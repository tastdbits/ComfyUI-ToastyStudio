"""Offline smoke tests for the distributable nodes. Does not contact ComfyUI or Ollama."""
import sys, types, tempfile, os, json, importlib.util
from pathlib import Path
from unittest.mock import patch

with tempfile.TemporaryDirectory() as tmp:
    config=Path(tmp)/"settings.json"
    os.environ["TOASTYSTUDIO_CONFIG"]=str(config)
    root=Path(__file__).resolve().parents[1]
    files={}
    sys.modules["folder_paths"]=types.SimpleNamespace(base_path=tmp,get_filename_list=lambda k:files.get(k,[]))
    sys.modules["nodes"]=types.SimpleNamespace(NODE_CLASS_MAPPINGS={})
    def load(name):
        spec=importlib.util.spec_from_file_location(name,root/"runtime"/"__init__.py")
        m=importlib.util.module_from_spec(spec)
        sys.modules[name]=m
        spec.loader.exec_module(m)
        return m
    m=load("blank")
    assert len(m.PRESETS)==16 and m.Recipe.INPUT_TYPES()["optional"]["diffusion_model"][0]==[m.AUTO]
    assert not m.create_defaults.catalog()["models"]
    for f in m.PRESETS:
        r=m.info(f,"Quality","art")
        assert not any(r[k] for k in ("model","vae","encoder","adapter"))
    try:m.select("Anima","Preset","art")
    except ValueError as e: assert "model" in str(e)
    else: raise AssertionError("missing model silently accepted")
    with patch("http.client.HTTPConnection") as http:
        try: m.prompts.local_phrases("",{},[],0)
        except ValueError:pass
        else:raise AssertionError("missing Ollama settings")
        http.assert_not_called()
    files.update(checkpoints=["Pony/only"],diffusion_models=["external/one","external/two","dual"],text_encoders=["text","clip","t5"],vae=["decoder"],loras=["addon"])
    m.weights(True)
    assert m.select("Pony","Preset","photo")["model"]=="Pony/only"
    config.write_text(json.dumps({"ollama_model":"mock","ollama_port":12345,"wildcards":"words","krea_catalog":"catalog","families":{
        "Anima":{"model":"external/one","folder":"external","encoder":"text","vae":"decoder","adapter":"addon","profiles":{"Speed":{"steps":12},"Speed/photo":{"cfg":2}}},
        "Flux 1D":{"model":"dual","encoder":"clip","t5":"t5","vae":"decoder"}
    }}))
    m=load("configured")
    assert m.menus.WILDCARDS==Path(tmp)/"words"
    assert m.style_library.ROOT==Path(tmp)/"catalog"
    assert m.settings.ollama()==("mock",12345)
    with patch("http.client.HTTPConnection") as http:
        response=http.return_value.getresponse.return_value
        response.status=200
        response.read.return_value=b'{"response":"{}"}'
        m.prompts.local_phrases("",{},[],0)
        http.assert_called_once_with("127.0.0.1",12345,timeout=45)
        assert json.loads(http.return_value.request.call_args.args[2])["model"]=="mock"
    r=m.ModelRecipe().run("Anima","Speed","photo","Auto")[0]
    assert (r["model"],r["encoder"],r["steps"],r["cfg"],r["adapter"],r["attention"])==("external/one","text",12,2,"addon","Auto")
    assert m.select("Anima","Preset","art","external/two")["model"]=="external/two"
    assert m.select("Flux 1D","Preset","art")["t5"]=="t5"
    assert m.create_defaults.catalog()["models"]["external/one"]["family"]=="Anima"
    sampling=config.with_name("model-sampling.json")
    sampling.write_text("invalid")
    assert m.create_defaults.catalog()["models"]["external/one"]["steps"]==30
    sampling.write_text(json.dumps([{"family":"Anima","model":"external/one","steps":9}]),encoding="utf-8-sig")
    assert m.create_defaults.catalog()["models"]["external/one"]["steps"]==9
    files["vae"]=[]
    m.weights(True)
    try:m.select("Anima","Preset","photo")
    except ValueError as e:assert "vae" in str(e)
    else:raise AssertionError("missing VAE silently accepted")
print("Passed empty, configured, manual, dual encoder, profile, loopback and missing-weight tests")
