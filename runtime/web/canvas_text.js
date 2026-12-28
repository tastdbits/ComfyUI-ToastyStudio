import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const snapshotKey="toasty_text_preview";
const pending=new WeakMap();
const kind=node=>node?.comfyClass||node?.type;
const renderTypes=["XStudioCanvasRender","XStudioRender"];
let installed=false, artPort=false;
const readings=new WeakMap();
const submitted=new Map();
const canon=name=>name.replace(/[^a-z0-9]/gi,"").toLowerCase();
const jobKey=(id,idea)=>JSON.stringify([id,String(idea.id)]);
export function jobDirection(id,render){
    const idea=source(render,"family");
    if(kind(idea)==="XStudioPrompt")return submitted.get(jobKey(id,idea));
}

// Previous Studio PNGs have a labeled readout but no structured choices.
// Only read known fields, and keep the complete text in the separate preview.
function selections(node,info){
    const result={};
    const keys=new Map(node.widgets.filter(w=>w.type==="combo").map(w=>[canon(w.name),w.name]));
    for(const line of (typeof info?.art==="string"?info.art:"").split("\n")){
        const i=line.indexOf(" — ");
        const key=i>0&&keys.get(canon(line.slice(0,i)));
        if(key&&!result[key])result[key]=line.slice(i+3);
    }
    for(const key of keys.values()){
        if(typeof info?.selected?.[key]==="string")result[key]=info.selected[key];
    }
    // The Krea library supplies "Name. Descriptor". Trim the display copy
    // only, preserving decimal names like "Pony 2.5D Realism" and custom items.
    if(result.style){
        const options=node.widgets.find(w=>w.name==="style")?.options?.values;
        const end=result.style.indexOf(". ");
        if(end>0&&!(Array.isArray(options)&&options.includes(result.style)))
            result.style=result.style.slice(0,end).trim();
    }
    return result;
}
function displayChoices(idea,info){
    const node=source(idea,"directions");
    if(kind(node)!=="XStudioDirection")return;
    const resolved=selections(node,info);
    readings.set(node,{info,resolved});
    const subject=node.widgets.find(w=>w.name==="subject");
    if(info?.values?.subject==="Auto" && subject?.options?.values?.includes(resolved.subject)){
        node.studioAutoSubject=resolved.subject;
        source(node,"style_prompt")?.studioRefreshStyles?.();
    }
    for(const w of node.widgets){
        if(w.type!=="combo"||!w.options)continue;
        if(!Object.hasOwn(w,"studioTooltip"))w.studioTooltip=w.tooltip;
        const text=resolved[w.name];
        w.tooltip=text&&w.value==="Vary"?(w.name==="style"?"Vary · "+text:text):w.studioTooltip;
        // Change only the display. "Vary" stays the serialized value, and the
        // native combo retains its original values and navigation behavior.
        if(!w.studioLabel){
            w.studioLabel=true;
            const original=w.options.getOptionLabel;
            w.options.getOptionLabel=value=>{
                const literal=original?original(value):value;
                if(w.name==="subject" && value==="Auto" && w.value==="Auto" && node.studioAutoSubject)
                    return "Auto  ·  "+node.studioAutoSubject;
                if(value!=="Vary"||w.value!=="Vary")return literal;
                const last=readings.get(node);
                const previous=last?.info?.values?.[w.name];
                if(previous&&previous!=="Vary")return literal;
                const selection=last?.resolved?.[w.name];
                if(!selection)return literal;
                // LiteGraph also uses labels for HTML menu entries.
                const safe=selection.replaceAll("<","‹").replaceAll(">","›").replace(/\s+/g," ");
                return "Vary  ·  "+safe;
            };
        }
    }
    node.setDirtyCanvas?.(true,true);
}

export function currentDirection(idea){
    const node=source(idea,"directions");
    if(kind(node)!=="XStudioDirection")return;
    const values=Object.fromEntries(node.widgets.filter(w=>w.type==="combo"||w.name==="detail")
        .map(w=>[w.name,w.value]));
    const info=readings.get(node)?.info;
    if(info&&Object.entries(values).every(([k,v])=>info.values?.[k]===v))return info;
    return {values};
}

export function favoriteDirection(idea,info,positive){
    // A replay bypasses Art direction. Preserve its readout without changing
    // the text sent to Render or running the randomizer a second time.
    if(info?.art&&positive){
        (idea.properties??={}).studio_locked_art={positive,art:info.art,values:info.values};
    }else if(idea.properties)delete idea.properties.studio_locked_art;
    displayChoices(idea,info);
    for(const n of idea.getOutputNodes(4)??[]){
        if(kind(n)==="PreviewAny")app.nodeOutputs[n.id]={text:[typeof info?.art==="string"?info.art:""]};
    }
}

