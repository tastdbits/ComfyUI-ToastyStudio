import vm from "node:vm";
import fs from "node:fs";
import assert from "node:assert/strict";
const web=process.argv[2]??"runtime/web";
const {fields,old}=JSON.parse(fs.readFileSync(0,"utf8").split("\n")[0]);
const styles=[{name:"Alpha",categories:["Art"]},{name:"Beta",categories:["Art"]},{name:"Gamma",categories:["Photo"]}];
const folders={folder:{root:"diffusion_models",names:["a","b"]}};
const presets={
    a:{family:"Test",sampler:"euler",scheduler:"simple",steps:8,cfg:1},
    b:{family:"Test",sampler:"ddim",scheduler:"normal",steps:21,cfg:5}
};
const queueSettings={mode:"idle",$subscribe(){}},extensions=[],graph={_nodes:[]};
let queued,submit;
const app={extensionManager:{queueSettings},registerExtension:e=>extensions.push(e),graph,queuePrompt:(_n,count)=>{for(let i=0;i<count;i++)submit();}};
const api={fetchApi:async url=>({ok:true,json:async()=>url.includes("create-defaults")?{models:presets,families:{Test:{type:"checkpoint"}}}:url.includes("styles.json")?{styles}:{prompts:[]}})};
const context=vm.createContext({app,api,console,window:{addEventListener(){},setInterval(){}},requestAnimationFrame(){},document:{addEventListener(){},createElement(){return {style:{},append(){},setAttribute(){},addEventListener(){},removeAttribute(){}}}},setTimeout(){},clearTimeout(){}});
const deps={};
for(const key of ["app","api"])deps[key]=new vm.SourceTextModule("export const "+key+"=globalThis."+key,{context});
for(const file of ["directions","style_library","checkpoint_sweep","create_defaults"]){
    const mod=new vm.SourceTextModule(fs.readFileSync(web+"/"+file+".js","utf8"),{context});
    await mod.link(spec=>deps[spec.split("/").pop().split(".")[0]]);await mod.evaluate();
}
const def=(name,req)=>({name,input:{required:req}});
for(const ext of extensions){
    for(const data of [def("XStudioCanvasRender",{}),def("XStudioCheckpointSweep",{base_folder:[["folder"],{studio_folders:folders}]}),def("XStudioDirection",Object.fromEntries(fields.map(k=>[k,[["Bypass","Vary"]]])))])
        await ext.beforeRegisterNodeDef?.(class{},data);
    await ext.setup?.();
}
const mod=name=>extensions.find(e=>e.name.endsWith(name));
const dir={id:2,type:"XStudioDirection",widgets_values:old.map(k=>k==="style"?"As written":k+"-value"),inputs:old.map(name=>({name,widget:{name},link:name==="weather"?8:null})),properties:{}};
const prompt={id:3,type:"XStudioPrompt",inputs:[{name:"converted_idea",link:6}]};
const lib={id:4,type:"XStudioKreaLibrary",widgets_values:["As written",true,"Art"]};
const g={nodes:[dir,prompt,lib],links:[[8,1,0,2,old.indexOf("weather"),"COMBO"],{id:8,target_id:2,target_slot:old.indexOf("weather")}]};
for(let i=0;i<2;i++)for(const e of extensions)await e.beforeConfigureGraph?.(g);
assert.equal(prompt.inputs[0].name,"tags_input");assert.equal(prompt.inputs[0].link,6);
assert.equal(lib.widgets_values[0],"Bypass");
assert.equal(g.links[0][4],fields.indexOf("weather"));assert.equal(g.links[1].target_slot,fields.indexOf("weather"));
fields.forEach((k,i)=>assert.equal(dir.widgets_values[i],k==="style"?"Bypass":k+"-value"));
const widgets=obj=>Object.entries(obj).map(([name,value])=>({name,value,options:{}}));
function addWidget(type,name,value,callback){const w={type,name,value,callback};this.widgets.push(w);return w;}
const w=(node,key)=>node.widgets.find(w=>w.name===key);
const krea={type:lib.type,graph,widgets:widgets({style:"Alpha",randomize:true,category:"Art"}),addWidget,addDOMWidget(){return {}}};
mod("StyleLibraries").nodeCreated(krea);
await w(krea,"Randomize Category").callback();
assert.equal(w(krea,"style").value,"Beta");assert.equal(w(krea,"randomize").value,false);
vm.runInContext("Math.random=()=>0.99",context);
await w(krea,"Randomize All").callback();
assert.equal(w(krea,"style").value,"Gamma");assert.equal(w(krea,"category").value,"Art");
w(krea,"style").value="Bypass";w(krea,"randomize").value=true;
krea.onExecuted({selected_style:["Beta"]});assert.equal(w(krea,"style").value,"Bypass");
const sweep={type:"XStudioCheckpointSweep",graph,mode:0,widgets:widgets({base_folder:"folder",checkpoint:"a",mode:"Incremental"}),properties:{},outputs:[{links:[1]}],addWidget};
const lora={type:"LoraLoaderModelOnly",inputs:[{name:"model",link:1}],getInputNode:()=>sweep};
const render={type:"XStudioCanvasRender",graph,mode:0,widgets:widgets({sampler_name:"bad",scheduler:"bad",steps:1,cfg:0}),inputs:[{name:"model",link:2}],getInputNode:()=>lora};
graph._nodes=[sweep,lora,render];
for(const e of extensions)for(const n of graph._nodes)e.nodeCreated?.(n);
const mode=w(sweep,"mode"),picker=w(sweep,"checkpoint");
picker.callback=undefined; // Simulate a widget integration that replaces the combo callback.
function check(){
    const p=presets[picker.value];
    for(const key of ["sampler_name","scheduler","steps","cfg"]){
        if(render.inputs.some(i=>i.name===key&&i.link!=null))continue;
        assert.equal(w(render,key).value,p[key==="sampler_name"?"sampler":key]);
    }
}
submit=()=>{mode.beforeQueued();check();queued.push(picker.value);mode.afterQueued();check();};
for(const state of ["idle","instant-running"])for(const choice of ["Incremental","Randomized"]){
    queueSettings.mode=state;mode.value=choice;picker.value="a";queued=[];w(render,"steps").value=99;
    await app.queuePrompt(0,4);assert.deepEqual(queued,["a","b","a","b"]);
}
render.inputs.push({name:"cfg",link:10});w(render,"cfg").value=7;
sweep.properties.stop_after_folder=true;queued=[];await app.queuePrompt(0,6);
assert.deepEqual(queued,["a","b"]);assert.equal(queueSettings.mode,"instant-idle");assert.equal(w(render,"cfg").value,7);
mode.value="Fixed";w(render,"steps").value=44;submit=()=>{mode.beforeQueued();mode.afterQueued()};
await app.queuePrompt(0,1);assert.equal(w(render,"steps").value,44);
console.log("Passed Krea picks, legacy workflow links, Run and Run (Instant) batches, randomized/incremental, connected CFG, folder stop and fixed controls.");
