"""Seeded art direction. Only the explicit Local mode contacts loopback Ollama."""
from pathlib import Path
from .settings import ollama as ollama_settings, directory
import random, json, http.client, re, math, hashlib, sys
from .subjects import resolve, compatible, android_shell, ANDROID_NEGATIVE, filtered_style
from .direction import choose,DIRECTIONS,LABELS
try:
    import folder_paths
    BASE = Path(folder_paths.base_path)
except ImportError:
    BASE = Path(__file__).resolve().parents[3]
FAMILIES=['Flux 1D','Flux 1 Kontext','Flux 2 Klein 9B Base','Flux 2 Klein 9B','ZImageBase','ZImageTurbo','Qwen 2509','Qwen 2511','Qwen 2.1','Anima','Krea 2','MOSS Image Edit','MiniMax H3 Image','Illustrious','NoobAI','Pony']
EDIT={'Flux 1 Kontext','Qwen 2509','Qwen 2511','MOSS Image Edit'}
KLEIN={'Flux 2 Klein 9B Base','Flux 2 Klein 9B'}
EDIT_CAPABLE=EDIT|KLEIN|{'MiniMax H3 Image','Qwen 2.1','Krea 2'}
TAGS={'Illustrious','NoobAI','Pony'}
RATIOS=['1:1','4:5','3:4','2:3','9:16','5:4','4:3','3:2','16:9','21:9']
STYLES=['As written','Photography','Cinema','Ink and wash','Anime','Manga color','Oil painting','Graphic poster','Architecture','Product','Surprise me']
# A setting, material and detail form one scene. Never sample them independently.
SCENES=[
('a hilltop observatory','oxidized copper and slate','a partially open dome frames a narrow slice of sky'),
('a working letterpress studio','walnut, paper and ink','fresh prints hang from a line in soft focus'),
('a glasshouse after rain','ribbed glass and iron','condensation beads trace the curve of a pane'),
('a tidal causeway','wet slate and pale sea foam','a ribbon of shallow water catches a broken reflection'),
('an old rail terminal','dark tile and brushed brass','repeating arches recede toward the platform'),
('a rooftop garden','sun-bleached timber and linen','leaves cast small irregular shadows across a bench'),
('a ceramics workshop','terracotta and chalky plaster','a row of glazed cups softens into the distance'),
('a quiet canal','brick and weathered stone','reflections stretch into wavering bands'),
('a wind-carved canyon','layered sandstone and fine sand','a narrow path traces the base of the wall'),
('a mountain library','oiled oak and worn leather','a tall window reveals a distant ridge'),
('a neighborhood market','woven baskets and canvas','folds of an awning repeat across the background'),
('a forest footbridge','fern fronds and damp cedar','a thin mist settles between the trunks'),
('a repair shop','painted steel and worn rubber','a shallow tray holds a few brass parts'),
('a small harbor','salt-stained wood and heavy rope','a mooring line cuts across the far edge of the frame'),
('a winter garden','frosted glass and pale limestone','faint frost crystals soften the edges of the panes'),
('a modern gallery','smooth concrete and white oak','a single doorway frames a second quiet room')]
MEDIA={
'As written':'a clear silhouette, restrained peripheral detail and a readable focal point',
'Photography':'a natural photograph with measured exposure, realistic textures and a gradual falloff in sharpness',
'Cinema':'a cinematic still with motivated lighting, controlled contrast and subtle film grain',
'Ink and wash':'an ink and wash illustration with broken contours, transparent pigment and paper grain',
'Anime':'an anime illustration with confident line weight, distinct shadow shapes and painted background layers',
'Manga color':'colored manga with preserved black contours, flat color groups and sparse screentone shadows',
'Oil painting':'an oil painting with broad shadow masses, visible bristle marks and selective impasto',
'Graphic poster':'a graphic poster with bold silhouettes, clean negative space and a limited color separation',
'Architecture':'an architectural study with straight verticals, accurate perspective and readable material transitions',
'Product':'a product photograph with a seamless background, crisp contours and a defined contact shadow'}
LAYOUT=['centered framing with breathing room around the subject','an off-center composition with a quiet opposite third','a low viewpoint with layered depth','eye-level framing with a clean contour against the background','a slightly elevated view with a deliberate diagonal']
FINISH=['Repeat a small accent color near the focal point.','Let the brightest edge describe the silhouette.','Keep the highest contrast at the point of interest.','Separate the foreground, middle distance and background through tone.','Use fine texture sparingly where the eye should settle.']
GUIDE={
'Flux 1D':'Describe spatial relationships in continuous prose.','Flux 1 Kontext':'Change only the specified region and match the original perspective.',
'Flux 2 Klein 9B Base':'Describe material, composition and light in distinct clauses.','Flux 2 Klein 9B':'Lead with the subject and use a compact description.',
'ZImageBase':'Emphasize materials and plausible light.','ZImageTurbo':'Use one direct composition and a simple palette.',
'Qwen 2509':'Keep the shape and placement of unrelated objects unchanged.','Qwen 2511':'Match the source geometry, identity and relative scale.',
'Qwen 2.1':'Keep literal text in quotation marks and describe its placement.',
'Anima':'Use a concise subject followed by visual attributes.','Krea 2':'Use one readable focal point and concrete visual texture.',
'MOSS Image Edit':'Keep the original crop, boundaries and perspective intact.',
'MiniMax H3 Image':'Describe one still moment with a clear foreground and background.',
'Illustrious':'Use short comma-separated tags in subject-first order.','NoobAI':'Use concise attribute tags grouped by subject and scene.',
'Pony':'Use short comma-separated subject and scene tags.'}
def automatic_grid(family):
 if not family:return 8
 return 32 if 'Klein' in family or family in ('Krea 2','MiniMax H3 Image','Qwen 2.1') else 16
