"""ToastyStudio. Local-only ComfyUI nodes with no new package dependencies."""
import json,math,os,time
from pathlib import Path
from .prompts import BASE,FAMILIES,EDIT,EDIT_CAPABLE,KLEIN,TAGS,RATIOS,STYLES,compose,dimensions,wildcard_tokens
from .subjects import SUBJECTS, DETECTION
from .direction import DIRECTIONS,add_triggers,split_framing
from .menus import canvas_choices,menu_version
from .tag_language import TagsToNaturalLanguage
from . import output_folders, lora_records, replay, canvas_text
from .output_folders import OUTPUT_FOLDERS,OUTPUT_WIDGET,OutputPath
WEB_DIRECTORY='./web'
def string(default='',multi=False):return ('STRING',dict(default=default,multiline=multi,dynamicPrompts=False))
def seed():return ('INT',dict(default=0,min=0,max=0xffffffffffffffff,control_after_generate=True))
class Prompt:
 HAS_INTERMEDIATE_OUTPUT = True
 CATEGORY='ToastyStudio'
 FUNCTION='execute'
 RETURN_TYPES=('STRING','STRING','STRING','STRING','STRING')
 RETURN_NAMES=('positive','negative','notes','basemodel','art_direction')
 @classmethod
 def INPUT_TYPES(cls):
  return {'required':dict(
           family=(FAMILIES,),idea=string('A red sailboat on an alpine lake',True),seed=seed(),
           mode=(['Auto','Create','Edit','Tags',replay.FINAL_MODE],dict(tooltip='Idea expands wildcards and uses your words and selected Art Direction. Final prompt uses the exact positive and negative text without wildcard expansion, Art Direction or extra triggers.')),
           variation=(['Subtle','Balanced','Explore'],dict(default='Subtle',tooltip='Controls generated details only when Art Direction has auto_details set to Generate. Wildcard choices use the Idea seed.')),
           length=(['Compact','Detailed','Extended'],dict(default='Detailed',tooltip='Controls the amount of generated detail when Art Direction has auto_details set to Generate. Your own text is never shortened.')),
           keep=string(),avoid=string(),
           engine=(['Seeded','Local Ollama'],dict(tooltip='Only used for generated details. Local Ollama requires Generate on Art Direction and Detailed or Extended length.'))),
          'optional':{'directions':('TOASTY_DIRECTION',),
                      'tags_input':('STRING',{'forceInput':True,'tooltip':'Connect natural_language from Tags to Natural Language. In populate, nonempty text replaces the typed idea for this run. Clear the tags or disconnect to use your typed idea.'}),
                      'wildcard_mode':(['populate','fixed','reproduce'],dict(default='populate',studio_wildcards=wildcard_tokens(),tooltip='populate expands Idea with its seed on each run. fixed uses the editable populated text. reproduce uses it once, then returns to populate. Art direction still applies.')),
                      'populated_text':('STRING',dict(default='',multiline=True,dynamicPrompts=False,tooltip='The resolved Idea before styling and LoRA triggers. Edit in fixed or reproduce.')),
                      'negative_prompt':('STRING',dict(default='',multiline=True,dynamicPrompts=False,
                          studio_negative_models=[name for name,preset in PRESETS.items() if preset[5]!=1 or name=='Qwen 2.1'],
                          studio_zero_negative=[name for name,preset in PRESETS.items() if preset[2]=='minimax'],
                          tooltip='Additional negative conditioning. Avoid filters Vary choices and generated details. CFG 1 skips negative guidance.'))},
          'hidden':dict(extra_pnginfo='EXTRA_PNGINFO',unique_id='UNIQUE_ID')}
 @classmethod
 def IS_CHANGED(cls,extra_pnginfo=None,unique_id=None,**kw):
  if kw.get('mode')==replay.FINAL_MODE:
   return json.dumps(canvas_text.locked(extra_pnginfo,unique_id,kw.get('idea')),sort_keys=True)
  return menu_version()
 def execute(self,extra_pnginfo=None,unique_id=None,**kw):
  # Native executed events are tied to this job, including cached results.
  # Send the choices as soon as the Idea is composed, before sampling.
  resolved={}
  expanded=[]
  result=self.run(_resolved=resolved,_expanded=expanded,**kw)
  choices=canvas_text.choices(kw.get('directions'),result[4])
  choices['selected']=resolved
  if kw.get('mode')==replay.FINAL_MODE:
   saved=canvas_text.locked(extra_pnginfo,unique_id,kw.get('idea'))
   if saved:
    choices=saved
    result=(*result[:4],saved['art'])
  ui={'studio_choices':[choices]}
  if expanded:ui['studio_populated']=expanded
  return {'ui':ui,'result':result}
 def run(self,tags_input=None,negative_prompt='',_resolved=None,**kw):
  legacy=kw.pop('converted_idea',None)
  if tags_input is None:tags_input=legacy
  if kw.get('mode')==replay.FINAL_MODE:
   return kw['idea'],negative_prompt,'Using the final prompt verbatim. Choose Auto to compose again.',kw['family'],canvas_text.VERBATIM
  if kw.get('wildcard_mode') in ('fixed','reproduce'):
   kw['idea']=kw.get('populated_text','')
   if not kw['idea'].strip():raise ValueError('Enter populated text or run Idea in populate mode first.')
  elif tags_input and tags_input.strip():kw['idea']=tags_input.strip()
  args=dict(kw,canvas_menus=canvas_choices());directions=dict(args.get('directions') or {});args['detail']=directions.pop('detail','');args['style_prompt']=directions.pop('style_prompt','') or '';args['directions']=directions
  resolved={} if _resolved is None else _resolved
  positive,negative,notes=compose(**args,resolved_direction=resolved)
  if negative_prompt.strip() and PRESETS[kw['family']][2]!='minimax':
   negative=', '.join(dict.fromkeys(part for part in (negative,negative_prompt.strip()) if part))
  return positive,negative,notes,kw['family'],canvas_text.describe(resolved)
