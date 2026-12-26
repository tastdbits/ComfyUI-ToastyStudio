import { app } from "../../scripts/app.js";
import { widget, finalMode } from "./idea_settings.js";

// ComfyUI supplies the same list the backend can expand, including optional
// Impact Pack entries. Refreshing node definitions also refreshes the picker.
let tokens=[];
export function updateWildcards(definition){
    const values=definition?.input?.optional?.wildcard_mode?.[1]?.studio_wildcards;
    if(Array.isArray(values))tokens=values;
}

function addWildcardPicker(node,message){
    const idea=widget(node,"idea");
    if(!idea)return;
    const label=()=>tokens.length?"Select to add Wildcard":"No wildcards found";
    let selected;
    const picker=node.addWidget("combo","Select to add Wildcard",label(),value=>{
        const token=selected??value;
        selected=undefined;
        if(!tokens.includes(token))return;
        if(widget(node,"mode")?.value===finalMode){
            message("Final prompt keeps the exact text. Switch to Auto to expand wildcards.","warn");
            return;
        }
        const behavior=widget(node,"wildcard_mode");
        if(behavior&&behavior.value!=="populate"){
            message("Switch wildcard_mode to populate to add a wildcard to Idea.","warn");
            return;
        }
        if(node.inputs?.some(i=>i.name==="idea"&&i.link!=null)){
            message("Idea is connected. Edit the source text instead.","warn");
            return;
        }
        const text=String(idea.value??"").trimEnd();
        const next=text+(text?(text.endsWith(",")?" ":", "):"")+token;
        node.graph?.beforeChange?.(node);
        try{
            idea.value=next;
            idea.callback?.call(idea,next,app.canvas,node);
        }finally{
            node.graph?.afterChange?.(node);
        }
        node.setDirtyCanvas(true,true);
    },{values:[],serialize:false});
    picker.serialize=false;
    picker.tooltip="Append a wildcard to Idea. The Idea seed controls the choice.";
    Object.defineProperty(picker,"value",{
        configurable:true,get:label,
        set(value){selected=tokens.includes(value)?value:undefined;}
    });
    Object.defineProperty(picker.options,"values",{
        configurable:true,get:()=>tokens,set(){}
    });
    return picker;
}

export function wildcardControls(node,message){
    const behavior=widget(node,"wildcard_mode"),text=widget(node,"populated_text");
    if(!behavior||!text)return;
    const picker=addWildcardPicker(node,message);
    if(!picker)return;
    const idea=widget(node,"idea"),mode=widget(node,"mode");
    const el=text.element??text.inputEl;
    text.label="populated_text";
    text.options.getMinHeight=()=>48;
    text.options.getMaxHeight=()=>68;
    const layout=text.computeLayoutSize?.bind(text);
    if(layout)text.computeLayoutSize=(...args)=>text.hidden?{minWidth:0,minHeight:0,maxHeight:0}:layout(...args);
    if(el)el.setAttribute("aria-label","Populated wildcard text");

    // UI order is independent of the optional fields' position in the Python schema.
    const group=[text,behavior,picker];
    for(const w of group)node.widgets.splice(node.widgets.indexOf(w),1);
    node.widgets.splice(node.widgets.indexOf(widget(node,"seed")),0,...group);
    const configure=node.configure;
    node.configure=function(saved,...args){
        const old=saved?.widgets_values;
        if(Array.isArray(old)&&[10,11].includes(old.length)&&(old[2]==null||Number.isFinite(Number(old[2])))){
            saved={...saved,widgets_values:[...old.slice(0,2),"","populate",...old.slice(2)]};
        }
        const result=configure.call(this,saved,...args);
        update();
        return result;
    };
    function update(){
        const auto=behavior.value==="populate";
        const connected=node.inputs?.some(i=>["idea","tags_input"].includes(i.name)&&i.link!=null);
        const hidden=mode.value===finalMode||auto&&!connected&&!String(idea.value).includes("__");
        text.hidden=hidden;
        if(el){
            el.hidden=hidden;
            el.readOnly=auto;
            el.placeholder=auto?"Populated text · Run or Compose preview to expand":"Populated text · Enter the exact wording to use";
        }
        node.setDirtyCanvas?.(true,true);
    }
    function watch(w){
        const callback=w.callback;
        w.callback=function(...args){
            const result=callback?.apply(this,args);
            update();
            return result;
        };
    }
    for(const w of [behavior,mode,idea])watch(w);
    (idea.element??idea.inputEl)?.addEventListener("input",()=>queueMicrotask(update));
    // The server expands only the queued seed and template. Never send a previous preview as a new input.
    text.serializeValue=()=>behavior.value==="populate"?"":text.value;
    node.studioPopulate=value=>{
        if(typeof value==="string"&&behavior.value==="populate"&&mode.value!==finalMode&&text.value!==value){
            text.value=value;
            update();
        }
    };
    node.studioWildcardQueued=()=>{
        if(behavior.value==="reproduce"&&mode.value!==finalMode&&text.value?.trim()){
            behavior.value="populate";
            update();
        }
    };
    const afterQueued=behavior.afterQueued;
    behavior.afterQueued=function(...args){
        afterQueued?.apply(this,args);
        if(node.mode===0&&node.outputs?.some(o=>o.links?.length))node.studioWildcardQueued();
    };
    update();
}