function composed({detail}){
    const info=detail?.output?.studio_choices?.[0];
    if(!info||detail.workflow_id&&detail.workflow_id!==app.graph?.id)return;
    const idea=app.graph?.getNodeById(detail.display_node??detail.node);
    if(kind(idea)!=="XStudioPrompt")return;
    idea.studioPopulate?.(detail.output.studio_populated?.[0]);
    if(detail.prompt_id){
        submitted.set(jobKey(detail.prompt_id,idea),info);
        while(submitted.size>64)submitted.delete(submitted.keys().next().value);
    }
    displayChoices(idea,info);
}

// Migrate a Studio preview column once. Keep the original four Idea slots
// and every existing ID, position and link, including any manual disconnects.
function addArtPreview(graph){
    if(!artPort||!Array.isArray(graph?.nodes)||!Array.isArray(graph.links)||!graph.links.every(Array.isArray))return;
    for(const idea of graph.nodes.filter(n=>n.type==="XStudioPrompt")){
        const outputs=idea.outputs;
        if(!outputs || outputs[2]?.name!=="notes" || ![4,5].includes(outputs.length))continue;
        if(outputs.length===4)outputs.push({name:"art_direction",type:"STRING",slot_index:4,links:[]});
        const port=outputs[4];
        if(port.name!=="art_direction"||idea.properties?.studio_art_preview)continue;
        const preview=slot=>graph.nodes.filter(n=>n.type==="PreviewAny"&&
            n.inputs?.some(i=>i.name==="source"&&i.link!=null&&outputs[slot]?.links?.includes(i.link)));
        const [notes]=preview(2);
        if(!notes||!idea.inputs?.some(i=>i.name==="directions"&&i.link!=null))continue;
        (idea.properties??={}).studio_art_preview=true;
        if(preview(4).length)continue;
        const x=notes.pos[0], w=Math.max(370,notes.size[0]), h=295;
        let y=notes.pos[1]+notes.size[1]+60;
        // Don't move a user's other nodes. Fit below any overlapping previews.
        for(const n of [...graph.nodes].sort((a,b)=>a.pos[1]-b.pos[1])){
            if(n.pos[0]<x+w+12 && n.pos[0]+n.size[0]>x-12 &&
               n.pos[1]<y+h+55 && n.pos[1]+n.size[1]>y-55)y=n.pos[1]+n.size[1]+60;
        }
        const next=(last,ids)=>Math.max(Number(last)||0,...ids.filter(Number.isSafeInteger))+1;
        const id=graph.last_node_id=next(graph.last_node_id,graph.nodes.map(n=>n.id));
        const link=graph.last_link_id=next(graph.last_link_id,graph.links.map(l=>l[0]));
        (port.links??=[]).push(link);
        graph.links.push([link,idea.id,4,id,0,"STRING"]);
        graph.nodes.push({id,type:"PreviewAny",title:"Art direction choices",
            pos:[x,y],size:[w,h],flags:{},mode:0,order:graph.nodes.length,widgets_values:[],
            properties:{"Node name for S&R":"PreviewAny"},
            inputs:[{name:"source",type:"*",link}],
            outputs:[{name:"STRING",type:"STRING",slot_index:0,links:[]}]});
    }
}

// For pre-upgrade PNGs only. ComfyUI normally hands its graph loader just
// the workflow, leaving the original Studio recipe behind in the PNG.
async function withPreview(file,parsed){
    if(!parsed?.workflow||!(/\.png$/i.test(file?.name)||file?.type==="image/png"))return parsed;
    const graph=typeof parsed.workflow==="string"?JSON.parse(parsed.workflow):parsed.workflow;
    if(graph?.extra?.[snapshotKey]||!graph?.nodes?.some(n=>renderTypes.includes(n.type))||
       !graph.nodes.some(n=>n.type==="XStudioPrompt")||!file.size||file.size>64*1024*1024)return parsed;
    const res=await api.fetchApi("/toasty-studio/idea-import?canvas=1",{
        method:"POST",body:file,headers:{"Content-Type":"application/octet-stream"}
    });
    if(!res.ok)return parsed;
    const data=await res.json();
    if(!data?.positive)return parsed;
    return {...parsed,workflow:{...graph,extra:{...graph.extra,[snapshotKey]:data}}};
}

