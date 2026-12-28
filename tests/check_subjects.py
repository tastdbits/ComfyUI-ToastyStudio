"""Offline checks for subject selection, generated additions and library routing."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import runtime as studio
from runtime import subjects, style_library, menus, prompts

schema = studio.Direction.INPUT_TYPES()['optional']
assert schema['subject'][0] == subjects.SUBJECTS and schema['subject'][1]['default'] == 'Auto'
assert list(schema)[-2:] == ['auto_details', 'subject']
assert studio.Direction.VALIDATE_INPUTS(subject='Android') is True
assert studio.Direction.VALIDATE_INPUTS(subject='unknown') is not True

harbor = 'A quiet harbor in a futuristic city. A black cat sits on a ledge overlooking boats.'
for idea, expected in [(harbor, 'Animal'), ('A woman walking her dog', 'Human'),
                       ('A female android', 'Android'), ('A male robot', 'Android'),
                       ('A lake surrounded by mountains, no people', 'Landscape'),
                       ('Temple overlooking a lake', 'Architecture'), ('A brass watch', 'Object'),
                       ('Intersecting colors', 'Unrestricted')]:
    assert subjects.resolve('Auto', idea) == expected, idea
assert subjects.resolve('Unrestricted', harbor) == 'Unrestricted'


def compose(idea, subject='Auto', **opts):
    directions = dict(subject=subject, **opts.pop('art', {}))
    args = dict(family='Krea 2', idea=idea, seed=31, directions=directions, **opts)
    return studio.Prompt().execute(**args)


with TemporaryDirectory() as tmp, patch.object(menus, 'WILDCARDS', Path(tmp)), \
        patch.object(prompts, 'BASE', Path(tmp)), patch.object(style_library, 'ROOT', Path(tmp)):
    path = Path(tmp, 'wildcards')
    path.mkdir()
    (path / 'pet.txt').write_text('black kitten')
    Path(tmp, 'pose.txt').write_text('human posing\n')
    Path(tmp, 'lighting.txt').write_text('Split Light\nMoonlight\n')
    Path(tmp, 'framing_new.txt').write_text('group portrait\nmedium two-shot, both people framed from the waist up\nlayered composition\n')
    Path(tmp, 'framing_classic.txt').write_text('full-body composition\nwide establishing shot\n')
    Path(tmp, 'data').mkdir()
    records = [
        dict(name='Cyberpunk Photography', categories=['Night'], descriptor='A neon city, wet-look reflective skin.'),
        dict(name='Group Portrait', categories=['People'], descriptor='Both people facing the camera.'),
        dict(name='Moonlight', categories=['Night'], descriptor='Silver reflections.'),
        dict(name='Ink', categories=['Drawing'], descriptor='Delicate lines.'),
        dict(name='Chrome', categories=['Metal'], descriptor='Polished metal with visible genitalia.'),
    ]
    file = Path(tmp, 'data', 'styles.json')
    file.write_text(json.dumps(dict(styles=records)))
    lib = style_library.KreaLibrary()
    raw = lib.run('Cyberpunk Photography')[0]
    assert 'reflective skin' in raw
    assert lib.run('Cyberpunk Photography', studio_subject='Android')[0] == 'Cyberpunk Photography'
    assert lib.run('Group Portrait', studio_subject='Animal') == ('', '')
    assert lib.run('Chrome', studio_subject='Android') == ('Chrome', 'Chrome')
    assert lib.run('Ink', True, 'Metal', studio_subject='Android')['result'] == ('', '')
    for term in ('penis', 'vagina', 'vulva', 'testicles', 'pubic hair', 'crotch bulge'):
        assert not subjects.compatible('Android', term)
        assert subjects.compatible('Unrestricted', term)
    assert lib.run('Bypass', randomize_all=True, studio_subject='Animal') == ('', '')
    assert lib.run('Ink', True, 'People', studio_subject='Animal')['result'] == ('', '')
    assert lib.run('Ink', True, 'Night', studio_subject='Animal')['result'][1] == 'Moonlight'
    assert lib.run('Moonlight', True, 'Night', True, 'Animal')['result'][1] == 'Ink'
    gallery = style_library.read_catalog('Animal')['styles']
    assert [item['name'] for item in gallery if item['eligible']] == ['Moonlight', 'Ink']
    assert gallery[0]['style_prompt'] == 'Cyberpunk Photography' and not gallery[1]['style_prompt']
    assert json.loads(file.read_text())['styles'] == records

    art = dict(style_position='after prompt', style_prompt=raw, pose='Vary', character='Vary',
               framing_classic='Vary', framing_new='Vary', lighting='Vary', clothing_male='Vary')
    for mode in ['Bypass', 'Generate']:
        result = compose(harbor, art=dict(art, auto_details=mode), variation='Explore')
        pos, neg, notes, _, readout = result['result']
        assert 'Moonlight' in pos and 'layered composition' in pos.lower() and 'Cyberpunk Photography' in pos
        assert 'wide establishing shot' in pos.lower() and 'Subject — Animal' in readout
        assert not neg and not any(word in pos for word in ('portrait', 'skin', 'posing', 'full-body', 'Split Light'))
        choices = result['ui']['studio_choices'][0]
        assert choices['selected']['subject'] == 'Animal' and choices['values']['subject'] == 'Auto'
        assert choices['values']['pose'] == 'Vary' and 'pose' not in choices['selected']
        assert 'pose' in notes
        assert result == compose(harbor, art=dict(art, auto_details=mode), variation='Explore')
        for who, shape in [('woman', 'rounded feminine bust'), ('man', 'pectoral contours'), ('silver', 'designed chest contours')]:
            robot = compose(who + ' android', art=dict(art, auto_details=mode), negative_prompt='blur')
            positive, negative = robot['result'][:2]
            assert shape in positive and 'one seamless opaque shell' in positive
            assert 'completely blank, shaded only by broad, uninterrupted gradients of light' in positive
            assert all(word not in positive for word in ('dots', 'fasteners', 'rivets', 'screws', 'chest ports'))
            assert 'seamless, opaque pelvic plate' in positive and 'smooth, flush and featureless' in positive
            assert 'pelvic plate' in robot['result'][4]
            excluded = ('nipples', 'areolae', 'genitalia', 'vagina', 'vulva', 'penis', 'crotch bulge')
            assert not any(w in positive for w in (*excluded, 'areola', 'reflective skin'))
            assert all(w in negative for w in (*excluded, 'blur'))
            assert 'Android' in robot['result'][4]
    assert compose('A __pet__', art=art)['ui']['studio_choices'][0]['selected']['subject'] == 'Animal'
    assert 'rounded feminine bust' in compose('Cat', tags_input='female android')['result'][0]
    assert 'pectoral contours' in compose('Cat', wildcard_mode='fixed', populated_text='male android')['result'][0]
    assert 'rounded feminine bust' in compose('A woman', 'Android')['result'][0]
    mixed = compose('A female android and a male android')['result'][0]
    assert 'rounded feminine busts' in mixed and 'sculpted pectoral contours' in mixed
    assert 'pelvic plate' in compose('A humanoid', 'Android')['result'][0]
    assert 'pelvic plate' not in compose('A female android', 'Unrestricted')['result'][0]
    # The shell is a material instruction. The user's crop and camera still come from Art direction.
    for shot in ('full-body composition', 'waist-up portrait', 'Bypass'):
        framing = dict(framing_classic=shot, framing_new='Bypass', lighting='Moonlight')
        for who in ('male', 'female', 'neutral'):
            idea = f'A {who} android'
            result = compose(idea, 'Android', art=framing, keep='Blue casing')
            pos, neg = result['result'][:2]
            selected = result['ui']['studio_choices'][0]['selected']
            shell = selected['android_shell']
            assert selected.get('framing_classic', 'Bypass') == shot and 'framing_new' not in selected
            assert pos == '. '.join(v for v in (idea, 'Blue casing', shot if shot != 'Bypass' else '', shell, 'Moonlight') if v)
            assert all(v not in shell.lower() for v in ('camera', 'view', 'framing', 'close-up', 'full-body', 'zoom'))
            assert all(v in neg for v in ('dots on chest plate', 'visible chest fasteners', 'chest rivets'))
    assert 'chest fasteners' not in compose('A male android', 'Unrestricted')['result'][1]
    assert 'reflective skin' in compose(harbor, 'Unrestricted', art=art)['result'][0]
    assert compose('Cat', 'Android', mode='Final prompt', negative_prompt='x')['result'][:2] == ('Cat', 'x')

    graph = {
        '1': dict(class_type='XStudioDirection', inputs=dict(subject='Auto', style_prompt=['15', 0])),
        '2': dict(class_type='XStudioPrompt', inputs=dict(idea=harbor, directions=['1', 0])),
        '15': dict(class_type='XStudioKreaLibrary', inputs=dict(style='Ink', randomize=True, category='Night')),
    }
    studio.upgrade_direction_inputs(dict(prompt=graph))
    fields = graph['15']['inputs']
    assert fields['studio_subject'] == 'Animal' and lib.run(**fields)['result'][1] == 'Moonlight'
    graph['2']['inputs'].update(wildcard_mode='reproduce', populated_text='A male android')
    style_library.link_subjects(graph)
    assert fields['studio_subject'] == 'Android'
    graph['3'] = dict(class_type='XStudioDirection', inputs=dict(subject='Human', style_prompt=['15', 0]))
    style_library.link_subjects(graph)
    assert fields['studio_subject'] == 'Unrestricted'
print('Subject routing, Android contours, cat scene, style filtering and replay passed.')
