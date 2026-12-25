"""Read local image metadata into a favorite. Never load an embedded workflow."""
import asyncio
import hashlib
import io
import json
import math
import re
import sys

from PIL import Image
from . import PRESETS, create_defaults, lora_records, sweep

LIMIT = 64 * 1024 * 1024
STACK = 'Orion4DModelOnlyLoRAStack'
TAGS = {'studio','studio_desk','prompt','workflow','parameters','positive_prompt','negative_prompt','imagemetahub_data','loras'}


def text(v):
    return v if isinstance(v,str) else ''


def number(v):
    if isinstance(v,bool):
        return None
    try:
        value = float(v)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError, OverflowError):
        return None


def integer(v):
    if isinstance(v,(int,str)) and re.fullmatch(r'[0-9]{1,20}',str(v)):
        return int(v)
    return None


def obj(value):
    if isinstance(value,str):
        try:
            value = json.loads(value)
        except (ValueError, RecursionError):
            return {}
    return value if isinstance(value,dict) else {}


def decode_exif(value):
    if isinstance(value,bytes):
        if value.startswith(b'UNICODE\0'):
            data=value[8:]
            encoding='utf-16' if data.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-16-be'
            if encoding=='utf-16-be' and data[1::2].count(0)>data[::2].count(0):
                encoding='utf-16-le'
            return data.decode(encoding,'replace').strip('\0')
        value=value.removeprefix(b'ASCII\0\0\0').decode('utf8','replace')
    return text(value).strip('\0')


def read_tags(data):
    with Image.open(io.BytesIO(data), formats=['PNG','JPEG','WEBP']) as image:
        if image.width*image.height>50_000_000:
            raise ValueError('Image exceeds the 50 megapixel import limit.')
        tags={k:v for k,v in image.info.items() if k in TAGS and isinstance(v,str)}
        exif=image.getexif()
        fields=dict(exif)
        if 0x8769 in exif:
            fields.update(exif.get_ifd(0x8769))
        for key,raw in fields.items():
            value=decode_exif(raw)
            name,sep,body=value.partition(':')
            if sep and name in TAGS:
                tags.setdefault(name,body)
            elif key in (37510,270) and 'Steps:' in value:
                tags.setdefault('parameters',value)
        return tags,image.size


def node(graph,link):
    if isinstance(link,list) and len(link)==2 and isinstance(link[0],(str,int)):
        return graph.get(str(link[0]),{})
    return {}


def fields(n):
    return obj(n.get('inputs'))


def scalar(graph,v,depth=0):
    """Read literal values, without invoking any nodes from the image."""
    if not isinstance(v,list):
        return v
    if depth>=10:
        return None
    n=node(graph,v)
    a=fields(n)
    if n.get('class_type')=='StringConcatenate':
        left=scalar(graph,a.get('string_a'),depth+1)
        right=scalar(graph,a.get('string_b'),depth+1)
        if isinstance(left,str) and isinstance(right,str) and len(left)+len(right)<150000:
            return left+text(a.get('delimiter'))+right
        return None
    for key in ('text','value','string','seed','noise_seed','int','cfg','float','conditioning','prompt'):
        if key in a:
            return scalar(graph,a[key],depth+1)
    return None


def branch(graph,link,port='model'):
    seen=set()
    while (n:=node(graph,link)) and id(n) not in seen and len(seen)<100:
        seen.add(id(n))
        yield n.get('class_type'),fields(n)
        link=fields(n).get(port)


def sampler_params(value):
    result={}
    m=re.search(r'(?:^|\n)Steps:\s*\d+',value)
    if not m:
        return result
    head=value[:m.start()].replace('\r\n','\n')
    pos,_,neg=head.partition('\nNegative prompt:')
    result.update(positive=pos.strip(),negative=neg.strip())
    opts={k.strip().lower():v.strip().strip('"') for k,v in re.findall(
        r'(?:^|,\s*)([^:,]{1,36}):\s*("[^"]*"|[^,\n]+)',value[m.start():].strip())}
    for k,name in [('steps','steps'),('cfg scale','cfg'),('seed','seed'),('model','model'),
                   ('schedule type','scheduler'),('scheduler','scheduler'),('vae','vae')]:
        if k in opts:
            result[name]=opts[k]
    if size:=re.fullmatch(r'(\d+)\s*[xX×]\s*(\d+)',opts.get('size','')):
        result['width'],result['height']=size.groups()
    sampler=opts.get('sampler','').lower()
    for schedule in ('karras','exponential','sgm uniform','simple','normal','beta','ddim uniform'):
        if sampler.endswith(' '+schedule):
            result.setdefault('scheduler',schedule)
            sampler=sampler[:-len(schedule)-1]
            break
    result['sampler']={'euler a':'euler_ancestral','dpm++ 2m':'dpmpp_2m','dpm++ 2m sde':'dpmpp_2m_sde',
        'dpm++ sde':'dpmpp_sde','dpm++ 2s a':'dpmpp_2s_ancestral','dpm++ 3m sde':'dpmpp_3m_sde',
        'dpm2 a':'dpm_2_ancestral','dpm2':'dpm_2'}.get(sampler,sampler)
    if 'scheduler' in result:
        result['scheduler']=result['scheduler'].lower().replace(' ','_')
    pattern=r'<lora:([^:<>]+):([+-]?\d*\.?\d+)>'
    result['loras']=[dict(name=name,strength=weight) for name,weight in re.findall(pattern,pos,re.I)]
    if result['loras']:
        result['positive']=re.sub(pattern,'',pos,flags=re.I).strip()
    return result


