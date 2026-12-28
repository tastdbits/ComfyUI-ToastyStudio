"""Canvas-only controls. Desktop and older workflows keep their recipe inputs."""
from . import (PRESETS, RATIOS, MAX_CFG, MAX_STEPS, Render, dimensions, info,
               ATTENTION_WIDGET, apply_attention, resolve_attention, seed, weights)
from .prompts import automatic_grid


def minimum_grid(family):
    if family not in PRESETS:
        raise ValueError('Choose a supported Studio base model.')
    step = 16
    if PRESETS[family][2] in ('checkpoint','krea2','flux'):
        step = 8
    elif family in ('Qwen 2.1','MiniMax H3 Image'):
        step = 32
    return step


def checked_size(family, width, height):
    if family not in PRESETS:
        raise ValueError('Choose a supported Studio base model.')
    if not (64 <= width <= 4096 and 64 <= height <= 4096 and width * height < 4500000):
        raise ValueError('Use sides from 64 to 4096 px and a total under 4.5 MP.')
    return width, height


def sampling_size(family, width, height):
    """Align only the internal canvas. Anima handles patch padding on its 8 px latent grid."""
    step = 8 if family == 'Anima' else minimum_grid(family)
    return width + (-width % step), height + (-height % step)


class Resolution:
    HAS_INTERMEDIATE_OUTPUT = True
    CATEGORY = 'ToastyStudio'
    FUNCTION = 'execute'
    # The text stays at index 2 for existing consumers. New canvases use the inline readout.
    RETURN_TYPES = ('INT','INT','STRING')
    RETURN_NAMES = ('width','height','resolution')

    @classmethod
    def INPUT_TYPES(cls):
        side = ('INT',dict(default=1024,min=1,max=16384,step=1,tooltip='Exact output pixels in Width + height. Auto accepts any whole pixel count within the size limits.'))
        grids = {name:[minimum_grid(name),automatic_grid(name)] for name in PRESETS}
        return {'required':dict(
            size_mode=(['Aspect + MP','Width + height','Source aspect','Source size'],dict(
                tooltip='Source aspect preserves proportions at the target MP. Source size uses the image dimensions, aligned to the selected pixel grid.')),
            aspect=(RATIOS,),
            megapixels=('FLOAT',dict(default=1.,min=.01,max=64.,step=.05,round=.01)),
            width=side, height=side),
            'optional':dict(
                family=('STRING',dict(forceInput=True,tooltip='Connect basemodel from Idea for Studio sizing rules. Leave empty for general use.')),
                reference=('IMAGE',dict(tooltip='Connect an IMAGE for Source aspect or Source size. This measures the image. To edit it, also connect it to Render.')),
                multiple_of=(['Auto','1','8','16','32','64'],dict(default='Auto',studio_grids=grids,
                    tooltip='Width + height accepts any pixel size on Auto or 1. Select 8, 16, 32 or 64 to require that multiple. Aspect and source modes use the model grid when connected.')))}

    def execute(self, **inputs):
        result = self.run(**inputs)
        return {'ui':{'studio_size':[result[2]]},'result':result}

    def run(self,family=None,size_mode='Aspect + MP',aspect='1:1',megapixels=1.,width=1024,height=1024,
            reference=None,multiple_of='Auto'):
        automatic = size_mode in ('Aspect + MP','Source aspect')
        # Manual dimensions describe the final image. Only an explicit grid constrains them.
        minimum = minimum_grid(family) if family and size_mode != 'Width + height' else 1
        step = automatic_grid(family) if automatic else minimum
        if multiple_of != 'Auto':
            step = max(minimum, int(multiple_of))
        if size_mode in ('Source aspect','Source size'):
            if reference is None:
                raise ValueError(f'{size_mode} needs a connected reference image.')
            height,width = map(int,reference.shape[1:3])
            aspect = f'{width}:{height}'
        if automatic:
            width,height = dimensions(family,aspect,megapixels,step)
        elif size_mode == 'Source size':
            width,height = (max(step,round(x/step)*step) for x in (width,height))
        elif width % step or height % step:
            raise ValueError(f'Use dimensions divisible by {step}, or change multiple_of.')
        if family:
            checked_size(family,width,height)
        elif not (1 <= width <= 16384 and 1 <= height <= 16384):
            raise ValueError('Use sides from 1 to 16384 px.')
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
                raise ValueError(f'This loader selects {other}. Match the Idea base model and loaders or choose {other} under By family.')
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
            'optional':dict(reference=('IMAGE',dict(tooltip='Connect an IMAGE for editing with a supported base model.'))),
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
