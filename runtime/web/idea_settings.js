// Only inspect the branch connected to this Idea. No graph serialization or queueing.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

import { attachPreview, displayedFrame } from "./idea_preview.js";
import { currentDirection, favoriteDirection } from "./canvas_text.js";

const kind = n => n?.comfyClass || n?.type;
export const widget = (n,key) => n?.widgets?.find(w=>w.name===key);
const value = (n,key) => widget(n,key)?.value;
const sweep = "XStudioCheckpointSweep";
const modelKeys = {UNETLoader:"unet_name",CheckpointLoaderSimple:"ckpt_name",[sweep]:"checkpoint"};
const stackType = "Orion4DModelOnlyLoRAStack";
const adapterTypes = [stackType,"LoraLoader","LoraLoaderModelOnly"];
const samplerKeys = ["sampler_name","scheduler","cfg","steps"];
export const finalMode="Final prompt";
const input = (n,key) => n?.inputs?.find(i=>i.name===key);
function source(n,key) {
    const slot=n?.inputs?.findIndex(i=>i.name===key);
    let node=slot>=0 ? n.getInputNode(slot) : null;
    const seen=new Set();
    while(kind(node)==="Reroute" && !seen.has(node)){
        seen.add(node);
        node=node.getInputNode(0);
    }
    return node;
}

export function renders(idea) {
    return (idea.graph?._nodes ?? []).filter(n=>kind(n)==="XStudioCanvasRender" &&
        (source(n,"family")?.id===idea.id || source(n,"positive")?.id===idea.id));
}

function wire(idea) {
    const targets=renders(idea);
    const render=targets.length===1 ? targets[0] : null;
    const adapters=[],seen=new Set();
    let loader=source(render,"model");
    while(loader && !modelKeys[kind(loader)] && !seen.has(loader)){
        seen.add(loader);
        if(adapterTypes.includes(kind(loader))) adapters.push(loader);
        loader=source(loader,"model");
    }
    let clip=source(render,"clip");
    const visited=new Set();
    while(kind(clip)==="LoraLoader" && !visited.has(clip)){
        visited.add(clip);
        clip=source(clip,"clip");
    }
    return {render,loader,adapters,clip,vae:source(render,"vae")};
}

function readAdapter(n) {
    if(kind(n)===stackType){
        const raw=JSON.parse(value(n,"lora_stack_json")||"[]");
        return {type:kind(n),mode:n.mode,stack_enabled:raw.stack_enabled!==false,
                rows:Array.isArray(raw)?raw:raw.rows??[]};
    }
    return {type:kind(n),mode:n.mode,rows:[{name:value(n,"lora_name"),strength:value(n,"strength_model"),
        strength_clip:value(n,"strength_clip")}]};
}

const supportKeys = {CLIPLoader:["clip_name","type"],DualCLIPLoader:["clip_name1","clip_name2","type"],
    VAELoader:["vae_name"],CheckpointLoaderSimple:["ckpt_name"]};
function support(n,loader) {
    if(!n || n===loader || !supportKeys[kind(n)])return null;
    return {type:kind(n),values:Object.fromEntries(supportKeys[kind(n)].map(k=>[k,value(n,k)]))};
}

export function previewFor(idea){
    const targets=renders(idea);
    if(targets.length===1)return displayedFrame(targets[0]);
}

export function capturePreview(idea,frame){
    const branch=wire(idea);
    return attachPreview(capture(idea,branch),frame,branch.adapters.map(node=>String(node.id)));
}

