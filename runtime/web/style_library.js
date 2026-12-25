import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const base="/toasty-studio/krea-library/";
const key=n=>n?.comfyClass||n?.type;
const libraryTitle="Krea 2 Style Library (ToastyStudio)";
const allCategories="All categories";
let catalog;
function loadCatalog(){
    if(!catalog){
        const get=async name=>{
            const response=await api.fetchApi(base+"data/"+name+".json");
            if(!response.ok)throw Error(name);
            return response.json();
        };
        catalog=Promise.all([get("styles").then(data=>{if(!data.styles?.length)throw Error("Empty catalog");return data;}),get("base_prompts").catch(()=>({prompts:[]}))]).catch(error=>{
            catalog=null;throw error;
        });
    }
    return catalog;
}
const imageUrl=(scene,style)=>api.apiURL(base+"images/"+encodeURIComponent(scene)+"/"+encodeURIComponent(style.id)+".webp");

function preview(node){
    const style=node.widgets.find(w=>w.name==="style");
    const box=document.createElement("div");
    box.className="xs-krea-preview";
    box.style.cssText="display:flex;flex-direction:column;gap:9px;min-height:0;height:100%;padding:4px 6px;box-sizing:border-box";
    const text=document.createElement("textarea");
    text.readOnly=true;
    text.setAttribute("aria-label","Selected style text");
    text.style.cssText="resize:none;flex:0 0 158px;box-sizing:border-box;width:100%;padding:9px;background:#1c1d20;color:#ececf1;border:1px solid #51535a;border-radius:6px;font:12px/1.42 monospace;cursor:text;user-select:text";
    const frame=document.createElement("button");
    frame.type="button";
    frame.title="Browse styles and preview subjects";
    frame.style.cssText="display:flex;position:relative;align-items:center;justify-content:center;flex:1;min-height:0;overflow:hidden;padding:0;cursor:pointer;background:#15151a;border:1px solid #474750;border-radius:9px;color:#eee";
    const img=document.createElement("img");
    img.style.cssText="height:100%;width:100%;object-fit:contain";
    img.draggable=false;
    const caption=document.createElement("span");
    caption.style.cssText="position:absolute;bottom:6px;max-width:94%;padding:4px 9px;border-radius:6px;background:#101015da;color:#f4f4f6;font:12px system-ui";
    frame.append(img,caption);
    frame.onclick=()=>browse(node);
    box.append(text,frame);
    for(const event of ["pointerdown","mousedown","keydown","wheel"])box.addEventListener(event,e=>e.stopPropagation());
    const widget=node.addDOMWidget("style_preview","xs_krea_preview",box,{serialize:false});
    widget.serialize=false;
    widget.computeSize=()=>[0,434];
    let records,subjects;
    function refresh(){
        const item=records?.find(s=>s.name===style.value);
        const scene=subjects?.find(s=>s.id===node.properties?.preview_subject)??subjects?.[0];
        text.value=item?item.style_prompt:records?"Choose a style to see its description.":"Loading local styles…";
        img.hidden=!item;
        if(item&&scene){
            img.alt=item.name;
            img.src=imageUrl(scene.id,item);
            caption.textContent=item.name+"  ·  "+scene.label;
        }else{
            img.removeAttribute("src");
            caption.textContent="Browse styles";
        }
        node.setDirtyCanvas?.(true,true);
    }
    img.onerror=()=>{img.hidden=true;caption.textContent="Preview unavailable · Browse styles"};
    const change=style.callback;
    style.callback=function(...args){const result=change?.apply(this,args);refresh();return result};
    const configured=node.onConfigure;
    node.onConfigure=function(...args){
        const result=configured?.apply(this,args);
        requestAnimationFrame(resize);
        return result;
    };
    const executed=node.onExecuted;
    node.onExecuted=function(data){
        executed?.apply(this,arguments);
        const selected=data?.selected_style?.[0];
        if(selected&&style.value!=="Bypass"&&style.value!=="As written"&&node.widgets.find(w=>w.name==="randomize")?.value){
            style.value=selected;
            refresh();
        }
    };
    function resize(){
        if(["Studio / Krea 2 Style Library","Krea 2 Style Library"].includes(node.title))node.title=libraryTitle;
        node.setSize([Math.max(385,node.size[0]),Math.max(580,node.computeSize()[1]+5,node.size[1])]);
        refresh();
    }
    requestAnimationFrame(resize);
    loadCatalog().then(([{styles},{prompts}])=>{records=styles;subjects=prompts;refresh()})
        .catch(()=>{text.value="Check krea_catalog and data/styles.json in your local settings, then refresh ComfyUI."});
}