class Size:
 CATEGORY='ToastyStudio'
 RETURN_TYPES=('INT','INT')
 RETURN_NAMES=('width','height')
 FUNCTION='run'
 @classmethod
 def INPUT_TYPES(cls):return {'required':{'family':('STRING',{'forceInput':True}),'aspect':(RATIOS,), 'megapixels':('FLOAT',dict(default=1.,min=.25,max=4.,step=.25))}}
 def run(self,family,aspect,megapixels):
  from .native_canvas import checked_size
  return checked_size(family,*dimensions(family,aspect,megapixels))
from .settings import family_settings
PRESETS={
 'MiniMax H3 Image': ('', '', 'minimax', '', 6, 1.0, 'euler', 'simple'),
 'Anima': ('', '', 'stable_diffusion', '', 30, 4.0, 'euler', 'simple'),
 'Krea 2': ('', '', 'krea2', '', 8, 1.0, 'euler', 'simple'),
 'Flux 1D': ('', '', 'flux', '', 20, 1.0, 'euler', 'simple'),
 'Flux 1 Kontext': ('', '', 'flux', '', 20, 1.0, 'euler', 'beta'),
 'Flux 2 Klein 9B Base': ('', '', 'flux2', '', 25, 4.0, 'euler', 'flux2'),
 'Flux 2 Klein 9B': ('', '', 'flux2', '', 4, 1.0, 'euler', 'flux2'),
 'ZImageBase': ('', '', 'lumina2', '', 25, 4.0, 'res_multistep', 'simple'),
 'ZImageTurbo': ('', '', 'lumina2', '', 8, 1.0, 'res_multistep', 'simple'),
 'Qwen 2509': ('', '', 'qwen_image', '', 24, 4.0, 'euler', 'simple'),
 'Qwen 2511': ('', '', 'qwen_image', '', 24, 4.0, 'euler', 'simple'),
 'Qwen 2.1': ('', '', 'qwen_image', '', 25, 1.0, 'euler', 'simple'),
 'MOSS Image Edit': ('', '', 'moss_image', '', 30, 4.0, 'euler', 'normal'),
 'Illustrious': ('', '', 'checkpoint', '', 26, 5.0, 'dpmpp_2m', 'karras'),
 'Pony': ('', '', 'checkpoint', '', 26, 5.0, 'dpmpp_2m', 'karras'),
 'NoobAI': ('', '', 'checkpoint', '', 26, 5.0, 'euler', 'normal'),
}
AUTO='Recipe default'
# Match ComfyUI's LoraLoader inputs for both Model and CLIP.
LORA_LIMIT=100.
# Native KSampler bounds. On Render only, 0 steps and -1 CFG inherit the recipe.
MAX_STEPS=10000
MAX_CFG=100.
def valid_steps(value):
 return type(value) is int and 1<=value<=MAX_STEPS
def valid_cfg(value):
 return type(value) in (int,float) and 0<=value<=MAX_CFG
def valid_strength(value):
 return -LORA_LIMIT<=value<=LORA_LIMIT
from . import inventory

def weights(force=False):
    return inventory.get(PRESETS, force)


def info(family, goal, medium):
    if family not in PRESETS:
        raise ValueError("Choose a supported Studio family before rendering.")
    _, _, kind, _, steps, cfg, sampler, scheduler = PRESETS[family]
    settings = family_settings(family)
    index = weights()
    models, encoders = index.families[family]
    def pick(field, group, candidates=()):
        name = settings.get(field) or (candidates[0] if len(candidates) == 1 else "")
        return index.resolve(group, name)
    values = dict(steps=steps, cfg=cfg, sampler=sampler, scheduler=scheduler)
    profiles = settings.get("profiles", {})
    for overrides in (settings, profiles.get(goal, {}), profiles.get(f"{goal}/{medium}", {})):
        values.update({k: overrides[k] for k in values if k in overrides})
    from .model_defaults import validate
    validate(values)
    recipe = dict(family=family, type=kind, model=pick("model", index.kinds[family], models),
                  encoder="", vae="", adapter=pick("adapter", "loras"), source="Family preset", **values)
    if kind != "checkpoint":
        recipe["vae"] = pick("vae", "vae")
        recipe["encoder"] = pick("encoder", "text_encoders", () if kind == "flux" else encoders)
    if kind == "flux":
        recipe["t5"] = pick("t5", "text_encoders", encoders)
    if goal in profiles or f"{goal}/{medium}" in profiles:
        recipe["source"] = f"Local profile · {goal} / {medium}"
    return recipe


