import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { wildcardControls, updateWildcards } from "./idea_wildcards.js";
import { installHistory } from "./idea_history.js";
import { installDrop, readImage } from "./idea_import.js";
import { capture, capturePreview, previewFor, finalMode, loras, renders, restore, widget } from "./idea_settings.js";

const directory="ToastyStudio/ideas";
const type="XStudioPrompt";
const kind=node=>node?.comfyClass||node?.type;
const basename=name=>name?.split(/[\\/]/).pop().replace(/\.(safetensors|ckpt|pt|pth|bin|gguf)$/i,"")??"";
const oldTitle=title=>title?.replace(/^(\s*(?:02\s*\/\s*)?)Your idea(?=\s*(?:•|$))/i,"$1Idea");
let installed=false, folders={}, negativeModels=[], noNegative=[];
const records=new Map(), panels=new WeakMap();
const message=(detail,severity="info")=>app.extensionManager.toast.add({severity,summary:"Idea",detail,life:3500});
const nodeValue=(node,name)=>widget(node,name)?.value;
const now=()=>new Date().toISOString();

// Local keyphrase selection inspired by RAKE and YAKE. Favor descriptive,
// early phrases, repeated subject words and proper names over generator tags.
function titleFor(text){
    const skip=/^(?:masterpiece|(?:best|high|absurd|amazing|very high|ultra high) quality|highres|ultra hd|uhd|[48]k|hdr|photorealistic|realistic|highly detailed|ultra detailed|score \d+.*|rating .+|source .+|solo|\d+(?:girl|boy|person|woman|man)s?)$/i;
    const filler=/^(?:a|an|the|of|in|into|on|at|by|with|beside|and|or|for|to|from|is|as|this|that|it|there|through|under|over|near|wearing|standing)$/i;
    const parts=text.normalize("NFKC").replace(/<[^>]*>|https?:\/\/\S+|:\s*-?\d+(?:\.\d+)?(?=\s*\))/gi," ")
        .replace(/[()[\]{}_*#|]+/g," ").split(/[,;.!?\n。！？，、]+/u)
        .map(t=>t.replace(/\s+/g," ").trim().replace(/^(?:(?:please )?(?:generate|create|draw|make|render) )?(?:a |an |the )?(?:(?:cinematic |realistic |detailed )?(?:photo(?:graph)?|image|portrait|picture|illustration|painting|render) of )?(?:an? |the )?/i,""))
        .filter(p=>p && !skip.test(p));
    const freq=new Map();
    const phrases=parts.map(part=>part.split(/\s+/).filter(Boolean));
    for(const words of phrases)for(const word of words){
        const key=word.toLowerCase();
        if(!filler.test(key))freq.set(key,(freq.get(key)||0)+1);
    }
    const choices=phrases.map((words,i)=>{
        const content=words.filter(w=>!filler.test(w));
        const weight=content.reduce((sum,w)=>sum+Math.min(2,(freq.get(w.toLowerCase())||1)-1)*0.35+
            (/^\p{Lu}\p{Ll}+/u.test(w)?0.45:0),0);
        return {words,i,score:Math.min(4,content.length)+weight+5/(1+i)};
    }).sort((a,b)=>b.score-a.score);
    let words=[];
    for(const part of choices){
        if(words.length>=5)break;
        if(words.length && part.words.length>5)continue;
        const phrase=part.words.slice(0,9-words.length);
        while(phrase.length>1 && filler.test(phrase.at(-1)))phrase.pop();
        if(!words.length || !words.join(" ").toLowerCase().includes(phrase.join(" ").toLowerCase()))
            words.push(...phrase);
    }
    let title=words.join(" ") || text.trim().split(/\s+/).slice(0,5).join(" ");
    if(Array.from(title).length>70)title=Array.from(title).slice(0,67).join("").trimEnd()+"…";
    return title.replace(/^\p{Ll}/u,c=>c.toLocaleUpperCase());
}

async function readFile(file){
    const response=await api.getUserData(directory+"/"+file,{cache:"no-store"});
    if(!response.ok)return null;
    const data=await response.json().catch(()=>null);
    if(typeof data?.idea!=="string")return null;
    return {...data,file,title:data.title||titleFor(data.idea),favorite:data.favorite!==false};
}
let reading;
function refresh(){
    if(reading)return reading;
    reading=(async()=>{
        const response=await api.fetchApi("/userdata?dir="+encodeURIComponent(directory),{cache:"no-store"});
        if(!response.ok && response.status!==404)throw Error("Could not read the Idea library.");
        const files=response.ok?await response.json():[];
        const paths=files.filter(f=>/^\d+-[a-f0-9-]+\.json$/i.test(f));
        const next=new Map();
        for(let i=0;i<paths.length;i+=8){
            const entries=await Promise.all(paths.slice(i,i+8).map(readFile));
            for(const item of entries)if(item)next.set(item.file,item);
        }
        records.clear();
        for(const [k,v] of next)records.set(k,v);
    })().finally(()=>{reading=null;});
    return reading;
}
async function write(entry){
    if(reading)await reading;
    const {file,...data}=entry;
    const id=Array.from(crypto.getRandomValues(new Uint32Array(4)),v=>v.toString(16)).join("-");
    const name=file||Date.now()+"-"+id+".json";
    if(file && !records.has(file))throw Error("Reopen the library to refresh this favorite.");
    const response=await api.fetchApi("/userdata/"+encodeURIComponent(directory+"/"+name)+"?overwrite="+Boolean(file),
        {method:"POST",body:JSON.stringify(data,null,2),headers:{"Content-Type":"application/json"}});
    if(!response.ok)throw Error("Could not update your local Idea library.");
    const result={...data,file:name};
    records.set(name,result);
    return result;
}
// Serialize writes across the History shortcut and drop target so two
// quick clicks on the same output still create only one favorite.
let importing=Promise.resolve();
function importItem(item){
    const result=importing.then(async()=>{
        if(reading)await reading;
        const prior=[...records.values()].find(e=>e.imported?.digest===item.imported.digest);
        if(prior?.favorite)return {entry:prior,existing:true};
        const entry=await write(prior?{...prior,favorite:true}:
            {...item,title:titleFor(item.idea),favorite:true,saved:now()});
        return {entry,existing:false};
    });
    importing=result.catch(()=>{});
    return result;
}

async function fromHistory(src){
    try{
        const item=await readImage(src);
        const {entry,existing}=await importItem(item);
        for(const node of app.graph?._nodes??[]){
            if(!panels.has(node))continue;
            panels.get(node).selected=entry.file;
            repaint(node);
        }
        const verb=existing?"Already in Favorites":"Added to Idea favorites";
        message(verb+" · "+entry.title+(entry.imported?.partial?" · Prompt only":""),"success");
    }catch(error){message(error.message||"Could not favorite this image.","warn");}
}

const asText=t=>(t??"").trim();
function samePrompt(a,b){
    return asText(a.idea)===asText(b.idea) && asText(a.negative)===asText(b.negative);
}
function setupKey(setup){
    if(!setup)return "";
    // Inactive alternatives retained on the canvas don't change a render.
    return JSON.stringify({...setup,adapters:loras(setup).map(row=>
        [row.name,row.strength,row.strength_clip,row.trigger_text??null])},
        (key,v)=>key==="auto_details"&&v==="Bypass"?undefined:v);
}
function match(node,frame){
    const current={idea:nodeValue(node,"idea"),negative:nodeValue(node,"negative_prompt")};
    const last=records.get(panels.get(node)?.selected);
    let active;
    const matches=item=>{
        if(!item?.favorite)return false;
        if(item.replay && nodeValue(node,"mode")===finalMode &&
           samePrompt({idea:item.replay.positive,negative:item.replay.negative},current) &&
           (frame?item.preview?.id===frame.id:item===last))return true;
        if(!samePrompt(item,current))return false;
        if(frame)return item.preview?.id===frame.id;
        // Changing a checkpoint or stack should allow another favorite
        // without removing the previous version of this prompt.
        if(!item.setup)return true;
        try {active??=setupKey(capture(node).setup);}
        catch {return false;}
        return setupKey(item.setup)===active;
    };
    if(matches(last))return last;
    return [...records.values()].find(matches);
}
function repaint(node){
    const ui=panels.get(node);
    if(!ui)return;
    const frame=previewFor(node);
    const item=match(node,frame);
    if(ui.last===item && ui.frame===frame?.id && ui.favorite.hasAttribute("aria-pressed"))return;
    ui.frame=frame?.id;
    ui.last=item;
    ui.favorite.textContent=item?"★  Unfavorite":"☆  Favorite";
    ui.favorite.title=item?item.title:frame?"Favorite Idea with the image and checkpoint showing in Render":
        "Favorite the typed prompt and its connected settings";
    ui.favorite.setAttribute("aria-pressed",String(!!item));
}
async function toggle(node){
    const ui=panels.get(node);
    if(ui.favorite.disabled)return;
    ui.favorite.disabled=true;
    try{
        const frame=previewFor(node);
        const item=match(node,frame);
        if(item){
            await write({...item,favorite:false});
            message("Moved to Unfavorited. You can restore it in the library.");
        }else{
            const content=await capturePreview(node,frame);
            if(!content.idea.trim())throw Error("Type a prompt in Idea first.");
            const previous=[...records.values()].find(e=>!e.favorite&&samePrompt(e,content) &&
                (!frame || e.preview?.id===frame.id) && setupKey(e.setup)===setupKey(content.setup));
            const entry=await write(previous?{...previous,favorite:true,preview:content.preview??previous.preview,replay:content.replay??previous.replay}:
                {...content,favorite:true,saved:now(),title:titleFor(content.idea)});
            ui.selected=entry.file;
            message("Favorited · "+entry.title,"success");
        }
    }catch(e){message(e.message,"warn");}
    finally{ui.favorite.disabled=false;repaint(node);}
}

function updateNegative(node){
    const field=widget(node,"negative_prompt");
    if(!field)return;
    const family=nodeValue(node,"family");
    const linked=renders(node);
    const enabled=!noNegative.includes(family) && (negativeModels.includes(family) ||
        !!field.value ||
        linked.some(render=>typeof nodeValue(render,"cfg")==="number"&&nodeValue(render,"cfg")!==1));
    if(field.hidden===!enabled)return;
    field.hidden=!enabled;
    if(field.element)field.element.hidden=!enabled;
    node.setDirtyCanvas?.(true,true);
}
function labelModel(node){
    const family=widget(node,"family");
    if(family)family.label="Base model";
    const mode=widget(node,"mode");
    if(mode)mode.label="idea_mode";
    const port=node.outputs?.[3];
    if(port&&["family","basemodel"].includes(port.name)){
        port.name=port.label=port.localized_name="basemodel";
    }
    const input=node.inputs?.find(i=>i.name==="mode");
    if(input)input.label=input.localized_name="idea_mode";
}
function decorate(node){
    labelModel(node);
    // Loading an existing workflow replaces the output objects, including
    // their old localized display names. Preserve the API names and indexes.
    const configure=node.onConfigure;
    node.onConfigure=function(...args){
        const result=configure?.apply(this,args);
        labelModel(this);
        return result;
    };
    const negative=widget(node,"negative_prompt");
    if(negative){
        negative.label="Negative prompt";
        const element=negative.element??negative.inputEl;
        if(element){
            element.placeholder="Negative prompt";
            element.setAttribute("aria-label","Negative prompt");
            element.title="Negative prompt · CFG 1 skips negative guidance";
        }
        negative.options.getMinHeight=()=>65;
        negative.options.getMaxHeight=()=>100;
        const layout=negative.computeLayoutSize?.bind(negative);
        if(layout)negative.computeLayoutSize=(...args)=>negative.hidden?{minWidth:0,minHeight:0,maxHeight:0}:layout(...args);
        negative.serializeValue=()=>negative.hidden&&nodeValue(node,"mode")!==finalMode?"":negative.value;
    }
    const controls=document.createElement("div");
    controls.className="xs-idea-actions";
    const favorite=button(controls,"☆  Favorite",()=>toggle(node));
    button(controls,"Favorites…",()=>browse(node));
    const bar=node.addDOMWidget("idea_favorites","XS_IDEA_FAVORITES",controls,
        {serialize:false,hideOnZoom:false,margin:5,getMinHeight:()=>43,getMaxHeight:()=>43});
    bar.serialize=false;
    bar.computeSize=width=>[width,43];
    wildcardControls(node, message);
    panels.set(node,{favorite});
    for(const key of ["family","mode","idea","negative_prompt"]){
        const w=widget(node,key);
        if(!w)continue;
        const original=w.callback;
        w.callback=function(...args){
            const result=original?.apply(this,args);
            updateNegative(node);repaint(node);
            return result;
        };
        w.element?.addEventListener("input",()=>queueMicrotask(()=>repaint(node)));
    }
    updateNegative(node);
    repaint(node);
}

app.registerExtension({
    name:"ToastyStudio.IdeaLibrary",
    beforeRegisterNodeDef(_class,data){
        if(data.name==="XStudioCheckpointSweep")folders=data.input.required.base_folder[1].studio_folders;
        if(data.name!==type)return;
        installed=true;
        updateWildcards(data);
        data.display_name="Studio • Idea";
        const options=data.input.optional?.negative_prompt?.[1];
        negativeModels=options?.studio_negative_models??[];
        noNegative=options?.studio_zero_negative??[];
    },
    refreshComboInNodes(defs){
        updateWildcards(defs?.XStudioPrompt);
        folders=defs?.XStudioCheckpointSweep?.input?.required?.base_folder?.[1]?.studio_folders??folders;
    },
    beforeConfigureGraph(graph){
        for(const n of graph?.nodes??[])if(n.type===type&&typeof n.title==="string")n.title=oldTitle(n.title);
    },
    nodeCreated(node){
        if(kind(node)===type)decorate(node);
    },
    afterConfigureGraph(){
        for(const n of app.graph?._nodes??[])if(kind(n)===type){labelModel(n);updateNegative(n);repaint(n);}
    },
    setup(){
        if(!installed)return;
        installStyles();
        installHistory(fromHistory);
        const sync=()=>{for(const n of app.graph?._nodes??[])if(kind(n)===type){updateNegative(n);repaint(n);}};
        refresh().then(sync).catch(e=>console.warn(e));
        // Connected CFG and direct widget edits may bypass callbacks.
        window.setInterval(()=>{if(!document.hidden)sync();},500);
    }
});

function el(parent,tag,text,cls){
    const element=document.createElement(tag);
    if(cls)element.className=cls;
    if(text!=null)element.textContent=text;
    parent.append(element);
    return element;
}
function button(parent,title,callback,cls){
    const b=el(parent,"button",title,cls);
    b.type="button";b.onclick=callback;
    return b;
}
function installStyles(){
const style=el(document.head,"style");
style.textContent=[
    ".xs-idea-actions,.xs-ideas{font:14px/1.45 system-ui,sans-serif;color:#eff1f5;color-scheme:dark}",
    ".xs-idea-actions{display:flex;gap:8px;padding:0 8px;box-sizing:border-box}",
    ".xs-ideas{width:min(1000px,94vw);max-height:92vh;overflow:auto;margin:auto;padding:0;border:1px solid #42474d;background:#191c21;box-shadow:0 20px 80px #0009;border-radius:16px}",
    ".xs-ideas *{box-sizing:border-box}.xs-ideas [hidden]{display:none!important}.xs-ideas::backdrop{background:#050810b8}",
    ".xs-ideas header,.xs-ideas footer,.xs-ideas .row{display:flex;align-items:center;gap:8px;flex-wrap:wrap}",
    ".xs-ideas header,.xs-ideas footer{padding:16px 20px;justify-content:space-between}.xs-ideas h2{font-size:20px;margin:0;font-weight:600}",
    ".xs-ideas .filters{display:grid;grid-template-columns:1.7fr repeat(3,1fr);gap:10px;padding:0 20px 16px}",
    ".xs-ideas .content{display:grid;grid-template-columns:34% minmax(0,1fr);min-height:370px;border-block:1px solid #32373e}",
    ".xs-ideas aside{padding:10px;background:#14171b;max-height:57vh;overflow:auto}.xs-ideas article{padding:16px 20px;max-height:57vh;overflow:auto;min-width:0}",
    ".xs-ideas button,.xs-idea-actions button{background:#30363e;color:inherit;font:inherit;border:1px solid transparent;border-radius:7px;padding:8px 12px;cursor:pointer}",
    ".xs-idea-actions button{flex:1;background:#23282c;border-color:#444d51;padding:2px 6px;font-weight:500}",
    ".xs-idea-actions button[aria-pressed=true]{color:#ffe19c;border-color:#9d7f48}",
    ".xs-ideas button:hover,.xs-idea-actions button:hover{background:#35474e}.xs-ideas button:disabled{opacity:.42;cursor:default}",
    ".xs-ideas .xs-import{background:#1b3234;border:1px dashed #62b7ac;color:#a7eddd}.xs-ideas .xs-import:hover{background:#25464a}",
    ".xs-ideas.xs-drop-active{outline:3px solid #8de1ce;outline-offset:-3px}.xs-ideas.xs-drop-active .xs-import{background:#8de1ce;color:#122728}",
    ".xs-ideas article .xs-warning{font-size:13px;line-height:1.4;background:#352c22;color:#ffd4a9;padding:9px 11px;border-radius:7px;white-space:pre-line;overflow-wrap:anywhere}",
    ".xs-ideas button.primary{background:#8de1ce;color:#09231f;font-weight:600}.xs-ideas button.primary:hover{background:#a7eddd}",
    ".xs-ideas input,.xs-ideas select,.xs-ideas textarea{width:100%;min-width:0;background:#101317;color:#edf0f4;padding:9px 11px;border:1px solid #3d434b;border-radius:7px;font:14px/1.45 system-ui}",
    ".xs-ideas input,.xs-ideas select{height:38px}.xs-ideas label{color:#abb8c3;font-size:12px;display:block;min-width:0}.xs-ideas label>*{margin-top:5px}",
    ".xs-ideas input:focus,.xs-ideas textarea:focus,.xs-ideas select:focus{outline:2px solid #80d9c6;outline-offset:1px}",
    ".xs-ideas textarea{display:block;resize:vertical;min-height:72px;max-height:32vh}",
    ".xs-ideas aside button{width:100%;text-align:left;background:transparent;margin-bottom:4px;padding:12px;overflow-wrap:anywhere}",
    ".xs-ideas aside button:has(img){display:grid;grid-template-columns:62px minmax(0,1fr);column-gap:12px;align-items:center}",
    ".xs-ideas aside img{width:62px;height:66px;grid-row:1 / span 3;border-radius:5px;object-fit:contain;background:#101316}",
    ".xs-ideas aside button:has(img) strong{align-self:end}.xs-ideas aside button:has(img) small{align-self:start}",
    ".xs-ideas article img{float:right;margin:0 0 14px 18px;max-width:37%;max-height:210px;object-fit:contain;border-radius:8px}",
    ".xs-ideas article dl{clear:both}.xs-ideas article h3{line-height:1.35}",
    ".xs-ideas aside button[aria-pressed=true]{background:#213b3e;border:1px solid #406766}.xs-ideas aside button:hover{background:#263338}",
    ".xs-ideas small{display:block;color:#a9b8bf;font-size:12px;margin-top:5px}.xs-ideas article label{margin-bottom:12px}",
    ".xs-ideas h3{font-size:18px;margin:0;overflow-wrap:anywhere}.xs-ideas pre{font:14px/1.55 system-ui;white-space:pre-wrap;overflow-wrap:anywhere;margin:5px 0 14px;color:#e9edf0}",
    ".xs-ideas dl{margin:12px 0 0;display:grid;grid-template-columns:98px 1fr;gap:7px;padding:13px;background:#20252a;border-radius:9px;font-size:13px}",
    ".xs-ideas dt{color:#a7b7bf}.xs-ideas dd{margin:0;overflow-wrap:anywhere;white-space:pre-line}",
    ".xs-ideas footer{justify-content:flex-end}.xs-ideas .info{font-size:12px;color:#b8c8ce;flex:1;min-width:125px}.xs-ideas .error{color:#ffc39b}",
    "@media(max-width:760px){.xs-ideas .filters{grid-template-columns:1fr 1fr}.xs-ideas .content{grid-template-columns:1fr}.xs-ideas aside{max-height:24vh}}"
].join("\n");

}

const dateKey=entry=>{
    const d=new Date(entry.saved);
    if(!Number.isFinite(d.getTime()))return "";
    return [d.getFullYear(),String(d.getMonth()+1).padStart(2,"0"),String(d.getDate()).padStart(2,"0")].join("-");
};
function showThumbnail(parent,preview){
    if(!/^data:image\/(?:webp|png|jpeg);base64,/.test(preview?.image??""))return;
    const image=el(parent,"img");
    image.loading="lazy";
    image.alt=preview.live?"Sampler preview":"Rendered image";
    image.title=image.alt;
    image.src=preview.image;
}
function describe(article, setup, replay){
    if(!setup){el(article,"small","Prompt only · No settings were recorded for this earlier entry.");return;}
    const details=el(article,"dl");
    const row=(key,text)=>{if(text!=null && text!==""){el(details,"dt",key);el(details,"dd",text);}};
    row("Base model",setup.family);
    row("Checkpoint",setup.checkpoint);
    if(replay){
        row("Image seed",replay.seed);
        row("Idea seed",replay.idea_seed);
        if(replay.width&&replay.height)row("Size",replay.width+" × "+replay.height);
        row("Attention",setup.attention);
    }
    row("LoRAs",loras(setup).map(r=>basename(r.name)+" × "+(r.strength??1)).join("\n")||"None");
    row("Sampler",setup.sampler_name);
    row("Scheduler",setup.scheduler);
    row("CFG",setup.cfg);
    row("Steps",setup.steps);
    row("Keep",setup.keep);
    row("Avoid",setup.avoid);
}

async function browse(node){
    const box=el(document.body,"dialog",null,"xs-ideas");
    box.setAttribute("aria-label","Idea favorites");
    const header=el(box,"header");
    el(header,"h2","Idea favorites");
    const tools=el(header,"div",null,"row");
    const importer=button(tools,"↓  Drop images or browse…",null,"xs-import");
    const show=button(tools,"Unfavorited",()=>{archived=!archived;show.textContent=archived?"Favorites":"Unfavorited";selected=null;draw();});
    button(tools,"Close",()=>box.close());
    const filters=el(box,"div",null,"filters");
    const field=(parent,text,tag)=>{
        const item=el(el(parent,"label",text),tag);
        item.setAttribute("aria-label",text);
        return item;
    };
    const search=field(filters,"Search","input");
    search.type="search";search.placeholder="Title, prompt or seed";
    const date=field(filters,"Created","select");
    const family=field(filters,"Base model","select");
    const adapter=field(filters,"LoRA","select");
    const content=el(box,"div",null,"content");
    const list=el(content,"aside");
    const article=el(content,"article");
    const footer=el(box,"footer");
    const info=el(footer,"span",null,"info");
    info.setAttribute("role","status");
    const actions=el(footer,"div",null,"row");
    let selected=panels.get(node)?.selected, archived=false, busy=false, editing=false;
    const note=(text,error=false)=>{info.textContent=text;info.classList.toggle("error",error);};
    const selectValues=(control,empty,entries)=>{
        const prior=control.value;
        control.replaceChildren(new Option(empty,""));
        for(const key of new Set(entries.filter(Boolean)))control.add(new Option(control===adapter?basename(key):key,key));
        if([...control.options].some(o=>o.value===prior))control.value=prior;
    };
    function updateFilters(){
        const entries=[...records.values()];
        selectValues(date,"All dates",entries.map(dateKey).sort().reverse());
        selectValues(family,"All base models",entries.map(e=>e.setup?.family).sort());
        selectValues(adapter,"All LoRAs",["No LoRA",...entries.flatMap(e=>loras(e.setup).map(r=>r.name)).sort()]);
    }
    function lock(value){
        for(const control of [search,date,family,adapter,show,importer,...list.children])control.disabled=value;
    }
    async function perform(fn){
        if(busy)return;
        busy=true;lock(true);
        try{await fn();}
        catch(e){note(e.message||"Could not update this favorite.",true);}
        finally{busy=false;lock(editing);}
    }
    installDrop(box,importer,sources=>perform(async()=>{
        if(!sources.length)throw Error("Drop an image file or a local ComfyUI image.");
        const failures=[];
        let added=0,existing=0,match;
        for(const [index,source] of sources.entries()){
            if(!box.open)break;
            note("Reading image "+(index+1)+" of "+sources.length+"…");
            try{
                const item=await readImage(source);
                if(!box.open)break;
                const result=await importItem(item);
                match=result.entry;
                if(result.existing)existing++;
                else added++;
            }catch(e){failures.push(e.message||"Could not import image.");}
        }
        if(match){
            archived=false;show.textContent="Unfavorited";
            selected=match.file;
            for(const field of [search,date,family,adapter])field.value="";
            updateFilters();draw();repaint(node);
            list.querySelector('[aria-pressed=true]')?.scrollIntoView({block:"nearest"});
        }
        const result=[added?added+" added":"",existing?existing+" already in Favorites":"",
            failures.length?(failures.length>1?failures.length+" skipped. ":"")+failures[0]:""];
        note(result.filter(Boolean).join(" · "),!!failures.length);
    }));
    function edit(entry){
        editing=true;lock(true);
        article.replaceChildren();actions.replaceChildren();
        const title=field(article,"Title","input");
        title.value=entry.title;title.maxLength=120;
        const prompt=field(article,"Idea","textarea");prompt.value=entry.idea;prompt.rows=5;
        const negative=field(article,"Negative prompt","textarea");negative.value=entry.negative??"";negative.rows=2;
        let setup=entry.setup,preview=entry.preview,replay=entry.replay,imported=entry.imported;
        const settings=el(article,"div");
        const redraw=()=>{
            settings.replaceChildren();
            showThumbnail(settings,preview);
            describe(settings,setup,replay);
            if(replay)el(settings,"small","Prompt only uses the editable Idea. Prompt + settings uses the recorded final prompt and fixed seed.");
            if(replay)el(settings,"pre",replay.positive);
        };
        redraw();
        if(previewFor(node))button(actions,"Use Render",()=>perform(async()=>{
            const frame=previewFor(node);
            if(!frame)throw Error("Wait for the next preview in Render.");
            const content=await capturePreview(node,frame);
            setup=content.setup;
            preview=content.preview;
            replay=content.replay;
            imported=undefined;
            redraw();
            note("Apply edits to keep this preview and its settings.");
        }));
        button(actions,"Use current settings",()=>perform(async()=>{
            setup=capture(node).setup;
            preview=undefined;
            replay=undefined;
            imported=undefined;
            redraw();
            note("Apply edits to keep the new settings.");
        }));
        button(actions,"Cancel",()=>{editing=false;lock(false);draw();});
        button(actions,"Apply edits",()=>perform(async()=>{
            if(!prompt.value.trim())throw Error("Enter prompt text first.");
            await write({...entry,title:title.value.trim()||titleFor(prompt.value),idea:prompt.value,
                negative:negative.value,updated:now(),setup,preview,replay,imported});
            editing=false;
            for(const field of [search,date,family,adapter])field.value="";
            updateFilters();draw();note("Favorite updated.");
        }),"primary");
        note("Clear the title to generate a new one.");
        title.focus();
    }
    function details(entry){
        article.replaceChildren();actions.replaceChildren();
        if(!entry){
            el(article,"h3",records.size?"No matching prompts":"Your favorites will appear here");
            el(article,"p",records.size?"Try a different filter or search.":"Drop an image here or click Favorite on Idea.");
            return;
        }
        showThumbnail(article,entry.preview);
        el(article,"h3",entry.title);
        el(article,"small","Created "+new Date(entry.saved).toLocaleString());
        if(entry.imported){
            el(article,"small","Imported · "+entry.imported.source);
            if(entry.imported.warnings?.length)el(article,"p",entry.imported.warnings.join("\n"),"xs-warning");
        }
        el(article,"small","Idea");el(article,"pre",entry.idea);
        if(entry.negative){el(article,"small","Negative prompt");el(article,"pre",entry.negative);}
        if(entry.replay){
            el(article,"small","Final prompt");el(article,"pre",entry.replay.positive);
            if(entry.replay.negative){
                el(article,"small","Final negative prompt");el(article,"pre",entry.replay.negative);
            }
        }
        describe(article,entry.setup,entry.replay??entry.imported?.details);
        button(actions,archived?"Favorite":"Unfavorite",()=>perform(async()=>{
            await write({...entry,favorite:!entry.favorite});selected=null;draw();repaint(node);
        }));
        button(actions,"Edit",()=>edit(entry));
        button(actions,"Duplicate",()=>perform(async()=>{
            const copy=await write({...entry,file:undefined,title:entry.title+" (copy)",imported:entry.imported?{...entry.imported,digest:undefined}:undefined,saved:now(),updated:undefined,favorite:true});
            date.value="";search.value="";archived=false;show.textContent="Unfavorited";selected=copy.file;updateFilters();draw();
            note("Duplicate created.");
        }));
        function load(full){
            return perform(async()=>{
                if(node.graph!==app.graph)throw Error("Open the library on the active workflow.");
                note("Checking the connected controls…");
                await restore(node,entry,full,folders);
                panels.get(node).selected=entry.file;
                updateNegative(node);repaint(node);box.close();
                message(full&&entry.replay?"Final prompt and fixed seed loaded. Click Run to recreate.":full?"Loaded prompt and settings.":"Loaded prompt text only.","success");
            });
        }
        const fullAvailable=entry.setup&&!entry.imported?.partial;
        button(actions,"Prompt only",()=>load(false),fullAvailable?"":"primary");
        if(fullAvailable){
            const full=button(actions,"Prompt + settings",()=>load(true),"primary");
            if(entry.replay)full.title="Recreate with the recorded final prompt, fixed image seed and original resolution";
        }
    }
    function draw(){
        list.replaceChildren();
        const term=search.value.trim().toLowerCase();
        const matches=[...records.values()].filter(entry=>{
            if(entry.favorite===archived || date.value && date.value!==dateKey(entry) ||
                family.value && family.value!==entry.setup?.family)return false;
            const rows=loras(entry.setup);
            if(adapter.value && (adapter.value==="No LoRA"?rows.length>0:!rows.some(r=>r.name===adapter.value)))return false;
            return [entry.title,entry.idea,entry.negative,entry.replay?.positive,entry.replay?.negative,entry.replay?.seed,entry.imported?.details?.seed,entry.setup?.checkpoint].some(v=>v?.toLowerCase().includes(term));
        }).sort((a,b)=>String(b.saved).localeCompare(String(a.saved)));
        if(!matches.some(entry=>entry.file===selected))selected=matches[0]?.file;
        for(const entry of matches){
            const row=button(list,"",()=>{
                selected=entry.file;
                for(const child of list.children)child.setAttribute("aria-pressed",String(child===row));
                details(entry);note(matches.length+" shown");
            });
            showThumbnail(row,entry.preview);
            el(row,"strong",entry.title);
            el(row,"small",[entry.setup?.family,dateKey(entry)].filter(Boolean).join(" · "));
            if(entry.replay)el(row,"small","Seed "+entry.replay.seed);
            row.setAttribute("aria-pressed",String(selected===entry.file));
        }
        details(records.get(selected));note(matches.length+" shown");
    }
    for(const filter of [search,date,family,adapter])filter.oninput=draw;
    box.onclose=()=>{repaint(node);box.remove();};
    for(const event of ["keydown","keyup","pointerdown","wheel"])box.addEventListener(event,e=>e.stopPropagation());
    box.showModal();search.focus();note("Opening your library…");
    await perform(async()=>{await refresh();updateFilters();draw();});
}