function browse(node) {
    const dialog=document.createElement("dialog");
    dialog.className="xs-styles";
    const make=(tag,owner,text="")=>{
        const el=document.createElement(tag);
        el.textContent=text;
        owner.appendChild(el);
        return el;
    };
    make("style",dialog,".xs-styles{color:#eaeef5;background:#1d2025;border:1px solid #4b515d;border-radius:14px;padding:18px;width:min(1160px,90vw);max-height:89vh;font:14px system-ui;box-sizing:border-box}.xs-styles::backdrop{background:#000a}.xs-styles header{display:flex;align-items:center;gap:9px;flex-wrap:wrap;margin-bottom:14px}.xs-styles button,.xs-styles select,.xs-styles input{background:#303640;color:inherit;border:1px solid #515764;border-radius:7px;font:inherit;padding:7px;min-width:0}.xs-styles button{cursor:pointer}.xs-styles button:disabled{opacity:.42}.xs-styles button:hover,.xs-styles button:focus-visible{background:#384866;border-color:#7cacf7}.xs-styles section{display:grid;grid-template-columns:repeat(auto-fill,minmax(155px,1fr));gap:10px;overflow:auto;max-height:62vh}.xs-styles img{width:100%;height:clamp(120px,20vh,220px);display:block;object-fit:contain;background:#16181d;margin-bottom:6px}.xs-styles footer{display:flex;align-items:center;justify-content:space-between;padding-top:12px}");
    const head=make("header",dialog);
    make("strong",head,libraryTitle);
    const query=make("input",head);query.placeholder="Search styles";query.type="search";query.style.flex="1";
    const category=make("select",head), scene=make("select",head);
    category.title="Category";scene.title="Preview subject";
    make("button",head,"Compare all ↗").onclick=()=>window.open(api.apiURL(base),"_blank","noopener");
    make("button",head,"Close").onclick=()=>dialog.close();
    const grid=make("section",dialog);
    const foot=make("footer",dialog),prev=make("button",foot,"Previous"),count=make("span",foot,"Loading styles…"),next=make("button",foot,"Next");
    dialog.addEventListener("close",()=>dialog.remove());
    dialog.addEventListener("click",e=>{
        const box=dialog.getBoundingClientRect();
        if(e.target===dialog && (e.clientX<box.left || e.clientX>box.right || e.clientY<box.top || e.clientY>box.bottom))dialog.close();
    });
    dialog.addEventListener("keydown",e=>e.stopPropagation());
    document.body.appendChild(dialog);dialog.showModal();query.focus();
    loadCatalog().then(([{styles},{prompts}])=>{
        const widget=node.widgets.find(w=>w.name==="style");
        const filter=node.widgets.find(w=>w.name==="category");
        const categories=Array.from(new Set(styles.flatMap(s=>s.categories))).sort();
        category.add(new Option(allCategories,""));
        categories.forEach(c=>category.add(new Option(c,c)));
        const remembered=filter?.value??node.properties?.style_category;
        if(categories.includes(remembered))category.value=remembered;
        prompts.forEach(p=>scene.add(new Option(p.label,p.id)));
        if(prompts.some(p=>p.id===node.properties?.preview_subject))scene.value=node.properties.preview_subject;
        const limit=12;
        const matches=s=>!category.value||s.categories.includes(category.value);
        let page=Math.max(0,Math.floor(styles.filter(matches).findIndex(s=>s.name===widget.value)/limit));
        function draw(){
            const term=query.value.trim().toLowerCase();
            const filtered=styles.filter(s=>matches(s)&&
                (s.name+" "+s.descriptor).toLowerCase().includes(term));
            const max=Math.max(1,Math.ceil(filtered.length/limit));
            page=Math.min(page,max-1);prev.disabled=page===0;next.disabled=page>=max-1;
            count.textContent=filtered.length+" styles   ·   "+(page+1)+" / "+max;
            grid.replaceChildren();
            for(const s of filtered.slice(page*limit,page*limit+limit)){
                const button=make("button",grid);
                const img=make("img",button);img.alt=s.name;img.loading="lazy";
                if(scene.value)img.src=imageUrl(scene.value,s);else img.hidden=true;
                make("span",button,s.name);button.title=s.style_prompt;
                if(widget.value===s.name)button.style.borderColor="#83bcff";
                button.onclick=()=>{
                    node.graph?.beforeChange?.();
                    (node.properties??={}).preview_subject=scene.value;
                    widget.value=s.name;widget.callback?.call(widget,s.name,app.canvas,node);
                    node.graph?.afterChange?.();node.setDirtyCanvas(true,true);
                    dialog.close();
                };
            }
            grid.scrollTop=0;
        }
        prev.onclick=()=>{page--;draw()};next.onclick=()=>{page++;draw()};
        query.oninput=()=>{page=0;draw()};
        category.onchange=()=>{
            const value=category.value||allCategories;
            node.graph?.beforeChange?.();
            if(filter){
                filter.value=value;
                filter.callback?.call(filter,value,app.canvas,node);
            }else (node.properties??={}).style_category=value;
            node.graph?.afterChange?.();
            node.setDirtyCanvas?.(true,true);
            page=0;draw();
        };
        scene.onchange=draw;
        draw();
    }).catch(()=>{count.textContent="Could not open the local Krea 2 catalog."});
}

