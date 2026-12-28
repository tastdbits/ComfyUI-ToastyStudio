import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

// All three Studio workflows share this node. Refresh its menus without reloading
// unrelated definitions, resetting the user's values or dirtying the workflow.
const type = "XStudioDirection";
const previousFields=["style","place","palette","scene","environment","character","pose","expression","wardrobe","weather","lighting","color","framing","aesthetic","detail"];
const labels={clothing_male:"clothing (male)",clothing_female:"clothing (female)",style_position:"style_position",format:"format",
    framing_classic:"framing_classic",framing_new:"framing_new"};
let directionFields=[], hasSubject=false;
let newFrames=new Set();
function updateDirection(node,links){
    if(!directionFields.includes("clothing_male")||!Array.isArray(node.widgets_values))return;
    const legacy=node.widgets_values.length===previousFields.length;
    const split=directionFields.includes("framing_new");
    const single=split&&node.widgets_values.length===directionFields.length-1;
    if(!legacy&&!single&&node.widgets_values.length!==directionFields.length)return;
    const positional=["style_position","style","place","palette","scene","environment","character","pose",
        "expression","clothing_male","clothing_female","weather","lighting","color","framing_classic",
        "framing_new","aesthetic","format","detail"];
    const slots=(node.inputs??[]).filter(i=>i.widget).map(i=>i.name);
    const first=slots[0];
    const named=node.widgets_values_named;
    const modern=node.properties?.studio_direction_order===2;
    let fields=legacy?previousFields:single?
        positional.filter(k=>k!=="framing_new").map(k=>k==="framing_classic"?"framing":k):
        modern?directionFields:positional;
    if(slots.length===fields.length && fields.every(k=>slots.includes(k)))fields=slots;
    else if(!legacy&&!modern&&first!=="style_position"&&!node.properties?.studio_position_first){
        [fields[0],fields[1]]=[fields[1],fields[0]];
    }
    const values=Object.fromEntries(fields.map((name,i)=>[name,named?.[name]??node.widgets_values[i]]));
    const frameKey=newFrames.has(values.framing)?"framing_new":"framing_classic";
    if(split&&"framing" in values){
        values[frameKey]=values.framing;
        if(node.size)node.size[1]=Math.max(545,node.size[1]);
    }
    const old=values.wardrobe;
    if(old&&old!=="As written"&&old!=="Bypass"){
        values.detail=[values.detail,old==="Vary"?"__wardrobe__":old].filter(Boolean).join(", ");
    }
    node.widgets_values=directionFields.map(name=>name==="detail"?(values[name]??""):
        (!values[name]||values[name]==="As written"?"Bypass":values[name]));
    (node.properties??={}).studio_direction_order=2;
    node.properties.studio_position_first=true;
    if(node.widgets_values_named)node.widgets_values_named=Object.fromEntries(directionFields.map((k,i)=>[k,node.widgets_values[i]]));
    // Recent ComfyUI tabs also store one input per widget. Remap connected slots by name.
    if(!node.inputs?.some(i=>i.widget))return;
    const byName=new Map(node.inputs.map(i=>[i.name,i]));
    const frame=byName.get("framing");
    if(split&&frame){
        byName.set(frameKey,{...frame,name:frameKey,localized_name:frameKey,widget:{...frame.widget,name:frameKey}});
    }
    const wardrobe=byName.get("wardrobe");
    if(wardrobe?.link!=null&&byName.get("detail")?.link==null){
        byName.set("detail",{name:"detail",localized_name:"detail",widget:{name:"detail"},type:"STRING",link:wardrobe.link});
    }
    node.inputs=directionFields.map(name=>byName.get(name)??{
        name,localized_name:labels[name]??name,type:"COMBO",widget:{name},link:null
    });
    if(byName.has("style_prompt"))node.inputs.push(byName.get("style_prompt"));
    for(const edge of links??[]){
        if(!Array.isArray(edge)&&edge?.target_id===node.id){
            const slot=node.inputs.findIndex(i=>i.link===edge.id);
            if(slot>=0)edge.target_slot=slot;
        }else if(Array.isArray(edge)&&edge[3]===node.id){
            const slot=node.inputs.findIndex(i=>i.link===edge[0]);
            if(slot>=0)edge[4]=slot;
        }
    }
}

let pending = false;
let timer;
function directionNodes() {
    const nodes = new Set();
    for (const graph of [app.rootGraph, app.graph]) {
        for (const node of graph?._nodes ?? []) {
            if (node.comfyClass === type || node.type === type) nodes.add(node);
        }
    }
    return nodes;
}

