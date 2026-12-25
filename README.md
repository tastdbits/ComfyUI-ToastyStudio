# ToastyStudio for ComfyUI

ToastyStudio is a collection of 16 individually installable [ComfyUI](https://github.com/Comfy-Org/ComfyUI) nodes. Start with a prompt, compare models under the same conditions, or save a render with the settings that produced it.

[Node directory](#node-directory) · [Installation](#installation) · [Settings](CONFIGURATION.md) · [Release board](https://github.com/users/tastdbits/projects/1/views/2) · [Report a suite issue](https://github.com/tastdbits/ComfyUI-ToastyStudio/issues)

## Where to start

- **Already have a model loader?** Connect its model, CLIP and VAE outputs to **Canvas sampler**. Supply positive and negative prompt text, dimensions and a seed. Send the image and record outputs to **Save with recipe**.
- **Want to compare checkpoints?** Connect **Checkpoint Sweep (Model Only)** to **Canvas sampler**. Incremental and Randomized apply the selected model’s sampler, scheduler, steps and CFG before each run. Connected inputs take priority. The render panel shows the submitted settings while the dropdowns can advance to the next job.
- **Building a recipe?** Start with **Model and sampling**. Connect its recipe to **Render**, add prompts and dimensions, then connect the image and record to **Save with recipe**. Use **Load model and encoder** to reuse weights across renders.

## Installation

This repository is the directory and setup guide. Each link below opens a separate installable package. Choose the nodes you need and check their READMEs for prerequisites.

1. Close ComfyUI and open a terminal in its `custom_nodes` directory. Disable older copies that register the same nodes.
2. Clone the packages you want. For example, to use your existing loaders and save a render with its settings, run

   ```sh
   git clone https://github.com/tastdbits/ComfyUI-ToastyStudio-CanvasRender.git
   git clone https://github.com/tastdbits/ComfyUI-ToastyStudio-Save.git
   ```

3. Restart ComfyUI, refresh the editor and search for **ToastyStudio** or a display name from the directory.

**Update installed packages together.** They share a runtime. If ComfyUI reports that ToastyStudio releases differ, update every installed ToastyStudio node to a matching revision and restart. Keep your own settings outside the package folders. The [configuration guide](CONFIGURATION.md) covers model paths, sampling defaults and optional integrations.

## Node directory

### Plan a prompt

| Search in ComfyUI | Use it to | Repository |
| --- | --- | --- |
| Studio • Idea | Turn a short idea into positive and negative prompts for your model family. | [Prompt](https://github.com/tastdbits/ComfyUI-ToastyStudio-Prompt) |
| Studio • Art direction | Choose Bypass, Vary or a fixed value from each alphabetized menu. Style position stays at the top. | [Direction](https://github.com/tastdbits/ComfyUI-ToastyStudio-Direction) |
| Krea 2 Style Library (ToastyStudio) | Pick a look from a local catalog with Randomize Category or Randomize All. Bypass sends no style text. | [KreaLibrary](https://github.com/tastdbits/ComfyUI-ToastyStudio-KreaLibrary) |
| Studio • Tags to Natural Language | Convert tags to English and connect `natural_language` to Idea’s `tags_input`. | [TagsToNaturalLanguage](https://github.com/tastdbits/ComfyUI-ToastyStudio-TagsToNaturalLanguage) |
| Studio • Orion4D prompt palette | Preview the trigger words and strengths of LoRAs in an Orion4D stack. | [Lookbook](https://github.com/tastdbits/ComfyUI-ToastyStudio-Lookbook) |
| Studio • Trigger words | Toggle LoRA trigger words on and off for a comparison. | [Finish](https://github.com/tastdbits/ComfyUI-ToastyStudio-Finish) |

### Choose dimensions and models

| Search in ComfyUI | Use it to | Repository |
| --- | --- | --- |
| Studio • Size | Convert an aspect ratio and megapixel target to a compatible width and height. | [Size](https://github.com/tastdbits/ComfyUI-ToastyStudio-Size) |
| Studio / Resolution | Set exact dimensions or match the proportions of a reference image. | [Resolution](https://github.com/tastdbits/ComfyUI-ToastyStudio-Resolution) |
| Studio • Model and sampling | Build a recipe from a model family, rendering goal and optional LoRAs. | [Recipe](https://github.com/tastdbits/ComfyUI-ToastyStudio-Recipe) |
| Studio • Model and sampling v2 | Select model and encoder files directly or let the recipe resolve them. | [ModelRecipe](https://github.com/tastdbits/ComfyUI-ToastyStudio-ModelRecipe) |
| Studio • Load model and encoder | Load the model, text encoder and VAE from a recipe for reuse. | [Weights](https://github.com/tastdbits/ComfyUI-ToastyStudio-Weights) |

### Render, compare and save

| Search in ComfyUI | Use it to | Repository |
| --- | --- | --- |
| Studio / Canvas sampler | Connect your own loaders and adjust sampling settings on the canvas. | [CanvasRender](https://github.com/tastdbits/ComfyUI-ToastyStudio-CanvasRender) |
| Studio • Render | Generate an image from a recipe and return a record of the settings. | [Render](https://github.com/tastdbits/ComfyUI-ToastyStudio-Render) |
| Studio / Checkpoint Sweep (Model Only) | Compare models across queued runs with the same text encoder and VAE. | [CheckpointSweep](https://github.com/tastdbits/ComfyUI-ToastyStudio-CheckpointSweep) |
| Studio • Output path | Organize outputs by model family, date or a custom folder template. | [OutputPath](https://github.com/tastdbits/ComfyUI-ToastyStudio-OutputPath) |
| Studio • Save with recipe | Save a PNG with a settings record or switch off embedded metadata. | [Save](https://github.com/tastdbits/ComfyUI-ToastyStudio-Save) |

## Testing and support

Installation is currently through GitHub. The original suite passed a CPU integration test with ComfyUI 0.50.0 and small test models.

All 16 nodes registered together in an isolated ComfyUI session. Two GPU renders with different checkpoints passed. Each produced a 512 × 512 PNG with the expected model, seed, sampler, scheduler, steps and CFG. Separate frontend tests simulated Run and Run (Instant) in both Incremental and Randomized modes.

Report a problem with one node in its linked repository. For problems involving multiple nodes, [open a suite issue](https://github.com/tastdbits/ComfyUI-ToastyStudio/issues) with the affected nodes, versions and steps to reproduce. Review logs, workflows and PNG metadata for private prompts, paths and identifying details before sharing them.

## License:

ToastyStudio is distributed under the [GNU General Public License version 3 only](LICENSE) (`GPL-3.0-only`). External models, catalogs and extensions retain their own licenses.

## Credits:

Thanks to the [ComfyUI](https://github.com/Comfy-Org/ComfyUI) and [ComfyUI frontend](https://github.com/Comfy-Org/ComfyUI_frontend) contributors. Each node README credits the upstream projects and optional integrations used by that package.
