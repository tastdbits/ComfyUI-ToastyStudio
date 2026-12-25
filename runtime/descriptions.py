"""Short introductions shared by ComfyUI node help and the package READMEs."""

DESCRIPTIONS = {
    "XStudioPrompt": "Turn a short idea into positive and negative prompts for your chosen model family. Use a seed to repeat a composition, lock details with Art direction, and review the notes to see what changed.",
    "XStudioSize": "Convert an aspect ratio and megapixel target into a width and height for your model family. Switch between portrait and landscape while keeping the total pixel count close to your target.",
    "XStudioRecipe": "Choose a model family and a goal such as speed or quality to build a rendering recipe. Add a LoRA or a stack, then inspect the resolved model and sampling settings before you render.",
    "XStudioRender": "Generate an image from a Studio recipe, prompts, dimensions and a seed. Connect a reference image for supported edits or reuse loaded weights across runs. Send the image and settings record to Save with recipe to keep them together.",
    "XStudioSave": "Save a rendered image with its generation settings embedded in the PNG. Keep the seed and dimensions in the filename for easy comparison, or turn off metadata to save a copy without the prompt or recipe.",
    "XStudioWeights": "Load the model, text encoder and VAE specified by a Studio recipe. Pass the bundle to Render for reuse, or route the model and CLIP outputs through a LoRA stack before sampling.",
    "XStudioTagsToNaturalLanguage": "Convert Illustrious, Pony or NoobAI tags into an English description. Connect the result to the Idea node to reuse a tagged prompt with a model that responds better to prose.",
    "XStudioOutputPath": "Build a save location from the model family, date and a folder template. Use the filename prefix with Save Image or the directory path with Image Saver to keep outputs organized across runs.",
    "XStudioDirection": "Decide which visual details stay fixed and which can vary between generations. Connect the directions to Idea to explore variations in framing or style while keeping the rest of the image consistent.",
    "XStudioModelRecipe": "Choose a diffusion model and text encoder, or let Studio select them for your model family and rendering goal. Review the resolved settings and pass the recipe to Render while managing LoRAs separately.",
    "XStudioLookbook": "Preview the trigger words, filenames and strengths of enabled LoRAs in an Orion4D stack without loading their weights. Feed the trigger words into your prompt to test the wording before committing GPU memory.",
    "XStudioFinish": "Add LoRA trigger words to an existing prompt with a single switch. Turn the switch off to compare the original wording using the same workflow.",
    "XStudioCanvasRender": "Sample an image with your own model, CLIP and VAE. Adjust the sampler, scheduler, steps and guidance directly on the canvas, then compare the image and settings record across runs.",
    "XStudioResolution": "Choose exact dimensions, set an aspect ratio and megapixel target, or match a reference image’s proportions. The node checks the size against your model family and reports the final pixel dimensions and megapixel count.",
    "XStudioKreaLibrary": "Preview Krea 2 looks, pick a random style from the current category or the entire library, or randomize on each run. Bypass sends no style text.",
    "XStudioCheckpointSweep": "Compare checkpoints while keeping your text encoder and VAE fixed. Select a model folder, then keep the current model, advance through the list or pick another at random after each queued job.",
}
