import { api } from "../../scripts/api.js";
import { thumbnail } from "./idea_preview.js";

const MAX_BYTES=64*1024*1024;

// Accept a file from Explorer or the original file behind a local Comfy
// preview. Never follow an external URL or load the image as a workflow.
function sources(transfer){
    const files=Array.from(transfer?.files??[]);
    if(files.length)return files;
    const plain=transfer.getData("text/uri-list")||transfer.getData("text/plain");
    return plain.split(/\r?\n/).map(originalView).filter(Boolean);
}

export function originalView(line){
    if(!line || line.startsWith("#"))return;
    let url;
    try {url=new URL(line,location.href);} catch {return;}
    if(url.origin!==location.origin || !["/api/view","/view"].includes(url.pathname))return;
    const q=url.searchParams;
    if(!q.get("filename")||!["input","output","temp"].includes(q.get("type")??"output"))return;
    const query=new URLSearchParams();
    for(const field of ["filename","subfolder","type"])if(q.has(field))query.set(field,q.get(field));
    return "/view?"+query;
}

export async function readImage(source){
    let file=source;
    if(typeof source==="string"){
        const response=await api.fetchApi(source,{cache:"no-store",redirect:"error"});
        if(!response.ok)throw Error("ComfyUI could not open this image.");
        file=await response.blob();
    }
    if(!file?.size || file.size>MAX_BYTES)throw Error("Choose a nonempty image up to 64 MB.");
    const response=await api.fetchApi("/toasty-studio/idea-import",{
        method:"POST",body:file,headers:{"Content-Type":"application/octet-stream"}
    });
    const item=await response.json().catch(()=>null);
    if(!response.ok||!item?.imported?.digest)throw Error(item?.error||"Cannot read image metadata. Try the original PNG.");
    const src=URL.createObjectURL(file);
    try{
        item.preview={id:"import/"+item.imported.digest,image:await thumbnail({src}),live:false};
    }finally{URL.revokeObjectURL(src);}
    return item;
}

export function installDrop(box,button,submit){
    const picker=document.createElement("input");
    picker.type="file";
    picker.accept="image/png,image/webp,image/jpeg,.png,.webp,.jpg,.jpeg";
    picker.multiple=true;
    picker.hidden=true;
    box.append(picker);
    button.title="Drop PNG, WebP or JPEG images anywhere in Favorites, or click to browse";
    button.onclick=()=>picker.click();
    picker.onchange=()=>{
        const files=Array.from(picker.files);
        picker.value="";
        if(files.length)submit(files);
    };
    const controller=new AbortController();
    const hide=()=>box.classList.remove("xs-drop-active");
    // Intercept the drop before the canvas's workflow importer. Detach as
    // soon as the library closes so normal canvas drops are unchanged.
    function intercept(e){
        if(!box.open)return;
        const types=Array.from(e.dataTransfer?.types??[]);
        if(!types.some(t=>["Files","text/uri-list","text/plain"].includes(t)))return;
        if(!types.includes("Files")&&!types.includes("text/uri-list")&&e.target?.matches?.("textarea,input"))return;
        e.stopImmediatePropagation();
        e.preventDefault();
        if(e.type==="dragleave"){
            if(!box.contains(e.relatedTarget))hide();
        }else if(e.type==="drop"){
            hide();
            if(!button.disabled)submit(sources(e.dataTransfer));
        }else{
            e.dataTransfer.dropEffect=button.disabled?"none":"copy";
            box.classList.toggle("xs-drop-active",!button.disabled);
        }
    }
    for(const event of ["dragenter","dragover","dragleave","drop"])
        window.addEventListener(event,intercept,{capture:true,signal:controller.signal});
    box.addEventListener("close",()=>controller.abort(),{once:true});
}