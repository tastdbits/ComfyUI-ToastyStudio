"""Shared sampling and loader choices for Studio Create and Studio Edit."""
import asyncio
import logging
import sys
from . import EDIT, EDIT_CAPABLE, PRESETS, info, weights
from .model_defaults import read_defaults, FIELDS


def catalog():
    index = weights()
    try:
        saved = read_defaults()
    except (OSError,ValueError,TypeError,RecursionError) as error:
        logging.warning("Cannot read ToastyStudio model-sampling.json. Using family presets. %s",error)
        saved = {}
    # The sweep lists every registered model, including files outside the
    # family folder. A saved per-model entry explicitly identifies its family.
    def key(name):
        return name.replace('\\','/')
    overrides = {(family,key(name)):v for (family,name),v in saved.items()}
    create = dict(families={},models={})
    edit = dict(families={},models={})
    for family in PRESETS:
        destinations = []
        if family not in EDIT:
            destinations.append(create)
        if family in EDIT_CAPABLE:
            destinations.append(edit)
        preset = info(family, 'Preset', 'photo')
        loaders = dict(type=preset['type'], vae=preset['vae'],
            clip=index.resolve('text_encoders',preset['encoder']),
            t5=preset.get('t5',''))
        for group in destinations:
            group['families'][family] = loaders
        names = dict.fromkeys(key(n) for n in index.families[family][0])
        names.update({n:None for f,n in overrides if f==family})
        for name in names:
            values = {k:preset[k] for k in FIELDS}
            if family=='Anima' and 'turbo' in name.lower():
                values.update(steps=8,cfg=1.)
            values.update(overrides.get((family,name),{}))
            for group in destinations:
                # Never let an inferred family replace an explicit model preset.
                if (family,name) in overrides or name not in group['models']:
                    group['models'][name] = dict(family=family,**values)
    return dict(**create,edit=edit)


def install():
    # The same package is imported by the desktop panel without a Comfy server.
    server = getattr(getattr(sys.modules.get('server'),'PromptServer',None),'instance',None)
    if server is None or getattr(server,'toasty_create_defaults',False):
        return
    from aiohttp import web

    @server.routes.get('/toasty-studio/create-defaults')
    async def get_defaults(request):
        try:
            data = await asyncio.to_thread(catalog)
        except (OSError,ValueError,TypeError):
            logging.exception('Cannot read Studio model defaults')
            return web.json_response({'error':'Check Studio model defaults.'},status=503)
        return web.json_response(data,headers={'Cache-Control':'no-store'})

    server.toasty_create_defaults = True