def select(family, goal, medium, diffusion_model=AUTO, text_encoder=AUTO):
    r = info(family, goal, medium)
    index = weights()
    if diffusion_model != AUTO:
        r["model"] = diffusion_model
    if text_encoder != AUTO and r["type"] != "checkpoint":
        r["t5" if r["type"] == "flux" else "encoder"] = text_encoder
    fields = {"model": index.kinds[family]}
    if r["type"] != "checkpoint":
        fields.update(encoder="text_encoders", vae="vae")
    if r["type"] == "flux":
        fields["t5"] = "text_encoders"
    if r["adapter"]:
        fields["adapter"] = "loras"
    for field, group in fields.items():
        r[field] = index.require(group, r[field], family, field)
    return r

ATTENTION_WIDGET=(['Auto','SDPA','Sage 2','Sage 3'],{
 'default':'Auto',
 'tooltip':'Sage 3 uses Blackwell FP4 attention for Krea 2 and Anima. Other families, short sequences and masked attention use SDPA. Auto keeps ComfyUI’s selected attention backend. Choose SDPA to request PyTorch attention.'
})
SAGE3_FAMILIES=('Krea 2','Anima')

def sage3_function():
 from comfy.ldm.modules import attention
 lookup=getattr(attention,'get_attention_function',None)
 return lookup('sage3',None) if lookup else None

def sage3_available():
 import torch
 from comfy import model_management
 device=model_management.get_torch_device()
 return (device.type=='cuda' and torch.cuda.get_device_capability(device)[0]==12
         and sage3_function() is not None)

def resolve_attention(r,attention):
  r['attention']=attention
  import importlib.util,nodes
  if r['attention']=='Sage 2' and ('PathchSageAttentionKJ' not in nodes.NODE_CLASS_MAPPINGS or not importlib.util.find_spec('sageattention')):r['attention']='SDPA (fallback)'
  if r['attention']=='Sage 3' and (r['family'] not in SAGE3_FAMILIES or not sage3_available()):
   import logging
   logging.warning('Studio: Sage 3 unavailable for %s on this setup. Using SDPA.',r['family'])
   r['attention']='SDPA (fallback)'

def apply_attention(model,mode):
 if mode=='Sage 2':
  import nodes
  return nodes.NODE_CLASS_MAPPINGS['PathchSageAttentionKJ']().patch(model,'auto')[0]
 if mode=='Auto':return model
 if mode=='Sage 3':
  native=sage3_function()
  if native is None:raise RuntimeError('Sage 3 is unavailable. Choose SDPA or Auto.')
 elif mode in ('SDPA','SDPA (fallback)'):
  from comfy.ldm.modules.attention import attention_pytorch
  native=attention_pytorch
 else:raise ValueError('Choose a supported attention mode.')
 # Apply the override only to this clone, leaving other jobs unchanged.
 def override(original,*args,**kwargs):
  return native(*args,**kwargs)
 patched=model.clone()
 patched.model_options['transformer_options']['optimized_attention_override']=override
 return patched

class Recipe:
 CATEGORY='ToastyStudio'
 FUNCTION='run'
 RETURN_TYPES=('TOASTY_RECIPE','STRING')
 RETURN_NAMES=('recipe','settings')
 @classmethod
 def INPUT_TYPES(cls):
  files=weights(force=True).names
  groups=(("diffusion_models","checkpoints"),("text_encoders",))
  values=lambda i:([AUTO]+sorted({name for group in groups[i] for name in files[group].values()},key=str.casefold),)
  return {'optional':dict(diffusion_model=values(0),text_encoder=values(1),lora_stack=string('[]')),'required':dict(family=('STRING',{'forceInput':True}),goal=(['Preset','Quality','Balanced','Speed'],),medium=(['photo','anime','art'],),attention=ATTENTION_WIDGET,lora_search=string(),strength=('FLOAT',dict(default=.65,min=-LORA_LIMIT,max=LORA_LIMIT,step=.05)))}
 def run(self,family,goal,medium,attention,lora_search,strength,diffusion_model=AUTO,text_encoder=AUTO,lora_stack='[]'):
  r=select(family,goal,medium,diffusion_model,text_encoder)
  resolve_attention(r,attention)
  if lora_search.strip():
   names=[n for n in __import__('folder_paths').get_filename_list('loras') if lora_search.strip().lower() in n.lower()]
   if len(names)!=1:raise ValueError('LoRA must match exactly one file in the registered LoRA directories. Matches: '+str(len(names))+' '+str(names[:3]))
   if names[0]==r.get('adapter'):raise ValueError('This LoRA is already the configured adapter.')
   if not valid_strength(strength):raise ValueError('Invalid LoRA strength.')
   r.update(lora=names[0],strength=strength)
  if lora_stack and lora_stack!='[]':
   items=json.loads(lora_stack)
   if not isinstance(items,list):raise ValueError('Expected a list of LoRAs')
   valid=set(__import__('folder_paths').get_filename_list('loras'))
   used={r.get('adapter'),r.get('lora')};stack=[]
   for item in items:
    if not isinstance(item,dict):raise ValueError('Each LoRA entry must be an object.')
    if not item.get('enabled',True):continue
    file=item.get('name')
    if not isinstance(file,str) or not file:raise ValueError('Each enabled LoRA needs a filename.')
    try:strength=float(item.get('strength',1.));clip=float(item.get('clip',0))
    except (TypeError,ValueError,OverflowError) as error:raise ValueError('Use numeric LoRA strengths.') from error
    if file not in valid:raise ValueError('Check LoRA path for '+file)
    if file in used:raise ValueError('Duplicate LoRA or automatic recipe adapter '+file)
    if not (valid_strength(strength) and valid_strength(clip)):raise ValueError(f'Use LoRA strengths from -{LORA_LIMIT:g} to +{LORA_LIMIT:g}')
    stack.append(dict(name=file,strength=strength,clip=clip));used.add(file)
   r['loras']=stack
  return r,json.dumps(r,ensure_ascii=False,indent=2)
