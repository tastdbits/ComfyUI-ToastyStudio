# Node reference

[Installation and migration](../README.md#installation) · [Shared settings](../CONFIGURATION.md)

## CanvasRender

**Studio / Canvas sampler** · Workflow ID `XStudioCanvasRender`

Sample an image with your own model, CLIP and VAE. Adjust the sampler, scheduler, steps and guidance directly on the canvas, then compare the image and settings record across runs.

## CheckpointSweep

**Studio / Checkpoint Sweep (Model Only)** · Workflow ID `XStudioCheckpointSweep`

Compare checkpoints while keeping your text encoder and VAE fixed. Select a model folder, then keep the current model, advance through the list or pick another at random after each queued job.

Connect compatible CLIP and VAE loaders separately. Each queued job loads only the selected model. Incremental and Randomized apply the selected checkpoint’s sampling preset to the Canvas sampler in both Run and Run (Instant). Connected inputs take priority. Configure per-model overrides in `model-sampling.json`. Models without a matching preset keep your current controls.

## Direction

**Studio • Art direction** · Workflow ID `XStudioDirection`

Decide which visual details stay fixed and which can vary between generations. Connect the directions to Idea to explore variations in framing or style while keeping the rest of the image consistent.

## Finish

**Studio • Trigger words** · Workflow ID `XStudioFinish`

Add LoRA trigger words to an existing prompt with a single switch. Turn the switch off to compare the original wording using the same workflow.

## KreaLibrary

**Krea 2 Style Library (ToastyStudio)** · Workflow ID `XStudioKreaLibrary`

Preview Krea 2 looks, pick a random style from the current category or the entire library, or randomize on each run. Bypass sends no style text.

Randomize Category picks one style from your current category. Randomize All draws from the whole catalog without changing your category. Both buttons pin the result and turn off per-run randomization. To vary the style on each run, select a style and turn on randomize. Bypass leaves both outputs blank even when randomize is on.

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

Turn a short idea into positive and negative prompts for your chosen model family. Use a seed to repeat a composition, lock details with Art direction, and review the notes to see what changed.

## Recipe

**Studio • Model and sampling** · Workflow ID `XStudioRecipe`

Choose a model family and a goal such as speed or quality to build a rendering recipe. Add a LoRA or a stack, then inspect the resolved model and sampling settings before you render.

## Render

**Studio • Render** · Workflow ID `XStudioRender`

Generate an image from a Studio recipe, prompts, dimensions and a seed. Connect a reference image for supported edits or reuse loaded weights across runs. Send the image and settings record to Save with recipe to keep them together.

## Resolution

**Studio / Resolution** · Workflow ID `XStudioResolution`

Choose exact dimensions, set an aspect ratio and megapixel target, or match a reference image’s proportions. The node checks the size against your model family and reports the final pixel dimensions and megapixel count.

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
