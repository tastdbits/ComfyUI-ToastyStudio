"""Canvas-only controls. Desktop and older workflows keep their recipe inputs."""
from . import (PRESETS, RATIOS, MAX_CFG, MAX_STEPS, Render, dimensions, info,
               ATTENTION_WIDGET, apply_attention, resolve_attention, seed, weights)


def checked_size(family, width, height):
    if family not in PRESETS:
        raise ValueError('Choose a supported Studio model family.')
    step = 16
    if PRESETS[family][2] in ('checkpoint','krea2','flux'):
        step = 8
    elif family in ('Qwen 2.1','MiniMax H3 Image'):
        step = 32
    if width % step or height % step:
        raise ValueError(f'Use width and height divisible by {step} for {family}, or choose Aspect + MP.')
    if not (64 <= width <= 4096 and 64 <= height <= 4096 and width * height < 4500000):
        raise ValueError('Use sides from 64 to 4096 px and a total under 4.5 MP.')
    return width, height


class Resolution:
    CATEGORY = 'ToastyStudio'
    FUNCTION = 'run'
    RETURN_TYPES = ('INT','INT','STRING')
    RETURN_NAMES = ('width','height','resolution')

    @classmethod
    def INPUT_TYPES(cls):
        side = ('INT',dict(default=1024,min=64,max=4096,step=8,tooltip='Used in Width + height mode.'))
        return {'required':dict(
            family=('STRING',{'forceInput':True}),
            size_mode=(['Aspect + MP','Width + height','Source aspect'],),
            aspect=(RATIOS,),
            megapixels=('FLOAT',dict(default=1.,min=.25,max=4.,step=.05,round=.01)),
            width=side, height=side),
            'optional':dict(reference=('IMAGE',))}

    def run(self,family,size_mode,aspect,megapixels,width,height,reference=None):
        if size_mode == 'Source aspect':
            if reference is None:
                raise ValueError('Source aspect needs a connected reference image. Choose Aspect + MP for text to image.')
            aspect = f'{reference.shape[2]}:{reference.shape[1]}'
        if size_mode != 'Width + height':
            # Use the same automatic grid as the desktop. Qwen 2.1 also rounds its references to 32.
            width,height = dimensions(family,aspect,megapixels)
        checked_size(family,width,height)
        return width,height,f'{width} × {height} px  ·  {width*height/1e6:.2f} MP'


def loader_fields(graph,link,port):
    """Follow only the connected branch, including model-only LoRA stacks."""
    seen=set()
    while isinstance(link,list) and link and str(link[0]) not in seen:
        key=str(link[0])
        seen.add(key)
        node=graph.get(key,{})
        args=node.get('inputs',{})
        if node.get('class_type')=='XStudioCheckpointSweep':
            return dict(args,sweep_loader=key)
        if node.get('class_type') in ('UNETLoader','CLIPLoader','DualCLIPLoader','VAELoader','CheckpointLoaderSimple'):
            return {k:v for k,v in args.items() if isinstance(v,str)}
        link=args.get(port)
    return {}


def align_sweep_preview(payload):
    """Match the Studio Final prompt preview to Render when the user bypasses Finish."""
    graph=payload.get('prompt',{})
    if not isinstance(graph,dict):
        return payload
    renders=[n.get('inputs',{}) for n in graph.values()
             if isinstance(n,dict) and n.get('class_type')=='XStudioCanvasRender']
    if len(renders)!=1 or 'sweep_loader' not in loader_fields(graph,renders[0].get('model'),'model'):
        return payload
    positive=renders[0].get('positive')
    if not isinstance(positive,list) or len(positive)!=2 or graph.get(str(positive[0]),{}).get('class_type')!='XStudioPrompt':
        return payload
    for node in graph.values():
        if node.get('class_type')!='PreviewAny' or node.get('_meta',{}).get('title')!='Final prompt':
            continue
        source=node.get('inputs',{}).get('source')
        if isinstance(source,list) and source:
            finish=graph.get(str(source[0]),{})
            if finish.get('class_type')=='XStudioFinish' and finish.get('inputs',{}).get('prompt')==positive:
                # Affect only this queued preview, preserving the user's editable links.
                node['inputs']['source']=positive
    return payload


