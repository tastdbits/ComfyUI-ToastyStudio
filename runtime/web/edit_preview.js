import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

// Work on a queue snapshot only. Never disconnect links or change a user's seed policy.
const kind=n=>n?.comfyClass||n?.type;
const widget=(n,name)=>n?.widgets?.find(w=>w.name===name);
const linked=(a,b)=>Array.isArray(a)&&Array.isArray(b)&&String(a[0])===String(b[0])&&a[1]===b[1];
const maxSeed=Number.MAX_SAFE_INTEGER;
const next=s=>s>=maxSeed?0:s+1;
const busy=new WeakSet();
const mounted=new WeakSet();
const panels=new WeakMap();
let installed=false, hasLookbook=false;
const converter="XStudioTagsToNaturalLanguage";
const execution=()=>app.extensionManager?._p?._s?.get?.("execution");
const activeWorkflow=()=>app.extensionManager?.workflow?.activeWorkflow;
const validCount=n=>Number.isInteger(n)&&n>=1&&n<=100;
const quantity=n=>n+(n===1?" image":" images");
function notify(summary,detail,severity="info"){
    app.extensionManager.toast.add({severity,summary,detail,life:5400});
}
// These are partial graphs. app.queuePrompt would rebuild the entire canvas
// and run its seed/sweep hooks. Register the same tab ownership as Run so
// Comfy routes text, sampler previews, Save results and errors to this tab.
async function enqueue(owner,output,workflow){
    const result=await api.queuePrompt(0,{output,workflow});
    const id=result?.prompt_id;
    if(!id)throw Error("ComfyUI did not return a job ID. Check the queue before retrying.");
    if(owner){
        try{execution()?.registerJobOwner?.(id,owner)}
        catch(error){console.warn("Studio could not associate the submitted job with its tab.",error)}
    }
    const errors=Object.values(result.node_errors??{});
    if(errors.length)throw Error(errors[0].errors?.[0]?.message||"Check the Studio connections and model settings.");
    return id;
}
function branch(graph,ids) {
    const picked={};
    function visit(id){
        if(Object.hasOwn(picked,id))return;
        const n=graph[id];
        if(!n)throw Error("Missing connected node. Check the Studio workflow.");
        picked[id]=n;
        for(const link of Object.values(n.inputs))if(Array.isArray(link)&&link.length===2&&graph[link[0]])visit(link[0]);
    }
    ids.forEach(visit);
    return picked;
}
function shown(id,outputs=app.nodeOutputs){
    // A blank Avoid list is valid. A newly created, empty text widget
    // without an execution result is not a completed Avoid list.
    const raw=outputs?.[id]?.text;
    return Array.isArray(raw)?raw[0]:raw;
}
function complete(outputs,pos,neg){
    const text=shown(pos,outputs);
    return typeof text==="string"&&text.trim()!==""&&typeof shown(neg,outputs)==="string";
}
// Match both text outputs to this exact submission. A tiny or cached text
// pass can finish before the POST returns, so recover it by ID if necessary.
function waitForText(node,id,pos,neg){
    return new Promise((resolve,reject)=>{
        const outputs={};
        let timer,failures=0,finished=false;
        const listeners={
            executed:detail=>{outputs[detail.display_node??detail.node]=detail.output},
            execution_error:detail=>finish(detail.exception_message||"Composition failed. Check Idea and Art direction."),
            execution_interrupted:()=>finish("Composition stopped. Compose again to retry."),
            execution_success:()=>{if(complete(outputs,pos,neg))finish(null,outputs)}
        };
        function receive({type,detail}){
            if(detail?.prompt_id===id)listeners[type](detail);
        }
        function finish(message,result){
            if(finished)return;
            finished=true;
            clearTimeout(timer);
            for(const name in listeners)api.removeEventListener(name,receive);
            if(message)reject(Error(message));
            else resolve(result);
        }
        async function check(){
            if(!node.graph)return finish("The preview workflow was closed.");
            try{
                const response=await api.fetchApi("/jobs/"+encodeURIComponent(id),{
                    cache:"no-store",signal:AbortSignal.timeout(10000)
                });
                if(response.status===404)return finish("Preview removed. Compose again to retry.");
                if(!response.ok)throw Error();
                const job=await response.json();
                if(job.status==="completed"){
                    if(complete(job.outputs,pos,neg))return finish(null,job.outputs);
                    return finish("Missing prompt text. Check Idea and the preview connections.");
                }
                if(["failed","cancelled","canceled"].includes(job.status))
                    return finish("Preview failed or was removed. Compose again to retry.");
                if(!["pending","in_progress"].includes(job.status))throw Error();
                failures=0;
            }catch{
                if(++failures>=3)return finish("Lost connection to ComfyUI. Check the queue, then compose again.");
            }
            if(!finished)timer=setTimeout(check,3000);
        }
        for(const name in listeners)api.addEventListener(name,receive);
        timer=setTimeout(check,800);
    });
}
function updateSeed(node,value){
    const w=widget(node,"seed");
    if(w){w.value=value;node.setDirtyCanvas?.(true,true)}
}
function advanceIdea(node,seed){
    const policy=node?.widgets?.find(w=>w.name.startsWith("control_after"))?.value;
    if(policy==="increment")updateSeed(node,next(seed));
    if(policy==="decrement")updateSeed(node,seed>0?seed-1:0);
    if(policy==="randomize")updateSeed(node,Math.floor(Math.random()*maxSeed));
}
async function previewConversion(node){
    if(busy.has(node))return;
    busy.add(node);
    try{
        const owner=activeWorkflow();
        const {output,workflow}=await app.graphToPrompt();
        if(node.graph!==app.graph||output[node.id]?.class_type!==converter)
            throw Error("Open the workflow and enable the converter first.");
        const id=Object.keys(output).find(k=>output[k].class_type==="PreviewAny"&&
            linked(output[k].inputs.source,[node.id,0]));
        if(!id)throw Error("Connect natural_language to a Preview Any node.");
        const preview=branch(output,[id]);
        if(Object.keys(preview).length!==2)throw Error("For a conversion-only preview, paste tags directly into the converter.");
        await enqueue(owner,preview,workflow);
        notify("Tags to Natural Language","Check tags_input. No image was queued.");
    }catch(error){
        notify("Tags to Natural Language",error?.message||"Check the converter connections.","warn");
    }finally{busy.delete(node)}
}
async function submit(render,compose,count){
    if(busy.has(render))return;
    busy.add(render);
    const edit=render.inputs?.some(i=>i.name==="reference"&&i.link!=null);
    const title=edit?"Studio Edit":"Studio Create";
    const panel=panels.get(render);
    const owner=activeWorkflow();
    let done=0;
    try{
        if(compose)panel.preview(null,"Composing text…");
        else panel.progress("Preparing "+quantity(count)+"…");
        if(render.graph!==app.graph)throw Error("Open the "+title+" tab first.");
        if(!compose&&!validCount(count))throw Error("Choose 1 to 100 images.");
        const {output,workflow}=await app.graphToPrompt();
        const g=JSON.parse(JSON.stringify(output));
        const r=g[render.id]?.inputs;
        if(render.graph!==app.graph||activeWorkflow()!==owner||!r)throw Error("Open the workflow and enable Render first.");
        const ideaId=r.family?.[0],idea=g[ideaId];
        if(idea?.class_type!=="XStudioPrompt"||typeof idea.inputs.family!=="string")
            throw Error("Connect basemodel on Idea to basemodel on Render.");
        const find=link=>Object.keys(g).find(id=>g[id].class_type==="PreviewAny"&&linked(g[id].inputs.source,link));
        let pos=find(r.positive);
        // A direct Render wire can bypass the optional trigger node. Preview that exact wire.
        if(!pos&&linked(r.positive,[ideaId,0])){
            const finish=Object.keys(g).find(id=>g[id].class_type==="XStudioFinish"&&linked(g[id].inputs.prompt,r.positive));
            if(finish)pos=find([finish,0]);
            if(pos)g[pos].inputs.source=r.positive;
        }
        const neg=find(r.negative),notes=find([ideaId,2]),art=find([ideaId,4]);
        if(!pos||!neg)throw Error("Reconnect Final prompt and Avoid list to the Studio prompt outputs.");
        if(compose){
            // Reuse the Desk's trigger reader. The model branch and source image are unnecessary here.
            const finish=g[r.positive[0]],stack=g[finish?.inputs.triggers?.[0]];
            if(finish?.class_type==="XStudioFinish"&&stack?.class_type==="Orion4DModelOnlyLoRAStack"){
                if(!hasLookbook)throw Error("Install ToastyStudio Lookbook to preview Orion4D trigger words without loading weights.");
                stack.class_type="XStudioLookbook";
                stack.inputs={lora_stack_json:stack.inputs.lora_stack_json};
                finish.inputs.triggers=[finish.inputs.triggers[0],0];
            }
            const converted=idea.inputs.tags_input??idea.inputs.converted_idea;
            const raw=Array.isArray(converted)&&g[converted[0]]?.class_type===converter&&find(converted);
            const preview=branch(g,[pos,neg,notes,art,raw].filter(Boolean));
            if(Object.values(preview).some(n=>["XStudioSave","XStudioCanvasRender","UNETLoader","CheckpointLoaderSimple","XStudioCheckpointSweep"].includes(n.class_type)))
                throw Error("This preview depends on a model. Use the standard Studio prompt connections.");
            const id=await enqueue(owner,preview,workflow);
            // This text-only queue bypasses ComfyUI's standard afterQueued widget hook.
            if(idea.inputs.wildcard_mode==="reproduce"&&app.graph===render.graph)
                render.graph?.getNodeById(ideaId)?.studioWildcardQueued?.();
            panel.preview(null,"Waiting for preview…");
            const results=await waitForText(render,id,pos,neg);
            if(render.graph!==app.graph||activeWorkflow()!==owner||app.graph.getNodeById(render.id)!==render)
                throw Error("Tab changed. Compose again in this workflow.");
            // Catch up if the websocket finished before job registration.
            for(const key of [pos,neg,notes,art,raw]){
                if(key&&typeof shown(key,results)==="string"&&shown(key)!==shown(key,results))
                    app.nodeOutputs[key]=results[key];
            }
            const source=app.graph.getNodeById(ideaId);
            if(Number.isSafeInteger(idea.inputs.seed)&&widget(source,"seed")?.value===idea.inputs.seed)
                advanceIdea(source,idea.inputs.seed);
            panel.preview({pos,neg,positive:shown(pos,results),negative:shown(neg,results)},"Preview ready · Text only");
            return;
        }
        const positive=shown(pos),negative=shown(neg);
        const draft=panel.draft;
        if(!draft||draft.pos!==pos||draft.neg!==neg||positive!==draft.positive||negative!==draft.negative){
            panel.preview(null,"Compose to refresh the text");
            throw Error("Click Compose preview first and wait for Final prompt.");
        }
        const save=Object.keys(g).find(id=>g[id].class_type==="XStudioSave"&&linked(g[id].inputs.image,[render.id,0]));
        if(!save)throw Error("Connect the Render image to Studio Save.");
        if(!Number.isSafeInteger(r.seed)||r.seed<0)throw Error("Use a numeric image seed on Render, up to "+maxSeed+".");
        if((edit||idea.inputs.mode==="Edit")&&!r.reference)
            throw Error("Connect a reference image for Edit or use Create mode.");
        const reference=r.reference&&g[r.reference[0]];
        if(reference?.class_type==="LoadImage"&&!reference.inputs.image)
            throw Error("Choose a source image before queuing.");
        // Lock both displayed strings, including the already applied LoRA triggers.
        r.positive=positive;
        r.negative=negative;
        r.family=idea.inputs.family;
        // This path deliberately skips Idea. Carry the two displayed strings
        // with the locked prompt rather than resolving Vary again.
        const imported=app.graph.getNodeById(ideaId)?.studioImportedNotes;
        const displayed=notes&&shown(notes);
        if(displayed){
            let raw=displayed;
            if(imported?.display===displayed){
                raw=imported.raw;
                if(imported.seed&&!raw.startsWith(r.family+" | "+imported.seed+" | "))
                    raw=[r.family,imported.seed,raw].join(" | ");
            }
            g[save].inputs.studio_notes=raw;
        }
        if(art&&shown(art)){
            g[save].inputs.studio_direction=shown(art);
            const values=g[idea.inputs.directions?.[0]]?.inputs;
            if(values)workflow.extra={...workflow.extra,toasty_queued_art:{art:shown(art),values}};
        }
        for(const n of Object.values(g))if(["XStudioResolution","XStudioSize"].includes(n.class_type)&&linked(n.inputs.family,[ideaId,3]))n.inputs.family=r.family;
        // Only Save is an output. An invalid image branch must fail the
        // submission instead of succeeding with just two text previews.
        const graph=branch(g,[save]);
        if(graph[ideaId])throw Error("A custom link still requires a new prompt. Check the Studio connections.");
        const saved=workflow.nodes.find(n=>String(n.id)===String(render.id));
        const seed=widget(render,"seed");
        for(;done<count;done++){
            if(render.graph!==app.graph||activeWorkflow()!==owner)throw Error("Workflow changed. Remaining images were not queued.");
            panel.progress("Queuing "+(done+1)+" of "+count+"…");
            if(saved?.widgets_values)saved.widgets_values[0]=r.seed;
            if(saved?.widgets_values_named)saved.widgets_values_named.seed=r.seed;
            await enqueue(owner,graph,workflow);
            const used=r.seed;
            r.seed=next(used);
            if(seed?.value===used)updateSeed(render,r.seed);
        }
        panel.progress("Queued "+done+" of "+count+" · See Queue");
        notify(title,"Queued "+quantity(done)+" with the displayed prompt.");
    }catch(err){
        const problem=Object.values(err?.response?.node_errors??{})[0]?.errors?.[0];
        const message=problem?.details||problem?.message||err?.response?.error?.message||err?.message||"Check the Studio workflow inputs.";
        if(compose)panel.preview(null,"Preview failed · Try again",message);
        else panel.progress(validCount(count)?"Queued "+done+" of "+count+" · Stopped":"Choose 1 to 100 images",message);
        notify(title,(done?"Queued "+done+" of "+count+" before stopping. ":"")+message,"warn");
    }finally{busy.delete(render);panel.refresh()}
}
// A normal Run and a Studio PNG can also supply a complete pair. Wait for
// both nodes from the same Run, including when the negative string is empty.
function observePreview(render,detail){
    const panel=panels.get(render);
    if(!panel||busy.has(render))return;
    const source=(node,key)=>node.getInputNode(node.inputs.findIndex(i=>i.name===key));
    const idea=source(render,"family"),positive=source(render,"positive");
    if(kind(idea)!=="XStudioPrompt"||source(render,"negative")!==idea||!positive)return;
    const target=(node,slot)=>node?.getOutputNodes(slot)?.find(n=>kind(n)==="PreviewAny");
    const finish=positive===idea?idea.getOutputNodes(0)?.find(n=>kind(n)==="XStudioFinish"):null;
    const pos=target(positive,0)??target(finish,0),neg=target(idea,1);
    if(!pos||!neg)return;
    if(detail){
        const key=String(detail.display_node??detail.node);
        if(key!==String(pos.id)&&key!==String(neg.id))return;
        if(!panel.seen||panel.job!==detail.prompt_id){
            panel.job=detail.prompt_id;
            panel.seen=new Set();
            panel.preview(null,"Updating preview…");
        }
        panel.seen.add(key);
        if(panel.seen.size<2)return;
    }
    if(complete(app.nodeOutputs,pos.id,neg.id)){
        panel.preview({pos:String(pos.id),neg:String(neg.id),positive:shown(pos.id),negative:shown(neg.id)},
            detail?"Preview ready · From Run":"Preview ready · From image");
    }
}