def dimensions(family,ratio,mp,step=None):
 a,b=map(int,ratio.split(':'))
 if step is None:step=automatic_grid(family)
 w=math.sqrt(mp*1000000*a/b); return tuple(max(step,round(x/step)*step) for x in (w,w*b/a))
WILDCARD_KEY = re.compile(r'[a-zA-Z0-9_,/ -]{1,192}')


def valid_key(name):
 return bool(WILDCARD_KEY.fullmatch(name)) and all(name.split('/')) and '__' not in name


def impact_cache():
 # Impact Pack is optional. Only use a compatible, already registered module.
 module=sys.modules.get('impact.wildcards')
 if all(callable(getattr(module,k,None)) for k in ('get_wildcard_list','get_wildcard_value','process')):
  return module


def wildcard_tokens():
 """Offer only usable tokens, never filesystem paths or list contents."""
 root=directory('wildcards',BASE/'wildcards')
 tokens=set()
 try:
  for path in root.glob('*.txt'):
   name=path.stem
   if (len(name)<=80 and ',' not in name and valid_key(name) and not path.is_symlink()
       and path.is_file() and path.stat().st_size<=1024*1024):
    tokens.add(f'__{name}__')
 except OSError:
  pass
 impact=impact_cache()
 if impact:
  tokens.update(t for t in impact.get_wildcard_list() if isinstance(t,str) and
                t.startswith('__') and t.endswith('__') and valid_key(t[2:-2]))
 return sorted(tokens,key=str.casefold)


def impact_wildcard(name,rng):
 # Only resolve exact keys from Impact's cache. Folder names never become file paths.
 impact=impact_cache()
 token=f'__{name}__'
 if impact is None or token not in impact.get_wildcard_list():
  raise ValueError('Missing wildcard '+name)
 values=impact.get_wildcard_value(name)
 if not values:raise ValueError('Empty wildcard '+name)
 # Impact's token matcher excludes commas even though some YAML keys contain them.
 text=rng.choice(values) if ',' in name else token
 state=random.getstate()
 try:
  value=impact.process(text,seed=rng.getrandbits(63)).strip()
 finally:
  random.setstate(state)
 if not value or '__' in value:raise ValueError('Could not expand wildcard '+name)
 return value

