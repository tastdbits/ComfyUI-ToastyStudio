import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const type = n => n?.comfyClass || n?.type;
const widget = (n, key) => n?.widgets?.find(w => w.name === key);
const sweep = "XStudioCheckpointSweep";
const loaderKey = n => ({UNETLoader:"unet_name", CheckpointLoaderSimple:"ckpt_name", [sweep]:"checkpoint"})[type(n)];
const modelName = n => String(widget(n,loaderKey(n))?.value ?? "").replaceAll("\\","/");
const last = new WeakMap();
const pending = new WeakMap();
const attached = new WeakSet();
let installed=false, current, requestId=0, priming;

function warn(detail) {
    if (app.extensionManager?.toast) app.extensionManager.toast.add({severity:"warn",summary:"Studio model defaults",detail,life:6000});
    else console.warn("Studio Create",detail);
}

async function refresh() {
    const id=++requestId;
    const response=await api.fetchApi("/toasty-studio/create-defaults",{cache:"no-store"});
    if (!response.ok) throw new Error("Studio defaults unavailable");
    const data=await response.json();
    if (!data?.families || !data?.models) throw new Error("Missing Studio defaults");
    if (id===requestId) current=data;
    return data;
}

const input=(node,key) => node?.inputs?.find(i=>i.name===key);
function upstream(node,key) {
    const slot=node?.inputs?.findIndex(i=>i.name===key);
    return slot>=0 ? node.getInputNode(slot) : null;
}

function loaderFor(render) {
    const seen=new Set();
    let n=upstream(render,"model");
    while (n && !seen.has(n)) {
        if (loaderKey(n)) return n;
        seen.add(n);
        n=upstream(n,"model") ?? (type(n)==="Reroute" ? n.getInputNode(0) : null);
    }
}

const isRender = node => type(node)==="XStudioCanvasRender";
const isEdit = node => input(node,"reference")?.link!=null;

// Only replace the stock, dedicated Edit loader. Leave shared outputs, connected
// widget inputs and custom encoder chains alone.
function replacementClip(old,required) {
    if (!["CLIPLoader","DualCLIPLoader"].includes(type(old)) || old.mode!==0 ||
        old.inputs?.some(i=>i.link!=null) || old.outputs?.[0]?.links?.length!==1) return null;
    const next=window.LiteGraph.createNode(required);
    if (!next) return null;
    next.pos=[...old.pos];
    next.size=[old.size[0],Math.max(150,old.size[1])];
    if (old.color) next.color=old.color;
    if (old.bgcolor) next.bgcolor=old.bgcolor;
    const device=widget(old,"device")?.value;
    if (device && widget(next,"device")) widget(next,"device").value=device;
    return next;
}

function connectClip(render,old,next) {
    const graph=render.graph;
    const slot=render.inputs.findIndex(i=>i.name==="clip");
    if (slot<0 || upstream(render,"clip")!==old) return false;
    try {
        graph.add(next);
        next.connect(0,render,slot);
        if (upstream(render,"clip")!==next) throw new Error("CLIP reconnection failed");
    } catch (error) {
        if (next.graph===graph) graph.remove(next);
        if (!upstream(render,"clip")) old.connect(0,render,slot);
        return false;
    }
    graph.remove(old);
    return true;
}
const controls = ["steps","cfg","sampler_name","scheduler"];
function snapshot(n) {
    return controls.map(k=>widget(n,k)?.value);
}