async function pickStyle(node,all){
    const field=name=>node.widgets.find(w=>w.name===name);
    const style=field("style"),category=field("category"),repeat=field("randomize");
    const warn=detail=>app.extensionManager?.toast?.add({severity:"warn",summary:"Krea 2 Style Library",detail,life:4500});
    if(node.inputs?.some(i=>i.link!=null && ["style","randomize",...(all?[]:["category"])].includes(i.name)))
        return warn("Disconnect the linked style controls to choose a style here.");
    let styles;
    try{[{styles}]=await loadCatalog();}
    catch{return warn("Check the local Krea 2 catalog and refresh ComfyUI.");}
    const group=category?.value??allCategories;
    const pool=styles.filter(s=>all||group===allCategories||s.categories.includes(group));
    if(!pool.length)return warn("No styles in this category.");
    const others=pool.filter(s=>s.name!==style.value);
    const choices=others.length?others:pool;
    const selected=choices[Math.floor(Math.random()*choices.length)].name;
    node.graph?.beforeChange?.();
    try{
        // Buttons pin a single choice. Keep the filter for the next category draw.
        if(repeat?.value){
            repeat.value=false;
            repeat.callback?.call(repeat,false,app.canvas,node);
        }
        style.value=selected;
        style.callback?.call(style,selected,app.canvas,node);
    }finally{
        node.graph?.afterChange?.();
        node.setDirtyCanvas?.(true,true);
    }
}

function button(node,title,callback) {
    const w=node.addWidget("button",title,null,callback,{serialize:false});
    w.serialize=false;
}
app.registerExtension({
    name:"ToastyStudio.StyleLibraries",
    beforeConfigureGraph(graph){
        for(const node of graph?.nodes??[]){
            if(node.type!=="XStudioKreaLibrary")continue;
            if(node.widgets_values?.[0]==="As written")node.widgets_values[0]="Bypass";
            if(node.widgets_values_named?.style==="As written")node.widgets_values_named.style="Bypass";
        }
    },
    nodeCreated(node) {
        if(key(node)==="XStudioKreaLibrary"){
            button(node,"Randomize Category",()=>pickStyle(node,false));
            button(node,"Randomize All",()=>pickStyle(node,true));
            preview(node);
            button(node,"Browse styles…",()=>browse(node));
        }
    }
});
