import vm from "node:vm";
import fs from "node:fs";
import assert from "node:assert/strict";
const web=process.argv[2]??"runtime/web";
const {fields,old,subject}=JSON.parse(fs.readFileSync(0,"utf8").split("\n")[0]);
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
const listeners={};
api.addEventListener=(type,fn)=>{listeners[type]=fn};
for(const file of ["directions","style_library","checkpoint_sweep","create_defaults","resolution"]){
    const mod=new vm.SourceTextModule(fs.readFileSync(web+"/"+file+".js","utf8"),{context});
    await mod.link(spec=>deps[spec.split("/").pop().split(".")[0]]);await mod.evaluate();
}
const def=(name,req)=>({name,input:{required:req,optional:name==="XStudioDirection"?{subject}:{}}});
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
assert.deepEqual(Array.from(dir.widgets_values.slice(-2)),["Bypass","Auto"]);
assert.deepEqual(Array.from(dir.inputs.slice(-2),i=>i.name),["auto_details","subject"]);
const prior={id:11,type:"XStudioDirection",properties:{studio_direction_order:2},size:[435,560],
    widgets_values:[...fields.map(k=>k+"-value"),"Generate"],inputs:[{name:"style_prompt",link:44}]};
const linked={nodes:[prior],links:[[44,15,0,11,0,"STRING"]]};
for(let i=0;i<2;i++)mod("SharedArtDirection").beforeConfigureGraph(linked);
assert.deepEqual(Array.from(prior.widgets_values),[...fields.map(k=>k+"-value"),"Generate","Auto"]);
assert.equal(linked.links[0][4],0);
assert.equal(prior.size[1],584);
prior.widgets_values[fields.length+1]="Android";
mod("SharedArtDirection").beforeConfigureGraph(linked);
assert.equal(prior.widgets_values.at(-1),"Android");
const widgets=obj=>Object.entries(obj).map(([name,value])=>({name,value,options:{}}));
function addWidget(type,name,value,callback,options={}){const w={type,name,value,callback,options};this.widgets.push(w);return w;}
const w=(node,key)=>node.widgets.find(w=>w.name===key);
const krea={type:lib.type,graph,widgets:widgets({style:"Alpha",randomize:true,category:"Art",randomize_all:false}),addWidget,addDOMWidget(){return {}}};
mod("StyleLibraries").nodeCreated(krea);
const category=w(krea,"randomize"),all=w(krea,"randomize_all");
assert.equal(category.label,"Randomize Category");assert.equal(all.label,"Randomize All");
krea.onExecuted({selected_style:["Beta"]});
assert.equal(w(krea,"style").value,"Beta");assert.equal(category.value,true);
all.value=true;all.callback(true);
assert.equal(category.value,false);
krea.onExecuted({selected_style:["Gamma"]});
assert.equal(w(krea,"style").value,"Gamma");assert.equal(w(krea,"category").value,"Art");
category.value=true;category.callback(true);assert.equal(all.value,false);
krea.inputs=[{name:"randomize",link:1}];
all.value=true;all.callback(true);assert.equal(category.value,true);
w(krea,"style").value="Bypass";w(krea,"randomize").value=true;
krea.onExecuted({selected_style:["Beta"]});assert.equal(w(krea,"style").value,"Bypass");
const originalFetch=api.fetchApi;
const artNode={type:dir.type,widgets:widgets({subject:"Animal"}),inputs:[{name:"style_prompt",link:44}],getInputNode:()=>krea};
mod("SharedArtDirection").nodeCreated(artNode);
krea.getOutputNodes=()=>[artNode];
api.fetchApi=async url=>url.includes("?subject=Animal")?
    {ok:true,json:async()=>({styles:styles.map(s=>({...s,eligible:s.name!=="Beta"}))})}:originalFetch(url);
await krea.studioRefreshStyles();
assert.deepEqual(Array.from(w(krea,"style").options.values),["Bypass","Alpha","Gamma"]);
assert.equal(w(krea,"style").value,"Bypass");
w(artNode,"subject").value="Auto";
const sampleIdea={type:"XStudioPrompt",widgets:widgets({idea:"Harbor with a black cat, no people",keep:"",mode:"Create"})};
artNode.getOutputNodes=()=>[sampleIdea];
await krea.studioRefreshStyles();
assert.deepEqual(Array.from(w(krea,"style").options.values),["Bypass","Alpha","Gamma"]);
w(sampleIdea,"idea").value="A woman walking a dog";
await krea.studioRefreshStyles();
assert.deepEqual(Array.from(w(krea,"style").options.values),["Bypass","Alpha","Beta","Gamma"]);
w(artNode,"subject").value="Unrestricted";
await krea.studioRefreshStyles();
assert.deepEqual(Array.from(w(krea,"style").options.values),["Bypass","Alpha","Beta","Gamma"]);
api.fetchApi=originalFetch;

const size=mod("ResolutionReadout");
size.beforeRegisterNodeDef(null,{name:"XStudioResolution",input:{optional:{
    multiple_of:[[],{studio_grids:{"Qwen 2.1":[32,32]}}]}}});
const legacy={type:"XStudioResolution",widgets_values:["Source aspect","1:1",1,512,512],
    outputs:[{},{},{name:"resolution",links:[17]}]};
