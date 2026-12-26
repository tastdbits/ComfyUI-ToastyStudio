"""Exercise Idea and Art Direction without starting ComfyUI or contacting Ollama."""
import itertools
import random
from types import SimpleNamespace
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import runtime as studio
from runtime import menus, prompts


def verify():
    node = studio.Prompt()
    fields = node.INPUT_TYPES()['required']
    variations, options = fields['variation']
    assert variations == ['Subtle', 'Balanced', 'Explore'] and options['default'] == 'Subtle'
    assert studio.Direction.INPUT_TYPES()['optional']['auto_details'][1]['default'] == 'Bypass'
    defaults = dict(family='Krea 2', mode='Create', idea='  Rowboat, __color__!\nsecond line...  ', seed=15)
    expanded = defaults['idea'].replace('__color__', 'warm sepia')

    def run(**changes):
        return node.execute(**{**defaults, **changes})

    with TemporaryDirectory() as tmp, patch.object(menus, 'WILDCARDS', Path(tmp)), \
            patch.object(prompts, 'directory', return_value=Path(tmp)), \
            patch.object(prompts, 'ollama') as llm:
        Path(tmp, 'color.txt').write_text('warm sepia\n', encoding='utf-8')
        assert prompts.wildcard_tokens()==['__color__']
        # The picker can use the registered Impact Pack cache without depending on
        # the name or location of a sibling extension directory.
        def process(value, seed):
            random.seed(seed)
            return 'rain' if value=='__sky/weather__' else value
        impact=SimpleNamespace(get_wildcard_list=lambda: [
            '__sky/weather__','__sky/clouds,colors__','__color__','__../outside__','__bad//key__'],
            get_wildcard_value=lambda name:['silver'], process=process)
        with patch.dict(sys.modules,{'impact.wildcards':impact}):
            options=studio.Prompt.INPUT_TYPES()['optional']['wildcard_mode'][1]
            assert options['studio_wildcards']==['__color__','__sky/clouds,colors__','__sky/weather__']
            state=random.getstate()
            assert run(idea='__color__ __sky/weather__ __sky/clouds,colors__')['result'][0]=='warm sepia rain silver'
            assert random.getstate()==state
            for bad in ('__../outside__','__bad//key__','__sky/missing__','__color__ '*7):
                try:run(idea=bad)
                except ValueError:pass
                else:raise AssertionError(bad)
        with patch.dict(sys.modules,{'impact.wildcards':object()}):
            assert prompts.wildcard_tokens()==['__color__']
        for mode in ('fixed','reproduce'):
            inputs=dict(wildcard_mode=mode,converted_idea=['1',0],tags_input=['2',0],directions=['3',0])
            studio.replay.prepare_final_prompt({'prompt':{'4':dict(class_type='XStudioPrompt',inputs=inputs)}})
            assert inputs==dict(wildcard_mode=mode,directions=['3',0])
            try:run(wildcard_mode=mode,populated_text='')
            except ValueError as ex:assert 'populated text' in str(ex)
            else:raise AssertionError('Empty populated text accepted')
        pools = menus.canvas_choices()
        off = {k: 'Bypass' for k in pools}
        combinations = itertools.product(studio.FAMILIES, ('Auto', 'Create', 'Edit', 'Tags'),
                                         variations, fields['length'][0], fields['engine'][0])
        count = 0
        with patch.object(studio, 'canvas_choices', return_value=pools):
            for family, mode, variation, length, engine in combinations:
                result = run(family=family, mode=mode, variation=variation, length=length, engine=engine,
                             directions=off if count % 2 else None)
                assert result['result'][0] == expanded and result['ui']['studio_populated'] == [expanded]
                assert result['result'][4] == studio.canvas_text.EMPTY
                count += 1
        assert run(idea='a boat', seed=999)['result'][0] == 'a boat'
        assert run(tags_input='an orange house')['result'][0] == 'an orange house'
        for mode in ('fixed', 'reproduce'):
            x = run(wildcard_mode=mode, populated_text='  fixed: __color__? ', tags_input='ignored')
            assert x['result'][0] == '  fixed: __color__? '
        x = run(mode='Final prompt', directions={'auto_details': 'Generate', 'lighting': 'Vary'})
        assert x['result'][0] == defaults['idea'] and 'studio_populated' not in x['ui']
        k = run(idea='a red box', keep='brass hinges', avoid='red, blur', negative_prompt='glare')
        assert k['result'][0].startswith('a red box') and 'brass hinges' in k['result'][0]
        assert k['result'][1] == 'red, blur, glare'
        d = studio.Direction().run(lighting='Vary', framing_classic='Bypass', auto_details='Bypass')[0]
        selected = run(idea='A boat', directions=d)
        picked = selected['ui']['studio_choices'][0]['selected']
        assert set(picked) == {'lighting'} and picked['lighting'] in pools['lighting'][2:]
        assert selected['result'][0] == 'A boat. ' + picked['lighting']
        assert selected == run(idea='A boat', directions=d)
        assert run(idea='A boat', directions={'style':'Cinema'})['result'][0] == 'A boat. Cinema'
        for position, expected in [('before prompt', 'Ink. A boat'), ('after prompt', 'A boat. Ink')]:
            result = run(idea='A boat', directions=dict(style_prompt='Ink', style_position=position))
            assert result['result'][0] == expected
        llm.assert_not_called()
        explicit = run(idea='A boat', length='Compact', directions={'auto_details':'Generate'})
        assert explicit['result'][0] == 'A boat. A slightly elevated view with a deliberate diagonal.'
        assert explicit['ui']['studio_choices'][0]['values']['auto_details'] == 'Generate'
        print(f'Passed {count} Idea settings and explicit direction, hold, replay, negatives and opt-in checks.')


if __name__ == '__main__':
    verify()
