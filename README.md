# ToastyStudio for ComfyUI

ToastyStudio is one package with 16 [ComfyUI](https://github.com/Comfy-Org/ComfyUI) nodes. Start with a prompt, compare models under the same conditions, or save a render with the settings that produced it.

[Node directory](#node-directory) · [Installation](#installation) · [Settings](CONFIGURATION.md) · [Release board](https://github.com/users/tastdbits/projects/1/views/2) · [Report a suite issue](https://github.com/tastdbits/ComfyUI-ToastyStudio/issues)

## Where to start

- **Already have a model loader?** Connect its model, CLIP and VAE outputs to **Canvas sampler**. Connect **Idea** to the `basemodel`, positive and negative inputs. Supply dimensions and a seed. Send the image and metadata outputs to **Save with recipe**.
- **Editing an image with Krea 2?** Connect one image to the sampler’s `reference` input and describe the change in Idea. [Set up a Krea 2 edit](docs/nodes.md#krea-2-image-editing).
- **Want to compare checkpoints?** Connect **Checkpoint Sweep (Model Only)** to **Canvas sampler**. Incremental and Randomized apply the selected model’s sampler, scheduler, steps and CFG before each run. Connected inputs take priority. The render panel shows the submitted settings while the dropdowns can advance to the next job.
- **Building a recipe?** Start with **Model and sampling**. Connect its recipe to **Render**, add prompts and dimensions, then connect the image and metadata to **Save with recipe**. Use **Load model and encoder** to reuse weights across renders.

## Installation

Close ComfyUI. From its `custom_nodes` directory, run

```sh
git clone https://github.com/tastdbits/ComfyUI-ToastyStudio.git
```

Restart ComfyUI, refresh the editor and search for **ToastyStudio**. All 16 nodes load together. The suite uses ComfyUI’s existing Python environment. See the [node reference](docs/nodes.md) for optional catalogs and extensions.

### Updating an existing suite

Close ComfyUI and run `git pull --ff-only` inside `ComfyUI-ToastyStudio`. Restart ComfyUI and refresh the editor. Keep your [settings](CONFIGURATION.md) outside the checkout.

**Upgrading to 1.2.** [Art direction](docs/nodes.md#direction) defaults to **Subject → Auto**, including for older favorites. This can change which directions and Krea 2 styles a saved seed selects. Choose **Unrestricted** to use the full set of choices. For [exact pixel dimensions](docs/nodes.md#resolution), use **Width + height** with `multiple_of` set to **Auto** or **1**.

**Prompt behavior changed in 1.1.** Idea keeps your wording and expands wildcards by default. If an existing workflow relied on automatic scene or lighting details, connect **Art direction** to **Idea** and set `auto_details` to **Generate**. Saved variation choices still apply when generation is enabled.

The [Krea library](docs/nodes.md#krealibrary) now has two per-run randomization switches. Turn both off to keep the displayed style. Existing workflows retain the category switch and filter.

### Migrating from individual packages

1. Close ComfyUI. Back up workflows and any local changes you made inside the old packages.
2. Move the individual `ComfyUI-ToastyStudio-*` folders outside `custom_nodes`. Keep your settings, models and Krea 2 catalog in place.
3. Install the suite using the clone command above. If you already have the suite in `custom_nodes`, update that checkout.
4. Restart ComfyUI and refresh your browser. Open an existing workflow to check the connections. All 16 workflow IDs and display names are unchanged. Running the old and new packages together can register the same nodes twice.

## Node directory

### Plan a prompt

| Search in ComfyUI | Use it to | Guide |
| --- | --- | --- |
| Studio • Idea | Expand seeded wildcards and reuse or edit the result. | [Prompt](docs/nodes.md#prompt) |
| Studio • Art direction | Lock specific details, vary individual fields or generate missing details. | [Direction](docs/nodes.md#direction) |
| Krea 2 Style Library (ToastyStudio) | Pick a look from a local catalog with Randomize Category or Randomize All. Bypass sends no style text. | [KreaLibrary](docs/nodes.md#krealibrary) |
| Studio • Tags to Natural Language | Convert tags to English and connect `natural_language` to Idea’s `tags_input`. | [TagsToNaturalLanguage](docs/nodes.md#tagstonaturallanguage) |
| Studio • Orion4D prompt palette | Preview the trigger words and strengths of LoRAs in an Orion4D stack. | [Lookbook](docs/nodes.md#lookbook) |
| Studio • Trigger words | Toggle LoRA trigger words on and off for a comparison. | [Finish](docs/nodes.md#finish) |

### Choose dimensions and models

| Search in ComfyUI | Use it to | Guide |
| --- | --- | --- |
| Studio • Size | Convert an aspect ratio and megapixel target to a compatible width and height. | [Size](docs/nodes.md#size) |
| Studio / Resolution | Set dimensions, match a source image or choose a pixel grid. Read the result on the node. | [Resolution](docs/nodes.md#resolution) |
| Studio • Model and sampling | Build a recipe from a model family, rendering goal and optional LoRAs. | [Recipe](docs/nodes.md#recipe) |
| Studio • Model and sampling v2 | Select model and encoder files directly or let the recipe resolve them. | [ModelRecipe](docs/nodes.md#modelrecipe) |
| Studio • Load model and encoder | Load the model, text encoder and VAE from a recipe for reuse. | [Weights](docs/nodes.md#weights) |

### Render, compare and save

| Search in ComfyUI | Use it to | Guide |
| --- | --- | --- |
| Studio / Canvas sampler | Connect your own loaders and adjust sampling settings on the canvas. | [CanvasRender](docs/nodes.md#canvasrender) |
| Studio • Render | Generate an image from a recipe and return a record of the settings. | [Render](docs/nodes.md#render) |
| Studio / Checkpoint Sweep (Model Only) | Compare models across queued runs with the same text encoder and VAE. | [CheckpointSweep](docs/nodes.md#checkpointsweep) |
| Studio • Output path | Organize outputs by model family, date or a custom folder template. | [OutputPath](docs/nodes.md#outputpath) |
| Studio • Save with recipe | Save a PNG with a settings record or switch off embedded metadata. | [Save](docs/nodes.md#save) |

## Testing and support

The [offline checks](tests/README.md) cover node registration, settings, wildcard expansion, workflow compatibility, simulated rendering and canvas controls.

For any of the 16 nodes, [open a suite issue](https://github.com/tastdbits/ComfyUI-ToastyStudio/issues) with the affected nodes, versions and steps to reproduce. Review logs, workflows and PNG metadata for private prompts, paths and identifying details before sharing them.

## License

ToastyStudio is distributed under the [GNU General Public License version 3 only](LICENSE) (`GPL-3.0-only`). External models, catalogs and extensions retain their own licenses.

## Credits

- The [ComfyUI](https://github.com/Comfy-Org/ComfyUI) and [ComfyUI frontend](https://github.com/Comfy-Org/ComfyUI_frontend) contributors provide the node API and canvas extension system.
- The optional Sage 2 mode uses the attention patch from [kijai’s ComfyUI-KJNodes](https://github.com/kijai/ComfyUI-KJNodes) with [SageAttention](https://github.com/thu-ml/SageAttention).
- [city96’s ComfyUI-GGUF](https://github.com/city96/ComfyUI-GGUF) supplies the optional loader for GGUF models.
- [ComfyUI Impact Pack](https://github.com/ltdrdata/ComfyUI-Impact-Pack) can supply additional wildcard lists for Idea.
- [Orion4D Model Only LoRA Stack](https://github.com/orion4d/Orion4D_ModelOnlyLoRA) provides the stack format, parser and trigger lookup used for LoRA previews, prompts, saved records and replay.
- The [Krea 2 Style Library](https://github.com/matplinta/t2i-krea-2-style-library) provides the separately installed style descriptions, categories and preview images. ToastyStudio supplies the ComfyUI adapter.
- The directory output works with the Image Saver and Image Saver Simple nodes from [alexopus’s ComfyUI-Image-Saver](https://github.com/alexopus/ComfyUI-Image-Saver).
- The optional local language model runs through [Ollama](https://github.com/ollama/ollama).
- The idea library’s automatic titles draw inspiration from [RAKE by Rose and colleagues](https://doi.org/10.1002/9780470689646.ch1) and [YAKE!](https://github.com/INESCTEC/yake).
- The optional style preview integration uses the catalog and thumbnail format from [Neon-Sparks’ Style Explorer](https://github.com/Neon-Sparks/ComfyUI-NeonsStyleExplorer).