const previous={nodes:[legacy,{type:"PreviewAny",title:"width × height"}],links:[[17,1,2,2,0,"STRING"]]};
for(let i=0;i<2;i++)size.beforeConfigureGraph(previous);
assert.deepEqual(legacy.widgets_values,["Source aspect","1:1",1,512,512,"Auto"]);
assert.equal(previous.nodes.length,2);assert.deepEqual(legacy.outputs[2].links,[17]);
let readout;
const source={type:"EmptyImage",inputs:[],widgets:widgets({width:820,height:652})};
const res={type:legacy.type,inputs:[{name:"family",link:null},{name:"reference",link:1}],
    outputs:[{},{},{name:"resolution",links:[]}],removeOutput(i){this.outputs.splice(i,1)},
    widgets:widgets({size_mode:"Source size",multiple_of:"8",width:820,height:652}),
    getInputNode:i=>i===1?source:{type:"XStudioPrompt",widgets:widgets({family:"Qwen 2.1"})},
    addDOMWidget(_name,_type,el){readout=el;return {}}};
size.nodeCreated(res);
assert.equal(res.outputs.length,2);
assert.equal(res.inputs[0].label,"basemodel");assert.equal(res.inputs[0].name,"family");
assert.match(readout.textContent,/816 × 656/);
res.inputs[0].link=2;res.onDrawForeground();assert.match(readout.textContent,/832 × 640/);
w(res,"size_mode").value="Width + height";res.onDrawForeground();
assert.match(readout.textContent,/multiples of 8/);
w(res,"multiple_of").value="Auto";w(res,"width").value=1665;w(res,"height").value=1025;
res.onDrawForeground();
assert.ok(readout.textContent.startsWith("1665") && readout.textContent.includes("1025"));
assert.equal(w(res,"width").options.step2,1);assert.equal(w(res,"height").options.step2,1);
w(res,"multiple_of").value="16";res.onDrawForeground();assert.match(readout.textContent,/multiples of 16/);
w(res,"multiple_of").value="1";res.onDrawForeground();assert.ok(readout.textContent.startsWith("1665"));
graph.getNodeById=()=>res;
listeners.executed({detail:{output:{studio_size:["Measured"]}}});
assert.equal(readout.textContent,"Measured");
const save={type:"XStudioSave",inputs:[{name:"record",link:4}]};
size.nodeCreated(save);assert.equal(save.inputs[0].label,"metadata");assert.equal(save.inputs[0].name,"record");

// The picker and readout must work without third-party extensions.
function moduleFor(spec){
    const key=spec.split("/").pop().split(".")[0];
    return deps[key]??=new vm.SourceTextModule(fs.readFileSync(web+"/"+key+".js","utf8"),{context,identifier:key});
}
const library=moduleFor("idea_library");
await library.link(moduleFor);
await library.evaluate();
const {wildcardControls,updateWildcards}=deps.idea_wildcards.namespace;
let migrated;
const idea={mode:0,outputs:[{links:[3]}],widgets:widgets({family:"Test",idea:"A boat",seed:17,
    mode:"Auto",wildcard_mode:"populate",populated_text:""}),addWidget,configure:g=>{migrated=g.widgets_values},setDirtyCanvas(){}};
const warnings=[];
wildcardControls(idea,m=>warnings.push(m));
idea.configure({widgets_values:["Test","A boat",17,"fixed","Auto","Balanced","Detailed","","","Seeded","rain"]});
assert.deepEqual(Array.from(migrated),["Test","A boat","","populate",17,"fixed","Auto","Balanced","Detailed","","","Seeded","rain"]);
const choose=w(idea,"Select to add Wildcard"),behavior=w(idea,"wildcard_mode"),text=w(idea,"populated_text");
assert.equal(choose.serialize,false);assert.equal(choose.options.values.length,0);
updateWildcards({input:{optional:{wildcard_mode:[[],{studio_wildcards:["__color__"]}]}}});
choose.callback("__color__");assert.equal(w(idea,"idea").value,"A boat, __color__");
idea.studioPopulate("A boat, blue");assert.equal(text.value,"A boat, blue");assert.equal(text.serializeValue(),"");
behavior.value="fixed";behavior.callback();idea.studioPopulate("A boat, green");
assert.equal(text.serializeValue(),"A boat, blue");choose.callback("__color__");assert.equal(warnings.length,1);
behavior.afterQueued();assert.equal(behavior.value,"fixed");
behavior.value="reproduce";behavior.afterQueued();assert.equal(behavior.value,"populate");
w(idea,"mode").value="Final prompt";choose.callback("__color__");assert.equal(warnings.length,2);
const {capture,restore}=deps.idea_settings.namespace;
Object.assign(idea,{graph,inputs:[],getOutputNodes:()=>[]});
w(idea,"mode").value="Auto";behavior.value="fixed";
const favorite=capture(idea);
assert.equal(favorite.setup.populated_text,"A boat, blue");
behavior.value="populate";text.value="";
await restore(idea,favorite,true,{});
assert.equal(behavior.value,"fixed");assert.equal(text.value,"A boat, blue");
await restore(idea,{idea:"Another boat",setup:{family:"Test"}},true,{});
assert.equal(behavior.value,"populate");assert.equal(text.value,"");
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
console.log("Passed Krea toggles, wildcard controls, resolution readout, legacy links, Run and Run (Instant) batches, connected CFG and folder stop.");