function apply(render,loader,data,previous,manualReset=false) {
    const editing=isEdit(render);
    const mode=editing ? "Edit" : "Create";
    const sweeping=type(loader)===sweep;
    const other=editing ? data : data.edit;
    if (editing) data=data.edit;
    if (!data) return "Restart ComfyUI to load Studio Edit defaults.";
    const name=modelName(loader);
    // A model-only sweep keeps the attached encoder and VAE, even when
    // selecting a model that also appears in the other Studio catalog.
    if (sweeping && !data.models[name] && other?.models?.[name]) data=other;
    const item=data.models[name];
    if (sweeping && !item) return "No Studio sampling preset for "+name+". Kept the current steps, sampler, scheduler and CFG.";
    if (!item) return "No matching "+mode+" preset. Select a supported "+mode+" model before running.";
    const family=item.family;
    const preset=data.families[family];
    const prompt=upstream(render,"family");
    const changes=[];
    const set=(n,key,value)=>{
        const w=widget(n,key);
        if (!w || input(n,key)?.link!=null) return false;
        const options=w.options?.values;
        if (Array.isArray(options) && !options.includes(value)) return false;
        if (w.value!==value) changes.push([n,w,value]);
        return true;
    };

    const original=upstream(render,"clip"), vae=upstream(render,"vae");
    let clip=original;
    const clipType=widget(clip,"type")?.value;
    const required=preset.type==="flux" ? "DualCLIPLoader" : "CLIPLoader";
    const mismatch=(type(clip)==="CLIPLoader" && clipType!==preset.type) ||
        (editing && type(clip)!==required);
    const hint="Open By family → "+mode+" → "+family+" for the matching loaders.";
    if (!sweeping && !manualReset && (widget(prompt,"family")?.value!==family || mismatch)) {
        if (preset.type !== "checkpoint" &&
            (!preset.vae || !preset.clip || (preset.type === "flux" && !preset.t5))) {
            return "Set the encoder and VAE in ToastyStudio settings to switch loaders automatically.";
        }
        if (type(prompt)!=="XStudioPrompt" || !set(prompt,"family",family)) return hint;
        if (preset.type==="checkpoint") {
            if (clip!==loader || vae!==loader) return hint;
        } else {
            if (type(vae)!=="VAELoader") return hint;
            if (editing && type(clip)!==required) clip=replacementClip(original,required);
            if (type(clip)!==required) return hint;
            if (editing && (original.outputs?.[0]?.links?.length>1 || vae.outputs?.[0]?.links?.length>1)) return hint;
            if (!set(clip,"type",preset.type) || !set(vae,"vae_name",preset.vae)) return hint;
            if (preset.t5) {
                if (!set(clip,"clip_name1",preset.clip) || !set(clip,"clip_name2",preset.t5)) return hint;
            } else {
                // Keep a compatible encoder already picked for the destination family.
                // A type change still needs the destination's actual encoder weights.
                const oldFamily=data.families[widget(prompt,"family")?.value];
                const keep=clipType===preset.type && oldFamily?.type!==preset.type;
                if (!keep && !set(clip,"clip_name",preset.clip)) return hint;
            }
        }
    }

    for (const [i,k] of controls.entries()) {
        // Connected inputs take precedence. Respect edits made while the request was running.
        if (input(render,k)?.link!=null || widget(render,k)?.value!==previous[i]) continue;
        const value=item[k==="sampler_name" ? "sampler" : k];
        if (!set(render,k,value)) return "This server does not offer "+value+". Check Model defaults.";
    }
    if (clip!==original && !connectClip(render,original,clip)) return hint;
    for (const [n,w,value] of changes) {
        w.value=value;
        w.callback?.call(w,value,app.canvas,n);
        n.setDirtyCanvas?.(true,true);
    }
    if (changes.length) render.graph?.change?.();
    return "";
}

async function update(render,loader,reset=false) {
    const name=modelName(loader);
    const editing=isEdit(render);
    const token={};
    pending.set(render,token);
    // Use the last known settings synchronously for immediate queueing.
    if (current && !reset) {
        const message=apply(render,loader,current,snapshot(render));
        // Use the primed catalog for the whole batch. A delayed request
        // must never apply one checkpoint's settings to the following job.
        if(type(loader)===sweep && !message)return;
    }
    const before=snapshot(render);
    try {
        const data=await refresh();
        if (pending.get(render)!==token || !isRender(render) || isEdit(render)!==editing || loaderFor(render)!==loader ||
            modelName(loader)!==name) return;
        const message=apply(render,loader,data,before,reset);
        if (message) warn(message);
    } catch (e) {
        if (pending.get(render)===token) warn("Couldn't refresh model defaults. Check the Render settings.");
    }
}