class ModelRecipe(Recipe):
 @classmethod
 def INPUT_TYPES(cls):
  v=super().INPUT_TYPES()
  for key in ['lora_search','strength']:v['required'].pop(key)
  v['optional'].pop('lora_stack')
  return v
 def run(self,family,goal,medium,attention,diffusion_model=AUTO,text_encoder=AUTO):
  return super().run(family,goal,medium,attention,'',0,diffusion_model,text_encoder)
class Direction:
 CATEGORY='ToastyStudio'
 RETURN_TYPES=('TOASTY_DIRECTION',)
 RETURN_NAMES=('directions',)
 FUNCTION='run'
 @classmethod
 def INPUT_TYPES(cls):
  # Only sort the UI. Vary must draw from the original seeded pools in composition order.
  menus=canvas_choices()
  fields=sorted(menus,key=lambda k:(k!='style_position',k.casefold()))
  ordered={key:(['Bypass','Vary',*sorted((v for v in menus[key][2:] if v.casefold() not in ('as written','bypass','vary')),key=str.casefold)],) for key in fields}
  return {'required':{**ordered,'detail':string('',True)},
          'optional':{
           'style_prompt':('STRING',dict(forceInput=True,tooltip='Connect a library style here. A nonempty descriptor takes priority over style.')),
           'auto_details':(['Bypass','Generate'],dict(default='Bypass',tooltip='Bypass adds only the directions you select. Generate also fills in unspecified details such as framing, scene and lighting, using Variation, Length and Engine on Idea.')),
           'subject':(SUBJECTS,dict(default='Auto',display_name='Subject',studio_detection=DETECTION,tooltip='Filter Art direction and the connected Krea 2 library. Auto reads Idea and Keep. Android preserves chest contours and adds a smooth, featureless pelvic plate. Unrestricted disables filtering.'))}}
 @classmethod
 def VALIDATE_INPUTS(cls,**kw):
  if kw.get('subject') not in (None,*SUBJECTS):return 'Choose a valid Subject.'
  # Saved graphs may retain a literal choice removed from a newer menu.
  for k,value in kw.items():
   if k!='style_prompt':
    if not isinstance(value,str) or '\0' in value:return 'Invalid Art direction text for '+k
  return True
 @classmethod
 def IS_CHANGED(cls,**kw):return menu_version()
 def run(self,**kw):return (split_framing(kw),)

def upgrade_direction_inputs(payload):
 # Old API prompts bypass the frontend's saved-widget migration.
 graph=payload.get('prompt')
 if isinstance(graph,dict):
  for node in graph.values():
   if isinstance(node,dict) and node.get('class_type')=='XStudioPrompt':
    args=node.get('inputs')
    if isinstance(args,dict) and 'converted_idea' in args:
     args.setdefault('tags_input',args.pop('converted_idea'))
   if isinstance(node,dict) and node.get('class_type')=='XStudioDirection':
    args=node.get('inputs')
    if isinstance(args,dict) and 'framing' in args:
     node['inputs']=split_framing(args)
  style_library.link_subjects(graph)
 return payload

def install_canvas_handlers():
 import sys
 server=getattr(getattr(sys.modules.get('server'),'PromptServer',None),'instance',None)
 if server is not None and not getattr(server,'toasty_canvas_handlers',False):
  from .native_canvas import align_sweep_preview
  server.add_on_prompt_handler(upgrade_direction_inputs)
  server.add_on_prompt_handler(replay.prepare_final_prompt)
  server.add_on_prompt_handler(align_sweep_preview)
  server.add_on_prompt_handler(canvas_text.capture_inputs)
  server.toasty_canvas_handlers=True