def generic(tags,graph,size,warnings):
    # Prefer complete graph values for a single standard sampler. Explicit
    # parameter text can also supply data from Image Saver and other tools.
    info=obj(tags.get('imagemetahub_data'))
    r=sampler_params(text(tags.get('parameters')))
    for key,dest in [('prompt','positive'),('negativePrompt','negative'),('sampler_name','sampler'),
                     *((k,k) for k in ('steps','seed','cfg','model','width','height','scheduler','loras'))]:
        if key in info:
            r[dest]=info[key]
    for key in ('positive','negative'):
        if value:=text(tags.get(key+'_prompt')):
            r[key]=value
    samplers=[n for n in graph.values() if n.get('class_type') in (
        'KSampler','KSamplerAdvanced','KSamplerAdvanced //Inspire','KSampler //Inspire','SamplerCustomAdvanced')]
    # A single Save -> VAEDecode -> sampler path also identifies the right
    # branch when unrelated samplers are present in the embedded API graph.
    if len(samplers)>1:
        linked=[]
        for save in graph.values():
            if save['class_type']!='SaveImage':
                continue
            decode=node(graph,fields(save).get('images'))
            candidate=node(graph,fields(decode).get('samples'))
            if candidate in samplers and candidate not in linked:
                linked.append(candidate)
        if len(linked)==1:
            samplers=linked
            warnings.append('Only the sampler linked to Save was imported.')
    if len(samplers)>1:
        warnings.append('Multiple samplers were recorded. Only explicit image parameters can be used.')
    if len(samplers)==1:
        a=fields(samplers[0])
        if samplers[0]['class_type']=='SamplerCustomAdvanced':
            guider=fields(node(graph,a.get('guider')))
            schedule=node(graph,a.get('sigmas'))
            a={**a,**guider,**fields(schedule),**fields(node(graph,a.get('sampler'))),
               **fields(node(graph,a.get('noise')))}
            if schedule.get('class_type')=='Flux2Scheduler':
                a['scheduler']='flux2'
            warnings.append('Custom guidance and noise nodes may change the result.')
        if 'Inspire' in samplers[0]['class_type']:
            warnings.append('Inspire may use custom noise or seed variation.')
        for key,dest in [('cfg','cfg'),('steps','steps'),('sampler_name','sampler'),('scheduler','scheduler'),
                         ('noise_seed','seed'),('seed','seed'),('positive','positive'),('negative','negative')]:
            value=scalar(graph,a.get(key))
            if isinstance(value,(str,int,float)):
                r[dest]=value
        if a.get('denoise',1)!=1 or a.get('start_at_step',0)!=0 or a.get('add_noise','enable')!='enable':
            warnings.append('The original used a custom starting latent or denoise range.')
        chain=[]
        for kind,loader in branch(graph,a.get('model')):
            if kind==STACK:
                chain.append(lora_records.stack_rows(loader.get('lora_stack_json')))
            if kind=='LocalLoraGallery' or 'Power Lora Loader' in kind:
                raw=loader.get('selection_data') if kind=='LocalLoraGallery' else [
                    value for key,value in loader.items() if key.startswith('lora_')]
                if isinstance(raw,str):
                    try:
                        raw=json.loads(raw)
                    except (ValueError,RecursionError):
                        raw=None
                if isinstance(raw,list):
                    chain.append([dict(name=row.get('lora'),strength=row.get('strength',1),
                        clip=row.get('strength_clip',row.get('strength',1))) for row in raw
                        if isinstance(row,dict) and row.get('on',True) and row.get('lora')])
                else:
                    warnings.append('An external LoRA stack could not be read.')
            if 'lora_name' in loader:
                chain.append([dict(name=scalar(graph,loader['lora_name']),strength=scalar(graph,loader.get('strength_model',loader.get('lora_strength',1))),
                                   clip=scalar(graph,loader.get('strength_clip',0)))])
            for key,root in [('ckpt_name','checkpoints'),('unet_name','diffusion_models'),('gguf_name',None),('model_path',None),('checkpoint',None)]:
                if key in loader:
                    r['model']=scalar(graph,loader[key])
                    r['model_root']=root
        if chain:
            r['loras']=[row for group in reversed(chain) for row in group]
        latent=fields(node(graph,a.get('latent_image')))
        for key in ('width','height'):
            if integer(latent.get(key)):
                r[key]=latent[key]
        for _,support in branch(graph,a.get('positive'),'clip'):
            if 'clip_name' in support or 'clip_name1' in support:
                r['encoder']=support.get('clip_name',support.get('clip_name1'))
                r['t5']=support.get('clip_name2')
        for image_node in graph.values():
            if image_node['class_type']=='VAEDecode' and node(graph,fields(image_node).get('samples')) is samplers[0]:
                decoder=fields(node(graph,fields(image_node).get('vae')))
                if 'vae_name' in decoder:
                    r['vae']=decoder['vae_name']
    if not r.get('loras') and tags.get('loras'):
        try:
            r['loras']=json.loads(tags['loras'])
        except (ValueError,RecursionError):
            pass
    r.setdefault('width',size[0])
    r.setdefault('height',size[1])
    r.setdefault('negative','')
    r.setdefault('mode','Create')
    return r


