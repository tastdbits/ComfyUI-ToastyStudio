import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const kind = node => node?.comfyClass ?? node?.type;
const resolution = "XStudioResolution";
const value = (node, name) => node?.widgets?.find(w => w.name === name)?.value;
const input = (node, name) => node.inputs?.find(i => i.name === name);
let grids;

// These names are used by queue, sweep, favorites and PNG replay. Only change the canvas labels.
function labelPorts(node) {
    const model = input(node, "family");
    if (model) model.label = model.localized_name = "basemodel";
    const record = kind(node) === "XStudioSave"
        ? input(node, "record")
        : node.outputs?.find(port => port.name === "record");
    if (record) record.label = record.localized_name = "metadata";
}

// Keep existing preview connections. New canvases show the size inline.
function migrate(graph) {
    for (const node of graph?.nodes ?? []) {
        if (node.type !== resolution) continue;
        const port = node.outputs?.[2];
        if (port?.name === "resolution" && !port.links?.length) node.outputs.splice(2,1);
        if (Array.isArray(node.widgets_values) && node.widgets_values.length === 5)
            node.widgets_values.push("Auto");
    }
    for (const subgraph of graph?.definitions?.subgraphs ?? []) migrate(subgraph);
}

function upstream(node, key) {
    const index = node.inputs.findIndex(i => i.name === key);
    return index >= 0 && node.inputs[index].link != null ? node.getInputNode(index) : null;
}

// Match Python's nearest-even rounding, including exact half-grid sizes.
function rounded(x, step) {
    const q = x / step, floor = Math.floor(q);
    return step * Math.max(1, q - floor === .5 && floor % 2 === 0 ? floor : Math.round(q));
}
function preview(node, last) {
    const mode = value(node,"size_mode"), ratio = value(node,"aspect");
    const mp = value(node,"megapixels"), grid = value(node,"multiple_of") ?? "Auto";
    const model = upstream(node,"family"), base = value(model,"family");
    const source = upstream(node,"reference");
    const fromImage = mode === "Source aspect" || mode === "Source size";
    const dynamic = node.inputs.some(i => i.widget && i.link != null) ||
        (model && (kind(model) !== "XStudioPrompt" || input(model,"family")?.link != null));
    const automatic = mode === "Aspect + MP" || mode === "Source aspect";
    let width = value(node,"width"), height = value(node,"height");
    const imageName = value(source,"image");
    // Source modes can preview ordinary image loaders before the first queue.
    // For transformed/batched inputs wait for the measured tensor from the backend.
    let sourceW,sourceH;
    if (fromImage && kind(source)==="EmptyImage" && !source.inputs?.some(i=>i.link!=null)) {
        sourceW=value(source,"width");
        sourceH=value(source,"height");
    } else if (fromImage && kind(source)==="LoadImage" && !input(source,"image")?.link) {
        sourceW=source.imgs?.[0]?.naturalWidth;
        sourceH=source.imgs?.[0]?.naturalHeight;
    }
    const signature = [mode,ratio,mp,grid,width,height,base,source?.id,typeof imageName === "string" ? imageName : "",
        sourceW,sourceH,Boolean(dynamic),...node.inputs.map(i => i.link)].join("|");
    if (last?.signature === signature) return last;
    const show = (text, warning=false) => ({signature,text,warning});
    if (dynamic) return show("Run to read connected values");
    if (fromImage && !source) return show("Connect a reference image",true);
    if (fromImage && !(sourceW && sourceH)) return show("Run to measure the reference image");
    const [modelStep,auto] = grids[base] ?? [1,8];
    const min = mode === "Width + height" ? 1 : modelStep;
    const step = grid === "Auto" ? (automatic ? auto : min) : Math.max(min,Number(grid));
    if (automatic) {
        const [a,b] = fromImage ? [sourceW,sourceH] : ratio.split(":").map(Number);
        const w = Math.sqrt(mp * 1e6 * a / b);
        width = rounded(w,step);
        height = rounded(w*b/a,step);
    } else if (fromImage) {
        width = rounded(sourceW,step);
        height = rounded(sourceH,step);
    } else {
        // Keep arrow increments on the same grid as manual validation.
        for (const field of node.widgets.filter(w=>w.name==="width"||w.name==="height")) {
            field.options??={};
            field.options.step2=step;
            field.options.step=step*10;
        }
    }
    if (width % step || height % step) return show("Choose multiples of "+step+" px",true);
    if (model && (Math.min(width,height)<64 || Math.max(width,height)>4096 || width*height>=4500000))
        return show("Use 64–4096 px per side and under 4.5 MP",true);
    if (Math.max(width,height)>16384) return show("Use at most 16384 px per side",true);
    return show(width+" × "+height+" px  ·  "+(width*height/1e6).toFixed(2)+" MP");
}

function attach(node) {
    if (node.outputs?.[2]?.name === "resolution" && !node.outputs[2].links?.length) node.removeOutput(2);
    const line = document.createElement("div");
    line.setAttribute("aria-label","Resolution");
    line.style.cssText = "font:500 13px/24px system-ui,sans-serif;font-variant-numeric:tabular-nums;text-align:center;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;user-select:text";
    const readout = node.addDOMWidget("size_readout","STUDIO_SIZE",line,{
        serialize:false,hideOnZoom:false,margin:2,getMinHeight:()=>24,getMaxHeight:()=>24
    });
    readout.serialize=false;
    readout.computeSize=width=>[width,24];
    let last;
    const refresh = result => {
        const state = preview(node,last);
        if (result) {
            state.text=result;
            state.warning=false;
        } else if (last===state) return;
        last=state;
        line.textContent=state.text;
        line.title=state.text;
        line.style.color=state.warning?"#efb768":"var(--input-text, #dadada)";
    };
    const draw=node.onDrawForeground;
    node.onDrawForeground=function(...args){
        refresh();
        return draw?.apply(this,args);
    };
    node.studioShowSize=refresh;
    refresh();
}

app.registerExtension({
    name:"ToastyStudio.ResolutionReadout",
    beforeRegisterNodeDef(_,data){
        if (data.name===resolution) grids=data.input.optional?.multiple_of?.[1]?.studio_grids;
    },
    setup(){
        api.addEventListener("executed",({detail})=>{
            const size=detail?.output?.studio_size?.[0];
            if (!size || detail.workflow_id && detail.workflow_id!==app.graph?.id) return;
            const node=app.graph?.getNodeById(detail.display_node??detail.node);
            node?.studioShowSize?.(size);
        });
    },
    beforeConfigureGraph(graph){ if(grids)migrate(graph); },
    nodeCreated(node){
        if (!["XStudioCanvasRender","XStudioRender","XStudioSave",resolution,"XStudioSize","XStudioRecipe","XStudioModelRecipe","XStudioOutputPath"].includes(kind(node)))return;
        labelPorts(node);
        const configure=node.onConfigure;
        node.onConfigure=function(...args){
            const result=configure?.apply(this,args);
            labelPorts(this);
            return result;
        };
        if (kind(node)===resolution && grids)attach(node);
    }
});