function controls(node){
    const row=(name,options={})=>{
        const element=document.createElement("div");
        element.className="xs-preview-row";
        const height=34;
        const w=node.addDOMWidget(name,"XS_PREVIEW",element,{
            serialize:false,hideOnZoom:false,margin:4,
            getMinHeight:()=>height,getMaxHeight:()=>height,...options
        });
        w.serialize=false;
        w.computeSize=width=>[width,height];
        return w;
    };
    function button(label,title,action){
        const b=document.createElement("button");
        b.type="button";
        b.textContent=label;
        b.title=title;
        b.onclick=action;
        return b;
    }
    const compose=row("Compose preview");
    compose.callback=()=>submit(node,true,0);
    const start=button("Compose preview","Create Final prompt and Avoid list without rendering any images.",compose.callback);
    const status=document.createElement("span");
    status.setAttribute("role","status");
    compose.element.append(start,status);

    const input=document.createElement("input");
    Object.assign(input,{type:"number",min:"1",max:"100",step:"1",value:"1",inputMode:"numeric"});
    input.setAttribute("aria-label","Number of images");
    input.title="Type a whole number from 1 to 100. This count applies only to Queue preview.";
    const images=row("Images",{getValue:()=>input.valueAsNumber,setValue:v=>{
        input.value=String(v);
        panels.get(node)?.refresh();
    }});
    const adjust=delta=>{
        input.value=String(validCount(input.valueAsNumber)?Math.max(1,Math.min(100,input.valueAsNumber+delta)):1);
        input.oninput();
    };
    const minus=button("−","One fewer image",()=>adjust(-1));
    const plus=button("+","One more image",()=>adjust(1));
    minus.setAttribute("aria-label",minus.title);
    plus.setAttribute("aria-label",plus.title);
    const stepper=document.createElement("div");
    stepper.append(minus,input,plus);
    const caption=document.createElement("span");
    images.element.append(stepper,caption);

    const queue=row("Queue preview");
    queue.callback=()=>submit(node,false,input.valueAsNumber);
    const send=button("","Queue preview using the displayed text, current checkpoint and successive Render seeds.",queue.callback);
    send.className="xs-queue";
    const progress=document.createElement("span");
    progress.setAttribute("role","status");
    queue.element.append(send,progress);

    const panel={
        preview(draft,message,error){
            this.draft=draft;
            status.textContent=message;
            status.title=error??draft?.positive??message;
            status.dataset.state=error?"warn":draft?"ready":"";
            this.progress();
        },
        progress(message="Same prompt · New seed per image",error){
            progress.textContent=message;
            progress.title=error??message;
            progress.dataset.state=error?"warn":"";
            this.refresh();
        },
        refresh(){
            const count=input.valueAsNumber,valid=validCount(count),locked=busy.has(node);
            start.disabled=locked;
            // The count can be set while waiting for text. Freeze it only
            // during a batch so the label matches the jobs being submitted.
            input.disabled=locked&&!!this.draft;
            minus.disabled=input.disabled||count===1;
            plus.disabled=input.disabled||count===100;
            caption.textContent=valid?"Number of images  ·  1–100":"Enter a whole number from 1 to 100";
            caption.dataset.state=valid?"":"warn";
            send.disabled=locked||!valid||!this.draft;
            send.textContent=valid?"Queue "+quantity(count):"Queue preview";
            send.setAttribute("aria-label","Queue preview · "+send.textContent);
        }
    };
    panels.set(node,panel);
    input.oninput=()=>panel.progress();
    input.onkeydown=e=>{
        e.stopPropagation();
        if(e.key==="Enter"){e.preventDefault();input.blur()}
    };
    input.onwheel=e=>e.preventDefault();
    panel.preview(null,"Text only · See Final prompt");
}
function attach(node){
    if(mounted.has(node))return;
    if(kind(node)===converter){
        if(!(node.getOutputNodes(0)??[]).some(n=>kind(n)==="PreviewAny"))return;
        mounted.add(node);
        const w=node.addWidget("button","Preview conversion",null,()=>previewConversion(node),{serialize:false});
        w.serialize=false;
        node.setSize([node.size[0],Math.max(node.size[1],node.computeSize()[1]+12)]);
        return;
    }
    if(kind(node)!=="XStudioCanvasRender")return;
    mounted.add(node);
    controls(node);
    const h=Math.max(node.size[1],node.computeSize()[1]+6);
    if(h>node.size[1])node.setSize([node.size[0],h]);
}
app.registerExtension({
    name:"ToastyStudio.EditPreview",
    beforeRegisterNodeDef(_class,data){
        if(data.name==="XStudioLookbook")hasLookbook=true;
        if([converter,"XStudioCanvasRender"].includes(data.name))installed=true;
    },
    setup(){
        if(!installed)return;
        const style=document.createElement("style");
        style.textContent=`
        .xs-preview-row{display:grid;grid-template-columns:minmax(120px,36%) minmax(0,1fr);gap:12px;align-items:stretch;padding:1px 10px;box-sizing:border-box;color-scheme:dark;color:#d7e0e3;font:13px/1.2 system-ui,sans-serif}
        .xs-preview-row>span{align-self:center;text-overflow:ellipsis;white-space:nowrap;overflow:hidden}
        .xs-preview-row [data-state=warn]{color:#ffcc8c}
        .xs-preview-row [data-state=ready]{color:#8de1ce}
        .xs-preview-row>div{display:grid;grid-template-columns:1fr 1.6fr 1fr;gap:3px}
        .xs-preview-row button,.xs-preview-row input{min-width:0;box-sizing:border-box;margin:0;padding:0 4px;font:600 14px system-ui;text-align:center;border-radius:6px;color:#edf4f5;background:#242c30;border:1px solid #516067}
        .xs-preview-row input{appearance:textfield;background:#141b1e;font-variant-numeric:tabular-nums}
        .xs-preview-row input::-webkit-inner-spin-button,.xs-preview-row input::-webkit-outer-spin-button{appearance:none}
        .xs-preview-row button{cursor:pointer}
        .xs-preview-row div button{font-size:19px;font-weight:400}
        .xs-preview-row button.xs-queue{background:#8de1ce;color:#09231f;border-color:transparent}
        .xs-preview-row button:hover:enabled{filter:brightness(1.2)}
        .xs-preview-row button:disabled,.xs-preview-row input:disabled{cursor:default;opacity:.49}
        .xs-preview-row :focus-visible{outline:2px solid #8de1ce;outline-offset:1px}
        `;
        document.head.append(style);
        api.addEventListener("executed",({detail})=>{
            if(!detail?.output?.text||detail.workflow_id&&detail.workflow_id!==app.graph?.id)return;
            if(execution()?.rememberStampAndCheckOutputOwner?.(detail.prompt_id,detail.workflow_id)===false)return;
            queueMicrotask(()=>{for(const node of app.graph?._nodes??[])observePreview(node,detail)});
        });
    },
    nodeCreated(node){
        if(kind(node)==="XStudioCanvasRender"&&!app.configuringGraph)attach(node);
    },
    afterConfigureGraph(){for(const n of app.graph?._nodes??[])attach(n)},
    afterLoadGraph(){
        const graph=app.graph;
        requestAnimationFrame(()=>{
            if(graph===app.graph)for(const node of graph._nodes)observePreview(node);
        });
    }
});
