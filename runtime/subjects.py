"""Shared subject rules for Art direction and the connected Krea catalog."""
import re

SUBJECTS = ['Auto', 'Human', 'Animal', 'Android', 'Landscape', 'Architecture', 'Object', 'Unrestricted']
SCENERY = {'Landscape', 'Architecture', 'Object'}
NONHUMAN = SCENERY | {'Animal'}
ANDROID_NEGATIVE = ('nipples, areolae, areolas, genitalia, penis, scrotum, testicles, '
                    'vagina, vulva, labia, pubic hair, crotch bulge, '
                    'dots on chest plate, visible chest fasteners, chest rivets, chest screws, '
                    'chest ports, paired chest markings')


def words(pattern):
    return re.compile(r'\b(?:' + pattern + r')\b', re.I)


ANDROID = words(r'androids?|gynoids?|fembots?|(?:humanoid|female|male|feminine|masculine) robots?|robotic (?:wom[ae]n|m[ae]n)|synthetic humanoids?')
FEMALE = words(r'female|feminine|wom[ae]n|lady|gynoids?|fembots?|she|her|1girl')
MALE = words(r'male|masculine|m[ae]n|gentleman|he|his|1boy')
HUMAN = words(r'wom[ae]n|m[ae]n|lady|gentleman|1girl|1boy|people|persons?|humans?|couple|crowd|girls?|boys?|children|child|adults?|'
              r'warriors?|knights?|soldiers?|dancers?|astronauts?|musicians?|samurai|princess|prince')
ANIMAL = words(r'animals?|wildlife|pets?|cats?|kittens?|felines?|dogs?|pupp(?:y|ies)|canines?|horses?|'
               r'wol(?:f|ves)|fox(?:es)?|lions?|tigers?|bears?|rabbits?|bunn(?:y|ies)|deer|elephants?|'
               r'birds?|owls?|ravens?|crows?|eagles?|hawks?|parrots?|ducks?|swans?|dragons?|'
               r'snakes?|lizards?|fish|koi|whales?|dolphins?|sharks?|turtles?|insects?|butterflies|butterfly')
OBJECT = words(r'objects?|products?|still life|vehicles?|cars?|motorcycles?|bikes?|trains?|planes?|'
               r'(?:space|sail|air)?ships?|(?:sail)?boats?|watches|watch|clocks?|cameras?|vases?|bottles?|'
               r'robots?|swords?|statues?|sculptures?|flowers?|rings?|necklaces?|phones?')
BUILDING = words(r'architecture|architectural|buildings?|houses?|homes?|castles?|temples?|towers?|'
                 r'bridges?|interiors?|facades?|cathedrals?|skyscrapers?|rooms?|cabins?|palaces?')
SCENE = words(r'landscapes?|seascapes?|cityscapes?|scenery|skyline|city|cities|streets?|harbou?rs?|'
              r'forests?|mountains?|lakes?|oceans?|beaches?|valleys?|rivers?|deserts?|waterfalls?|meadows?')
NEGATED = words(r'(?:(?:no|without|excluding)\s+(?:any\s+)?(?:people|humans?|persons?|men|women|figures?|crowds?)|'
                r'(?:human|people|person)[- ]free)')


# The gallery reads these same regular expressions from the node definition.
# A subject takes priority over its surroundings. Otherwise use the first
# object or setting mentioned, e.g. "boat on a lake" versus "lake with boats".
PRIORITY = [('Android', ANDROID), ('Human', HUMAN), ('Animal', ANIMAL),
            ('Human', FEMALE), ('Human', MALE)]
CONTEXT = [('Object', OBJECT), ('Architecture', BUILDING), ('Landscape', SCENE)]
DETECTION = dict(ignore=NEGATED.pattern,
                 priority=[(name, pattern.pattern) for name, pattern in PRIORITY],
                 context=[(name, pattern.pattern) for name, pattern in CONTEXT])


def resolve(selection, idea='', keep=''):
    if selection != 'Auto':
        return selection if selection in SUBJECTS else 'Unrestricted'
    text = NEGATED.sub('', (idea + ' ' + keep).replace('_', ' '))
    for name, pattern in PRIORITY:
        if pattern.search(text):
            return name
    matches = [(hit.start(), name) for name, pattern in CONTEXT if (hit := pattern.search(text))]
    return min(matches)[1] if matches else 'Unrestricted'


def android_shell(text):
    """Describe the desired surface in positive conditioning, including at CFG 1."""
    text = text.replace('_', ' ')
    female, male = FEMALE.search(text), MALE.search(text)
    if female and male:
        shape = 'female androids have rounded feminine busts and male androids have sculpted pectoral contours'
    elif female:
        shape = 'the female android has a rounded feminine bust'
    elif male:
        shape = 'the male android has sculpted pectoral contours'
    else:
        shape = 'the android retains its designed chest contours'
    # Describe the finish in place. Leave the camera and crop to Art direction.
    return (shape.capitalize() + ' molded into one seamless opaque shell. '
            'The entire chest panel is completely blank, shaded only by broad, uninterrupted gradients of light. '
            'A single seamless, opaque pelvic plate spans the hips and curves between the legs. '
            'Its surface is smooth, flush and featureless')


