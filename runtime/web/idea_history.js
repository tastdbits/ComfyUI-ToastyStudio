// The native job menu is teleported outside its source row. Bind the
// clicked image before the virtual list recycles a row or another job ends.
import { originalView } from "./idea_import.js";

const label="Add to Idea favorites";
const rowSelector='[data-job-id], [data-asset-id], [data-testid="linear-history-item"]';

function imageSource(target){
    if(!(target instanceof Element))return;
    const row=target.closest(rowSelector);
    if(!row)return;
    const image=target.closest("img")??row.querySelector("img");
    const src=originalView(image?.currentSrc||image?.getAttribute("src"));
    if(!src)return;
    const q=new URL(src,location.href).searchParams;
    if(q.get("type")!=="output" || !/\.(?:png|webp|jpe?g)$/i.test(q.get("filename")))return;
    return src;
}

function insert(menu,src,add){
    const items=Array.from(menu.querySelectorAll('[role="menuitem"]'));
    const download=items.find(item=>item.querySelector('[class*="--download"]'));
    if(!download)return false;
    menu.querySelector(".xs-history-favorite")?.remove();
    const action=document.createElement("div");
    action.setAttribute("role","menuitem");
    action.setAttribute("aria-label",label);
    action.tabIndex=0;
    action.className=download.className+" xs-history-favorite";
    const icon=document.createElement("span");
    icon.textContent="☆";
    icon.style.cssText="font:18px/1 system-ui;color:#f1c77c";
    icon.setAttribute("aria-hidden","true");
    action.append(icon,document.createTextNode(label));
    function activate(event){
        event.preventDefault();
        event.stopImmediatePropagation();
        if(action.getAttribute("aria-disabled")==="true")return;
        action.setAttribute("aria-disabled","true");
        // Dismiss the same menu as Escape without executing a native action.
        menu.dispatchEvent(new KeyboardEvent("keydown",{key:"Escape",code:"Escape",bubbles:true,cancelable:true}));
        add(src);
    }
    action.onpointermove=()=>action.focus({preventScroll:true});
    action.onfocus=()=>action.setAttribute("data-highlighted","");
    action.onblur=()=>action.removeAttribute("data-highlighted");
    action.onkeydown=e=>{
        if(e.key==="Enter"||e.key===" ")activate(e);
    };
    action.onclick=activate;
    download.before(action);
    return true;
}

export function installHistory(add){
    let cancel;
    function listen(event){
        cancel?.();
        const src=imageSource(event.target);
        if(!src)return;
        const existing=new Set(document.querySelectorAll('[role="menu"][data-state="open"]'));
        const observer=new MutationObserver(find);
        let timer;
        function stop(){observer.disconnect();clearTimeout(timer);cancel=null;}
        function find(){
            for(const menu of document.querySelectorAll('[role="menu"][data-state="open"]')){
                if(!existing.has(menu)&&insert(menu,src,add)){stop();return;}
            }
        }
        cancel=stop;
        observer.observe(document.body,{childList:true,subtree:true});
        timer=setTimeout(stop,800);
    }
    window.addEventListener("contextmenu",listen,true);
    window.addEventListener("click",event=>{
        if(event.target.closest?.('button[aria-haspopup="menu"], button[aria-label*="menu" i]'))listen(event);
    },true);
}