def wildcard(name,rng,fallback,stack=()):
 if len(stack)>=5 or name in stack or not valid_key(name):
  raise ValueError('Invalid or recursive wildcard '+name)
 if '/' in name or ',' in name or len(name)>80:return impact_wildcard(name,rng)
 root=directory('wildcards',BASE/'wildcards').resolve();p=(root/(name+'.txt')).resolve()
 if p.parent!=root or (p.is_file() and p.stat().st_size>1024*1024):
  raise ValueError('Invalid wildcard '+name)
 if not p.is_file():
  if fallback:return fallback
  return impact_wildcard(name,rng)
 lines=[x.strip() for x in p.read_text('utf-8-sig',errors='replace').splitlines() if x.strip() and not x.strip().startswith(('#','//')) and len(x)<320]
 if not lines:
  if fallback:return fallback
  raise ValueError('Empty wildcard '+name)
 return expand(rng.choice(lines),rng,stack+(name,))
MAX_WILDCARDS=6
MAX_WILDCARD_CHARS=1200
def expand(text,rng,stack=()):
 # The limit applies only to text supplied by wildcard lists, never to the input around it.
 if '__' not in text:return text
 inserted=count=0
 def substitute(match):
  nonlocal inserted,count
  count+=1
  if count>MAX_WILDCARDS:
   raise ValueError(f'Use at most {MAX_WILDCARDS} wildcards in one field.')
  value=wildcard(match[1],rng,None,stack)
  inserted+=len(value)
  if inserted>MAX_WILDCARD_CHARS:
   raise ValueError(f'Wildcards added {inserted:,} characters (limit {MAX_WILDCARD_CHARS:,}). Use fewer or shorter wildcard entries.')
  return value
 out=re.sub(r'__([a-zA-Z0-9_,/ -]+?)__',substitute,text)
 if '__' in out:raise ValueError('Check wildcard spelling. Enter a list name between two pairs of underscores.')
 return out
def local_phrases(instr,data,fields,seed,*,context=2048,limit=144,temperature=.66):
 """Request a small structured response from Studio's existing loopback model."""
 schema={'type':'object','properties':{k:{'type':'string'} for k in fields},'required':fields,'additionalProperties':False}
 model,port=ollama_settings()
 c=http.client.HTTPConnection('127.0.0.1',port,timeout=45)
 try:
  body=dict(model=model,system=instr,prompt=json.dumps(data),stream=False,format=schema,keep_alive=0,options=dict(seed=seed%2147483647,num_ctx=context,num_predict=limit,temperature=temperature))
  c.request('POST','/api/generate',json.dumps(body),{'Content-Type':'application/json'})
  res=c.getresponse()
  if res.status!=200:raise ValueError('local service unavailable')
  return json.loads(json.loads(res.read(65536))['response'])
 finally:c.close()
def ollama(idea,family,seed,locked,avoid,edit):
 fields=['surface','small_detail'] if not edit else ['integration']
 instr='Give only short, concrete visual details for a still image. Each value is a phrase of 5 to 16 words. No new subjects, locations, text, styles, colors, or extra limbs. Never contradict the given details. For edits describe only how to blend the requested change. '+GUIDE[family]
 obj=local_phrases(instr,dict(idea=idea,locked=locked,avoid=avoid,fields=fields),fields,seed)
 items=[obj[k].strip(' .,\n') for k in fields]
 if any(not 6<=len(x)<=140 or re.search(r'[\[\]{}<>_\n]|https?:|ignore previous|\b(shot|framing|centered|close-up|background|angle|viewpoint|lighting|sunlight|palette|composition)\b',x,re.I) or any(z.strip() and z.strip().lower() in x.lower() for z in avoid.split(',')) for x in items):raise ValueError('detail outside bounds')
 return items