function source(n,name){
    const i=n?.inputs?.findIndex(input=>input.name===name);
    return i>=0?n.getInputNode(i):null;
}
function details(data){
    const parts=[];
    if(data.family)parts.push(data.family);
    if(data.ideaSeed)parts.push("Idea seed "+data.ideaSeed);
    if(data.seed)parts.push("Image seed "+data.seed);
    const prefix=[data.family,data.ideaSeed,""].join(" | ");
    const notes=typeof data.notes==="string"?data.notes:"";
    const body=notes.startsWith(prefix)?notes.slice(prefix.length):notes;
    return [parts.join("  ·  "),body].filter(Boolean).join("\n");
}
function restore(graph,data){
    const render=graph.getNodeById(data.render);
    if(!renderTypes.includes(kind(render)))return;
    const positive=source(render,"positive");
    const idea=graph.getNodeById(data.idea)||source(render,"family")||
        (kind(positive)==="XStudioFinish"?source(positive,"prompt"):positive);
    if(kind(idea)!=="XStudioPrompt"||!(source(render,"family")===idea||positive===idea||
        kind(positive)==="XStudioFinish"&&source(positive,"prompt")===idea))return;
    // Keep the raw notes for Queue preview. Its next render gets a new image seed.
    if(typeof data.notes==="string")idea.studioImportedNotes={display:details(data),raw:data.notes,seed:data.ideaSeed};
    // Use the normal output store, so Comfy's native text widgets, copying
    // and Queue preview all read the same strings. Next execution replaces them.
    function show(node,slot,value){
        if(typeof value!=="string")return;
        for(const target of node?.getOutputNodes(slot)??[]){
            if(kind(target)!=="PreviewAny")continue;
            app.nodeOutputs[target.id]={text:[value]};
        }
    }
    if(positive===idea)show(idea,0,data.positive);
    for(const n of idea.getOutputNodes(0)??[]){
        if(kind(n)==="XStudioFinish"&&(n===positive||positive===idea)){
            for(const target of n.getOutputNodes(0)??[]){
                if(kind(target)==="PreviewAny"&&(n===positive||target.title==="Final prompt"))
                    app.nodeOutputs[target.id]={text:[data.positive]};
            }
        }
    }
    if(source(render,"negative")===idea)show(idea,1,data.negative);
    show(idea,2,details(data));
    show(idea,4,data.art);
    displayChoices(idea,data.direction??{art:data.art});
    graph.setDirtyCanvas?.(true,true);
}

app.registerExtension({
    name:"ToastyStudio.CanvasText",
    setup(){
        if(!installed)return;
        api.addEventListener("executed",composed);
        const original=app.handleParsedFile;
        if(!original)return;
        app.handleParsedFile=async function(file,source,options,parsed,...rest){
            try{parsed=await withPreview(file,parsed);}
            catch(e){console.warn("Studio could not restore this image's text previews",e);}
            return original.call(this,file,source,options,parsed,...rest);
        };
    },
    beforeRegisterNodeDef(_type,data){
        if(data.name==="XStudioPrompt"){installed=true;artPort=data.output_name?.[4]==="art_direction";}
    },
    nodeCreated(node){
        if(kind(node)!=="XStudioPrompt")return;
        const serialize=node.onSerialize;
        node.onSerialize=function(data){
            const result=serialize?.apply(this,arguments);
            const saved=data.properties?.studio_locked_art;
            if(saved){
                const value=name=>this.widgets?.find(w=>w.name===name)?.value;
                if(value("mode")!=="Final prompt"||saved.positive!==value("idea")){
                    // Keep a previous favorite's text out of unrelated PNGs.
                    data.properties={...data.properties};
                    delete data.properties.studio_locked_art;
                }
            }
            return result;
        };
    },
    beforeConfigureGraph(data,_missing,context){
        if(!installed)return;
        addArtPreview(data);
        const graph=context?.graph??app.graph;
        pending.delete(graph);
        const preview=data?.extra?.[snapshotKey];
        if(data?.extra?.toasty_queued_art)delete data.extra.toasty_queued_art;
        if(typeof preview?.positive!=="string")return;
        pending.set(graph,preview);
        // An imported snapshot is transient. Never serialize it into the
        // editable tab or let it override the results of a subsequent run.
        data.extra={...data.extra};
        delete data.extra[snapshotKey];
    },
    afterLoadGraph(){
        const graph=app.graph,data=pending.get(graph);
        pending.delete(graph);
        if(data)restore(graph,data);
    }
});