def norm(name):
    return text(name).strip().replace('\\','/').casefold()


def resolve(name,choices):
    """Honor a full relative path first. Never pick among duplicate stems."""
    wanted=norm(name)
    if not wanted:
        return None
    exact=[item for item in choices if norm(item)==wanted]
    if len(exact)==1:
        return exact[0]
    base=wanted.rsplit('/',1)[-1]
    def stem(s):
        return re.sub(r'\.(?:ckpt|safetensors|pt|pth|gguf|bin)$','',s)
    matches=[item for item in choices if stem(norm(item).rsplit('/',1)[-1])==stem(base)]
    return matches[0] if len(matches)==1 else None


def assets():
    import folder_paths
    return sweep.catalog(),create_defaults.catalog(),folder_paths.get_filename_list('loras')


def stock_for(record,graph,render,installed,warnings):
    # Preserve native loaders only if the submitted branch agrees with the
    # applied list. The model chain is traversed in reverse application order.
    rows=record.get('loras')
    if not isinstance(rows,list) or not rows or len(rows)>100:
        return None
    pending=list(rows)
    result=[]
    for kind,args in branch(graph,render.get('model')):
        if kind==STACK:
            return None
        if kind not in ('LoraLoader','LoraLoaderModelOnly'):
            continue
        row=lora_records.stock_row(kind,args)
        if not row or max(abs(row['strength']),abs(row['clip']))>100:
            return None
        if row['strength'] or row['clip']:
            if not pending:
                return None
            saved=obj(pending.pop())
            if any(row[k]!=saved.get(k) for k in row):
                return None
        entry=dict(name=row['name'],strength=row['strength'])
        if kind=='LoraLoader':
            entry['strength_clip']=row['clip']
        result.append(dict(type=kind,mode=0,rows=[entry]))
    if pending:
        return None
    for stack in result:
        row=stack['rows'][0]
        match=resolve(row['name'],installed)
        if match:
            row['name']=match
        else:
            warnings.append('Missing or ambiguous LoRA · '+row['name'])
    return result


