import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const type = "XStudioCheckpointSweep";
const kind = node => node?.comfyClass || node?.type;
const widget = (node, key) => node?.widgets?.find(w => w.name === key);
const attached = new WeakSet();
let installed = false, folders = {};
let passes = new WeakMap();
const settings = () => app.extensionManager?.queueSettings;
const running = () => settings()?.mode === "instant-running";

function singlePass(node) {
    return kind(node) === type && node.mode === 0 && node.properties?.stop_after_folder === true &&
        node.outputs[0]?.links?.length && !node.inputs?.some(i => i.link != null);
}

function plan(node) {
    const folder = widget(node, "base_folder").value;
    const current = widget(node, "checkpoint").value;
    const mode = widget(node, "mode").value;
    const names = folders[folder]?.names ?? [];
    if (!names.includes(current) || mode === "Fixed") return;
    let pass = passes.get(node);
    if (!pass || pass.folder !== folder || pass.mode !== mode || pass.names !== names || pass.next !== current) {
        pass = {folder, mode, names, next: current, remaining: new Set(names)};
        passes.set(node, pass);
    }
    return pass;
}

function installInstantLimit() {
    const queue = settings();
    if (!installed || typeof app.queuePrompt !== "function") return;
    queue?.$subscribe?.((_change, state) => {
        if (state.mode !== "instant-running") passes = new WeakMap();
    }, {detached:true, flush:"sync"});
    // Comfy snapshots the batch count before calling any widget hooks. Limit
    // only the final Instant batch, without modifying the user's batch setting.
    const original = app.queuePrompt;
    app.queuePrompt = function (number, count, options, ...rest) {
        const partial = Array.isArray(options) ? options.length : options?.queueNodeIds?.length;
        if (running() && count > 1 && !partial) {
            for (const node of app.graph?._nodes ?? []) {
                if (!singlePass(node)) continue;
                const pass = plan(node);
                if (pass) count = Math.min(count, pass.remaining.size);
            }
        }
        const submit=()=>original.call(this, number, count, options, ...rest);
        if(partial)return submit();
        const waiting=[];
        for(const n of app.graph?._nodes??[]){
            if(kind(n)!==type)continue;
            const ready=n.studioSyncSweep?.();
            if(ready)waiting.push(ready);
        }
        return waiting.length?Promise.all(waiting).then(submit):submit();
    };
}

function folderFor(root, name) {
    return Object.keys(folders).find(key => folders[key].root === root && folders[key].names.includes(name));
}

function filterModels(node, changed = false) {
    const group = folders[widget(node, "base_folder").value];
    const model = widget(node, "checkpoint");
    const names = group?.names ?? [];
    model.options.values = [...names];
    // Preserve missing saved models on restore so validation can report the problem.
    if (changed && names.length && !names.includes(model.value)) {
        model.value = names[0];
        model.callback?.(model.value,app.canvas,node);
    }
    node.setDirtyCanvas?.(true, true);
}

