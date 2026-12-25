import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

import { trackPreviews } from "./idea_preview.js";

const sweep = "XStudioCheckpointSweep";
const render = "XStudioCanvasRender";
const panels = new WeakMap();
let installed = false, folders = {};
let active;
let runNumber = 0;
let session = "";

// Resolve the submitted MODEL branch, never the current canvas dropdown.
// Keep only the relevant connected fields, never a copy of the workflow or pixels.
const pending = new Map();
function summarize(item) {
    const [, id, graph, extra] = item;
    const labels = new Map();
    for (const [key, node] of Object.entries(graph)) {
        if (node.class_type !== render) continue;
        const seen = new Set();
        const stacks = new Map();
        let link = node.inputs.model;
        while (Array.isArray(link) && !seen.has(link[0])) {
            seen.add(link[0]);
            const source = graph[link[0]];
            if (source?.class_type === "Orion4DModelOnlyLoRAStack" && typeof source.inputs.lora_stack_json === "string")
                stacks.set(String(link[0]), source.inputs.lora_stack_json);
            if (source?.class_type === sweep) {
                const {base_folder, checkpoint, mode} = source.inputs;
                const settings = {};
                for (const field of ["cfg","steps","sampler_name","scheduler"]) {
                    const v = node.inputs[field];
                    if (typeof v === "number" || typeof v === "string") settings[field] = v;
                }
                const family = node.inputs.family;
                const base = Array.isArray(family) ? graph[family[0]]?.inputs?.family : family;
                if (typeof base === "string") settings.family = base;
                if (typeof checkpoint === "string") labels.set(key, {folder: base_folder, checkpoint, mode, settings, stacks});
                break;
            }
            link = source?.inputs?.model;
        }
    }
    return {id, workflow: extra?.extra_pnginfo?.workflow?.id, labels};
}

function makePanel(node) {
    const box = document.createElement("div");
    box.className = "xs-render-checkpoint";
    box.style.cssText = "box-sizing:border-box;display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:1px 10px;padding:4px 10px;background:#182328;color:#edf4f5;border-radius:7px;border:1px solid #36484e;font:14px/17px system-ui;overflow:hidden";
    const status = document.createElement("span");
    const name = document.createElement("strong");
    const position = document.createElement("span");
    status.style.cssText = "font-size:12px;line-height:14px";
    name.style.cssText = "font-weight:600";
    for (const line of [status, name]) {
        line.style.overflow = "hidden";
        line.style.whiteSpace = "nowrap";
        line.style.textOverflow = "ellipsis";
    }
    position.style.cssText = "grid-row:1/3;grid-column:2;background:#293c42;color:#d9efef;padding:4px 8px;border-radius:6px;white-space:nowrap;font-variant-numeric:tabular-nums";
    const params = document.createElement("span");
    params.style.cssText = "grid-column:1/3;font:12px/16px system-ui;overflow:hidden;white-space:nowrap;text-overflow:ellipsis";
    box.append(status, name, position, params);
    const height = 74;
    const widget = node.addDOMWidget("render_checkpoint", "XS_RENDER_CHECKPOINT", box, {
        serialize: false, hideOnZoom: false, margin: 6, getMinHeight: () => height, getMaxHeight: () => height
    });
    widget.serialize = false;
    widget.computeSize = width => [width, height];
    const panel = {box, status, name, position, params};
    panels.set(node, panel);
    return panel;
}

function display(job) {
    const graph = app.graph;
    if (!graph || !job.info || job.info.workflow && job.info.workflow !== graph.id) return;
    for (const node of graph._nodes) {
        if ((node.comfyClass || node.type) !== render) continue;
        const entry = job.info.labels.get(String(node.id));
        if (!entry) continue;
        const {folder, checkpoint, mode} = entry;
        const panel = panels.get(node) ?? makePanel(node);
        const names = folders[folder]?.names ?? [];
        const index = names.indexOf(checkpoint);
        const step = job.phase === "Rendering" && job.step?.id === String(node.id) ? job.step.text : "";
        panel.status.textContent = [job.phase, folder, mode, "Run "+job.number, step].filter(Boolean).join("  ·  ");
        panel.status.style.color = job.phase === "Rendering" ? "#78e5cd" : "#b2c6ce";
        panel.name.textContent = checkpoint.split(/[\\/]/).pop().replace(/\.(safetensors|ckpt|gguf|pt|pth|bin)$/i, "");
        panel.position.hidden = index < 0;
        panel.position.textContent = index < 0 ? "" : (index + 1) + " of " + names.length;
        // The dropdowns already show the next job. Label the submitted values separately.
        const {sampler_name,scheduler,steps,cfg}=entry.settings;
        const line=[sampler_name,scheduler,steps!=null?steps+" steps":"",cfg!=null?"CFG "+cfg:""].filter(Boolean).join(" · ");
        panel.params.textContent=line;
        panel.box.title = [checkpoint,line].filter(Boolean).join("\n");
        node.setDirtyCanvas?.(true, true);
    }
}

