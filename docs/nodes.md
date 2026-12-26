# Node reference

[Installation and migration](../README.md#installation) · [Shared settings](../CONFIGURATION.md)

## CanvasRender

**Studio / Canvas sampler** · Workflow ID `XStudioCanvasRender`

Sample an image with your own model, CLIP and VAE. Adjust the sampler, scheduler, steps and guidance directly on the canvas, then compare the image and settings record across runs.

Connect Idea’s `basemodel` to the sampler and pass its image and `metadata` to Save with recipe. API prompts still use `family` and `record` as input names. The output positions are unchanged.

## CheckpointSweep

**Studio / Checkpoint Sweep (Model Only)** · Workflow ID `XStudioCheckpointSweep`

Compare checkpoints while keeping your text encoder and VAE fixed. Select a model folder, then keep the current model, advance through the list or pick another at random after each queued job.

Connect compatible CLIP and VAE loaders separately. Each queued job loads only the selected model. Incremental and Randomized apply the selected checkpoint’s sampling preset to the Canvas sampler in both Run and Run (Instant). Connected inputs take priority. Configure per-model overrides in `model-sampling.json`. Models without a matching preset keep your current controls.

For GGUF diffusion models, install [ComfyUI-GGUF](https://github.com/city96/ComfyUI-GGUF). The suite uses the loader’s declared model output and checks for a single model when the result is wrapped.

## Direction

**Studio • Art direction** · Workflow ID `XStudioDirection`

Select the details to add to Idea. Set an individual field to `Vary` to choose just that field using the Idea seed. Leave the remaining fields and `auto_details` on `Bypass` to keep unspecified details out of the prompt. A connected style library can still supply a style.

Set `auto_details` to `Generate` to let Studio fill in missing details. Only this option uses Idea’s `variation`, `length` and `engine` settings for automatic prompt writing. Local Ollama requires Detailed or Extended length.

## Finish

**Studio • Trigger words** · Workflow ID `XStudioFinish`

Add LoRA trigger words to an existing prompt with a single switch. Turn the switch off to compare the original wording using the same workflow.

## KreaLibrary

**Krea 2 Style Library (ToastyStudio)** · Workflow ID `XStudioKreaLibrary`

Choose a style, then enable **Randomize Category** to draw from the current filter on every run or **Randomize All** to draw from the whole library. The category filter stays in place. Turn both switches off to keep the displayed selection. **Bypass** leaves both outputs blank even when randomization is enabled.

API workflows can keep using `randomize` for the category switch. If connected inputs set both switches to true, `randomize_all` takes priority.

The gallery needs a separate Krea 2 catalog. Place its data and images under `libraries/t2i-krea-2-style-library` in your ComfyUI directory. The node reads `data/styles.json` from that folder.

## Lookbook

**Studio • Orion4D prompt palette** · Workflow ID `XStudioLookbook`

Preview the trigger words, filenames and strengths of enabled LoRAs in an Orion4D stack without loading their weights. Feed the trigger words into your prompt to test the wording before committing GPU memory.

Install the Orion4D Model Only LoRA Stack extension and supply its stack JSON. The referenced LoRAs must be present locally.

## ModelRecipe

**Studio • Model and sampling v2** · Workflow ID `XStudioModelRecipe`

Choose a diffusion model and text encoder, or let Studio select them for your model family and rendering goal. Review the resolved settings and pass the recipe to Render while managing LoRAs separately.

## OutputPath

**Studio • Output path** · Workflow ID `XStudioOutputPath`

Build a save location from the model family, date and a folder template. Use the filename prefix with Save Image or the directory path with Image Saver to keep outputs organized across runs.

## Prompt

**Studio • Idea** · Workflow ID `XStudioPrompt`

Idea preserves your wording, punctuation and line breaks by default. Type a [wildcard](../CONFIGURATION.md#optional-integrations) such as `__color__` or select it from the picker.

| Wildcard mode | What happens when you queue |
| --- | --- |
| `populate` | Idea expands the template using its seed and shows the result in `populated_text`. A nonempty `tags_input` overrides the typed template. |
| `fixed` | Idea reuses the editable `populated_text` without expanding it again. |
| `reproduce` | Idea uses the edited text once. The canvas then switches back to `populate`. API callers choose the mode for each submission. |

For just your text and wildcards, leave `keep` empty and bypass Art direction, library styles and any downstream trigger words. The `Final prompt` mode also skips wildcard expansion. New nodes list `Subtle` first and use it by default. Previously saved variations are preserved.

## Recipe

**Studio • Model and sampling** · Workflow ID `XStudioRecipe`

Choose a model family and a goal such as speed or quality to build a rendering recipe. Add a LoRA or a stack, then inspect the resolved model and sampling settings before you render.

## Render

**Studio • Render** · Workflow ID `XStudioRender`

Generate an image from a Studio recipe, prompts, dimensions and a seed. Connect a reference image for supported edits or reuse loaded weights across runs. Send the image and settings record to Save with recipe to keep them together.

## Resolution

**Studio / Resolution** · Workflow ID `XStudioResolution`

Choose **Aspect + MP** for a target pixel count or **Width + height** for exact dimensions. With a reference image, **Source aspect** preserves its proportions at the target megapixels and **Source size** starts with its actual dimensions. The inline readout shows the resulting width, height and megapixels. Connected values may require a run to measure.

Use `multiple_of` to select a pixel grid. Automatic sizes and **Source size** round to the nearest grid point. **Width + height** checks your exact values. With no `basemodel` connected, **Auto** uses an 8-pixel grid for aspect modes and keeps exact sizes unchanged. Connect Idea’s `basemodel` to enforce Studio’s model-specific grid, 64–4096 pixels per side and a total below 4.5 MP.

## Save

**Studio • Save with recipe** · Workflow ID `XStudioSave`

Save a rendered image with its generation settings embedded in the PNG. Keep the seed and dimensions in the filename for easy comparison, or turn off metadata to save a copy without the prompt or recipe.

Connect both outputs from the same Render or Canvas sampler. For a copy to share, turn off `embed_metadata`. Save then uses the filename prefix `Image` and omits the prompt, workflow, LoRA details and recipe from this PNG. The folder template can still include the model and date. This setting does not clear job history, affect other savers, or remove visible text from the image.

## Size

**Studio • Size** · Workflow ID `XStudioSize`

Convert an aspect ratio and megapixel target into a width and height for your model family. Switch between portrait and landscape while keeping the total pixel count close to your target.

## TagsToNaturalLanguage

**Studio • Tags to Natural Language** · Workflow ID `XStudioTagsToNaturalLanguage`

Convert Illustrious, Pony or NoobAI tags into an English description. Connect the result to the Idea node to reuse a tagged prompt with a model that responds better to prose.

Connect `natural_language` to Idea’s `tags_input` input. Leave the tags blank to use the idea you typed.

## Weights

**Studio • Load model and encoder** · Workflow ID `XStudioWeights`

Load the model, text encoder and VAE specified by a Studio recipe. Pass the bundle to Render for reuse, or route the model and CLIP outputs through a LoRA stack before sampling.