class Lookbook:
 CATEGORY='ToastyStudio'
 RETURN_TYPES=('STRING','STRING')
 RETURN_NAMES=('triggers','selection')
 FUNCTION='run'
 @classmethod
 def INPUT_TYPES(cls):return {'required':{'lora_stack_json':string('[]',True)}}
 def run(self,lora_stack_json):
  import nodes,inspect,folder_paths
  loader=nodes.NODE_CLASS_MAPPINGS.get('Orion4DModelOnlyLoRAStack')
  orion=inspect.getmodule(loader) if loader else None
  if not all(callable(getattr(orion,k,None)) for k in ('_parse_stack_state','_resolve_trigger_data')):
   raise ValueError('Install or update Orion4D Model Only LoRA Stack and restart ComfyUI to use the prompt palette.')
  rows,on=orion._parse_stack_state(lora_stack_json)
  selected=[];words=[]
  for row in rows if on else []:
   if not row.get('enabled',True)or not row.get('name'):continue
   name=row['name'];path=folder_paths.get_full_path('loras',name)
   if not path:raise ValueError('Missing LoRA '+name)
   selected.append(name+'  × '+str(row.get('strength',1.)))
   trigger=row.get('trigger_text')
   words.append(trigger if isinstance(trigger,str) else orion._resolve_trigger_data(path)[0])
  return ', '.join(filter(None,words)),'\n'.join(selected)or 'No LoRAs selected'
class Finish:
 CATEGORY='ToastyStudio'
 FUNCTION='run'
 RETURN_TYPES=('STRING',)
 RETURN_NAMES=('prompt',)
 @classmethod
 def INPUT_TYPES(cls):return {'required':{'prompt':('STRING',{'forceInput':True}),'triggers':('STRING',{'forceInput':True}),'include_triggers':('BOOLEAN',{'default':True})}}
 def run(self,prompt,triggers,include_triggers):return (add_triggers(prompt,triggers)if include_triggers else prompt,)
def load_components(r):
 import nodes
 if r.get('bundled',r['type']=='checkpoint'):
  model,clip,vae=nodes.CheckpointLoaderSimple().load_checkpoint(r['model'])
  if clip is None or vae is None:raise ValueError('This checkpoint requires a separate encoder or VAE.')
  return model,clip,vae
 if r.get('model_root')=='checkpoints':
  # A connected loader may use standalone weights in the checkpoints folder.
  import comfy.sd,folder_paths
  model=comfy.sd.load_diffusion_model(folder_paths.get_full_path_or_raise('checkpoints',r['model']))
 else:
  from .sweep import load_diffusion
  model=load_diffusion(r['model'])[0]
 clip=nodes.DualCLIPLoader().load_clip(r['encoder'],r['t5'],'flux')[0] if r['type']=='flux' else nodes.CLIPLoader().load_clip(r['encoder'],r['type'])[0]
 return model,clip,nodes.VAELoader().load_vae(r['vae'])[0]

class Weights:
 # A separate node lets ComfyUI manage eviction and re-use unchanged loaders.
 CATEGORY='ToastyStudio'
 FUNCTION='run'
 RETURN_TYPES=('TOASTY_WEIGHTS','MODEL','CLIP')
 RETURN_NAMES=('weights','model','clip')
 @classmethod
 def INPUT_TYPES(cls):return {'required':{'recipe':('TOASTY_RECIPE',)}}
 def run(self,recipe):
  import nodes
  r=dict(recipe);typ=r['type']
  model,clip,vae=load_components(r)
  if r['adapter']:
   r['adapter_strength']=1.
   model=nodes.LoraLoaderModelOnly().load_lora_model_only(model,r['adapter'],r['adapter_strength'])[0]
  if r.get('lora'):model,clip=nodes.LoraLoader().load_lora(model,clip,r['lora'],r['strength'],r['strength'])
  for item in r.get('loras',[]):
   model,clip=nodes.LoraLoader().load_lora(model,clip,item['name'],item['strength'],item['clip'])
  model=apply_attention(model,r['attention'])
  if typ=='lumina2':
   from comfy_extras import nodes_model_advanced as adv
   model=adv.ModelSamplingAuraFlow().patch(model,3.)[0]
  return ((recipe,model,clip,vae),model,clip)
