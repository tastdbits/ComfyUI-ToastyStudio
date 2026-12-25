"""Shared Explorer 2 catalog and first-success thumbnail capture for Prompt Desk."""
import json, re, os, tempfile
from functools import lru_cache
from .prompts import BASE

NEON = BASE/'custom_nodes/ComfyUI-NeonsStyleExplorer'
NEON_IMAGES = NEON/'user/v2/previews'


def read(path, fallback):
    try:
        return json.loads(path.read_text('utf-8-sig'))
    except (OSError, ValueError):
        return fallback


def slug(value):
    return re.sub('[^a-z0-9]+', '_', value.lower()).strip('_')[:80]


def neon_records():
    root = NEON/'styles_v2'
    cats = list(read(root/'_taxonomy.json', {}).get('categories', []))
    cats.append(dict(id='custom',name='My Styles'))
    seen, ids = set(),set()
    for cat in cats:
        custom = cat['id']=='custom'
        rows = read(NEON/'user/v2/custom.json', []) if custom else read(root/(cat['id']+'.json'), {}).get('styles', [])
        for row in rows:
            name = ' '.join(re.sub(r'[,:@|\[\]()<>"\\]', ' ', row.get('name','')).split())
            ident = 'custom.'+slug(name) if custom else row.get('id') or cat['id']+'.'+slug(name)
            lead = ' '.join(row.get('lead','').split())[:120]
            if not lead or not name or name.lower() in seen or ident in ids:
                continue
            seen.add(name.lower())
            ids.add(ident)
            # The native single-style, standard-strength preset uses four parts.
            parts = [' '.join(v.split())[:100] for v in row.get('parts',[]) if v.strip()]
            text = ', '.join([lead]+parts[:60 if custom and row.get('fixed') else 4])
            groups = tuple(filter(None,[cat['name'],row.get('sub')]))
            yield (ident,name,text,groups,slug(ident)+'.jpg')


@lru_cache(maxsize=1)
def _catalog(version):
    return {key:(text,filename) for key,_,text,_,filename in neon_records()}


def capture(image,record,extra):
    """Only accept an exact catalog match in the actual rendered prompt."""
    desk=(extra or {}).get('studio_desk') or {}
    spec=desk.get('direction',{}).get('library') or {}
    key=spec.get('key','')
    if spec.get('mode')!='fixed' or not isinstance(key,str) or not key.startswith('Neon/'):
        return False
    custom=NEON/'user/v2/custom.json'
    version=custom.stat().st_mtime_ns if custom.is_file() else 0
    entry=_catalog(version).get(key[5:])
    if not entry or entry[0].rstrip(' .') not in record.get('positive',''):
        return False
    target=NEON_IMAGES/entry[1]
    if target.exists():return False
    from PIL import Image
    import numpy as np
    frame=image[0,:,:,:3]
    if hasattr(frame,'detach'):frame=frame.detach().float().cpu().numpy()
    pixels=np.clip(np.asarray(frame)*255,0,255).astype('uint8')
    thumb=Image.fromarray(pixels)
    thumb.thumbnail((768,768),Image.Resampling.LANCZOS)
    NEON_IMAGES.mkdir(exist_ok=True,parents=True)
    # Publish only a complete file. A manual or concurrent preview always wins.
    with tempfile.NamedTemporaryFile(dir=NEON_IMAGES,delete=False,suffix='.tmp') as tmp:
        temp=tmp.name
    try:
        thumb.save(temp,'JPEG',quality=92)
        if os.name=='nt':os.rename(temp,target)
        else:os.link(temp,target)
        return True
    except FileExistsError:
        return False
    finally:
        try:os.unlink(temp)
        except FileNotFoundError:pass
