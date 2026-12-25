"""Register the complete ToastyStudio suite with ComfyUI."""
from . import runtime

NODE_CLASS_MAPPINGS = runtime.NODE_CLASS_MAPPINGS
NODE_DISPLAY_NAME_MAPPINGS = runtime.NODE_DISPLAY_NAME_MAPPINGS
WEB_DIRECTORY = "./runtime/web"

for key in NODE_CLASS_MAPPINGS:
    runtime.activate(key)

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
