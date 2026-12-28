import json, sys, tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from unittest.mock import patch
from types import SimpleNamespace as NS
import runtime as t
from runtime import style_library as styles
from runtime import create_defaults as defaults
from runtime import menus
from runtime import replay
from runtime import direction

old=list(menus.FIELDS)+['detail']
with tempfile.TemporaryDirectory() as tmp,patch.object(menus,'WILDCARDS',Path(tmp)):
    Path(tmp,'scene.txt').write_text('Zebra\nAs written\nBypass\nVary\narrow\nCherry\n',encoding='utf8')
    schema=t.Direction.INPUT_TYPES()['required']
    assert list(schema)==['style_position',*sorted(old[1:-1]),'detail']
    for name,(options,*_) in list(schema.items())[:-1]:
        assert options[:2]==['Bypass','Vary'] and options[2:]==sorted(options[2:],key=str.casefold)
    assert schema['scene'][0]==['Bypass','Vary','arrow','Cherry','Zebra']
    for v in ['As written','Bypass']:
        assert not direction.choose(2,{'scene':v})
        assert styles.KreaLibrary().run(v,True,'missing')==('','')
        assert styles.KreaLibrary.IS_CHANGED(v,True)=='Bypass'
        assert styles.KreaLibrary.VALIDATE_INPUTS(v) is True
    assert direction.choose(3,{'style_position':'Vary'},menus=menus.canvas_choices())['style_position'] in ['before prompt','after prompt']
    assert 'tags_input' in t.Prompt.INPUT_TYPES()['optional'] and 'converted_idea' not in t.Prompt.INPUT_TYPES()['optional']
    kw=dict(family='Pony',idea='boat',mode='Auto',seed=2,variation='Subtle',length='Compact',engine='Seeded')
    for key in ['tags_input','converted_idea']:
        assert 'train' in t.Prompt().run(**kw,**{key:'train'})[0]
    assert 'boat' in t.Prompt().run(**kw,tags_input=' ')[0]
    inputs={'converted_idea':['1',0],'mode':'Auto'}
    payload={'prompt':{'2':dict(class_type='XStudioPrompt',inputs=inputs)}}
    t.upgrade_direction_inputs(payload)
    assert inputs=={'tags_input':['1',0],'mode':'Auto'}
    inputs['mode']='Final prompt'
    replay.prepare_final_prompt(payload)
    assert 'tags_input' not in inputs
    print(json.dumps(dict(old=old,fields=list(schema),subject=t.Direction.INPUT_TYPES()['optional']['subject'])))
with patch.object(defaults,'weights',return_value=NS(families={'Pony':(['Pony\\a'],[])},resolve=lambda k,n:n)),patch.object(defaults,'PRESETS',{'Pony':None}),patch.object(defaults,'info',return_value=dict(type='checkpoint',encoder='',vae='',steps=24,cfg=4,sampler='euler',scheduler='normal')),patch.object(defaults,'read_defaults',return_value={('Pony','Pony/a'):{'steps':10},('Pony','other\\b'):{'steps':8,'cfg':1,'sampler':'ddim','scheduler':'simple'}}):
    data=defaults.catalog()['models']
    assert data['Pony/a']['steps']==10 and data['other/b']['steps']==8 and data['other/b']['sampler']=='ddim'
print('Passed API migration, menu ordering, Bypass, tags input, model overrides and final prompt checks.')
