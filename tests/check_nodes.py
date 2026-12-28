"""Offline behavior and interoperability checks. No models or live server needed."""
from pathlib import Path
import importlib.util, sys, tempfile, json, os, copy
from types import SimpleNamespace as NS
from unittest.mock import patch
from contextlib import contextmanager


@contextmanager
def rejects(message):
    try: yield
    except ValueError as exc:
        assert message in str(exc), str(exc)
    else: raise AssertionError("Expected an error containing "+message)


def register(path):
    def bind(handler):
        assert path not in routes
        routes[path]=handler
        return handler
    return bind


class FakeGGUF:
    FUNCTION='load'
    RETURN_TYPES=('MODEL',)
    model=NS(model=object())
    @classmethod
    def INPUT_TYPES(cls):
        return {'required':{'unet_name':(['models/light.gguf','Krea 2/nested/demo.gguf'],)}}
    def load(self,unet_name):
        return (self.model,)


class Capture:
    def save_images(self,image,prefix,prompt,metadata):
        saved.append((prefix,metadata,prompt))
        return {'ui':{'images':[{'filename':'test.png'}]}}


with tempfile.TemporaryDirectory() as tmp:
    os.environ["TOASTYSTUDIO_CONFIG"]=str(Path(tmp)/'settings.json')
    routes, handlers, saved = {}, [], []
    server=NS(routes=NS(get=register,post=register),app=NS(on_startup=[]),add_on_prompt_handler=handlers.append)
    sys.modules["server"]=NS(PromptServer=NS(instance=server))
    sys.modules["aiohttp"]=NS(web=NS())
    files={'checkpoints':['Pony/example'], 'diffusion_models':['Anima/basic'],'loras':['ink']}
    sys.modules['folder_paths']=NS(base_path=tmp,get_filename_list=lambda group:files.get(group,[]),
        get_output_directory=lambda:tmp,get_full_path=lambda k,n:n)
    samplers=NS(KSampler=NS(SAMPLERS=['euler','dpmpp_2m'],SCHEDULERS=['simple','karras','flux2']))
    comfy=NS(samplers=samplers,utils=NS())
    sys.modules.update({'comfy':comfy,'comfy.samplers':samplers,'comfy.utils':comfy.utils,
         'torch':NS(isfinite=lambda x:NS(all=lambda:True))})
    img=NS(shape=(1,512,512,3))
    sys.modules['nodes']=nodes=NS(NODE_CLASS_MAPPINGS={'UnetLoaderGGUF':FakeGGUF},
        CheckpointLoaderSimple=lambda:NS(load_checkpoint=lambda name:('model','clip','vae')),
        EmptyLatentImage=lambda:NS(generate=lambda *args:({'samples':'empty'},)),
        CLIPTextEncode=lambda:NS(encode=lambda clip,text:(text,)),
        KSampler=lambda:NS(sample=lambda *args:({'samples':'sampled'},)),
        VAEDecode=lambda:NS(decode=lambda *args:(img,)),SaveImage=Capture,
        UNETLoader=lambda:NS(load_unet=lambda name,dtype:(name,)))
    folder=Path(__file__).resolve().parents[1]
    spec=importlib.util.spec_from_file_location(folder.name,folder/'__init__.py')
    pkg=importlib.util.module_from_spec(spec)
    sys.modules[folder.name]=pkg
    spec.loader.exec_module(pkg)
    keys=pkg.NODE_CLASS_MAPPINGS
    assert set(keys)==set(pkg.NODE_DISPLAY_NAME_MAPPINGS)==set(['XStudioCanvasRender', 'XStudioCheckpointSweep', 'XStudioDirection', 'XStudioFinish', 'XStudioKreaLibrary', 'XStudioLookbook', 'XStudioModelRecipe', 'XStudioOutputPath', 'XStudioPrompt', 'XStudioRecipe', 'XStudioRender', 'XStudioResolution', 'XStudioSave', 'XStudioSize', 'XStudioTagsToNaturalLanguage', 'XStudioWeights'])
    assert (folder/pkg.WEB_DIRECTORY/'style_library.js').is_file()
    t=pkg.runtime
    assert len(routes)==3 and len(handlers)==4 and not server.app.on_startup
    for name, cls in keys.items():
        assert callable(getattr(cls,cls.FUNCTION))
        assert cls.INPUT_TYPES()['required'] and cls.DESCRIPTION
        assert cls.CATEGORY=='ToastyStudio'
    ordinary={'prompt':{'1':{'class_type':'SaveImage','inputs':{'filename_prefix':'Holiday/image'}}}}
    graph=copy.deepcopy(ordinary)
    for hook in handlers:graph=hook(graph)
    assert graph==ordinary
    assert t.OutputPath().run('Alternate','Pony','General/test')[1]=='Alternate/test'
    with rejects('parent-directory'): t.OutputPath().run('General','Pony','../private')
    with rejects('Orion4D'):t.Lookbook().run('[]')
    class Orion:pass
    def _parse_stack_state(raw):return ([dict(name='ink')],True)
    def _resolve_trigger_data(path):return ('ink drawing',)
    nodes.NODE_CLASS_MAPPINGS['Orion4DModelOnlyLoRAStack']=Orion
    assert t.Lookbook().run('[]')[0]=='ink drawing'
    assert t.Finish().run('','ink, Ink',True)==('ink',)
    assert t.Finish().run('sunset','ink',False)==('sunset',)
    assert t.TagsToNaturalLanguage().run('')[0]==''
    tags=t.TagsToNaturalLanguage().run('sailboat, blue_sky, ocean, masterpiece')[0]
    assert 'sailboat' in tags and 'masterpiece' not in tags
    assert t.style_library.KreaLibrary().run('As written')==('','')
    directions=t.Direction().run(style_prompt='Blue ink',detail='fine lines')[0]
    for family in t.FAMILIES:
        opts=dict(family=family,idea='A blue boat',seed=123,mode='Auto',variation='Balanced',length='Compact',keep='',avoid='',engine='Seeded',directions=directions)
        prompt=t.Prompt().execute(**opts)['result']
        assert prompt==t.Prompt().execute(**opts)['result'] and prompt[3]==family
        assert t.Prompt().execute(**dict(opts,mode='Final prompt',converted_idea=tags))['result'][0]==opts['idea']
        for ratio in t.RATIOS:
            for mp in (.25,1,4):
                size=t.Size().run(family,ratio,mp)
                assert size==t.Resolution().run(family,'Aspect + MP',ratio,mp,0,0)[:2]
    with rejects('reference image'): t.Resolution().run('Pony','Source aspect','1:1',1,0,0)
    # Manual pixels and stored sizes are independent of a model's sampling grid.
    picker=t.Resolution()
    for family in t.FAMILIES:
        for grid in ('Auto','1'):
            manual=picker.execute(family=family,size_mode='Width + height',width=1665,height=1025,multiple_of=grid)
            assert manual['result'][:2]==(1665,1025) and '1665' in manual['ui']['studio_size'][0]
    assert picker.run('Anima','Width + height',width=1368,height=768)[:2]==(1368,768)
    assert t.native_canvas.sampling_size('Anima',1368,768)==(1368,768)
    assert picker.run('Qwen 2.1','Width + height',width=1368,height=768,multiple_of='8')[:2]==(1368,768)
    with rejects('divisible by 16'):
        picker.run('Anima','Width + height',width=1368,height=768,multiple_of='16')
    with rejects('4.5 MP'): picker.run('Anima','Width + height',width=2501,height=1801)
    with rejects('4096'): picker.run('Anima','Width + height',width=4097,height=513)
    res=t.Resolution()
    ref=NS(shape=(1,652,820,3))
    assert res.run(size_mode='Source size',reference=ref)[:2]==(820,652)
    # Round half-grid values to the nearest even grid index, like the canvas.
    aligned=res.execute(size_mode='Source size',reference=ref,multiple_of='8')
    assert aligned['result'][:2]==(816,656)
    assert aligned['ui']['studio_size']==[aligned['result'][2]]
    assert res.run(size_mode='Source aspect',reference=ref)[:2]==t.dimensions(None,'820:652',1,8)
    assert res.run(size_mode='Width + height',width=6001,height=512)[:2]==(6001,512)
    assert res.run('Qwen 2.1','Source size',reference=ref,multiple_of='1')[:2]==(832,640)
    with rejects('4.5 MP'): res.run('Pony','Width + height',width=4096,height=2048)
    with rejects('16384'): res.run(size_mode='Source size',reference=NS(shape=(1,1,20000,3)))
    def load_gguf():
        return t.CheckpointSweep().run('models','models/light.gguf','Fixed')
    assert load_gguf()[0] is FakeGGUF.model
    assert t.create_defaults.catalog()['models']['Krea 2/nested/demo.gguf']['family']=='Krea 2'
    other=NS(model=object())
    with patch.object(FakeGGUF,'RETURN_TYPES',('AUX','MODEL')), patch.object(
            FakeGGUF,'load',return_value={'ui':other,'result':(other,[FakeGGUF.model])}):
        assert load_gguf()==(FakeGGUF.model,)
    with patch.object(FakeGGUF,'load',return_value=NS(result=([FakeGGUF.model,FakeGGUF.model],))):
        assert load_gguf()==(FakeGGUF.model,)
    with patch.object(FakeGGUF,'load',return_value={'ui':other,'result':(None,)}):
        with rejects('0 distinct models'):load_gguf()
    with patch.object(FakeGGUF,'load',return_value=([FakeGGUF.model,other],)):
        with rejects('2 distinct models'):load_gguf()
    assert t.CheckpointSweep().run('Anima','Anima/basic','Fixed')==('Anima/basic',)
    with rejects('Choose a model'):t.CheckpointSweep().run('Anima','missing','Fixed')
    args=('Pony','Preset','photo','Auto')
    r,settings=t.ModelRecipe().run(*args)
    assert r==json.loads(settings)==t.Recipe().run(*args,'',1)[0]
    with rejects('filename'):t.Recipe().run(*args,'',1,lora_stack='[{}]')
    with rejects('Duplicate'):t.Recipe().run(*args,'ink',1,lora_stack='[{"name":"ink"}]')
    bundle,model,clip=t.Weights().run(r)
    assert bundle[1:]==('model','clip','vae')
    extra={'workflow': {'nodes':[]}}
    result,record=t.Render().run(r,'boat','rain',512,512,5,0,weights=bundle,extra_pnginfo=extra)
    assert extra=={'workflow':{'nodes':[]}}
    assert result is img and json.loads(record)['seed']==5
    a=dict(r,lora='ink',strength=.6,loras=[dict(name='blue',strength=.5,clip=0)])
    graph={'r':{'inputs':{'stacked_model':['a',0]}},'a':{'class_type':'LoraLoader','inputs':dict(lora_name='red',strength_model=.5,strength_clip=.3)}}
    rec=t.Render().run(a,'boat','',512,512,7,0,weights=(a,model,clip,'vae'),stacked_model=model,prompt=graph,unique_id='r')[1]
    assert [row['name'] for row in json.loads(rec)['loras']]==['ink','blue','red'] and len(a['loras'])==1
    canvas,details=t.CanvasRender().run(model,clip,'vae','Pony','boat','rain',512,512,8,20,4,'euler','simple','Auto')
    assert canvas is img and json.loads(details)['steps']==20
    # Check both the internal latent and final crop for off-grid dimensions.
    from unittest.mock import MagicMock
    decoded=MagicMock()
    latent_node=MagicMock()
    latent_node.generate.return_value=({'samples':'empty'},)
    with patch.object(nodes,'EmptyLatentImage',return_value=latent_node), patch.object(
            nodes,'VAEDecode',return_value=NS(decode=lambda *args:(decoded,))):
        odd,meta=t.CanvasRender().run(model,clip,'vae','Anima','boat','rain',1665,1025,8,20,4,'euler','simple','Auto')
    latent_node.generate.assert_called_once_with(1672,1032,1)
    decoded.__getitem__.assert_called_once_with((slice(None),slice(3,1028),slice(3,1668),slice(None)))
    assert odd is decoded.__getitem__.return_value.contiguous.return_value
    assert (json.loads(meta)['width'],json.loads(meta)['height'])==(1665,1025)

    # Krea 2 is available in both menus. Only Edit needs the native Krea encoder.
    choices=t.create_defaults.catalog()
    for menu in (choices,choices['edit']):
        assert menu['families']['Krea 2']['type']=='krea2'
        assert menu['models']['Krea 2/nested/demo.gguf']['family']=='Krea 2'
    class Pixels:
        def __init__(self,width,height):
            self.shape=(1,height,width,3)
        def movedim(self,*args):return self
        def __getitem__(self,key):return self
    ref=Pixels(1024,512)
    latent=NS(ndim=5,shape=(1,16,1,64,128))
    vae=NS(encode=MagicMock(return_value=latent))
    def resize(pixels,width,height,method,crop):
        if method=='lanczos':
            assert pixels is ref and (width,height,crop)==(1024,512,'center')
            return ref
        assert (width,height,method,crop)==(768,384,'area','disabled')
        return Pixels(width,height)
    def tokenize(text,images,skip_template):
        assert skip_template and text.startswith('user <|vision_start|><|image_pad|><|vision_end|>')
        assert len(images)==1 and images[0].shape==(1,384,768,3)
        return text
    encoder=NS(tokenize=tokenize,encode_from_tokens_scheduled=lambda tokens:tokens)
    sampler=MagicMock()
    sampler.sample.return_value=({'samples':'sampled'},)
    def krea(cfg,source):
        _,meta=t.CanvasRender().run(model,encoder,vae,'Krea 2','boat','rain',1024,512,8,8,cfg,
                                    'euler','simple','Auto',reference=source)
        return json.loads(meta),sampler.sample.call_args.args[6:8]
    with patch.object(nodes,'KSampler',return_value=sampler), \
         patch.object(nodes,'ConditioningZeroOut',return_value=NS(zero_out=lambda cond:('zero',)),create=True), \
         patch.object(comfy.utils,'common_upscale',resize,create=True), \
         patch.dict(sys.modules,{'node_helpers':NS(conditioning_set_values=lambda cond,values:(cond,values)),
                                 'comfy.text_encoders.krea2':None}):
        meta,pair=krea(3,None)
        assert meta['mode']=='Create' and 'reference_method' not in meta and pair==('boat','rain')
        vae.encode.assert_not_called()
        with rejects('native Krea 2'):krea(1,ref)
        sys.modules['comfy.text_encoders.krea2']=NS(KREA2_TEMPLATE='user {}')
        for cfg in (1,3):
            meta,(pos,neg)=krea(cfg,ref)
            assert meta['mode']=='Edit' and 'indexed' in meta['reference_method']
            vae.encode.assert_called_with(ref)
            assert pos[0].endswith('boat') and (neg[0]=='zero' if cfg==1 else neg[0].endswith('rain'))
            assert pos[1]==neg[1]==dict(reference_latents=[latent],reference_latents_method='index')
        for shape in ((1,4,64,128),(1,16,2,64,128),(1,48,1,64,128)):
            vae.encode.return_value=NS(ndim=len(shape),shape=shape)
            with rejects('single-frame Wan VAE'):krea(1,ref)
    with rejects('record'):t.Save().run(img,'{}')
    t.Save().run(img,record,output_path='General/test')
    assert saved[0][0].startswith('General/test/') and saved[0][1]['studio']['positive']=='boat'
    sensitive=json.dumps(dict(json.loads(record),loras=[{'name':'hidden'}],sweep={'name':'hidden'}))
    t.Save().run(img,sensitive,prompt={'hidden':{}},extra_pnginfo={'workflow':'hidden'},output_path='General/test',embed_metadata=False)
    assert saved[-1]==('General/test/Image',None,None)
    assert not server.app.on_startup
    t.settings.SETTINGS['extend_savers']=True
    t.activate('XStudioSave')
    assert len(server.app.on_startup)==1
    print('Passed all 16 node behavior checks, 480 size combinations, isolated routes and simulated renders including Krea 2 edits.')