async function sync() {
    if (pending || document.hidden || !directionNodes().size) return;
    pending = true;
    try {
        const response = await api.fetchApi("/object_info/" + type, {cache: "no-store"});
        if (!response.ok) return;
        const inputs = (await response.json())[type]?.input?.required;
        if (!inputs) return;
        for (const node of directionNodes()) {
            const slot=node.inputs?.findIndex(i=>i.name==="style_prompt");
            if(slot>=0)node.getInputNode?.(slot)?.studioRefreshStyles?.();
            let changed = false;
            for (const w of node.widgets ?? []) {
                const spec = inputs[w.name];
                const choices = Array.isArray(spec?.[0]) ? spec[0] : spec?.[1]?.options;
                if (w.type !== "combo" || !w.options || !Array.isArray(choices)) continue;
                const previous = w.options.values;
                if (Array.isArray(previous) && previous.length === choices.length &&
                    previous.every((value, i) => value === choices[i])) continue;
                w.options.values = choices.slice();
                changed = true;
            }
            if (changed) node.setDirtyCanvas?.(true, true);
        }
    } catch (error) {
        // Keep the last usable lists while the local server reconnects.
    } finally {
        pending = false;
    }
}

function schedule() {
    clearTimeout(timer);
    timer = setTimeout(sync, 120);
}

// ComfyUI may restore a serialized tab from before the controls moved.
function upgrade(graph) {
    if (!Array.isArray(graph?.nodes)) return;

    for(const node of graph.nodes) {
        const a=node.widgets_values;
        if(node.type!==type || !Array.isArray(a) || a.length!==13) continue;
        const link=node.outputs?.[0]?.links?.[0];
        const prompt=graph.nodes.find(n=>n.type==="XStudioPrompt" &&
            n.inputs?.some(i=>i.name==="directions" && link!=null && i.link===link));
        const p=prompt?.widgets_values;
        const old=Array.isArray(p)&&p.length===14;
        const menu=[...a.slice(0,11)];
        if(old && p[9])menu[7]=p[9];
        const extra=[a[12],...(!["As written","Bypass","Vary"].includes(a[11])?[a[11]]:[])].filter(Boolean).join(", ");
        delete node.widgets_values_named;
        node.widgets_values=[old?p[4]:"As written",old&&p[8]||"As written",old&&p[10]||"As written",...menu,extra];
        if(node.size)node.size[1]=Math.max(535,node.size[1]);
        if(!node.inputs?.some(i=>i.link!=null))node.inputs=[{name:"style_prompt",type:"STRING",link:null,shape:7}];
    }
    for(const node of graph.nodes) {
        if(node.type===type){
            updateDirection(node,graph.links);
            // Subject is appended after auto_details. Preserve existing slots and links.
            const values=node.widgets_values;
            if(hasSubject && Array.isArray(values) && values.length>=directionFields.length){
                const named=node.widgets_values_named;
                const hasSlots=node.inputs?.some(i=>i.widget);
                for(const [name,index,fallback] of [["auto_details",directionFields.length,"Bypass"],
                                                    ["subject",directionFields.length+1,"Auto"]]){
                    if(values.length===index){
                        values.push(named?.[name]??fallback);
                        if(name==="subject" && node.size)node.size[1]+=24;
                    }
                    if(named)named[name]=values[index];
                    if(hasSlots&&!node.inputs.some(i=>i.name===name)){
                        node.inputs.push({name,localized_name:name==="subject"?"Subject":name,
                            shape:7,type:"COMBO",widget:{name},link:null});
                    }
                }
            }
        }
        if(node.type==="XStudioPrompt"){
            for(const input of node.inputs??[]){
                if(input.name!=="converted_idea")continue;
                input.name="tags_input";
                if(input.localized_name)input.localized_name="tags_input";
                if(input.label==="converted_idea")input.label="tags_input";
                if(input.widget)input.widget.name="tags_input";
            }
        }
        const p=node.widgets_values;
        if(node.type!=="XStudioPrompt" || !Array.isArray(p) || p.length!==14) continue;
        delete node.widgets_values_named;
        node.widgets_values=[...p.slice(0,4),...p.slice(5,8),...p.slice(11)];
        node.inputs=(node.inputs??[]).filter(i=>!["style","place","light","palette"].includes(i.name));
        for(const edge of graph.links??[])if(Array.isArray(edge)&&edge[3]===node.id){
            const idx=node.inputs.findIndex(i=>i.link===edge[0]);
            if(idx>=0)edge[4]=idx;
        }
    }
}
// Labels are display-only. Keep every serialized value and prompt input unchanged.
// Use the connected Art Direction setting to describe the three legacy controls.
let explicitDetails=false;
const editFamilies=new Set(["Flux 1 Kontext","Qwen 2509","Qwen 2511","MOSS Image Edit"]);
function promptHelp(node, name, value) {
    if(explicitDetails){
        const slot=node.inputs?.findIndex(input=>input.name==="directions");
        const art=slot>=0&&node.graph?node.getInputNode?.(slot):null;
        if(art?.widgets?.find(w=>w.name==="auto_details")?.value!=="Generate")return;
    }
    const setting=k=>node.widgets?.find(w=>w.name===k)?.value;
    const family=setting("family"),mode=setting("mode");
    const edit=mode==="Edit"||editFamilies.has(family);
    const tags=family==="Pony"||family==="NoobAI"||family==="Illustrious"||(family==="Anima"&&mode==="Tags");
    if(name==="variation"){
        if(edit){
            return {Subtle:"Keep changes minimal",Balanced:"Blend with the source",Explore:"Vary the edited details"}[value];
        }
        if(value==="Subtle")return tags?"Fewer automatic tags":"Skip auto scene, light & color";
        if(value==="Balanced")return "Fill in missing scene details";
        if(value==="Explore")return tags||setting("length")==="Compact"?"More color cues if needed":"Add depth or negative space";
    }else if(name==="length"){
        if(value==="Compact")return "Skip finishing details";
        if(value==="Detailed")return edit?"Add blending guidance":tags?"Add detail tags":"Add finishing touches";
        if(value==="Extended"){
            return edit?"Add task-specific guidance":tags?"Add 3–4 visual tags":"More texture, layout & tone";
        }
    }
}
function addMenuHelp(node) {
    const kind=node.comfyClass||node.type;
    if(kind!=="XStudioPrompt")return;
    for(const w of node.widgets??[]){
        if(w.type!=="combo"||!w.options)continue;
        if(!["variation","length"].includes(w.name))continue;
        // A running backend may still advertise the previous order until restart.
        const values=w.options.values;
        const first=w.name==="variation"?"Subtle":"Compact";
        if(Array.isArray(values)&&values.indexOf(first)>0){
            w.options.values=[first,...values.filter(v=>v!==first)];
        }
        w.options.getOptionLabel=value=>{
            const hint=promptHelp(node,w.name,value);
            return hint?value+"  —  "+hint:value;
        };
        if(explicitDetails)w.tooltip=w.name==="variation"
            ?"Only affects extra details when Art Direction → auto_details is set to Generate. Wildcards still use the Idea seed."
            :"Only affects generated details. Compact skips finishing details and Local Ollama. Your typed text is never shortened.";
    }
}

