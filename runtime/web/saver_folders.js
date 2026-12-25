import { app } from "../../scripts/app.js";

// Reuse each saver's own editable field so there is only one path to serialize.
const fields = new Map([
    ["XStudioSave", "output_path"],
    ["XStudioOutputPath", "output_path"],
]);
const valid = value => value === "General" || value === "Alternate";
const attached = new WeakSet();
const widget = (node, name) => node.widgets?.find(w => w.name === name);

const kind = node => node?.comfyClass || node?.type;
function source(node, port) {
    const slot = kind(node) === "Reroute" ? 0 : node.inputs?.findIndex(i => i.name === port);
    return slot >= 0 ? node.getInputNode(slot) : null;
}

function showSavedPreview(save, output) {
    if (save.graph !== app.graph || !output?.images?.length) return;
    const seen = new Set();
    let render = source(save, "image");
    while (kind(render) === "Reroute" && !seen.has(render)) {
        seen.add(render);
        render = source(render, "image");
    }
    if (kind(render) !== "XStudioCanvasRender") return;
    // Only the sweep previously produced a second image. Follow its MODEL
    // branch through LoRA stacks, keeping other Studio workflows unchanged.
    let model = source(render, "model");
    while (model && !seen.has(model)) {
        if (kind(model) === "XStudioCheckpointSweep") {
            // The live sampler frame takes priority over node outputs. Replace
            // that frame with Save's URLs, without adding another job result.
            const store = app.extensionManager?._p?._s?.get?.("nodeOutput");
            const urls = store?.getNodeImageUrls?.(save);
            if (urls?.length && store.setNodePreviewsByNodeId) {
                store.setNodePreviewsByNodeId(render.id, urls);
            } else {
                // Older canvases use the legacy browser display cache.
                app.nodeOutputs[render.id] = {images: output.images};
            }
            render.setDirtyCanvas?.(true, true);
            return;
        }
        seen.add(model);
        model = source(model, "model");
    }
}

function synchronize(node, field, typed = false) {
    const pick = widget(node, "output_folder"), text = widget(node, field);
    if (!pick || !text || node.inputs?.some(i => i.name === field && i.link != null)) return;
    const original = String(text.value ?? "");
    // Only replace the first directory below output. Leave external paths,
    // filename substitutions, spaces and the user's slash style intact.
    const root = original.match(/^(?:[a-z]:)?[\\/]ComfyUI[\\/]output(?:[\\/]|$)/i)?.[0] ?? "";
    if (!root && /^(?:[a-z]:|[\\/])/i.test(original)) return;
    const slash = original.match(/[\\/]/)?.[0] ?? "/";
    let suffix = original.slice(root.length).replace(/^(?:\.[\\/])+/, "");
    const branch = suffix.match(/^(General|Alternate)([\\/]|$)/i);
    const prefix = field === "filename_prefix";
    // A single filename such as "General" is a valid Save Image basename.
    if (branch && (!prefix || branch[2])) {
        if (typed) pick.value = branch[1].toLowerCase() === "alternate" ? "Alternate" : "General";
        suffix = suffix.slice(branch[0].length);
    }
    if (!valid(pick.value)) pick.value = "General";
    if (prefix && (!suffix || /[\\/]$/.test(suffix))) suffix += "ComfyUI";
    if (field === "output_path" && !original.trim()) suffix = "{model}" + slash + "{date}";
    const next = root + (root && !/[\\/]$/.test(root) ? slash : "") +
        pick.value + (suffix ? slash + suffix : "");
    if (next !== original) text.value = next;
    node.setDirtyCanvas?.(true, true);
}

function attach(node) {
    const field = fields.get(node.comfyClass || node.type);
    if (!field || attached.has(node)) return;
    const pick = widget(node, "output_folder"), text = widget(node, field);
    if (!pick || !text) return;
    attached.add(node);
    let updating = false;
    function changed(key) {
        if (updating || app.configuringGraph || (key !== field && key !== "output_folder")) return;
        updating = true;
        try { synchronize(node, field, key === field); }
        finally { updating = false; }
    }
    for (const w of [pick, text]) {
        const callback = w.callback;
        w.callback = function (...args) {
            const result = callback?.apply(this, args);
            changed(w.name);
            return result;
        };
    }
    const previous = node.onWidgetChanged;
    node.onWidgetChanged = function (key, ...args) {
        const result = previous?.call(this, key, ...args);
        changed(key);
        return result;
    };
    if (!app.configuringGraph) synchronize(node, field);
}

app.registerExtension({
    name: "ToastyStudio.SaverFolders",
    nodeCreated: attach,
    beforeRegisterNodeDef(type, data) {
        if (data.name === "XStudioSave") {
            const executed = type.prototype.onExecuted;
            type.prototype.onExecuted = function (output, ...args) {
                const result = executed?.call(this, output, ...args);
                showSavedPreview(this, output);
                return result;
            };
        }
        if(data.input?.optional?.output_folder?.[1]?.toasty_picker){
            fields.set(data.name,data.name==="SaveImage"?"filename_prefix":"path");
        }
        const field = fields.get(data.name);
        if (!field || !(data.input?.optional?.output_folder || data.input?.required?.output_folder)) return;
        const previous = type.prototype.onConfigure;
        type.prototype.onConfigure = function (saved, ...args) {
            const result = previous?.call(this, saved, ...args);
            const widgets = this.widgets ?? [];
            const index = widgets.findIndex(w => w.name === "output_folder");
            if (index === -1) return result;
            const stored = saved?.widgets_values_named?.output_folder ??
                saved?.widgets_values?.output_folder ?? saved?.widgets_values?.[index];
            // Old graphs (including blank second widgets) can already have a
            // branch in their path. Previously saved dropdowns take precedence.
            widgets[index].value = valid(stored) ? stored : "General";
            synchronize(this, field, !valid(stored));
            return result;
        };
    },
});