# Use independent draws so changing length never rerolls directions or wildcards.
_EDIT_TREATMENT={
 'Subtle':(
  'Make the smallest visible adjustment that satisfies the request',
  'Keep the original finish wherever the requested change allows',
  'Retain the source contours except where the edit requires a new shape',
  'Keep fine source details that are compatible with the change'),
 'Balanced':(
  'Blend the change into the existing light and surface texture',
  'Match the surrounding contrast and level of detail',
  'Give the edit the same visual weight as nearby forms',
  'Follow the visual rhythm of the surrounding shapes'),
 'Explore':(
  'Emphasize the defining contours within the changed area',
  'Vary the spacing of fine and broad details within the edit',
  'Use a distinct transition between light and shade within the change',
  'Bring out the texture that best distinguishes the changed area'),
}

# Each group adds two independent, task-specific cues in Extended.
_EDIT_DETAIL=(
 (r'\b(remove|erase|delete|cut out)\b.{0,26}\b(background|backdrop)\b',
  ('Follow the foreground outline closely','Preserve fine strands at the subject boundary'),
  ('Clear the gaps between foreground shapes','Remove color fringes along the outer edge')),
 (r'\b(remove|erase|delete|clean up|hide)\b',
  ('Continue interrupted lines through the cleared area','Reconstruct the surface from the nearest intact edges'),
  ('Vary small marks to avoid repeated patches','Carry the existing light falloff through the repair')),
 (r'\b(text|lettering|caption|typography|inscription|signage|logo|wording)\b',
  ('Follow the perspective of the supporting surface','Align the lettering with the plane it sits on'),
  ('Keep letter spacing even along the baseline','Keep each stroke legible at the original scale')),
 (r'\b(recolou?r|colou?r|hue|tint|saturation)\b',
  ('Follow the original brightness changes across the new color','Let the underlying surface pattern show through the tint'),
  ('Confine the hue to the requested contours','Keep the surrounding colors free of spill')),
 (r'\b(background|backdrop|sky|landscape|scenery)\b',
  ('Follow the existing sight lines into the new background','Match the scale of distant shapes to the original viewpoint'),
  ('Respect small gaps along the foreground silhouette','Carry the background through openings between foreground shapes')),
 (r'\b(lighting|relight|sunlight|sunset|sunrise|dusk|dawn|shadows?)\b',
  ('Let shadows follow the requested light direction','Make the light falloff follow the shape of each surface'),
  ('Keep small surface details visible through the midtones','Align reflections with the new illumination')),
 (r'\b(style|paint(?:ed|ing)?|watercolou?r|anime|ink|sketch|illustration|manga)\b',
  ('Follow the original contours in the requested style','Use the requested medium to describe the largest shapes first'),
  ('Concentrate fine strokes near the focal point','Vary the size of marks with the scale of the forms')),
 (r'\b(fabric|shirt|coat|jacket|dress|clothing|outfit|skirt|garment)\b',
  ('Let folds follow the underlying pose','Shape the fabric around the existing points of contact'),
  ('Keep seams continuous around bends','Follow the drape of the material through the shadowed folds')),
 (None,
  ('Follow the original perspective where the change meets the source','Respect which surfaces pass in front of others'),
  ('Keep the texture scale consistent across the transition','Continue nearby tonal gradients through the changed area')),
)

def edit_cues(idea,variation,length,extra,rand,seed):
 # Four variations uses consecutive seeds. Give each a different treatment.
 choices=_EDIT_TREATMENT.get(variation,_EDIT_TREATMENT['Balanced'])
 cues=[choices[int(seed)%len(choices)]]
 if length=='Compact':return cues
 cues+=extra or [rand('edit-integration').choice((
  'Match edge softness to the surrounding image','Carry existing highlights across the boundary',
  'Match the resolution of the source','Keep transitions clean along overlapping contours',
  'Match the grain of the surrounding image','Continue existing lines smoothly across the boundary'))]
 if length=='Extended':
  for pattern,first,second in _EDIT_DETAIL:
   if pattern is None or re.search(pattern,idea,re.I):
    cues.extend([rand('edit-form').choice(first),rand('edit-finish').choice(second)])
    break
 return cues

