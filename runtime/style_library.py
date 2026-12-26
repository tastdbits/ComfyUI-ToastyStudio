"""ToastyStudio adapter for a separately installed Krea 2 comparison catalog."""
import json
import logging
import random
import re
import sys
from .prompts import BASE

from .settings import directory
ROOT=directory('krea_catalog', BASE/'libraries'/'t2i-krea-2-style-library')
NONE='Bypass'
BYPASS=(NONE,'As written')
ALL='All categories'

_VOGUE = re.compile(r"\bvogue\b(?:['’]s\b)?(?:[-‐‑](?=\w))?", re.IGNORECASE)


def _clean_part(text):
    if not _VOGUE.search(text):
        return text
    text = _VOGUE.sub("", text)
    text = re.sub(r'\(\s*\)|\[\s*\]|“\s*”|"\s*"', "", text)
    text = re.sub(r"[ \t]+([,.;:!?])", r"\1", text)
    text = re.sub(r"([,;:])(?:[,;:])+", r"\1", text)
    text = re.sub(r"[,;:](?=[.!?])", "", text)
    return re.sub(r"[ \t]{2,}", " ", text).lstrip(" \t,.;:-").rstrip(" \t,;:-")


def style_prompt(row):
    """Filter only catalog text. Keep the original name as the selection key."""
    name = _clean_part(row["name"])
    description = _clean_part(row["descriptor"])
    return ". ".join(part for part in (name, description) if part)


def read_catalog():
    file = ROOT / 'data' / 'styles.json'
    try:
        data = json.loads(file.read_bytes())
        if not isinstance(data,dict) or not isinstance(data.get('styles'),list):
            raise ValueError("Expected a styles array")
        valid = []
        for row in data['styles']:
            if not isinstance(row,dict) or not isinstance(row.get('name'),str) or not row['name'].strip():
                continue
            if row['name'] in BYPASS or not isinstance(row.get('descriptor'),str):
                continue
            categories = row.get('categories',[])
            row['categories'] = [c for c in categories if isinstance(c,str) and c] if isinstance(categories,list) else []
            row['style_prompt'] = style_prompt(row)
            valid.append(row)
        return {**data, 'styles':valid}
    except FileNotFoundError:
        return {'styles':[]}
    except (OSError, ValueError, RecursionError) as error:
        logging.warning("Cannot read the Krea 2 catalog. Check krea_catalog and data/styles.json. %s", error)
        return {'styles':[]}


def rows():
    return read_catalog()['styles']


class KreaLibrary:
    CATEGORY='ToastyStudio'
    FUNCTION='run'
    RETURN_TYPES=('STRING','STRING')
    RETURN_NAMES=('style_prompt','style_name')
    DESCRIPTION='Browse styles by category. Randomize Category draws within the filter. Randomize All ignores it. Bypass sends no style.'

    @classmethod
    def INPUT_TYPES(cls):
        catalog=rows()
        categories=sorted({c for v in catalog for c in v['categories']})
        return {'required':{'style':([NONE]+[v['name'] for v in catalog],)},
                'optional':{'randomize':('BOOLEAN',{'default':False,'display_name':'Randomize Category','tooltip':'Draw within the selected category each run. Bypass disables styling.'}),
                            'category':([ALL,*categories],{'default':ALL,'tooltip':'Filter the gallery and random choices. A fixed style stays unchanged.'}),
                            'randomize_all':('BOOLEAN',{'default':False,'display_name':'Randomize All','tooltip':'Draw from the whole library each run. Bypass disables styling.'})}}

    @classmethod
    def IS_CHANGED(cls,style,randomize=False,category=ALL,randomize_all=False):
        if style in BYPASS:return NONE
        if randomize or randomize_all:return float('nan')
        return next((v['style_prompt'] for v in rows() if v['name']==style),None)

    @classmethod
    def VALIDATE_INPUTS(cls,style):
        # Accept the old literal in API workflows without listing it in the menu.
        return True if style in BYPASS or any(v['name']==style for v in rows()) else 'Select an installed Krea 2 style.'

    def run(self,style,randomize=False,category=ALL,randomize_all=False):
        if style in BYPASS:return ('','')
        if randomize or randomize_all:
            catalog=[v for v in rows() if randomize_all or category==ALL or category in v['categories']]
            if not catalog:raise ValueError(f'No styles found for {category}. Check krea_catalog and data/styles.json or choose another category.')
            match=random.choice([row for row in catalog if row['name']!=style] or catalog)
            name=match['name']
            return {'ui':{'selected_style':[name]},'result':(match['style_prompt'],name)}
        match=next((v for v in rows() if v['name']==style),None)
        if not match:raise ValueError('Select an installed Krea 2 style.')
        return (match['style_prompt'],style)


def install():
    server=getattr(getattr(sys.modules.get('server'),'PromptServer',None),'instance',None)
    if server is None or getattr(server,'toasty_krea_gallery',False):return
    from aiohttp import web
    # Limit access to the published viewer files, including its relative asset URLs.
    public={'index.html','assets/app.js','assets/app.css','data/styles.json',
            'data/base_prompts.json','data/generation_manifest.json'}
    @server.routes.get('/toasty-studio/krea-library/{asset:.*}')
    async def library_asset(request):
        asset=request.match_info['asset'] or 'index.html'
        parts=asset.split('/')
        image=(len(parts)==3 and parts[0]=='images' and parts[2].endswith('.webp')
               and all(p and p not in ('.','..') and '\\' not in p and ':' not in p for p in parts))
        if asset not in public and not image:raise web.HTTPNotFound()
        file=(ROOT/asset).resolve()
        if not file.is_relative_to(ROOT.resolve()) or not file.is_file():raise web.HTTPNotFound()
        if asset == 'data/styles.json':
            import asyncio
            return web.json_response(await asyncio.to_thread(read_catalog))
        return web.FileResponse(file)
    server.toasty_krea_gallery=True
