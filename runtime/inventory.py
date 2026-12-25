"""Use ComfyUI's registered search paths, including extra model directories."""
import sys
import time
from .settings import family_settings
from .sweep import model_names


def canonical(name):
    return name.replace(chr(92), "/").strip("/")


class Inventory:
    def __init__(self, presets):
        self.created = time.monotonic()
        self.names = {}
        paths = sys.modules.get("folder_paths")
        for kind in ("diffusion_models", "checkpoints", "text_encoders", "vae", "loras"):
            files = model_names(kind) if hasattr(paths, "get_filename_list") else []
            self.names[kind] = {canonical(file): file for file in files}
        self.kinds = {}
        self.families = {}
        for family, spec in presets.items():
            kind = "checkpoints" if spec[2] == "checkpoint" else "diffusion_models"
            self.kinds[family] = kind
            options = family_settings(family)
            prefix = canonical(options.get("folder", family)).casefold() + "/"
            def candidates(group, field):
                preferred = canonical(options.get(field, ""))
                return sorted((name for key, name in self.names[group].items()
                               if key == preferred or key.casefold().startswith(prefix)),
                              key=str.casefold)
            self.families[family] = (candidates(kind, "model"),
                                     candidates("text_encoders", "t5" if spec[2] == "flux" else "encoder"))

    def resolve(self, kind, name):
        return self.names[kind].get(canonical(name), name)

    def require(self, kind, name, family, field):
        if not name or canonical(name) not in self.names[kind]:
            raise ValueError(f"Choose an installed {field} for {family} or set families → {family} → {field} in ToastyStudio settings.")
        return self.resolve(kind, name)


_current = None


def get(presets, force=False):
    global _current
    if force or _current is None or time.monotonic() - _current.created > 10:
        _current = Inventory(presets)
    return _current