def stack_for(record,graph,render,installed,warnings):
    rows=record.get('loras')
    if not isinstance(rows,list):
        rows=lora_records.connected_stacks(graph,render.get('model',render.get('stacked_model')))
    if not rows and text(record.get('lora')) and record.get('lora') not in ('off','None'):
        rows=[dict(name=record['lora'],strength=record.get('strength',1))]
    if len(rows)>256:
        raise ValueError('Too many LoRA entries in this image.')
    active=[]
    for raw in rows:
        row=obj(raw)
        name=text(row.get('name') or row.get('model_name'))
        weight=number(row.get('strength',row.get('weight',1)))
        if not row.get('enabled',True) or weight==0:
            continue
        if not name or weight is None or abs(weight)>100:
            warnings.append('An invalid LoRA entry was skipped.')
            continue
        matched=resolve(name,installed)
        if not matched:
            warnings.append('Missing or ambiguous LoRA · '+name)
        trigger=row.get('trigger_text',row.get('trigger'))
        if number(row.get('clip',0)):
            warnings.append('Original LoRA also modified CLIP. Studio’s Orion4D stack applies model weights only.')
        active.append(dict(name=matched or name,strength=weight,enabled=True,
                           trigger_text=trigger if isinstance(trigger,str) else None))
    # A Studio PNG also contains the editable Orion stack. Preserve its
    # disabled rows and manual triggers only when the enabled entries agree
    # with the image's recorded patches. Never apply an unverified row.
    raw=[args.get('lora_stack_json') for kind,args in branch(graph,render.get('model')) if kind==STACK]
    if len(raw)==1 and isinstance(raw[0],str):
        state=obj(raw[0])
        saved=state.get('rows')
        if isinstance(saved,list) and len(saved)<=256:
            rows=[]
            for item in saved:
                row=obj(item)
                name=text(row.get('name')).strip()
                weight=number(row.get('strength',1))
                if not name:
                    continue
                if weight is None or abs(weight)>100:
                    break
                trigger=row.get('trigger_text')
                rows.append(dict(name=name,strength=weight,enabled=bool(row.get('enabled',True)),
                    trigger_text=trigger if isinstance(trigger,str) else None))
            else:
                enabled=state.get('stack_enabled') is not False
                used=[(norm(r['name']),r['strength']) for r in rows if enabled and r['enabled'] and r['strength']]
                if used==[(norm(r['name']),r['strength']) for r in active]:
                    return dict(type=STACK,mode=0,stack_enabled=enabled,rows=rows)
    return dict(type=STACK,mode=0,stack_enabled=True,rows=active)