app.registerExtension({
    beforeRegisterNodeDef(_nodeType,data) {
        if(data.name===type){
            // A frontend refresh can precede a backend restart. Both use named API inputs.
            explicitDetails=!!data.input.optional?.auto_details;
            hasSubject=!!data.input.optional?.subject;
            const required=data.input.required;
            if(required.style_position){
                data.input.required={style_position:required.style_position,...required};
                if(data.input_order)data.input_order.required=Object.keys(data.input.required);
            }
            directionFields=Object.keys(data.input.required);
            const frames=required.framing_new;
            newFrames=new Set((Array.isArray(frames?.[0])?frames[0]:frames?.[1]?.options??[]).slice(2));
        }
    },
    beforeConfigureGraph(graph){ upgrade(graph); },
    name: "ToastyStudio.SharedArtDirection",
    setup() {
        if(!directionFields.length)return;
        window.addEventListener("focus", schedule);
        document.addEventListener("visibilitychange", schedule);
        window.setInterval(sync, 4000);
        schedule();
    },
    nodeCreated(node) {
        if(node.comfyClass==="XStudioPrompt" || node.type==="XStudioPrompt")addMenuHelp(node);
        if (node.comfyClass === type || node.type === type) {
            (node.properties??={}).studio_direction_order=2;
            for(const w of node.widgets??[])if(labels[w.name])w.label=labels[w.name];
            const subject=node.widgets?.find(w=>w.name==="subject");
            if(subject){
                const previous=subject.callback;
                subject.callback=function(...args){
                    const result=previous?.apply(this,args);
                    const slot=node.inputs?.findIndex(i=>i.name==="style_prompt");
                    if(slot>=0)node.getInputNode?.(slot)?.studioRefreshStyles?.();
                    return result;
                };
            }
            schedule();
        }
    },
    afterConfigureGraph() { if(directionFields.length)schedule(); },
    refreshComboInNodes() { if(directionFields.length)schedule(); },
});