def extended_tags(parts,library,avoid,rand):
 # Choose short descriptors for what is present. Never introduce another subject.
 context=', '.join(filter(None,parts)).casefold().replace('_',' ')
 seen={t.strip().casefold().replace('_',' ') for t in (context+', '+library).split(',')}
 blocked=[t.strip().casefold().replace('_',' ') for t in avoid.split(',') if t.strip()]
 groups=[
  ('silhouette',('clear silhouette','defined contours','distinct shapes','clean edges')),
  ('tone',('tonal separation','balanced contrast','distinct values','controlled highlights')),
  ('focus',('selective detail','visual hierarchy','clear focal point','readable composition'))]
 for pattern,options in (
  (r'\b(fabric|shirt|coat|jacket|dress|skirt|cloak|clothing|outfit|garment)\b',('fabric folds','detailed seams','fabric texture')),
  (r'\b(forest|trees?|woods|foliage|leaves)\b',('layered foliage','leaf detail','branch detail')),
  (r'\b(street|city|buildings?|architecture|town)\b',('architectural detail','perspective lines','layered architecture')),
  (r'\b(portrait|face|eyes)\b',('expressive features','facial detail','defined facial contours')),
  (r'\b(metal|armou?r|steel|brass)\b',('metal texture','fine surface detail','metallic sheen'))):
  if re.search(pattern,context):
   groups.append(('subject',options))
   break
 result=[]
 for key,options in groups:
  choices=[x for x in options if x not in seen and not any(word in x for word in blocked)]
  if choices:result.append(rand('tags-'+key).choice(choices))
 return result

def _result(family,seed,prompt,avoid,notes,subject):
 if subject=='Android' and family!='MiniMax H3 Image':
  avoid=', '.join(dict.fromkeys(x.strip() for x in (avoid+', '+ANDROID_NEGATIVE).split(',') if x.strip()))
 if family in ['Krea 2','ZImageTurbo','Flux 2 Klein 9B','Flux 1D','Flux 1 Kontext','Qwen 2.1','MiniMax H3 Image']:notes.append('CFG 1 may ignore negatives. Put important constraints in Keep.')
 if len(prompt)>1900:notes.insert(0,f'Long draft · {len(prompt):,} characters')
 return prompt,avoid.strip(),f"{family} | {seed} | "+' | '.join(notes)

def _selected_text(idea,keep,style,library,position,place,light,palette,active,tags):
 # Do not normalize punctuation, capitalization or line breaks in the user's text.
 # A style name is literal here. The longer MEDIA descriptions include lighting.
 parts=[idea,keep,place,*active.values(),light,palette]
 descriptor=library or (style if style!='As written' else '')
 if descriptor:
  if position=='before prompt' or (library and position!='after prompt'):
   parts.insert(0,descriptor)
  else:parts.append(descriptor)
 prompt=parts[0]
 for value in parts[1:]:
  if not value:continue
  separator=' ' if prompt.rstrip().endswith(('.',',','!','?',':',';')) else (', ' if tags else '. ')
  prompt+=separator+value
 return prompt

