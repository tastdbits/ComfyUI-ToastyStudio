"""A single model per ComfyUI job. The canvas advances the selection after queueing."""
from pathlib import PureWindowsPath
import re

MODES = ['Fixed', 'Incremental', 'Randomized']


def model_names(root):
    import folder_paths
    import sys
    names = set(folder_paths.get_filename_list(root))
    gguf = getattr(sys.modules.get("nodes"), "NODE_CLASS_MAPPINGS", {}).get("UnetLoaderGGUF")
    if root == "diffusion_models" and gguf:
        spec = gguf.INPUT_TYPES().get("required", {}).get("unet_name")
        if spec and isinstance(spec[0], (tuple, list)):
            names.update(n for n in spec[0] if isinstance(n,str) and n.lower().endswith(".gguf"))
    return sorted(names, key=str.casefold)


def load_diffusion(name):
    import nodes
    if name.lower().endswith(".gguf"):
        loader = nodes.NODE_CLASS_MAPPINGS.get("UnetLoaderGGUF")
        if not loader:
            raise ValueError("Install ComfyUI-GGUF to load this diffusion model.")
        output = getattr(loader(), loader.FUNCTION)(unet_name=name)
        # Use the registered output position before inspecting auxiliary data.
        types = getattr(loader, "RETURN_TYPES", ()) or ()
        slots = [i for i, t in enumerate(types) if t == "MODEL"]
        seen = set()
        found = {}
        trace = []

        def visit(value, depth=0, declared=False):
            if depth > 10 or id(value) in seen:
                return
            seen.add(id(value))
            if len(trace) < 20:
                trace.append(f"{depth}:{type(value).__name__}")
            if isinstance(value, dict):
                if "result" in value:
                    visit(value["result"], depth+1, declared)
                else:
                    for key, item in value.items():
                        if key not in ("ui", "expand"):
                            visit(item, depth+1)
            elif isinstance(value, (tuple, list)):
                if declared and len(slots) == 1 and len(value) == len(types):
                    visit(value[slots[0]], depth+1)
                else:
                    for item in value:
                        visit(item, depth+1)
            elif hasattr(value, "model") or callable(getattr(value, "clone", None)) and callable(getattr(value, "get_model_object", None)):
                found[id(value)] = value
            elif hasattr(value, "result"):
                visit(value.result, depth+1, declared)
            elif hasattr(value, "args") and type(value).__name__ == "NodeOutput":
                visit(value.args, depth+1, declared)

        visit(output, declared=True)
        if len(found) != 1:
            raise ValueError(f"UnetLoaderGGUF ({loader.__module__}.{loader.__name__}) "
                             f"declared {types}, found {len(found)} distinct models for {name}. "
                             f"Nested types (depth:type): {trace}")
        return (next(iter(found.values())),)
    return nodes.UNETLoader().load_unet(name, "default")


def catalog():
    """Use ComfyUI's registered roots, including extra model paths and nested files."""
    folders = {}
    for root in ('diffusion_models', 'checkpoints'):
        for name in model_names(root):
            top, sep, _ = name.replace('\\', '/').partition('/')
            label = (top if root == 'diffusion_models' else 'checkpoints/'+top) if sep else root+'/'
            if label in folders and folders[label]['root'] != root:
                label = root+'/'+top+'/'
            group = folders.setdefault(label, dict(root=root, names=[]))
            group['names'].append(name)
    return dict(sorted(folders.items(), key=lambda pair: pair[0].casefold()))


def selection(base_folder, checkpoint):
    group = catalog().get(base_folder)
    if not group or checkpoint not in group['names']:
        raise ValueError('Choose a model in the selected folder. Refresh the node definitions if the files changed.')
    names = group['names']
    return group['root'], dict(folder=base_folder, index=names.index(checkpoint)+1, total=len(names))


def filename_part(record):
    name = PureWindowsPath(record['model']).stem
    label = re.sub(r'[^\w.-]+', '-', name).strip('-.')[:64] or 'checkpoint'
    return f"{int(record['sweep']['index']):03d}_{label}"


class CheckpointSweep:
    CATEGORY = 'ToastyStudio'
    FUNCTION = 'run'
    RETURN_TYPES = ('MODEL',)
    RETURN_NAMES = ('model',)
    DESCRIPTION = ('Loads only the displayed model. Connect your own CLIP and VAE. '
                   'Use Run, a batch count, or Run (Instant) to queue images.')

    @classmethod
    def INPUT_TYPES(cls):
        folders = catalog()
        names = list(dict.fromkeys(name for group in folders.values() for name in group['names']))
        return {'required': dict(
            base_folder=(list(folders), dict(studio_folders=folders,
                tooltip='Top-level folder under diffusion_models or checkpoints, including its subfolders.')),
            checkpoint=(names, dict(tooltip='Model for the next job. Keep your other loaders compatible.')),
            mode=(MODES, dict(tooltip='After each queued job, keep this model, advance with wraparound, '
                                     'or choose a different random model in the folder.')))}

    @classmethod
    def VALIDATE_INPUTS(cls, base_folder, checkpoint):
        try:
            selection(base_folder, checkpoint)
        except ValueError as error:
            return str(error)
        return True

    def run(self, base_folder, checkpoint, mode):
        root, _ = selection(base_folder, checkpoint)
        if root == 'diffusion_models':
            return load_diffusion(checkpoint)
        import comfy.sd
        import folder_paths
        path = folder_paths.get_full_path_or_raise(root, checkpoint)
        model = comfy.sd.load_checkpoint_guess_config(path, output_clip=False, output_vae=False)[0]
        return (model,)
