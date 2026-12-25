"""Art direction choices shared by the desktop and the ComfyUI node. No GUI imports."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
from .direction import DIRECTIONS, OFF, ROLL
from .prompts import BASE, STYLES

from .settings import directory
WILDCARDS=directory('wildcards',BASE/'wildcards')
DEFAULTS={key:tuple(values[2:]) for key,values in DIRECTIONS.items()}
DEFAULTS.update(style=tuple(STYLES[1:]),place=DEFAULTS['environment'],palette=DEFAULTS['color'])
FIELDS=('style_position','style','place','palette',*(k for k in DIRECTIONS if k!='style_position'))
PINNED=(OFF,ROLL)


def choices_from(lines):
    choices = []
    seen = {word.casefold() for word in PINNED}
    skipped = 0
    for line in lines:
        value = line.strip()
        if not value:
            continue
        if value.casefold() in seen:
            skipped += 1
            continue
        seen.add(value.casefold())
        choices.append(value)
    return choices, skipped


def file_values(key):
    if key not in DEFAULTS:raise ValueError("Unknown Art direction field")
    try:
        lines=(WILDCARDS/(key+'.txt')).read_text('utf-8-sig').splitlines()
        choices,_=choices_from(x for x in lines if not x.lstrip().startswith(('#','//')) and '\0' not in x)
    except (OSError,UnicodeError):
        choices=[]
    return choices or list(DEFAULTS[key])


def save_values(key, values):
    if key not in DEFAULTS or not values:raise ValueError("Enter at least one choice.")
    target=WILDCARDS/(key+'.txt')
    with tempfile.NamedTemporaryFile(dir=WILDCARDS,delete=False,mode='w',encoding='utf8') as tmp:
        tmp.write('\n'.join(values)+'\n')
    try:os.replace(tmp.name,target)
    finally:Path(tmp.name).unlink(missing_ok=True)
    if key in DIRECTIONS:DIRECTIONS[key]=[*PINNED,*values]


def canvas_choices():
    menus={k:[*PINNED,*file_values(k)] for k in FIELDS}
    for k in DIRECTIONS:
        if DIRECTIONS[k]!=menus[k]:DIRECTIONS[k]=menus[k]
    return menus


def menu_version():
    # Invalidate cached prompts when a Vary pool changes even with the same seed.
    return hashlib.sha256(json.dumps(canvas_choices(),sort_keys=True).encode()).hexdigest()