function attach(node) {
    if (attached.has(node)) return;
    attached.add(node);
    const folder = widget(node, "base_folder");
    const model = widget(node, "checkpoint");
    const mode = widget(node, "mode");
    const stop = node.addWidget("toggle", "Stop after folder", false, value => {
        node.properties.stop_after_folder = Boolean(value);
        passes.delete(node);
        if (value && mode.value === "Fixed") mode.value = "Incremental";
        node.setDirtyCanvas?.(true, true);
    }, {serialize:false, on:"On", off:"Off"});
    stop.serialize = false;
    stop.tooltip = "Run (Instant) visits each model once, starting here. Enables Incremental from Fixed. Randomized uses no repeats.";
    const modeChanged = mode.callback;
    mode.callback = function (...args) {
        const result = modeChanged?.apply(this, args);
        if (!app.configuringGraph && mode.value === "Fixed" && stop.value) {
            node.properties.stop_after_folder = stop.value = false;
            passes.delete(node);
        }
        return result;
    };
    const original = folder.callback;
    folder.callback = function (...args) {
        const result = original?.apply(this, args);
        if (!app.configuringGraph) filterModels(node, true);
        return result;
    };
    const configure = node.onConfigure;
    node.onConfigure = function (...args) {
        const result = configure?.apply(this, args);
        stop.value = node.properties.stop_after_folder === true && mode.value !== "Fixed";
        filterModels(node);
        return result;
    };
    let queued, pass;
    mode.beforeQueued = (context) => {
        if(!context?.isPartialExecution)node.studioSyncSweep?.();
        queued = model.value;
        pass = running() && singlePass(node) && !context?.isPartialExecution ? plan(node) : null;
    };
    mode.afterQueued = () => {
        if (node.mode !== 0 || !node.outputs[0]?.links?.length || mode.value === "Fixed" ||
            model.value !== queued || node.inputs?.some(i => i.link != null)) return;
        const names = folders[folder.value]?.names ?? [];
        const i = names.indexOf(queued);
        if (i < 0) return;
        if (pass && running() && passes.get(node) === pass && pass.names === names && pass.mode === mode.value) {
            pass.remaining.delete(queued);
            if (!pass.remaining.size) {
                // Same state as Stop Run (Instant). Leave the last job and
                // every other accepted queue entry alone.
                settings().mode = "instant-idle";
                passes = new WeakMap();
                return;
            }
            const remaining = [...pass.remaining];
            pass.next = mode.value === "Randomized" ? remaining[Math.floor(Math.random() * remaining.length)]
                : names[(i + 1) % names.length];
            model.value = pass.next;
        } else {
            if (names.length < 2) return;
            const step = mode.value === "Randomized" ? 1 + Math.floor(Math.random() * (names.length - 1)) : 1;
            model.value = names[(i + step) % names.length];
        }
        node.studioSyncSweep?.();
        model.callback?.(model.value, app.canvas, node);
        node.setDirtyCanvas?.(true, true);
    };
    filterModels(node);
}

// Swap just the MODEL wire going into the Render chain, upstream of any LoRAs.
function findLoader(render) {
    const seen = new Set();
    let target = render;
    while (target && !seen.has(target)) {
        seen.add(target);
        const slot = kind(target) === "Reroute" ? 0 : target.inputs?.findIndex(i => i.name === "model");
        if (!(slot >= 0)) return;
        const loader = target.getInputNode(slot);
        const bundled = kind(loader) === "CheckpointLoaderSimple";
        if (!bundled && kind(loader) !== "UNETLoader") {
            target = loader;
            continue;
        }
        if (loader.mode !== 0 || loader.inputs?.some(i => i.link != null)) return;
        const name = widget(loader, bundled ? "ckpt_name" : "unet_name")?.value;
        const folder = folderFor(bundled ? "checkpoints" : "diffusion_models", name);
        if (folder) return {loader, target, slot, name, folder};
        return;
    }
}

function connectSweep(render) {
    const setup = findLoader(render);
    if (!setup) return;
    const {loader, target, slot, name, folder} = setup;
    const graph = render.graph;
    const node = window.LiteGraph.createNode(type);
    if (!node) return;
    const replace = kind(loader) === "UNETLoader" && loader.outputs[0].links?.length === 1;
    const [x, y] = loader.pos;
    const width = Math.max(375, loader.size[0]), height = Math.max(122, node.computeSize()[1]);
    let top = y;
    if (!replace) {
        top += loader.size[1] + 65;
        while (graph._nodes.some(n => n.pos[0] < x + width && n.pos[0] + n.size[0] > x &&
            n.pos[1] < top + height + 45 && n.pos[1] + n.size[1] + 45 > top)) top += 80;
    }
    node.pos = [x, top];
    node.size = [width, height];
    graph.beforeChange?.();
    try {
        graph.add(node);
        widget(node, "base_folder").value = folder;
        if(node.studioRestoreModel)node.studioRestoreModel(name);
        else widget(node, "checkpoint").value = name;
        filterModels(node);
        node.connect(0, target, slot);
        if (target.getInputNode(slot) !== node) {
            graph.remove(node);
            if (!target.getInputNode(slot)) loader.connect(0, target, slot);
            return;
        }
        if (replace) graph.remove(loader);
    } finally {
        graph.afterChange?.();
    }
    app.canvas.centerOnNode(node);
}