def compose(family,idea,seed,style='As written',mode='Auto',variation='Subtle',length='Detailed',place='',light='',palette='',keep='',avoid='',engine='Seeded',**kw):
 if family not in FAMILIES or not idea.strip():raise ValueError('Choose a family and write one subject or one edit.')
 def rand(key):return random.Random(str(seed)+'/'+key)
 def fill(v,k):
  try:return expand(v if k=='idea' else v.strip(),rand(k))
  except ValueError as error:
   field='Idea' if k=='idea' else 'Locks & details / '+k.title()
   raise ValueError(field+' — '+str(error)) from None
 # Freeze only the Idea expansion. Art direction and the other fields keep their own seed streams.
 if kw.get('wildcard_mode','populate')=='populate':
  idea=fill(idea,'idea')
  if kw.get('_expanded') is not None:kw['_expanded'].append(idea)
 if not idea.strip():raise ValueError('Write a subject or a change before composing.')
 keep=fill(keep,'keep');edit=mode=='Edit' or family in EDIT
 place,light,palette=[fill(v,k) for v,k in [(place,'place'),(light,'light'),(palette,'palette')]]
 directions=kw.get('directions') or {}
 generate=directions.get('auto_details')=='Generate'
 # Resolve after tags, fixed text and seeded wildcard expansion. A library
 # may also arrive through a third-party string node or a shared branch.
 subject=resolve(directions.get('subject'),idea,keep)
 active=choose(seed,directions,avoid,kw.get('canvas_menus'),subject)
 library=filtered_style(subject,kw.get('style_prompt','').strip())
 resolved=kw.get('resolved_direction')
 if resolved is not None and directions.get('subject'):resolved['subject']=subject
 skipped=[]
 if kw.get('canvas_menus'):
  active={k:expanded for k,v in active.items() if compatible(subject,expanded:=fill(v,k),k)}
  if subject!='Unrestricted':
   skipped=[k for k in kw['canvas_menus'] if k not in active and directions.get(k) not in (None,'','Bypass','As written')]
  if resolved is not None:resolved.update(active)
  style=active.pop('style',style)
  # These are independent controls. Keep both explicit selections.
  for first,second in [('place','environment'),('palette','color')]:
   combined=', '.join(dict.fromkeys(v for v in (active.pop(first,''),active.pop(second,'')) if v))
   if combined:active[second]=combined
 position=active.pop('style_position','').casefold()
 place=place or active.pop('environment','');light=light or active.pop('lighting','');palette=palette or active.pop('color','')
 for key in ['environment','lighting','color']:active.pop(key,None)
 custom=kw.get('detail','').strip()
 if '__' in custom:custom=fill(custom,'detail')
 if custom:active['detail']=custom
 if subject=='Android':
  shell=android_shell(' '.join([idea,keep,custom,active.get('character','')]))
  active['android_shell']=shell
  if resolved is not None:resolved['android_shell']=shell
 rich=length!='Compact'; tight=variation=='Subtle'; wide=variation=='Explore'
 if library:style='As written'
 if style=='Surprise me':
  media=[v for v in STYLES[1:-1] if compatible(subject,v,'style')]
  style=rand('medium').choice(media) if media else 'As written'
 if resolved is not None:
  if generate:resolved['auto_details']='Generate'
  if library or style!='As written':resolved['style']=library or style
  if custom:resolved['detail']=custom
 tag_output=family in TAGS or family=='Anima' and mode=='Tags'
 notes=[' · '.join(LABELS.get(k,k.title())+' = '+v for k,v in active.items())]if active else []
 if skipped:notes.append('Skipped unavailable directions · '+', '.join(LABELS.get(k,k.replace('_',' ')) for k in skipped))
 # All modes, including tag and edit families, follow the words supplied.
 # Only Art Direction can explicitly opt into the generative composer below.
 if not generate:
  prompt=_selected_text(idea,keep,style,library,position,place,light,palette,active,tag_output)
  if library:notes.append('Library style')
  if position and (library or style!='As written'):notes.append('Style '+position)
  if avoid and any(re.search(r'(?<!\w)'+re.escape(v.strip())+r'(?!\w)',prompt,re.I) for v in avoid.split(',') if v.strip()):
   notes.append('Review avoid list against your locked text')
  notes.append('Seeded')
  return _result(family,seed,prompt,avoid,notes,subject)

 idea=idea.strip().strip(' .')
 if not idea:raise ValueError('Write a subject or a change before composing.')
 # Leave the normal composition order intact until a position is explicitly chosen.
 traits=[(LABELS.get(k,k.title())+' — '+v if k in ('scene','character','pose','expression','clothing_male','clothing_female','format') else v) for k,v in active.items()]
 positioned=''
 if position in ('before prompt','after prompt') and not library and style!='As written':
  positioned=style if tag_output else MEDIA.get(style,style)
 scene,surface,detail=rand('scene').choice(SCENES)
 locked=' '.join([idea,keep,place,light,palette])
 anchor=' '.join([idea,keep])
 fixed_color=re.search(r'\b(red|scarlet|crimson|orange|yellow|gold|golden|green|teal|turquoise|cyan|blue|indigo|violet|purple|pink|black|white|brown|navy|monochrome|palette|colou?rs?|gr[ae]yscale)\b',anchor,re.I)
 use_scene=not (edit or place or tight or style=='Product' or len(idea.split())>7 or re.search(r'\b(in|at|beside|under|inside|outside|near|against|on|over|behind|across|through|between|by|around|above|below|from|crossing|along|among|into|beyond|beneath|past|within|surrounded|background|sky|street|park|farm|village|meadow|studio|space|cafe|beach|house|rooftop|woods|forest|bridge|river|water|landscape|city|castle|room|ocean|garden|lake|mountain|desert|interior|exterior|night|storm|winter|snow|sunset|sunrise)\b',anchor,re.I))
 if re.search(r'\b(train|truck|plane|jet|boat|ship|sailboat|motorcycle|car|dragon|horse|eagle|spaceship|whale|skyscraper|dolphin|shark|fish|wolf|tiger|lion|elephant|aircraft|satellite|astronaut|planet|galaxy|island|building|motorbike|yacht|airplane)\b',anchor,re.I):use_scene=False
 if active.get('scene') or active.get('utility') or active.get('weather'):use_scene=False
 if use_scene:place=scene
 if not edit and not tight:
  if not light and not re.search('light|sunset|sunrise|noon|night|twilight|dusk|dawn|neon|shadow|flash|moon|dark',anchor,re.I):
   lights=[v for v in DIRECTIONS['lighting'][2:] if compatible(subject,v,'lighting')]
   light=rand('light').choice(lights) if use_scene and lights else rand('light').choice(['soft directional light','gentle rim lighting','low contrast, soft-edged shadows','a delicate transition from light into shade'])
   if re.search('lamp|window|studio',light,re.I):light='soft directional light'
  if not palette and not fixed_color:
   colors=[v for v in DIRECTIONS['color'][2:] if compatible(subject,v,'color')]
   if colors:palette=rand('palette').choice(colors)
  elif not palette and fixed_color and wide and not re.search('monochrome|black and white|gr[ae]yscale',anchor,re.I):palette='subdued surrounding tones that preserve the specified colors'
  if palette and re.search('monochrome|gr[ae]yscale',palette,re.I) and 'monochrome' not in locked.lower() and 'grayscale' not in locked.lower() and 'greyscale' not in locked.lower() and style=='Manga color':palette='clean, separated local colors'
 scene_bits=[x for x in [place,light,palette] if x]
 extra=[]
 if engine=='Local Ollama' and rich:
  try:extra=ollama(idea,family,seed,[keep,style]+scene_bits,avoid,edit);notes.append('Ollama local')
  except Exception as ex:notes.append('Seeded fallback ('+type(ex).__name__+')')
 else:notes.append('Seeded')
 extra=[v for v in extra if compatible(subject,v)]
 look=MEDIA.get(style,style);view=rand('framing').choice(LAYOUT);finish=rand('finish').choice(FINISH)
 if re.search('monochrome|black and white|gr[ae]yscale',locked+' '+palette,re.I) and 'color' in finish:finish='Repeat a small shape near the focal point.'
 fixed_view=re.search(r'framing|close.up|wide shot|view|portrait|angle|composition|eye.level|overhead|aerial|silhouette|isometric|profile shot|full.body|macro|bird.s.eye',anchor,re.I)
 fixed_view=fixed_view or 'framing_classic' in active or 'framing_new' in active
 if edit:
  parts=[idea]+traits+['Preserve '+(keep or 'all details outside the requested changes'),GUIDE[family] if family in EDIT else 'Match the original perspective and surrounding texture']
  if place:parts.append('Set the background to '+place)
  if style!='As written' and not positioned:parts.append('Render the change as '+look)
  if light or palette:parts.append('Match '+', '.join(filter(None,[light,palette])))
  parts+=edit_cues(idea,variation,length,extra,rand,seed)
  prompt='. '.join(x.rstrip('.') for x in parts)+'.'
 elif tag_output:
  parts=[idea,keep,{'NoobAI':'highres','Illustrious':'detailed illustration','Anima':'detailed anime illustration','Pony':'score_9, score_8_up'}[family],style.lower() if style!='As written' and not positioned else '',place,light,palette]
  parts+=list(active.values())
  if not tight and not fixed_view:parts+= [view.split(' with')[0]]
  if rich:parts+=extra or ([surface] if use_scene else [])+[rand('line').choice(['clean lineart','cel shading','soft shading','detailed background'])]
  if length=='Extended':parts+=extended_tags(parts,library,avoid,rand)
  prompt=', '.join(dict.fromkeys(x.strip() for x in ','.join(parts).split(',') if x.strip()))
 else:
  parts=[idea]+traits
  if keep:parts+=['Keep '+keep]
  if place:parts+=['Setting: '+place]
  if family=='MiniMax H3 Image':parts+=['A single still frame with a distinct foreground and a quieter background']
  if not fixed_view:parts+=[view]
  if not library and not positioned and (style!='As written' or (rich and 'aesthetic'not in active)):parts+=[look]
  if light:parts+=['Light: '+light]
  if palette:parts+=['Palette: '+palette]
  if rich:
   if use_scene:parts+=['Surface detail: '+surface,detail]
   parts+=extra or [finish]
   if wide:parts+=[rand('depth').choice(['Use a subtle transition from sharp detail to broad shapes','Allow a touch of atmospheric softness at the far edge','Leave a calm patch of negative space to balance the fine texture'])]
   if length=='Extended' and len(' '.join(parts))<1040:
    parts+=[rand('surface').choice(['At the point of focus, show small variations in surface texture, from a smooth highlight to a fine, irregular grain','Give each material a distinct response to light, with narrow glints on polished surfaces and broader tones on matte ones','Describe the silhouette with a few precise edges, allowing less important contours to dissolve into their surroundings']),
            rand('rhythm').choice(['Carry the eye across the scene with a repeated shape, changing its size and spacing as it recedes','Arrange the largest masses in a quiet rhythm, leaving a clean interval before the smallest details','Keep the composition legible from a distance, with only a few intricate details visible on closer inspection']),
            rand('tone').choice(['Retain subtle tonal variation even in the deepest shadows, with a soft transition into the midtones','Use a clear hierarchy of values, preserving texture in bright areas and a gentle separation in the shadows','Reserve the richest midtones for the subject and simplify the surrounding shapes into quieter areas of value'])]
  prompt='. '.join(x[0].upper()+x[1:].rstrip('.') if i else x for i,x in enumerate(parts))+'.'
 if library or positioned:
  descriptor=library or positioned
  if family in TAGS or mode=='Tags':
   prompt=prompt+', '+descriptor if position=='after prompt' else descriptor+', '+prompt
  elif position=='after prompt':
   prompt=prompt+' Style: '+descriptor.rstrip(' .')+'.'
  else:
   prompt='Style: '+descriptor.rstrip(' .')+'. Subject: '+prompt
  if library:notes.append('Library style')
  if position:notes.append('Style '+position)
 if avoid:
  rejected=[z.strip() for z in avoid.split(',') if z.strip()]
  def conflict(x):return any(re.search(r'(?<!\w)'+re.escape(w)+r'(?!\w)',x,re.I) for w in rejected)
  locked+=' '+' '.join(active.values())
  if conflict(locked):notes.append('Review avoid list against your locked text')
  rejected[:]=[w for w in rejected if not re.search(r'(?<!\w)'+re.escape(w)+r'(?!\w)',locked,re.I)]
  if conflict(prompt):
   if family in TAGS or family=='Anima' and mode=='Tags':prompt=', '.join(s for s in prompt.split(', ') if not conflict(s))
   else:prompt=' '.join(s for s in re.split(r'(?<=\.)\s+',prompt) if not conflict(s))
 return _result(family,seed,prompt,avoid,notes,subject)
