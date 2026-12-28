"""Independent, repeatable creative controls. No wildcard files needed."""
import re,random
from .subjects import compatible, resolve
from .art import CLASSIC_FRAMING, CROPS, POSES, WEATHER
OFF='Bypass'
ROLL='Vary'
def menu(data):return [OFF,ROLL]+data.split('|')
DIRECTIONS={
'style_position':menu('before prompt|after prompt'),
'scene':menu('the instant before a discovery|a quiet pause after the rain|first light at the beginning of a journey|a festival just winding down|an unexpected interruption|a long-awaited return|an ordinary morning ritual|a hidden passage coming into view|a sudden gust of wind|a race against an approaching storm|a peaceful moment at blue hour|the aftermath of a celebration'),
'environment':menu('a rain-slicked market lane|an old glasshouse overgrown with ferns|a cedar forest at the edge of a ravine|a coastal station above the surf|a sunlit studio with linen curtains|a rooftop above a neon city|a quiet library with high arches|a shallow alpine lake|a desert observatory|an abandoned orbital station|a mossy stone bridge|a walled garden in bloom|an open-air train platform|a minimalist seamless studio|a fogbound fishing harbor|a hillside town of terracotta roofs'),
'character':menu('an adult traveler with a weathered satchel|a retired navigator with silver hair|an adult mechanic in rolled-up sleeves|an adult dancer with close-cropped hair|an adult botanist carrying a field notebook|a thoughtful adult musician|a solitary masked guardian|an adult courier with a battered helmet|an adult archer in layered linen|a small brass automaton|an observant fox spirit|a lone explorer in a pressure suit'),
'pose':menu('standing in three-quarter view with relaxed shoulders|seated sideways with one foot planted|mid-stride, coat moving gently|leaning against a railing|looking back over one shoulder|crouching to inspect a detail|hands loosely clasped in front|one hand raised to shade the eyes|kneeling in profile|arms folded, weight on one leg|turning toward a sound|resting with elbows on knees'),
'expression':menu('a slight, knowing smile|quiet concentration|a startled glance|open delight|a pensive downward gaze|a skeptical raised eyebrow|calm determination|a tired smile of relief|barely contained laughter|a wistful look into the distance|a guarded, serious gaze|wide-eyed wonder'),
'clothing_male':menu('linen shirt and rolled chinos|navy blazer and cream trousers|pinstripe three-piece suit'),
'clothing_female':menu('sundress|summer jumpsuit|wrap dress'),
'weather':menu('mist hanging close to the ground|light rain in the distance|sun breaking through scattered clouds|fine drifting snow|still air and a clear sky|a warm breeze with airborne pollen|low storm clouds|an early frost|heat shimmer in the distance'),
'lighting':menu('soft light from high on the left|low raking sunlight|cool indirect skylight|a bright rim against deep shade|diffuse light under a cloud bank|lantern light with soft falloff|a narrow shaft of dusty sunlight|soft bounce light with open shadows|a single dramatic spotlight'),
'color':menu('muted sage and cream|deep indigo and copper|sun-bleached earth tones|cool silver and charcoal|high-key pastels|warm sepia|limited colors with one bright accent|rich, jewel-toned shadows|soft monochrome|turquoise and coral'),
'framing_classic':[OFF,ROLL,*CLASSIC_FRAMING],
'framing_new':[OFF,ROLL,*CROPS],
'aesthetic':menu('editorial fashion photography|hand-painted fantasy illustration|Japanese woodblock print|mid-century travel poster|vintage 35 mm film|fine art charcoal drawing|paper cutout diorama|moody film noir|soft gouache storybook illustration|atmospheric concept art|retro science fiction cover|delicate botanical engraving|architectural line drawing|art nouveau ornament|dreamlike surrealism|cozy cottage interior aesthetic|clean cel animation|brutalist graphic design'),
'format':menu('Cinematic Still|Comic Panel|Magazine Cover|Character Model Sheet|Phone Wallpaper')}
DIRECTIONS['pose'].extend(POSES)
DIRECTIONS['weather'].extend(WEATHER)
# Keep the wording of existing prompts independent of menu captions.
LABELS={'android_shell':'Android shell','framing_classic':'Framing (classic)','framing_new':'Framing (new)',
        'clothing_male':'Clothing (Male)','clothing_female':'Clothing (Female)',
        'format':'Format','style_position':'Style position'}
MENU_LABELS={'framing_classic':'framing_classic','framing_new':'framing_new',
             'clothing_male':'clothing (male)','clothing_female':'clothing (female)',
             'format':'format','style_position':'style_position'}

def split_framing(values,menus=None):
 """Upgrade a saved single selection without enabling two random draws."""
 if 'framing' not in values:return values
 result=dict(values)
 old=result.pop('framing')
 fresh=(menus or DIRECTIONS).get('framing_new',[])[2:]
 key='framing_new' if old in fresh or old in CROPS else 'framing_classic'
 result.setdefault(key,old)
 result.setdefault('framing_classic',OFF)
 result.setdefault('framing_new',OFF)
 return result

def choose(seed,values,avoid='',menus=None,subject=None):
 values=split_framing(values,menus)
 subject=subject or resolve(values.get('subject'))
 out={};ban=[x.strip().casefold() for x in avoid.split(',') if x.strip()]
 for k,choices in (DIRECTIONS if menus is None else menus).items():
  val=str(values.get(k) or OFF).strip()
  if val in (OFF,'As written') or not val:continue
  if val==ROLL:
   safe=[x for x in choices[2:] if compatible(subject,x,k) and x.casefold() not in ("as written","bypass","vary") and not any(re.search(r'(?<!\w)'+re.escape(t)+r'(?!\w)',x,re.I)for t in ban)]
   if not safe:continue
   val=random.Random(str(seed)+'/studio/'+k).choice(safe)
  elif not compatible(subject,val,k):continue
  out[k]=val
 return out
def add_triggers(prompt,triggers):
 tokens=[v.strip()for v in re.split(r'[,;\n]',triggers)if v.strip()]
 found={s.strip(' .').casefold()for s in prompt.split(',')}
 extra=[]
 for t in tokens:
  if t.casefold()not in found:extra.append(t);found.add(t.casefold())
 return ', '.join(extra+([prompt] if prompt.strip() else [])) if extra else prompt