async function snapshot(id) {
    if (pending.has(id)) {
        const info = pending.get(id);
        pending.delete(id);
        return info;
    }
    const response = await api.fetchApi("/queue", {cache: "no-store"});
    if (!response.ok) return;
    const queue = await response.json();
    pending.clear();
    for (const item of queue.queue_pending) {
        const info = summarize(item);
        if (info.labels.size) pending.set(info.id, info);
    }
    const running = queue.queue_running.find(item => !id || item[1] === id);
    if (running) return summarize(running);
    if (!id) return;
    // A fully cached run may have left the queue before the response arrived.
    const history = await api.fetchApi("/history/" + encodeURIComponent(id), {cache: "no-store"});
    if (history.ok) {
        const item = (await history.json())[id]?.prompt;
        if (item) return summarize(item);
    }
}

async function start(detail = {}) {
    const graph = app.graph;
    if (!graph?._nodes.some(n => (n.comfyClass || n.type) === sweep)) return;
    if (detail.workflow_id && graph.id !== detail.workflow_id) return;
    if (detail.prompt_id && active?.id === detail.prompt_id && active.graph === graph) return;
    const job = {id: detail.prompt_id, phase: "Rendering", graph};
    active = job;
    try {
        job.request = snapshot(job.id);
        const info = await job.request;
        if (active !== job || app.graph !== graph) return;
        if (!info?.labels.size || info.workflow && info.workflow !== graph.id) {
            active = null;
            return;
        }
        job.id = info.id;
        job.info = info;
        const key = JSON.stringify([info.workflow,...Array.from(info.labels, ([id,v])=>[id,v.folder,v.mode])]);
        if (key !== session) runNumber = 0;
        session = key;
        job.number = ++runNumber;
        display(job);
    } catch (error) {
        if (active === job) active = null;
        console.warn("Studio could not read the running checkpoint.", error);
    }
}

app.registerExtension({
    name: "ToastyStudio.RenderCheckpoint",
    beforeRegisterNodeDef(_class, data) {
        if ([sweep,render].includes(data.name)) installed=true;
        if (data.name === sweep) folders = data.input.required.base_folder[1].studio_folders;
    },
    refreshComboInNodes(defs) {
        folders = defs?.[sweep]?.input?.required?.base_folder?.[1]?.studio_folders ?? folders;
    },
    setup() {
        if (!installed) return;
        trackPreviews(() => active, snapshot);
        const settings = app.extensionManager?.queueSettings;
        let previous = settings?.mode;
        settings?.$subscribe?.((_change, state) => {
            if (state.mode === "instant-running" && previous !== state.mode) runNumber = 0;
            previous = state.mode;
        }, {detached:true, flush:"sync"});
        api.addEventListener("execution_start", event => start(event.detail));
        // Live progress can outlast a websocket reconnect or an early queue
        // lookup. Recover from the job ID, never the next sweep selection.
        api.addEventListener("progress", ({detail}) => {
            if (!detail?.prompt_id) return;
            if (active?.id !== detail.prompt_id) start(detail);
            if (!active || active.id !== detail.prompt_id || active.phase !== "Rendering") return;
            active.step = {id:String(detail.display_node ?? detail.node), text:"Step "+detail.value+"/"+detail.max};
            if (active.info) display(active);
        });
        api.addEventListener("reconnected", () => start());
        for (const [event, phase] of [["execution_success", "Rendered"], ["execution_error", "Failed"],
                                     ["execution_interrupted", "Stopped"]]) {
            api.addEventListener(event, ({detail}) => {
                if (!active || detail.prompt_id !== active.id) return;
                active.phase = phase;
                display(active);
            });
        }
    },
    afterConfigureGraph() { start(); }
});