// Restore the separate loaders left on the canvas by the former three-output
// shortcut. The original standalone template instead needs new stock loaders.
async function upgrade(graph) {
    const old = graph?.nodes?.filter(n => n.type === type && n.outputs?.length === 3) ?? [];
    if (!old.length) return;
    const defaults = await api.fetchApi("/toasty-studio/create-defaults").then(r => r.json()).catch(() => ({}));
    for (const node of old) {
        const [base, name, encoder] = node.widgets_values;
        const root = base.split("/")[0];
        const folder = folderFor(root, name) ?? base;
        const family = defaults.models?.[name.replaceAll("\\", "/")]?.family;
        const preset = defaults.families?.[family];
        const bundled = root === "checkpoints" && (!preset || preset.type === "checkpoint");
        const manual = encoder && encoder !== "Recipe default";
        const add = (type, offset, values, ports) => {
            const id = Math.max(graph.last_node_id ?? 0, ...graph.nodes.map(n => n.id)) + 1;
            graph.last_node_id = id;
            const n = {id, type, pos:[node.pos[0], node.pos[1]+offset], size:[435, 145],
                order:node.order, flags:{}, mode:0, inputs:[], widgets_values:values,
                properties:{"Node name for S&R":type},
                outputs:ports.map((type, i) => ({name:type, type, slot_index:i, links:[]}))};
            graph.nodes.push(n);
            return n;
        };
        const unused = (...types) => {
            const matches = graph.nodes.filter(n => types.includes(n.type) && n.mode === 0 &&
                !n.outputs.some(o => o.links?.length) && !n.inputs?.some(i => i.link != null));
            return matches.length === 1 ? matches[0] : null;
        };
        let bundledNode;
        for (const slot of [1, 2]) {
            const links = graph.links.filter(l => l[1] === node.id && l[2] === slot);
            if (!links.length) continue;
            let from, port = 0;
            if (bundled) {
                bundledNode ??= unused("CheckpointLoaderSimple") ?? add("CheckpointLoaderSimple", 190, [name], ["MODEL","CLIP","VAE"]);
                from = bundledNode;
                port = slot;
            } else if (slot === 1) {
                from = unused("CLIPLoader", "DualCLIPLoader");
                if (!from && preset?.type === "flux")
                    from = add("DualCLIPLoader", 190, [preset.clip, manual ? encoder : preset.t5, "flux", "default"], ["CLIP"]);
                from ??= add("CLIPLoader", 190, [manual ? encoder : preset?.clip, preset?.type, "default"], ["CLIP"]);
            } else {
                from = unused("VAELoader") ?? add("VAELoader", 395, [preset?.vae], ["VAE"]);
            }
            for (const link of links) {
                link[1] = from.id;
                link[2] = port;
                (from.outputs[port].links ??= []).push(link[0]);
            }
        }
        node.outputs = node.outputs.slice(0, 1);
        node.inputs = node.inputs?.filter(i => !i.widget) ?? [];
        node.widgets_values = [folder, name, "Fixed"];
        delete node.widgets_values_named;
        node.size[1] = 125;
        if (node.title === "Create checkpoint sweep") node.title = "Checkpoint Sweep (Model Only)";
    }
}

app.registerExtension({
    name: "ToastyStudio.CheckpointSweep",
    setup: installInstantLimit,
    beforeRegisterNodeDef(_class, data) {
        if (data.name === type) {installed = true; folders = data.input.required.base_folder[1].studio_folders;}
    },
    beforeConfigureGraph(graph) { if (installed) return upgrade(graph); },
    nodeCreated(node) {
        if (!installed) return;
        if (kind(node) === type) attach(node);
        if (kind(node) !== "XStudioCanvasRender") return;
        const original = node.getExtraMenuOptions;
        node.getExtraMenuOptions = function (canvas, options, ...args) {
            const result = original?.call(this, canvas, options, ...args);
            if (findLoader(this)) options.unshift({content:"Use checkpoint sweep (model only)", callback:() => connectSweep(this)});
            return result;
        };
    },
    afterConfigureGraph() {
        for (const n of app.graph?._nodes ?? []) if (kind(n) === type) filterModels(n);
    },
    refreshComboInNodes(defs) {
        const current = defs?.[type]?.input?.required?.base_folder?.[1]?.studio_folders;
        if (current) folders = current;
        for (const n of app.graph?._nodes ?? []) if (kind(n) === type) filterModels(n);
    },
});