class Render:
 CATEGORY='ToastyStudio'
 FUNCTION='run'
 RETURN_TYPES=('IMAGE','STRING')
 RETURN_NAMES=('image','record')
 @classmethod
 def INPUT_TYPES(cls):
  import comfy.samplers as cs
  samplers=[AUTO,*cs.KSampler.SAMPLERS]
  schedules=list(dict.fromkeys([AUTO,*cs.KSampler.SCHEDULERS,'flux2']))
  return {'required':dict(recipe=('TOASTY_RECIPE',),positive=('STRING',{'forceInput':True}),negative=('STRING',{'forceInput':True}),width=('INT',{'forceInput':True}),height=('INT',{'forceInput':True}),seed=seed(),steps_override=('INT',dict(default=0,min=0,max=MAX_STEPS,tooltip='0 uses the recipe step count.'))), 'optional':dict(reference=('IMAGE',),weights=('TOASTY_WEIGHTS',),stacked_model=('MODEL',),stacked_clip=('CLIP',),sampler_override=(samplers,),scheduler_override=(schedules,),cfg_override=('FLOAT',dict(default=-1.,min=-1.,max=MAX_CFG,step=.1,round=.01,tooltip='-1 uses the recipe CFG. Enter 0 to 100 to override.'))),'hidden':{'extra_pnginfo':'EXTRA_PNGINFO','prompt':'PROMPT','unique_id':'UNIQUE_ID'}}
 def run(self,recipe,positive,negative,width,height,seed,steps_override,reference=None,extra_pnginfo=None,weights=None,stacked_model=None,stacked_clip=None,prompt=None,unique_id=None,sampler_override=AUTO,scheduler_override=AUTO,cfg_override=-1.,match_reference=True):
  import nodes,comfy.samplers,torch,comfy.utils
  start=time.perf_counter()
  r=dict(recipe);f=r['family'];typ=r['type'];steps=steps_override or r['steps']
  if typ in ('flux','flux2','moss_image'):
   from comfy_extras import nodes_flux as flux
  if f in ('Qwen 2509','Qwen 2511','Qwen 2.1'):
   from comfy_extras import nodes_qwen as qwen
  if typ=='moss_image':
   from comfy_extras import nodes_moss_image as moss
  if f=='Flux 1 Kontext' or (typ=='flux2' and reference is not None):
   from comfy_extras import nodes_edit_model as edit
  if cfg_override!=-1.:r['cfg']=cfg_override
  if not valid_steps(steps):raise ValueError(f'Steps must be a whole number from 1 to {MAX_STEPS}.')
  if not valid_cfg(r['cfg']):raise ValueError(f'CFG must be from 0 to {MAX_CFG:g}. Use -1 for the recipe.')
  if sampler_override!=AUTO:r['sampler']=sampler_override
  if scheduler_override!=AUTO:r['scheduler']=scheduler_override
  if r['sampler'] not in comfy.samplers.KSampler.SAMPLERS:raise ValueError('Unknown sampler. Check the sampler name in ToastyStudio settings.')
  if r['scheduler']!='flux2' and r['scheduler'] not in comfy.samplers.KSampler.SCHEDULERS:raise ValueError('Unknown scheduler. Check the scheduler name in ToastyStudio settings.')
  if r['scheduler']=='flux2' and typ!='flux2':raise ValueError('The flux2 schedule requires a Flux 2 model.')
  if f in EDIT and reference is None:raise ValueError('Select the Studio Edit workflow and load a source image.')
  if reference is not None and f not in EDIT_CAPABLE:raise ValueError('Use Studio Create for this family. The selected preset cannot use an edit reference.')
  from .native_canvas import checked_size, sampling_size
  checked_size(f,width,height)
  if reference is not None and match_reference:
   ratio=f'{reference.shape[2]}:{reference.shape[1]}'
   width,height=checked_size(f,*dimensions(f,ratio,width*height/1e6))
  # Keep the requested size in the recipe and replay. Align only the sampler inputs.
  sample_w,sample_h=sampling_size(f,width,height)
  dx,dy=sample_w-width,sample_h-height
  left,top=dx//2,dy//2
  if reference is not None:
   pixels=comfy.utils.common_upscale(reference[:1].movedim(-1,1),width,height,'lanczos','disabled' if match_reference else 'center')
   if dx or dy:
    pixels=torch.nn.functional.pad(pixels,(left,dx-left,top,dy-top),mode='replicate')
   reference=pixels.movedim(1,-1)
  if weights is None:weights=Weights().run(recipe)[0]
  if weights[0]!=recipe:raise ValueError('Connect the same Studio recipe to Load and Render.')
  _,model,clip,vae=weights
  if r.get('lora') and 'strength' in r:
   main=dict(name=r['lora'],strength=r['strength'],clip=r['strength'])
   r['loras']=[main,*r.get('loras',[])]
  if stacked_model is not None:
   model=stacked_model
   lora_records.record_model(r,model,prompt,unique_id,extra_pnginfo)
  if stacked_clip is not None:clip=stacked_clip
  if r.get('loras'):r['lora']=', '.join(x['name'] for x in r['loras'])
  if r['adapter']:r['adapter_strength']=1.
  r['mode']='Edit' if reference is not None else 'Create'
  r['load_seconds_this_run']=round(time.perf_counter()-start,3)
  encoded_at=time.perf_counter()
  if typ in ('flux2','moss_image'):latent=flux.EmptyFlux2LatentImage.execute(sample_w,sample_h,1)[0]
  elif typ!='minimax' and f!='Qwen 2.1':latent=nodes.EmptyLatentImage().generate(sample_w,sample_h,1)[0]
  if f=='Krea 2' and reference is not None:
   from .krea_edit import condition_reference
   pos,neg=condition_reference(clip,vae,reference,positive,negative,r['cfg'])
   r['reference_method']='Krea 2 · Qwen3-VL + indexed VAE latent'
  elif typ=='minimax':
   from comfy_extras.nodes_minimax_h3 import MiniMaxH3ImageConditioning
   if reference is not None and '<Picture' not in positive:positive='Edit <Picture 1>. '+positive
   pos,latent=MiniMaxH3ImageConditioning.execute(clip,positive,sample_w,sample_h,vae,{'image_1':reference} if reference is not None else {}).result
   neg=nodes.ConditioningZeroOut().zero_out(pos)[0]
  elif f=='Qwen 2.1':
   pos,neg,latent=qwen.TextEncodeQwenImage21.execute(clip,positive,negative,vae,0,{'image_1':reference} if reference is not None else {}).result
   if reference is None:
    samples=latent['samples']
    latent=dict(latent,samples=samples.new_zeros((*samples.shape[:-2],sample_h//16,sample_w//16)))
  elif f in ('Qwen 2509','Qwen 2511'):
   pos,neg=[qwen.TextEncodeQwenImageEditPlus.execute(clip,x,vae,reference)[0] for x in (positive,negative)]
  elif typ=='moss_image':
   pos,neg=[moss.TextEncodeMOSSImageEdit.execute(clip,x,'Moss-Image-Edit',{'image_1':reference},vae)[0] for x in (positive,negative)]
  else:
   pos=nodes.CLIPTextEncode().encode(clip,positive)[0]
   neg=nodes.CLIPTextEncode().encode(clip,negative)[0] if r['cfg']!=1 else nodes.ConditioningZeroOut().zero_out(pos)[0]
   if typ=='flux':
    pos=flux.FluxGuidance.execute(pos,3.5)[0]
    if f=='Flux 1 Kontext':pos=edit.ReferenceLatent.execute(pos,{'samples':vae.encode(reference[:,:,:,:3])})[0]
  if typ=='flux2' and reference is not None:
   ref_latent=nodes.VAEEncode().encode(vae,reference)[0]
   pos,neg=[edit.ReferenceLatent.execute(c,ref_latent)[0] for c in (pos,neg)]
  if r.get('source')=='ComfyUI canvas' and unique_id is not None:
   r['render_id']=str(unique_id)
   r.update(positive=positive,negative=negative,seed=seed,width=width,height=height,steps=steps)
   replay.publish(r,prompt)
  sampled_at=time.perf_counter()
  r['encode_seconds']=round(sampled_at-encoded_at,3)
  if r['scheduler']=='flux2':
   from comfy_extras import nodes_custom_sampler as custom
   sigmas=flux.Flux2Scheduler.execute(steps,sample_w,sample_h)[0]
   samples=custom.SamplerCustom.execute(model,True,seed,r['cfg'],pos,neg,comfy.samplers.sampler_object(r['sampler']),sigmas,latent)[0]
  else:samples=nodes.KSampler().sample(model,seed,steps,r['cfg'],r['sampler'],r['scheduler'],pos,neg,latent,1.)[0]
  decoded_at=time.perf_counter()
  r['sample_seconds']=round(decoded_at-sampled_at,3)
  img=nodes.VAEDecode().decode(vae,samples)[0]
  if dx or dy:
   img=img[:,top:top+height,left:left+width,:].contiguous()
  if not torch.isfinite(img).all() or not torch.isfinite(samples['samples']).all():raise ValueError('Invalid pixels or latents. Retry with the preset.')
  r['decode_seconds']=round(time.perf_counter()-decoded_at,3)
  r.update(positive=positive,negative=negative,seed=seed,width=width,height=height,steps=steps,seconds=round(time.perf_counter()-start,3))
  # The Save node embeds its connected record. Do not mutate metadata shared with sibling branches.
  return img,json.dumps(r,ensure_ascii=False,indent=2)
class Save:
 CATEGORY='ToastyStudio'
 FUNCTION='run'
 OUTPUT_NODE=True
 RETURN_TYPES=()
 @classmethod
 def IS_CHANGED(cls,**kwargs):return OutputPath.IS_CHANGED()
 @classmethod
 def INPUT_TYPES(cls):
  preview=('STRING',{'forceInput':True,'tooltip':'Studio automatically records this text from the connected Idea when left unwired.'})
  return {'required':dict(image=('IMAGE',),record=('STRING',{'forceInput':True})),
          'optional':dict(output_folder=OUTPUT_WIDGET,output_path=output_folders.PATH_WIDGET,studio_notes=preview,studio_direction=preview,
             embed_metadata=('BOOLEAN',dict(default=True,tooltip='Turn off to omit prompt, workflow and recipe data from this PNG. Job history and other savers are unchanged.'))),
          'hidden':{'prompt':'PROMPT','extra_pnginfo':'EXTRA_PNGINFO'}}
 def run(self,image,record,prompt=None,extra_pnginfo=None,output_folder='General',output_path='',studio_notes=None,studio_direction=None,embed_metadata=True):
  import nodes
  try:r=json.loads(record)
  except (TypeError,ValueError) as error:raise ValueError('Connect the record output from Render or Canvas sampler.') from error
  if not isinstance(r,dict) or r.get('family') not in FAMILIES or type(r.get('seed')) is not int:
   raise ValueError('Expected a Studio render record with a supported family and an integer seed.')
  r['output_folder']=output_folder
  r['output_path']=output_folders.path_template(output_folder,output_path)
  prefix=output_folders.save_prefix(output_folder,r['family'],r['output_path'])
  if not embed_metadata:
   # Bypass every metadata path, including LoRA parameters and sweep filenames.
   folder=prefix.rsplit('/',1)[0]
   return nodes.SaveImage().save_images(image,folder+'/Image',None,None)
  if r.get('sweep'):
   from .sweep import filename_part
   prefix+='_'+filename_part(r)
  prefix+='_'+str(int(r['seed']))+'_'+str(image.shape[2])+'x'+str(image.shape[1])
  # Match the API prompt to the resolved Explorer widgets in the PNG.
  # Copy only changed nodes, preserving the queued graph and its cache keys.
  saved_prompt=prompt.copy() if prompt else prompt
  for key,selection in (extra_pnginfo or {}).get('neons_resolved',{}).items():
   entry=(prompt or {}).get(key,{})
   if entry.get('class_type') not in ('NeonsStyleExplorer2','NeonsStyleExplorer2Encode'):continue
   inputs=entry['inputs']
   fixed={k:v for k,v in selection.items() if k in ('styles','lighting','palette','camera','mood','format','finish') and isinstance(inputs.get(k),str)}
   saved_prompt[key]={**entry,'inputs':{**inputs,**fixed}}
  metadata=canvas_text.for_save(extra_pnginfo,r,prompt,studio_notes,studio_direction)
  result=lora_records.save_studio(nodes.SaveImage(),image,prefix,saved_prompt,metadata,r)
  if r.get('render_id') and result.get('ui',{}).get('images'):
   result['ui']['studio_replay']=[replay.snapshot(r,prompt)]
   preview=(metadata or {}).get('workflow',{}).get('extra',{}).get(canvas_text.KEY)
   if preview and preview.get('direction'):
    result['ui']['studio_choices']=[preview['direction']]
  if output_folder=='General' and result.get('ui',{}).get('images') and (extra_pnginfo or {}).get('studio_desk'):
   try:
    from .neon_previews import capture
    capture(image,r,extra_pnginfo)
   except Exception:
    import logging
    logging.exception('Studio saved the image but could not add the Neon preview.')
  return result
NODE_CLASS_MAPPINGS={'XStudioPrompt':Prompt,'XStudioSize':Size,'XStudioRecipe':Recipe,'XStudioRender':Render,'XStudioSave':Save,'XStudioWeights':Weights}
NODE_DISPLAY_NAME_MAPPINGS=dict(zip(NODE_CLASS_MAPPINGS,['Studio • Idea','Studio • Size','Studio • Model and sampling','Studio • Render','Studio • Save with recipe','Studio • Load model and encoder']))
NODE_CLASS_MAPPINGS['XStudioTagsToNaturalLanguage']=TagsToNaturalLanguage
NODE_DISPLAY_NAME_MAPPINGS['XStudioTagsToNaturalLanguage']='Studio • Tags to Natural Language'
NODE_CLASS_MAPPINGS['XStudioOutputPath']=OutputPath
NODE_DISPLAY_NAME_MAPPINGS['XStudioOutputPath']='Studio • Output path'

NODE_CLASS_MAPPINGS.update(XStudioDirection=Direction,XStudioModelRecipe=ModelRecipe,XStudioLookbook=Lookbook,XStudioFinish=Finish)
NODE_DISPLAY_NAME_MAPPINGS.update(XStudioDirection='Studio • Art direction',XStudioModelRecipe='Studio • Model and sampling v2',XStudioLookbook='Studio • Orion4D prompt palette',XStudioFinish='Studio • Trigger words')

from .native_canvas import CanvasRender,Resolution
NODE_CLASS_MAPPINGS.update(XStudioCanvasRender=CanvasRender,XStudioResolution=Resolution)
NODE_DISPLAY_NAME_MAPPINGS.update(XStudioCanvasRender='Studio / Canvas sampler',XStudioResolution='Studio / Resolution')

from . import style_library
NODE_CLASS_MAPPINGS['XStudioKreaLibrary']=style_library.KreaLibrary
NODE_DISPLAY_NAME_MAPPINGS['XStudioKreaLibrary']='Krea 2 Style Library (ToastyStudio)'

from . import create_defaults


from .sweep import CheckpointSweep
NODE_CLASS_MAPPINGS['XStudioCheckpointSweep']=CheckpointSweep
NODE_DISPLAY_NAME_MAPPINGS['XStudioCheckpointSweep']='Studio / Checkpoint Sweep (Model Only)'

from .descriptions import DESCRIPTIONS
for _key, _node in NODE_CLASS_MAPPINGS.items():
    _node.DESCRIPTION = DESCRIPTIONS[_key]


def activate(key):
    # Shared handlers are installed once even when several nodes use them.
    if key == 'XStudioKreaLibrary':
        style_library.install()
    if key in {'XStudioCanvasRender', 'XStudioCheckpointSweep'}:
        create_defaults.install()
    if key == 'XStudioPrompt':
        from . import idea_import
        idea_import.install()
    if key in {'XStudioDirection','XStudioPrompt','XStudioCanvasRender','XStudioSave'}:
        install_canvas_handlers()
    if key in {'XStudioSave','XStudioOutputPath'}:
        from .settings import SETTINGS
        if SETTINGS.get('extend_savers') is True:
            output_folders.install()