export function capture(idea,branch=wire(idea)) {
    const {render,loader,adapters,clip,vae}=branch;
    const setup={family:value(idea,"family"),keep:value(idea,"keep"),avoid:value(idea,"avoid")};
    if(value(idea,"mode")!==finalMode&&["fixed","reproduce"].includes(value(idea,"wildcard_mode"))){
        setup.wildcard_mode=value(idea,"wildcard_mode");
        setup.populated_text=value(idea,"populated_text");
    }
    const direction=currentDirection(idea);
    if(direction)setup.direction=direction;
    if(render){
        for(const k of [...samplerKeys,"attention"]) setup[k]=value(render,k);
        const key=modelKeys[kind(loader)];
        if(key){
            setup.checkpoint=value(loader,key);
            setup.root=kind(loader)===sweep ? (String(value(loader,"base_folder")).startsWith("checkpoints/")?"checkpoints":"diffusion_models")
                : kind(loader)==="CheckpointLoaderSimple"?"checkpoints":"diffusion_models";
            setup.folder=value(loader,"base_folder");
        }
        setup.clip=support(clip,loader);
        setup.vae=support(vae,loader);
        setup.adapters=adapters.map(readAdapter);
    } else {
        const palette=idea.graph?._nodes.filter(n=>kind(n)==="XStudioLookbook")??[];
        if(palette.length===1){
            const raw=JSON.parse(value(palette[0],"lora_stack_json")||"[]");
            setup.adapters=[{type:"XStudioLookbook",mode:palette[0].mode,
                stack_enabled:raw.stack_enabled!==false,rows:Array.isArray(raw)?raw:raw.rows??[]}];
        }
    }
    return {idea:value(idea,"idea")??"",negative:value(idea,"negative_prompt")??"",setup};
}

// The library indexes only applied LoRAs. The full editable stack remains
// in setup so a restore also preserves disabled rows and trigger overrides.
export function loras(setup) {
    return (setup?.adapters??[]).flatMap(stack=>{
        if((stack.mode??0)!==0 || stack.stack_enabled===false)return [];
        return (stack.rows??[]).filter(row=>{
            const weight=Number(row?.strength??1);
            return row?.name?.trim() && (row.enabled??true) && Number.isFinite(weight) && (weight!==0 || Boolean(row.strength_clip));
        });
    });
}

// Keep the favorite's order, weights, switches and duplicates. Preserve
// unrelated working rows as disabled alternatives instead of deleting them.
function restoreRows(stack,old){
    const state=JSON.parse(old||"[]");
    const current=Array.isArray(state)?state:state.rows??[];
    const key=row=>String(row.name??"").replaceAll("\\","/").trim().toLowerCase();
    const rows=(stack.rows??[]).filter(row=>key(row));
    const included=new Map();
    for(const row of rows)included.set(key(row),(included.get(key(row))??0)+1);
    for(const row of current){
        const name=key(row);
        if(!name)continue;
        if(included.get(name)>0){
            included.set(name,included.get(name)-1);
            continue;
        }
        rows.push({...row,enabled:false});
    }
    return JSON.stringify({stack_enabled:stack.stack_enabled!==false,rows});
}

