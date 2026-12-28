"""Short introductions shared by ComfyUI node help and the package READMEs."""

DESCRIPTIONS = {
    "XStudioPrompt": "Use your text as written and expand wildcards from the Idea seed. Hold the expanded text with fixed or reproduce it once. Art Direction controls styling and added details. LoRA triggers come afterward.",
    "XStudioSize": "Convert an aspect ratio and megapixel target into a width and height for your model family. Switch between portrait and landscape while keeping the total pixel count close to your target.",
    "XStudioRecipe": "Choose a model family and a goal such as speed or quality to build a rendering recipe. Add a LoRA or a stack, then inspect the resolved model and sampling settings before you render.",
    "XStudioRender": "Generate an image from a Studio recipe, prompts, dimensions and a seed. Connect a reference image for supported edits or reuse loaded weights across runs. Send the image and settings record to Save with recipe to keep them together.",
    "XStudioSave": "Save a rendered image with its generation settings embedded in the PNG. Keep the seed and dimensions in the filename for easy comparison, or turn off metadata to save a copy without the prompt or recipe.",
    "XStudioWeights": "Load the model, text encoder and VAE specified by a Studio recipe. Pass the bundle to Render for reuse, or route the model and CLIP outputs through a LoRA stack before sampling.",
    "XStudioTagsToNaturalLanguage": "Convert Illustrious, Pony or NoobAI tags into an English description. Connect the result to the Idea node to reuse a tagged prompt with a model that responds better to prose.",
    "XStudioOutputPath": "Build a save location from the model family, date and a folder template. Use the filename prefix with Save Image or the directory path with Image Saver to keep outputs organized across runs.",
    "XStudioDirection": "Subject filters framing, art direction and Krea 2 styles. Auto reads Idea and Keep. Unrestricted disables filtering. Vary changes only the selected field. Leave auto_details on Bypass to prevent automatic additions.",
    "XStudioModelRecipe": "Choose a diffusion model and text encoder, or let Studio select them for your model family and rendering goal. Review the resolved settings and pass the recipe to Render while managing LoRAs separately.",
    "XStudioLookbook": "Preview the trigger words, filenames and strengths of enabled LoRAs in an Orion4D stack without loading their weights. Feed the trigger words into your prompt to test the wording before committing GPU memory.",
    "XStudioFinish": "Add LoRA trigger words to an existing prompt with a single switch. Turn the switch off to compare the original wording using the same workflow.",
    "XStudioCanvasRender": "Sample an image with your own model, CLIP and VAE. Adjust the sampler, scheduler, steps and guidance directly on the canvas, then compare the image and settings record across runs.",
    "XStudioResolution": "Connect width and height to any compatible integer inputs. Use a ratio, exact dimensions, or a reference image. The optional basemodel connection applies Studio sizing rules. The readout shows the resulting size.",
    "XStudioKreaLibrary": "The connected Art direction subject filters fixed styles, Randomize Category and Randomize All. Bypass sends no style text.",
    "XStudioCheckpointSweep": "Compare checkpoints while keeping your text encoder and VAE fixed. Select a model folder, then keep the current model, advance through the list or pick another at random after each queued job.",
}
