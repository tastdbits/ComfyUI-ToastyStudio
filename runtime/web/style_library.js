import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const base="/toasty-studio/krea-library/";
const key=n=>n?.comfyClass||n?.type;
const libraryTitle="Krea 2 Style Library (ToastyStudio)";
const allCategories="All categories";
const catalogs=new Map();
const valueOf=(node,name)=>node?.widgets?.find(w=>w.name===name)?.value;
let detection;
function autoSubject(idea,art){
    const fallback=art.studioAutoSubject||"Unrestricted";
    if(!detection)return fallback;
    const fixed=["fixed","reproduce"].includes(valueOf(idea,"wildcard_mode"));
    const slot=idea.inputs?.findIndex(i=>i.name==="tags_input");
    const tags=slot>=0?valueOf(idea.getInputNode?.(slot),"tags")?.trim():"";
    const text=fixed?valueOf(idea,"populated_text"):tags||valueOf(idea,"idea");
    const source=(text||"")+" "+(valueOf(idea,"keep")||"");
    // Dynamic sources are resolved by the running Idea node.
    if(!text||source.includes("__"))return fallback;
    const clean=source.replaceAll("_"," ").replace(detection.ignore,"");
    for(const [name,pattern] of detection.priority)if(pattern.test(clean))return name;
    let winner="Unrestricted",first=Infinity;
    for(const [name,pattern] of detection.context){
        const at=clean.search(pattern);
        if(at>=0&&at<first){first=at;winner=name;}
    }
    return winner;
}
function artSubject(node){
    const filters=new Set();
    for(const art of node.getOutputNodes?.(0)??[]){
        if(key(art)!=="XStudioDirection")continue;
        const value=valueOf(art,"subject");
        if(value!=="Auto"){filters.add(value);continue;}
        const ideas=(art.getOutputNodes?.(0)??[]).filter(n=>key(n)==="XStudioPrompt"&&valueOf(n,"mode")!=="Final prompt");
        if(!ideas.length)filters.add(art.studioAutoSubject);
        for(const idea of ideas)filters.add(autoSubject(idea,art));
    }
    return (filters.size===1 && filters.values().next().value)||"Unrestricted";
}
function loadCatalog(subject){
    if(!catalogs.has(subject)){
        const get=async name=>{
            const query=name==="styles"&&subject!=="Unrestricted"?"?subject="+encodeURIComponent(subject):"";
            const response=await api.fetchApi(base+"data/"+name+".json"+query);
            if(!response.ok)throw Error(name);
            return response.json();
        };
        const catalog=Promise.all([get("styles").then(data=>{if(!data.styles?.length)throw Error("Empty catalog");return data;}),get("base_prompts").catch(()=>({prompts:[]}))]).catch(error=>{
            catalogs.delete(subject);throw error;
        });
        catalogs.set(subject,catalog);
    }
    return catalogs.get(subject);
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
    let records,subjects,filter;
    function refresh(){
        const item=records?.find(s=>s.name===style.value);
        const scene=subjects?.find(s=>s.id===node.properties?.preview_subject)??subjects?.[0];
        text.value=item?item.style_prompt:records?"Choose a style to see its description.":"Loading local styles…";
        if(item?.eligible===false)text.value=item.style_prompt?
            item.style_prompt+"\n\n"+filter+" · Fixed style uses the name only.":
            filter+" · This fixed style is skipped.";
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
        if(data?.style_skipped?.[0]){
            text.value="No matching styles for "+data.studio_subject[0]+" in this category. Rendering without a library style.";
            return;
        }
        const selected=data?.selected_style?.[0];
        if(selected&&style.value!=="Bypass"&&style.value!=="As written"&&node.widgets.some(w=>["randomize","randomize_all"].includes(w.name)&&w.value)){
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
    node.studioRefreshStyles=async()=>{
        const next=artSubject(node);
        if(next===filter)return;
        filter=next;
        try{
            const [{styles},{prompts}]=await loadCatalog(next);
            if(filter!==next)return;
            records=styles;subjects=prompts;
            // Keep a saved fixed choice intact when changing subjects.
            if(style.options)style.options.values=["Bypass",...styles.filter(s=>s.eligible!==false).map(s=>s.name)];
            refresh();
        }catch{
            if(filter!==next)return;
            filter=undefined;
            text.value="Check krea_catalog and data/styles.json in your local settings, then refresh ComfyUI.";
        }
    };
    const connected=node.onConnectionsChange;
    node.onConnectionsChange=function(...args){
        const result=connected?.apply(this,args);
        requestAnimationFrame(node.studioRefreshStyles);
        return result;
    };
    node.studioRefreshStyles();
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
    const subject=artSubject(node);
    make("strong",head,subject==="Unrestricted"?libraryTitle:libraryTitle+" · "+subject);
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
    loadCatalog(subject).then(([{styles},{prompts}])=>{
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
        const matches=s=>s.eligible!==false&&(!category.value||s.categories.includes(category.value));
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

function button(node,title,callback) {
    const w=node.addWidget("button",title,null,callback,{serialize:false});
    w.serialize=false;
}
app.registerExtension({
    name:"ToastyStudio.StyleLibraries",
    beforeRegisterNodeDef(_type,data){
        if(data.name!=="XStudioDirection")return;
        const rules=data.input.optional?.subject?.[1]?.studio_detection;
        if(!rules)return;
        const compile=rules=>rules.map(([name,source])=>[name,new RegExp(source,"i")]);
        detection={ignore:new RegExp(rules.ignore,"gi"),priority:compile(rules.priority),context:compile(rules.context)};
    },
    beforeConfigureGraph(graph){
        for(const node of graph?.nodes??[]){
            if(node.type!=="XStudioKreaLibrary")continue;
            if(node.widgets_values?.[0]==="As written")node.widgets_values[0]="Bypass";
            if(node.widgets_values_named?.style==="As written")node.widgets_values_named.style="Bypass";
        }
    },
    nodeCreated(node) {
        if(key(node)==="XStudioKreaLibrary"){
            // Keep the legacy category key and widget positions for saved graphs.
            for(const [name,label,other] of [["randomize","Randomize Category","randomize_all"],["randomize_all","Randomize All","randomize"]]){
                const w=node.widgets.find(w=>w.name===name);
                if(!w)continue;
                w.label=label;
                w.options={...w.options,on:"true",off:"false"};
                const previous=w.callback;
                w.callback=function(value,...args){
                    const result=previous?.call(this,value,...args);
                    const peer=node.widgets.find(item=>item.name===other);
                    if(value===true&&peer?.value&&!node.inputs?.some(i=>i.name===other&&i.link!=null)){
                        peer.value=false;
                        peer.callback?.call(peer,false,...args);
                    }
                    return result;
                };
            }
            preview(node);
            button(node,"Browse styles…",()=>browse(node));
        }
    }
});