export async function restore(idea,entry,full,folders) {
    const current=wire(idea),{render,loader,clip,vae}=current;
    const s=full ? entry.setup : null;
    const replay=s && entry.replay;
    const changes=[];
    const change=(apply,undo)=>changes.push({apply,undo});
    const set=(n,key,next,values)=>{
        if(next===undefined)return;
        const w=widget(n,key);
        if(!w || input(n,key)?.link!=null)throw Error("Cannot change the connected or unavailable "+key+" field.");
        const options=values??w.options?.values;
        if(Array.isArray(options) && !options.includes(next))throw Error("Unavailable "+key+" · "+next);
        if(typeof w.value==="number" && (!Number.isFinite(next) || next<w.options?.min || next>w.options?.max))
            throw Error("Invalid "+key+" value.");
        const previous=w.value;
        const write=v=>{
            if(modelKeys[kind(n)]===key && n.studioRestoreModel)n.studioRestoreModel(v);
            else {
                w.value=v;
                w.callback?.call(w,v,app.canvas,n);
            }
            n.setDirtyCanvas?.(true,true);
        };
        change(()=>write(next),()=>write(previous));
    };
    function fixSeed(node,seed){
        const number=Number(seed);
        if(!Number.isSafeInteger(number) || number<0 || String(number)!==String(seed))
            throw Error("This seed cannot be restored exactly in ComfyUI's numeric control.");
        set(node,"seed",number);
        const policy=node.widgets.find(w=>w.name.startsWith("control_after"));
        if(policy)set(node,policy.name,"fixed");
    }
    if(s){
        if(replay){
            if(!render || source(render,"family")!==idea || source(render,"negative")!==idea)
                throw Error("Recreation needs Idea connected to both Base model and negative on Render.");
            const positive=source(render,"positive");
            if(positive!==idea && !(kind(positive)==="XStudioFinish" && source(positive,"prompt")===idea))
                throw Error("Recreation needs the direct Idea or Studio Trigger words connection.");
            if(Boolean(input(render,"reference")?.link!=null)!==(replay.mode==="Edit"))
                throw Error("Open the matching Studio "+replay.mode+" workflow before recreating this image.");
            const resolution=source(render,"width");
            if(kind(resolution)!=="XStudioResolution" || source(render,"height")!==resolution)
                throw Error("Recreation needs the Studio Resolution node connected to width and height.");
            if(typeof replay.positive!=="string" || typeof replay.negative!=="string")
                throw Error("The saved final prompt is incomplete.");
            set(idea,"mode",finalMode);
            fixSeed(render,replay.seed);
            if(replay.idea_seed!=null)fixSeed(idea,replay.idea_seed);
            set(resolution,"size_mode","Width + height");
            if(widget(resolution,"multiple_of"))set(resolution,"multiple_of","Auto");
            set(resolution,"width",replay.width);
            set(resolution,"height",replay.height);

        }
        set(idea,"family",s.family);
        set(idea,"keep",s.keep);
        set(idea,"avoid",s.avoid);
        const art=source(idea,"directions");
        if(kind(art)==="XStudioDirection"&&s.direction?.values){
            for(const w of art.widgets){
                if(w.type!=="combo"&&w.name!=="detail")continue;
                // Older favorites never opted in to automatic composition.
                const v=s.direction.values[w.name]??(w.name==="subject"?"Auto":w.name==="auto_details"?"Bypass":undefined);
                if(typeof v!=="string"||input(art,w.name)?.link!=null)continue;
                // Studio accepts saved literals that have since left a menu.
                set(art,w.name,w.type==="combo"&&v==="As written"?"Bypass":v,false);
            }
        }
        if(s.checkpoint){
            const key=modelKeys[kind(loader)];
            if(!render || !key)throw Error("Use a workflow with one connected Studio Render and model loader.");
            if(kind(loader)===sweep){
                const folder=Object.keys(folders).find(key=>folders[key].root===s.root && folders[key].names.includes(s.checkpoint));
                if(!folder)throw Error("Checkpoint unavailable · "+s.checkpoint);
                if(replay)set(loader,"mode","Fixed");
                set(loader,"base_folder",folder);
                set(loader,key,s.checkpoint,folders[folder].names);
            }else{
                if((s.root==="checkpoints")!==(kind(loader)==="CheckpointLoaderSimple"))
                    throw Error("Open the matching base model workflow or use Checkpoint Sweep.");
                set(loader,key,s.checkpoint);
            }
            // Replays restore the recorded stock controls, even on the same
            // base. Older prompt presets keep the original pinning behavior.
            if(replay || value(idea,"family")!==s.family || (s.clip?.values.type && value(clip,"type")!==s.clip.values.type)){
                for(const [node,part] of [[clip,s.clip],[vae,s.vae]]){
                    if(node===loader && (!part || part.type==="CheckpointLoaderSimple" && part.values.ckpt_name===s.checkpoint))continue;
                    if(!part && s.root==="checkpoints" && kind(node)==="CheckpointLoaderSimple"){
                        // A separate bundled loader can supply the same CLIP
                        // and VAE to a model-only sweep.
                        set(node,"ckpt_name",s.checkpoint);
                        continue;
                    }
                    if(!part || kind(node)!==part.type || node===loader)
                        throw Error("This base model needs different encoder or VAE connections. Open its By family workflow.");
                    for(const [key,val] of Object.entries(part.values))set(node,key,val);
                }
            }
        }
        for(const k of [...samplerKeys,"attention"])set(render,k,s[k]);
        if(s.adapters){
            const nodes=render ? current.adapters : idea.graph._nodes.filter(n=>kind(n)==="XStudioLookbook");
            const stacks=entry.imported && !nodes.length && !loras(s).length ? [] : s.adapters;
            if(nodes.length!==stacks.length)throw Error("This favorite needs a matching LoRA stack layout.");
            for(const [i,stack] of stacks.entries()){
                const n=nodes[i];
                if(kind(n)!==stack.type && !([stackType,"XStudioLookbook"].includes(stack.type) &&
                    [stackType,"XStudioLookbook"].includes(kind(n))))throw Error("LoRA loader types differ.");
                if([stackType,"XStudioLookbook"].includes(kind(n))){
                    const ui=widget(n,"orion_lora_stack_ui") ?? widget(n,"lora_stack_json");
                    if(!ui || input(n,"lora_stack_json")?.link!=null)throw Error("The Orion4D stack is unavailable or externally controlled.");
                    const old=value(n,"lora_stack_json");
                    const write=v=>{
                        if(n.studioRestoreLoraStack)n.studioRestoreLoraStack(v);
                        else ui.value=v;
                        n.setDirtyCanvas?.(true,true);
                    };
                    const saved=restoreRows(stack,old);
                    change(()=>write(saved),()=>write(old));
                }else{
                    const [row]=stack.rows;
                    if(!row?.name)throw Error("The saved LoRA has no filename.");
                    set(n,"lora_name",row.name);
                    set(n,"strength_model",row.strength);
                    set(n,"strength_clip",row.strength_clip);
                }
                const previous=n.mode;
                if([0,4].includes(stack.mode))change(()=>{n.mode=stack.mode;},()=>{n.mode=previous;});
            }
            const needed=loras(s);
            if(needed.length){
                const response=await api.fetchApi("/models/loras",{cache:"no-store"});
                if(!response.ok)throw Error("Could not check installed LoRAs.");
                const names=new Set(await response.json());
                const missing=needed.find(row=>!names.has(row.name));
                if(missing)throw Error("LoRA unavailable · "+missing.name);
            }
        }
    }
    if(!replay && value(idea,"mode")===finalMode)set(idea,"mode","Auto");
    if(widget(idea,"wildcard_mode")){
        set(idea,"wildcard_mode",replay?"populate":s?.wildcard_mode??"populate");
        set(idea,"populated_text",replay?"":s?.populated_text??"");
    }
    set(idea,"idea",replay?.positive??entry.idea);
    if(widget(idea,"negative_prompt"))set(idea,"negative_prompt",replay?.negative??entry.negative??"");
    const latest=wire(idea);
    if(!idea.graph || idea.graph!==app.graph || latest.loader!==loader || latest.render!==render ||
       latest.clip!==clip || latest.vae!==vae || latest.adapters.length!==current.adapters.length ||
       latest.adapters.some((node,i)=>node!==current.adapters[i]))
        throw Error("The workflow changed. Reopen the favorite.");
    const graph=idea.graph, applied=[];
    graph.beforeChange?.();
    try {
        for(const item of changes){applied.push(item);item.apply();}
    } catch(error) {
        for(const item of applied.reverse())item.undo();
        throw error;
    } finally {
        graph.afterChange?.();
        graph.setDirtyCanvas?.(true,true);
    }
    if(s)favoriteDirection(idea,s.direction,replay?.positive);
    else if(idea.properties)delete idea.properties.studio_locked_art;
}
