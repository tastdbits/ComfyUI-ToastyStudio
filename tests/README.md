# Offline checks

Run these commands from the repository root with Python 3.11+ from your ComfyUI environment (including Pillow) and Node.js 24. They use temporary settings, sample inputs and simulated ComfyUI services. The last command passes menu definitions to the frontend checks.

```sh
python -B tests/check_nodes.py
python -B tests/check_idea_text.py
python -B tests/check_settings.py
python -B tests/check_krea.py
python -B tests/check_subjects.py
python -B tests/check_canvas_changes.py | node --experimental-vm-modules tests/check_canvas.mjs
```

The settings check deliberately supplies invalid JSON to verify fallback behavior. A warning is expected.

The node checks simulate Krea 2 Create and Edit with and without negative guidance, verify the preview and full-size reference paths, and reject incompatible VAEs. They also check exact sizing and cropping. The subject checks cover automatic detection, manual overrides, Android prompts, style filtering and replay. These tests require no model downloads or GPU.