def canvas_recipe(family,graph,uid):
    r=info(family,'Preset','photo')
    inputs=graph.get(str(uid),{}).get('inputs',{})
    model,clip,vae=(loader_fields(graph,inputs.get(k),k) for k in ('model','clip','vae'))
    r.update(source='ComfyUI canvas',model=model.get('unet_name',model.get('ckpt_name','')),
             encoder=clip.get('clip_name',clip.get('clip_name1','')),vae=vae.get('vae_name',''))
    if 'sweep_loader' in model:
        from .sweep import selection
        root, detail=selection(model['base_folder'],model['checkpoint'])
        r.update(model=model['checkpoint'],model_root=root,sweep={**detail,'mode':model['mode']})
        # A separate checkpoint can still supply CLIP and VAE.
        for port,source in [('encoder',clip),('vae',vae)]:
            if 'ckpt_name' in source:
                r[port+'_checkpoint']=source['ckpt_name']
    if 'clip_name2' in clip:
        r['t5']=clip['clip_name2']
    if clip.get('type',r['type'])!=r['type']:
        raise ValueError(f"Set Load CLIP to {r['type']} for {family} or open its By family workflow.")
    if r['model'] and 'sweep' not in r:
        known=weights().families
        if r['model'] not in known[family][0]:
            other=next((f for f,(models,_) in known.items() if r['model'] in models),None)
            if other:
                raise ValueError(f'This loader selects {other}. Match the Prompt family and loaders or choose {other} under By family.')
    return r


class CanvasRender:
    CATEGORY='ToastyStudio'
    FUNCTION='run'
    RETURN_TYPES=Render.RETURN_TYPES
    RETURN_NAMES=Render.RETURN_NAMES

    @classmethod
    def INPUT_TYPES(cls):
        from comfy.samplers import KSampler
        text=('STRING',{'forceInput':True})
        side=('INT',{'forceInput':True})
        return {'required':dict(
            model=('MODEL',),clip=('CLIP',),vae=('VAE',),family=text,positive=text,negative=text,
            width=side,height=side,seed=seed(),
            steps=('INT',dict(default=20,min=1,max=MAX_STEPS)),
            cfg=('FLOAT',dict(default=1.,min=0.,max=MAX_CFG,step=.1,round=.01)),
            sampler_name=(list(KSampler.SAMPLERS),),
            scheduler=(list(dict.fromkeys([*KSampler.SCHEDULERS,'flux2'])),{'tooltip':'flux2 is the native Flux 2 schedule for Klein only.'}),
            attention=ATTENTION_WIDGET),
            'optional':dict(reference=('IMAGE',)),
            'hidden':dict(extra_pnginfo='EXTRA_PNGINFO',prompt='PROMPT',unique_id='UNIQUE_ID')}

    def run(self,model,clip,vae,family,positive,negative,width,height,seed,steps,cfg,
            sampler_name,scheduler,attention,reference=None,extra_pnginfo=None,prompt=None,unique_id=None):
        import nodes
        checked_size(family,width,height)
        r=canvas_recipe(family,prompt or {},unique_id)
        r.update(steps=steps,cfg=cfg,sampler=sampler_name,scheduler=scheduler)
        resolve_attention(r,attention)
        if r['adapter']:
            model=nodes.LoraLoaderModelOnly().load_lora_model_only(model,r['adapter'],1.)[0]
        model=apply_attention(model,r['attention'])
        if r['type']=='lumina2':
            from comfy_extras import nodes_model_advanced as adv
            model=adv.ModelSamplingAuraFlow().patch(model,3.)[0]
        # Save owns the only history image. The canvas reuses it on Render.
        return Render().run(r,positive,negative,width,height,seed,steps,reference=reference,
                            weights=(r,model,clip,vae),stacked_model=model,prompt=prompt,
                            unique_id=unique_id,extra_pnginfo=extra_pnginfo,match_reference=False)
