"""Single-image Krea 2 editing using ComfyUI's native Krea2 model."""


def condition_reference(clip, vae, reference, positive, negative, cfg):
    import comfy.utils
    import node_helpers
    try:
        from comfy.text_encoders.krea2 import KREA2_TEMPLATE
    except ImportError as error:
        raise ValueError('Krea 2 edits require a ComfyUI build with native Krea 2 support.') from error
    from nodes import ConditioningZeroOut

    # Studio has already fitted the image to the output canvas. The diffusion
    # model needs that full grid, while Qwen3-VL only needs a smaller view.
    pixels = reference[..., :3]
    source = vae.encode(pixels)
    if source.ndim != 5 or source.shape[1:3] != (16, 1):
        raise ValueError('Krea 2 edits require a single-frame Wan VAE with 16 latent channels. '
                         'Use a compatible VAE such as qwen_image_vae.safetensors.')
    height, width = pixels.shape[1:3]
    scale = 768 / max(height, width)
    if scale < 1:
        pixels = comfy.utils.common_upscale(
            pixels.movedim(-1, 1), round(width * scale), round(height * scale),
            'area', 'disabled').movedim(1, -1)

    # Keep the Krea system turn, which its encoder strips after embedding.
    # With images alone Qwen3-VL otherwise switches to a user-only template.
    template = KREA2_TEMPLATE.replace('{}', '<|vision_start|><|image_pad|><|vision_end|>{}', 1)

    def grounded(text):
        tokens = clip.tokenize(template.format(text), images=[pixels], skip_template=True)
        return clip.encode_from_tokens_scheduled(tokens)

    pos = grounded(positive)
    neg = ConditioningZeroOut().zero_out(pos)[0] if cfg == 1 else grounded(negative)
    # Krea2 defaults to no reference method and would silently ignore a bare
    # reference_latents list. 'index' puts the aligned source on frame 1.
    values = {'reference_latents': [source], 'reference_latents_method': 'index'}
    return (node_helpers.conditioning_set_values(pos, values),
            node_helpers.conditioning_set_values(neg, values))