function bindSweep(loader) {
    // A sweep is also advanced programmatically, sometimes without a combo event.
    // Synchronize all connected canvas samplers before the prompt is serialized.
    loader.studioSyncSweep = () => {
        if (!loader.graph || loader.mode!==0 || app.configuringGraph ||
            widget(loader,"mode")?.value==="Fixed" || loader.inputs?.some(i=>i.link!=null)) return;
        const renders=(loader.graph._nodes??[]).filter(n=>isRender(n) && n.mode===0 && loaderFor(n)===loader);
        if (!renders.length) return;
        if (!current) {
            priming??=refresh().catch(()=>warn("Could not load sweep presets. Check the Render settings."))
                .finally(()=>{priming=null;});
            return priming.then(()=>{ if(current)loader.studioSyncSweep(); });
        }
        last.set(loader,modelName(loader));
        const warnings=new Set();
        for(const render of renders){
            pending.delete(render);
            const message=apply(render,loader,current,snapshot(render));
            if(message)warnings.add(message);
        }
        for(const message of warnings)warn(message);
    };
}

function changed(loader) {
    if (!loader.graph || app.configuringGraph || !last.has(loader)) return;
    const next=modelName(loader);
    if (last.get(loader)===next) return;
    last.set(loader,next);
    for (const render of [...(loader.graph._nodes ?? [])]) {
        if (isRender(render) && loaderFor(render)===loader) update(render,loader);
    }
}

function attach(node) {
    if (!installed || attached.has(node)) return;
    const picker=widget(node,loaderKey(node));
    if (picker && loaderKey(node)) {
        attached.add(node);
        // A favorite restores its own tested sampler settings. Do not let a
        // previous async model-defaults request replace them after loading.
        node.studioRestoreModel = value => {
            for (const render of node.graph?._nodes ?? []) {
                if (isRender(render) && loaderFor(render) === node) pending.delete(render);
            }
            last.set(node,String(value).replaceAll("\\","/"));
            picker.value=value;
            node.setDirtyCanvas?.(true,true);
        };
        const original=picker.callback;
        picker.callback=function(...args) {
            const result=original?.apply(this,args);
            changed(node);
            return result;
        };
        if(type(node)===sweep){
            bindSweep(node);
            // Also catch a programmatic selection that bypassed the combo callback.
            const before=picker.beforeQueued;
            picker.beforeQueued=function(...args){
                const result=before?.apply(this,args);
                changed(node);
                return result;
            };
        }
        const onWidgetChanged=node.onWidgetChanged;
        node.onWidgetChanged=function(key,...args) {
            const result=onWidgetChanged?.call(this,key,...args);
            if (key===picker.name) changed(node);
            return result;
        };
        last.set(node,modelName(node));
    } else if (type(node)==="XStudioCanvasRender") {
        attached.add(node);
        const menu=node.getExtraMenuOptions;
        node.getExtraMenuOptions=function(canvas,options,...rest) {
            const result=menu?.call(this,canvas,options,...rest);
            if (isRender(this) && loaderFor(this)) options.unshift({
                content:"Reload Studio model defaults",
                callback:()=>update(this,loaderFor(this),true)
            });
            return result;
        };
    }
}

app.registerExtension({
    name:"ToastyStudio.CreateModelDefaults",
    beforeRegisterNodeDef(_class, data) {
        if (data.name==="XStudioCanvasRender") installed=true;
    },
    async setup() {
        if (!installed) return;
        const prime=()=>refresh().catch(()=>{});
        window.addEventListener("focus",prime);
        priming=prime();
        await priming;
        priming=null;
    },
    nodeCreated:attach,
    afterConfigureGraph() {
        // Opening a saved workflow, including a manual override, is not a model change.
        for (const node of app.graph?._nodes ?? []) {
            attach(node);
            if (loaderKey(node)) last.set(node,modelName(node));
        }
    }
});
