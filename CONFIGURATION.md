# Local settings

ToastyStudio reads the model lists registered with ComfyUI, including extra model paths. Canvas nodes can use connected loaders directly. The recipe nodes use the settings below to resolve missing selections. No model files, measured rankings or personal settings are included.

## Setup

Create `~/.config/toastystudio/settings.json` in the home folder of the account running ComfyUI. Alternatively, set the environment variable `TOASTYSTUDIO_CONFIG` to the full path of a JSON file. Restart ComfyUI after editing it. All sibling nodes share this file.

Use only the fields you need. Replace the example names with entries from the corresponding ComfyUI loader menus. Use forward slashes for subfolders.

```json
{
  "families": {
    "Anima": {
      "folder": "Anima",
      "model": "Anima/your-model",
      "encoder": "your-text-encoder",
      "vae": "your-vae",
      "profiles": {
        "Speed": {"steps": 16},
        "Quality/photo": {"steps": 32, "cfg": 4}
      }
    }
  }
}
```

## Models and sampling

- Use the exact family label from the Idea node. A family folder defaults to that label. A single model in the folder can be selected automatically. If several models match, set `model` or choose one on the recipe node. Manual choices take priority. Check compatibility when selecting a model manually.
- For a bundled checkpoint, supply a checkpoint with its own CLIP and VAE. For separate weights, set `vae` and select an encoder in the node or set `encoder`. A single encoder in the family folder can be selected automatically. Flux 1 requires `encoder` for CLIP-L and `t5` for the second encoder. An optional `adapter` names an installed model-only LoRA.
- Override `steps`, `cfg`, `sampler` or `scheduler` on the family, then optionally under `profiles` by goal and by goal/medium. More specific entries take precedence. Goals without overrides use the family settings. No performance measurements or automatic quality rankings are assumed.
- Canvas sampling overrides can also be saved in `model-sampling.json` beside the settings file as a JSON array of objects containing `family`, `model` and the sampling fields to change.
- Auto keeps ComfyUI’s selected attention backend. SDPA requests PyTorch attention on the connected model. If an optional Sage mode is unavailable, Studio falls back to SDPA.

## Optional integrations

- Local Ollama runs only when selected. Set the top-level `ollama_model` to an installed model name and optionally set `ollama_port` (default 11434). Requests stay on loopback. Without a configured model, the prompt tools fall back to their local rules.
- Set `wildcards` or `krea_catalog` to a directory. Relative paths resolve beside the settings file. The defaults are `wildcards` and `libraries/t2i-krea-2-style-library` under ComfyUI.
- Edit the output path widget to customize folders. Use `{model}` and `{date}` for automatic substitution.

## Existing workflows

Installing a node leaves the built-in Save Image and other extensions' saver settings alone by default. To add folder selectors to supported savers and route unclassified relative saves under General, install Save or OutputPath and set the top-level JSON field `"extend_savers": true`. This affects other workflows on the same server. Remove that field and restart to disable the integration.

Install sibling packages from the same release. If their runtime versions differ, update all installed ToastyStudio packages together and restart ComfyUI.