# Match phrases, not substrings such as "man" in "mansion" or "arm" in "farm".
SKIN = words(r'skin(?:s|tone[sd]?|ned)?|complexions?|pores?|freckles?|blush(?:ing)?|flesh(?:y)?|'
             r'nipples?|areol(?:a|ae|as|ar)|breasts?|busty|cleavage|nudes?|nudity|naked|topless|bare[- ]chested|'
             r'genital(?:s|ia)?|penis(?:es)?|penile|scrot(?:um|al)|testicles?|vagina(?:s|l)?|vulva[rs]?|labia[l]?|'
             r'pubic[-_ ]hair|(?:crotch|groin)[-_ ]bulge|camel[-_ ]?toe|'
             r'lingerie|bikini|swimsuits?|pin[- ]?ups?|boudoir|playboy|sensual|erotic|sexy|sweat(?:y)?|'
             r'humans?|anatomy|anatomical(?:ly)?|musculature|muscular figure|bodily|subsurface scattering|'
             r'supermodels?|glamou?r|gq photoshoot|voluptuous|fetish|sexual(?:ized)?|bare skin')
PORTRAIT = words(r'portraits?|portraiture|sitcom|headshots?|selfies?|caricatures?|avatars?|busts?|figures?|figurative|'
                 r'characters?|protagonists?|hero(?:es|ine|ines)?|superheroes|fashion|beauty|'
                 r'models?|photoshoots?|hair(?:styles?)?|make[- ]?up|beards?|facial|faces?|'
                 r'expressions?|expressive eyes|eyes?|eyebrows?|eyelashes|lips?|mouths?|noses?|cheeks?|forehead|'
                 r'chins?|jaws?|jawline|heads?|headroom|gaze|smil(?:e|ing)|bodies|body|anatomy|torso|'
                 r'shoulders?|necks?|chest|waist|hips?|arms?|hands?|fingers?|legs?|thighs?|knees?|ankles?|'
                 r'feet|foot|toes?|mid[- ]calf|limbs?|poses?|posing|gestures?|two[- ]shot|cowboy|'
                 r'clothing|wardrobe|outfits?|costumes?|garments?|chibi|lookbook|id photograph|wanted poster|'
                 r'butterfly light(?:ing)?|clamshell light(?:ing)?|(?:split|broad|loop|short|ring) light(?:ing)?|'
                 r'stage follow spot|festival|celebration|morning ritual|travell?ers?|pedestrians?|crowded')
GROUP = words(r'group portrait|two[- ]shot|both (?:people|figures)|crowds?|couples?|companions?|partners?|someone|another person|other person')
PERSONAL = {'character', 'pose', 'expression', 'clothing_male', 'clothing_female'}


def compatible(subject, value, field=''):
    """Check menu entries and full descriptors before sampling, then expanded values."""
    if subject == 'Unrestricted':
        return True
    if subject == 'Human':
        if field == 'character':
            return not (ANDROID.search(value) or ANIMAL.search(value) or 'automaton' in value.casefold())
        return not re.search(r'\b(?:uninhabited|people[- ]free|no (?:humans?|people)|animal[- ]only|object[- ]only)\b', value, re.I)
    if subject == 'Android':
        if field == 'character' and not ANDROID.search(value):
            return False
        return not (SKIN.search(value) or GROUP.search(value))
    if subject not in NONHUMAN:
        return True
    if field in PERSONAL:
        return False
    if field.startswith('framing') and value.casefold() in ("birds-eye view", "worms-eye view", "eye level", "three-quarter view at eye level"):
        return True
    if subject in SCENERY and ANIMAL.search(value):
        return False
    if subject in ('Landscape', 'Architecture') and re.search(r'\b(?:product|packshot|flat lay|seamless studio|macro detail|back view|profile view)\b', value, re.I):
        return False
    if subject == 'Landscape' and field in ('style', 'aesthetic') and BUILDING.search(value):
        return False
    if subject == 'Object' and field.startswith('framing') and 'panoramic' in value.casefold():
        return False
    return not any(pattern.search(value) for pattern in (SKIN, PORTRAIT, ANDROID, HUMAN, FEMALE, MALE))


def filtered_style(subject, prompt):
    """A pinned visual style can keep its name when only its prose conflicts."""
    if not prompt or compatible(subject, prompt):
        return prompt
    name, sep, _ = prompt.partition('. ')
    if sep and compatible(subject, name) and len(name) <= 100:
        return name
    return ''