def parse_image(data,inventory=None):
    tags,size=read_tags(data)
    graph={key:v for key,v in obj(tags.get('prompt')).items() if isinstance(v,dict)
           and isinstance(v.get('inputs'),dict) and isinstance(v.get('class_type'),str)}
    warnings=[]
    studio=obj(tags.get('studio'))
    r=studio or generic(tags,graph,size,warnings)
    source='Studio' if studio else 'ComfyUI' if graph else 'Image parameters'
    positive=text(r.get('positive'))
    if not positive.strip():
        raise ValueError('No usable prompt metadata. Try the original PNG from Save.')
    negative=text(r.get('negative'))
    uid=str(r.get('render_id',''))
    if uid not in graph:
        candidates=[key for key,n in graph.items() if n.get('class_type') in ('XStudioCanvasRender','XStudioRender')]
        uid=candidates[0] if len(candidates)==1 else ''
    render=fields(graph.get(uid,{}))
    idea=fields(node(graph,render.get('family')))
    if not idea:
        for kind,values in branch(graph,render.get('positive'),'prompt'):
            if kind=='XStudioPrompt':
                idea=values
                break
    folders,defaults,loras=inventory or assets()
    root=text(r.get('model_root'))
    model=text(r.get('model'))
    if not root and r.get('type')=='checkpoint':
        root='checkpoints'
    names=[name for group in folders.values() if not root or group['root']==root for name in group['names']]
    matched=resolve(model,names)
    folder=next((k for k,v in folders.items() if (not root or v['root']==root) and matched in v['names']),None)
    if folder:
        model=matched
        root=folders[folder]['root']
    elif model:
        warnings.append('Missing or ambiguous checkpoint · '+model)
    mode='Edit' if r.get('mode')=='Edit' else 'Create'
    if mode=='Edit':
        warnings.append('Use the same source image in the matching Edit workflow.')
    group=defaults.get('edit',defaults) if mode=='Edit' else defaults
    local=group['models'].get(model.replace('\\','/'),{}).get('family')
    family=text(r.get('family')) or local
    if family not in PRESETS:
        family=None
    if family and local and family!=local:
        warnings.append('The saved base model differs from the local checkpoint category.')
    if mode=='Edit':
        reference=fields(node(graph,render.get('reference'))).get('image')
        if text(reference):
            warnings.append('Reference · '+text(reference))
    if not studio:
        warnings.append('External metadata may omit custom nodes, encoder settings or post-processing.')
    width=integer(r.get('width',size[0]))
    height=integer(r.get('height',size[1]))
    seed=integer(r.get('seed'))
    steps=integer(r.get('steps'))
    cfg=number(r.get('cfg'))
    sampler=text(r.get('sampler'))
    scheduler=text(r.get('scheduler'))
    attention=text(r.get('attention')) or 'Auto'
    if attention.startswith('SDPA'):
        attention='SDPA'
    if attention not in ('SDPA','Auto','Sage 2','Sage 3'):
        warnings.append('Unsupported attention setting. Using Auto.')
        attention='Auto'
    missing=[key for key,ok in [
        ('image seed',seed is not None and seed<2**64),('checkpoint',model),
        ('base model',family),('sampler',sampler),('scheduler',scheduler),
        ('steps',steps and 1<=steps<=10000),('CFG',cfg is not None and 0<=cfg<=100),
        ('resolution',width and height and 64<=width<=4096 and 64<=height<=4096 and width*height<4500000)
    ] if not ok]
    if seed is not None and seed>2**53-1:
        missing.append('seed within the exact range of the canvas')
    if missing:
        warnings.insert(0,'Prompt only. Missing or unsupported · '+', '.join(missing))
    settings=dict(checkpoint=model,root=root,family=family,steps=steps,cfg=cfg,sampler_name=sampler,
                  scheduler=scheduler,attention=attention,keep=text(idea.get('keep')),avoid=text(idea.get('avoid')))
    if studio:
        from .canvas_text import image_choices
        selection=image_choices(studio,graph,obj(tags.get('workflow')))
        if selection and selection['values']:
            settings['direction']=selection
    if folder:
        settings['folder']=folder
    native=stock_for(r,graph,render,loras,warnings) if studio else None
    settings['adapters']=native or [stack_for(r,graph,render,loras,warnings)]
    if family:
        defaults_for_model=group['families'].get(family,{})
        kind=PRESETS[family][2]
        for port,key in [('clip','encoder_checkpoint'),('vae','vae_checkpoint')]:
            if text(r.get(key)):
                settings[port]=dict(type='CheckpointLoaderSimple',values=dict(ckpt_name=r[key]))
        if kind!='checkpoint':
            encoder=text(r.get('encoder')) or defaults_for_model.get('clip')
            vae=text(r.get('vae')) or defaults_for_model.get('vae')
            t5=text(r.get('t5')) or defaults_for_model.get('t5')
            if 'clip' not in settings and encoder:
                if t5:
                    settings['clip']=dict(type='DualCLIPLoader',values=dict(clip_name1=encoder,clip_name2=t5,type=kind))
                else:
                    settings['clip']=dict(type='CLIPLoader',values=dict(clip_name=encoder,type=kind))
            if 'vae' not in settings and vae:
                settings['vae']=dict(type='VAELoader',values=dict(vae_name=vae))
    captured=dict(positive=positive,negative=negative,width=width,height=height,mode=mode)
    if seed is not None:
        captured['seed']=str(seed)
    desk=obj(tags.get('studio_desk'))
    idea_seed=integer(idea.get('seed',desk.get('prompt_seed',r.get('prompt_seed'))))
    if idea_seed is not None and idea_seed<=2**53-1:
        captured['idea_seed']=str(idea_seed)
    original=text(idea.get('idea')) or text(desk.get('draft'))
    entry=dict(idea=original if original.strip() else positive,negative=text(idea.get('negative_prompt',negative)),
        setup=settings,imported=dict(source=source,digest=hashlib.sha256(data).hexdigest(),
        warnings=list(dict.fromkeys(warnings)),partial=bool(missing)))
    # A partial record stays inspectable but cannot overwrite sampler controls.
    if missing:
        entry['imported']['details']=captured
    else:
        entry['replay']=captured
    return entry


def install():
    server=getattr(getattr(sys.modules.get('server'),'PromptServer',None),'instance',None)
    if server is None or getattr(server,'toasty_idea_import',False):
        return
    from aiohttp import web

    @server.routes.post('/toasty-studio/idea-import')
    async def import_image(request):
        if request.content_length and request.content_length>LIMIT:
            return web.json_response({'error':'Image is larger than 64 MB.'},status=413)
        data=bytearray()
        async for block in request.content.iter_chunked(256*1024):
            if len(data)+len(block)>LIMIT:
                return web.json_response({'error':'Image is larger than 64 MB.'},status=413)
            data.extend(block)
        try:
            if request.query.get('canvas')=='1':
                from .canvas_text import from_image
                result=await asyncio.to_thread(from_image,data)
                return web.json_response(result,headers={'Cache-Control':'no-store'})
            result=await asyncio.to_thread(parse_image,data)
            return web.json_response(result,headers={'Cache-Control':'no-store'})
        except ValueError as exc:
            return web.json_response({'error':str(exc)[:220]},status=422)
        except (OSError,KeyError,TypeError,RecursionError,OverflowError,Image.DecompressionBombError, SyntaxError):
            return web.json_response({'error':'Unreadable image or metadata. Try the original PNG, WebP or JPEG.'},status=422)

    server.toasty_idea_import=True
