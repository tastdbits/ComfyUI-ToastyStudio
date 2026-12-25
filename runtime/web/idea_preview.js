// Associate the actual saved image or live sampler frame with its submitted
// job. The running-job label and the sweep picker can BOTH be ahead of it.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { jobDirection } from "./canvas_text.js";

const frames=new WeakMap();
const kind=n=>n?.comfyClass||n?.type;
const store=()=>app.extensionManager?._p?._s?.get?.("nodeOutput");
const imageKey=({type,subfolder,filename})=>JSON.stringify([type??"output",(subfolder??"").replaceAll("\\","/"),filename]);
function urlKey(src){
    if(src.startsWith("blob:"))return src;
    const url=new URL(src,location.href);
    return imageKey(Object.fromEntries(url.searchParams));
}

function renderOf(save){
    const slot=save.inputs?.findIndex(i=>i.name==="image");
    let n=slot>=0?save.getInputNode(slot):null;
    const seen=new Set();
    while(kind(n)==="Reroute"&&!seen.has(n)){
        seen.add(n);
        n=n.getInputNode(0);
    }
    if(kind(n)==="XStudioCanvasRender")return n;
}

export function trackPreviews(currentJob,lookup){
    // Live frames can precede Save by many seconds. Key inputs by job AND
    // node, then pin them to the displayed frame, never to the newest job.
    const inputs=new Map();
    const keyFor=(id,node)=>JSON.stringify([id,String(node)]);
    api.addEventListener("toasty_studio.render_inputs",({detail})=>{
        if(!detail?.prompt_id || !detail.replay)return;
        inputs.set(keyFor(detail.prompt_id,detail.render_id),detail);
        while(inputs.size>32)inputs.delete(inputs.keys().next().value);
    });
    function remember(render,key,id,index,live,record,storedDirection){
        if(!render||!id)return;
        const job=currentJob();
        const frame={id:id+"/"+index,live,renderId:String(render.id),
            direction:jobDirection(id,render)??storedDirection,
            record:record??inputs.get(keyFor(id,render.id)),
            job:job?.id===id&&job.graph===render.graph?job:null,
            lookup:()=>lookup(id)};
        const history=frames.get(render)??new Map();
        history.set(key,frame);
        // Retain just the associations, never full-size images. Keep the last
        // saved frame while the next live previews are being decoded.
        const prior=[...history.keys()].filter(k=>k.startsWith("blob:")===live);
        while(prior.length>5)history.delete(prior.shift());
        frames.set(render,history);
    }
    api.addEventListener("executed",({detail})=>{
        if(!detail?.output?.images?.length || detail.workflow_id && detail.workflow_id!==app.graph?.id)return;
        const save=app.graph?.getNodeById(detail.display_node??detail.node);
        if(kind(save)!=="XStudioSave")return;
        const render=renderOf(save);
        detail.output.images.forEach((file,index)=>{
            if(file?.filename)remember(render,imageKey(file),detail.prompt_id,index,false,
                detail.output.studio_replay?.[index]??detail.output.studio_replay?.[0],
                detail.output.studio_choices?.[index]??detail.output.studio_choices?.[0]);
        });
    });
    api.addEventListener("b_preview_with_metadata",({detail})=>{
        if(!detail?.jobId || detail.workflowId && detail.workflowId!==app.graph?.id)return;
        const render=app.graph?.getNodeById(detail.displayNodeId??detail.nodeId);
        if(kind(render)!=="XStudioCanvasRender")return;
        // Comfy owns and releases the blob URLs. Read the URL it assigned.
        queueMicrotask(()=>{
            const url=store()?.getNodeImageUrls?.(render)?.[0];
            if(url?.startsWith("blob:"))remember(render,url,detail.jobId,0,true);
        });
    });
}

export function displayedFrame(render){
    const history=frames.get(render);
    if(!history)return;
    const index=render.imageIndex>=0?render.imageIndex:0;
    const image=render.imgs?.[index];
    const src=image?.currentSrc || image?.src || store()?.getNodeImageUrls?.(render)?.[index];
    if(!src)return;
    const frame=history.get(urlKey(src));
    if(frame)return {...frame,image,src};
}

export async function thumbnail(frame){
    let image=frame.image;
    if(!image?.naturalWidth){
        image=new Image();
        image.src=frame.src;
        await image.decode();
    }
    const canvas=document.createElement("canvas");
    const scale=Math.min(1,320/Math.max(image.naturalWidth,image.naturalHeight));
    canvas.width=Math.max(1,Math.round(image.naturalWidth*scale));
    canvas.height=Math.max(1,Math.round(image.naturalHeight*scale));
    const context=canvas.getContext("2d");
    context.imageSmoothingQuality="high";
    context.drawImage(image,0,0,canvas.width,canvas.height);
    return canvas.toDataURL("image/webp",0.82);
}

export async function attachPreview(content,frame,stackIds){
    if(!frame)return content;
    // Freeze pixels at click time, before waiting for any job or file reads.
    const image=await thumbnail(frame);
    const s=content.setup;
    // Don't take the next job's choices from the current widgets.
    if(frame.direction)s.direction=frame.direction;
    else delete s.direction;
    let stacks;
    if(frame.record?.replay){
        const record=frame.record;
        if(String(record.render_id)!==frame.renderId)throw Error("This image belongs to a different Render node.");
        content.replay=record.replay;
        Object.assign(s,record.settings);
        stacks=new Map(Object.entries(record.stacks??{}));
        if(record.stock){
            const pending=new Map(Object.entries(record.stock));
            for(const [i,id] of stackIds.entries()){
                const stack=s.adapters[i];
                if(!["LoraLoader","LoraLoaderModelOnly"].includes(stack.type))continue;
                const saved=pending.get(id);
                if(!saved){stack.mode=4;continue;}
                if(saved.type!==stack.type||!saved.row)
                    throw Error("Cannot recreate this preview with the current LoRA controls.");
                pending.delete(id);
                const {name,strength,clip}=saved.row;
                stack.mode=0;
                stack.rows=[{name,strength,...(stack.type==="LoraLoader"?{strength_clip:clip}:{})}];
            }
            if(pending.size)throw Error("The preview's LoRA loaders have changed.");
        }
    }else if(s.folder!=null){
        let info=frame.job?.info??await frame.job?.request?.catch(()=>null);
        if(!info)info=await frame.lookup();
        const label=info?.labels.get(frame.renderId);
        if(!label)throw Error("Couldn't verify the checkpoint for this preview. Wait for Render to finish and try again.");
        const {checkpoint,folder,settings}=label;
        stacks=label.stacks;
        Object.assign(s,settings,{checkpoint,folder,root:folder.startsWith("checkpoints/")?"checkpoints":"diffusion_models"});
    }
    if(stacks){
        // The submitted branch excludes bypassed nodes. Keep their rows
        // available for editing, but don't list them as applied.
        for(const [i,id] of stackIds.entries()){
            const stack=s.adapters[i];
            if(stack.type!=="Orion4DModelOnlyLoRAStack")continue;
            const raw=stacks.get(id);
            if(raw==null){stack.mode=4;continue;}
            const state=JSON.parse(raw);
            stack.mode=0;
            stack.stack_enabled=state.stack_enabled!==false;
            stack.rows=Array.isArray(state)?state:state.rows??[];
        }
    }
    content.preview={id:frame.id,image,live:frame.live};
    return content;
}
