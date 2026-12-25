"""Read optional per-user preferences. Never write settings into a node package."""
import json
import os
from pathlib import Path

CONFIG = Path(os.environ.get("TOASTYSTUDIO_CONFIG", "~/.config/toastystudio/settings.json")).expanduser()
def read_settings():
    import logging
    try:
        if not CONFIG.is_file():
            return {}
        data = json.loads(CONFIG.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict) or not isinstance(data.get("families", {}), dict):
            raise ValueError("Expected a JSON object with a families object.")
        for key in ("wildcards", "krea_catalog"):
            if key in data and not isinstance(data[key], str):
                raise ValueError(f"{key} must be a directory name.")
        for family, item in data.get("families", {}).items():
            if not isinstance(item, dict):
                raise ValueError(f"Expected an object for {family}.")
            for field in ("model","folder","encoder","t5","vae","adapter"):
                if field in item and not isinstance(item[field],str):
                    raise ValueError(f"{family}.{field} must be a name.")
            profiles = item.get("profiles", {})
            if not isinstance(profiles, dict) or not all(isinstance(v,dict) for v in profiles.values()):
                raise ValueError(f"Invalid sampling profiles for {family}.")
        return data
    except (OSError, ValueError, RecursionError) as error:
        logging.warning("ToastyStudio could not read settings. Using defaults. %s", error)
        return {}


SETTINGS = read_settings()


def family_settings(name):
    value = SETTINGS.get("families", {}).get(name, {})
    if not isinstance(value, dict):
        raise ValueError(f"Expected a settings object for {name}.")
    return value


def directory(key, default):
    value = SETTINGS.get(key)
    if not value:
        return default
    return CONFIG.parent / Path(value).expanduser()


def ollama():
    model = SETTINGS.get("ollama_model")
    port = SETTINGS.get("ollama_port", 11434)
    if not isinstance(model, str) or not model.strip():
        raise ValueError("Set ollama_model in ToastyStudio settings before using Local Ollama.")
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Invalid ollama_port in ToastyStudio settings.")
    return model.strip(), port
