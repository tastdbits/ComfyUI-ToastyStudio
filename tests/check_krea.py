"""Regression tests for the Krea prompt and preview using a temporary catalog."""
import asyncio, json, math, sys, tempfile, types
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from unittest.mock import patch
from runtime import style_library as krea

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    file = root / "data" / "styles.json"
    file.parent.mkdir()
    rows = [
        ("Vogue Editorial", "Soft light, VOGUE, vivid color.", "Editorial. Soft light, vivid color."),
        ("Vogue", "Vogue-inspired lighting", "inspired lighting"),
        ("Studio", "Vogue’s dramatic shadows", "Studio. dramatic shadows"),
        ("Voguette", "Film grain (Vogue)", "Voguette. Film grain"),
        ("Natural", "Late afternoon light.", "Natural. Late afternoon light."),
        ("VOGUE", "vogue", ""),
    ]
    data = dict(styles=[dict(name=n,descriptor=d,categories=[n]) for n,d,_ in rows])
    file.write_text(json.dumps(data), encoding="utf8")
    routes = {}
    def route(path):
        return lambda fn: routes.setdefault(path,fn)
    server = types.SimpleNamespace(routes=types.SimpleNamespace(get=route))
    modules = dict(server=types.SimpleNamespace(PromptServer=types.SimpleNamespace(instance=server)),
                   aiohttp=types.SimpleNamespace(web=types.SimpleNamespace(json_response=lambda obj:obj)))
    with patch.object(krea,"ROOT",root), patch.dict(sys.modules,modules):
        krea.install()
        request=types.SimpleNamespace(match_info={"asset":"data/styles.json"})
        preview=asyncio.run(next(iter(routes.values()))(request))
        node=krea.KreaLibrary()
        assert node.run("Bypass",randomize_all=True)==("","")
        assert math.isnan(node.IS_CHANGED("Studio",randomize_all=True))
        assert node.IS_CHANGED("Bypass",randomize_all=True)=="Bypass"
        with patch.object(krea.random,"choice",side_effect=lambda choices:choices[0]):
            for category_toggle in (True, False):
                result=node.run("Studio",category_toggle,"Studio",randomize_all=True)
                assert result["result"][1]==rows[0][0]
                assert result["ui"]["selected_style"]==[rows[0][0]]
        assert node.run("As written")==("","")
        for item,(name,_,expected) in zip(preview["styles"],rows,strict=True):
            assert node.run(name)==(expected,name)
            assert node.run("As written",True,name)==("","")
            assert node.run("Bypass",True,name)==("","")
            assert node.run(name,True,name)==dict(ui=dict(selected_style=[name]),result=(expected,name))
            assert item["style_prompt"]==expected
        assert json.loads(file.read_bytes())==data
print("Krea fixed, randomized and preview tests passed. Catalog unchanged.")
