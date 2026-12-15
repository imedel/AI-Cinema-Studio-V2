"""ASCV2 2.3 · personaje fiel: composición en alta resolución, hoja Ingredients y opciones recomendadas."""
from __future__ import annotations

import shutil

import pytest
from PIL import Image

from .conftest import make_image
from .test_v22 import H, _character_with_ref, _new, _upload, _wait, client, textured  # noqa: F401

ALL = {"ltx": True, "ltx25": True, "ingredients": True, "flux": True, "dino": True}


def _st(w=512, h=320, frames=97, mode="distilled"):
    return {"width": w, "height": h, "frames": frames, "fps": 24, "mode": mode}


def _ids(rec):
    return {it["id"]: it for it in rec["items"]}


# --- asesor ----------------------------------------------------------------------------------------

def test_recomendaciones_con_hoja_de_referencia():
    from ascv2 import fidelity

    ana = _new("Ana", aspecto_en="a woman in her thirties with long brown hair, wearing a white clinic coat")
    block = {"cast": [{"id": ana["id"]}], "voz": "ninguna", "identidad": "auto", "topologia": "standard"}
    r = fidelity.recommend(workflow="i2v", engine="ltx", model_id="ltx25-q8", st=_st(), block=block,
                           installed=ALL)
    it = _ids(r)
    assert r["uses_sheet"] and it["hoja"]["state"] == "ok"
    assert it["topologia"]["state"] == "todo" and r["patch"]["topologia"] == "single"
    assert r["patch"]["resolution"] == "personaje" and abs(r["patch"]["sec"] - 121 / 24) < 1e-9
    assert it["componer"]["action"] == "componer" and it["comprobar"]["patch"] == {"comprobar": True}
    assert it[f"aspecto:{ana['id']}"]["state"] == "ok"
    assert it[f"refs:{ana['id']}"]["state"] == "todo"  # sin fotos
    assert r["best"]["identidad"] == "ingredients" and r["pending"] >= 4
    for x in r["items"]:  # cada recomendación cita al menos una fuente conocida
        assert x["sources"] and all(s in r["sources"] for s in x["sources"])
    # Ya aplicadas: nada pendiente de vídeo
    block.update(topologia="single", comprobar=True)
    r2 = fidelity.recommend(workflow="i2v", engine="ltx", model_id="ltx25-q8", st=_st(768, 448, 121), block=block,
                            composed=True, installed=ALL)
    assert not {"topologia", "resolution", "sec", "comprobar"} & set(r2["patch"])
    assert _ids(r2)["componer"]["state"] == "ok"


def test_recomendaciones_sin_hoja_y_con_voces_guardadas():
    from ascv2 import fidelity

    sin = {**ALL, "ingredients": False}
    r = fidelity.recommend(workflow="flf", engine="ltx", model_id="ltx25-q8", st=_st(frames=193),
                           block={"cast": [], "identidad": "auto"}, installed=sin)
    it = _ids(r)
    assert it["hoja"]["state"] == "unavailable" and it["hoja"]["action"] == "modelos"
    assert r["patch"]["mode"] == "two-stage" and r["patch"]["resolution"] == "final"
    assert r["patch"]["integrar"] is True and abs(r["patch"]["sec"] - 121 / 24) < 1e-9
    assert it["motor"]["state"] == "ok"  # 2.3.1: en Fotograma a fotograma también se elige motor
    r = fidelity.recommend(workflow="flf", engine="wan14b", model_id=None, st=_st(frames=81), block={}, installed=ALL)
    assert r["patch"]["engine"] == "ltx"  # los personajes necesitan LTX
    # Voces guardadas → a2v: la hoja no se aplica (aviso, sin forzar la identidad)
    r = fidelity.recommend(workflow="i2v", engine="ltx", model_id="ltx25-q8", st=_st(),
                           block={"cast": [], "voz": "guardada"}, installed=ALL)
    it = _ids(r)
    assert it["voz"]["state"] == "warn" and it["hoja"]["state"] == "warn" and "identidad" not in r["patch"]
    # Motor Wan en el Estudio → cambiar a LTX
    r = fidelity.recommend(workflow="i2v", engine="fastwan", model_id=None, st=_st(), block={}, installed=ALL)
    assert r["patch"]["engine"] == "ltx"


def test_celdas_latentes_de_la_cara():
    from ascv2 import fidelity

    a = fidelity.face_cells(320, "distilled")  # 512×320 destilado: primera pasada a 160 px
    assert a["first_pass_height"] == 160 and a["cells"] == 1.25 and not a["ok"]
    b = fidelity.face_cells(448, None, "ic-lora", "single")  # una pasada completa
    assert b["first_pass_height"] == 448 and b["cells"] == 3.5 and b["ok"]
    assert fidelity.face_cells(448, "one-stage")["first_pass_height"] == 448


# --- tamaño de entrenamiento y memoria --------------------------------------------------------------

def test_tamano_personaje_y_riesgo_de_memoria():
    from ascv2 import controls

    assert controls.trained_size("16:9", 1920, 1080, 768, 448, 64) == (768, 448)
    assert controls.trained_size("9:16", 1080, 1920, 768, 448, 64) == (448, 768)
    assert controls.trained_size("auto", 1920, 1080, 768, 448, 64) == (768, 448)
    assert controls.trained_size("1:1", 1000, 1000, 768, 448, 64) == (576, 576)
    m = controls.memory_risk("ltx", 768, 448, 121)  # el preajuste «untested» no cuenta como probado
    assert m["level"] == "warn" and m["reference_tokens"] == 22 * 14 * 13


def test_resolucion_personaje_en_ajustes(tmp_path):
    from ascv2.runner import GenParams, resolved_settings

    img = make_image(tmp_path / "a.png", 1280, 720)
    st = resolved_settings(GenParams(image=str(img), prompt="x", resolution="personaje", duration_s=5), "ltx")
    assert (st["width"], st["height"], st["frames"]) == (768, 448, 121)


# --- motor: refinado con la hoja ---------------------------------------------------------------------

def test_ltx_ic_lora_topologias(tmp_path):
    from ascv2.engines import get_engine
    from ascv2.engines.base import GenRequest

    e = get_engine("ltx")

    def cmd(topo):
        return e.command(GenRequest(image=tmp_path / "a.png", prompt="p", output=tmp_path / "o.mp4", width=768,
                                    height=448, frames=121, seed=1, model_dir=tmp_path, model_id="ltx25-q8",
                                    extra={"pipeline": "ic-lora", "ic_lora": "l.safetensors", "sheet": "s.png",
                                           "ic_topology": topo}))
    assert "--single-stage" in cmd("single") and "--stage-2-ic-lora" not in cmd("single")
    assert "--stage-2-ic-lora" in cmd("stage2")
    c = cmd("standard")
    assert "--single-stage" not in c and "--stage-2-ic-lora" not in c and "--loop-still-references" in c
    assert "--single-stage" not in cmd(None)


# --- hoja Ingredients: formato de texto y 121 fotogramas -------------------------------------------

def test_ingredients_texto_en_dos_partes_y_121_fotogramas(tmp_path, monkeypatch):
    from ascv2 import cast_pipeline, manifest
    from ascv2 import characters as chars

    real = manifest.is_installed
    monkeypatch.setattr(manifest, "is_installed", lambda m: True if m == cast_pipeline.INGREDIENTS_ID else real(m))
    a = _new("Ana", consent=True, aspecto_en="a woman with curly red hair, wearing a navy blazer")
    chars.add_reference(a["id"], textured(tmp_path / "f.png", seed=1), "frontal")
    chars.add_reference(a["id"], textured(tmp_path / "c.png", seed=2), "cuerpo")
    block = cast_pipeline.validate({"cast": [{"id": a["id"]}], "identidad": "ingredients", "topologia": "single"})
    assert block["topologia"] == "single" and block["vestuario"] is True
    with pytest.raises(cast_pipeline.CastError):
        cast_pipeline.validate({"cast": [{"id": a["id"]}], "topologia": "rara"})
    pl = cast_pipeline.plan_for(block, "she waves", 4.0, 97, 24, "ltx25-q8")
    gp = pl["global_prompt"]
    assert gp.startswith("Reference sheet: ") and "\n\nGenerated video: " in gp
    assert "curly red hair" in gp.split("Generated video:")[0] and "front-facing face close-up" in gp
    prep = make_image(tmp_path / "p.png", 768, 448)
    res = cast_pipeline.prepare(tmp_path, block, prompt="she waves", st={"fps": 24, "frames": 97, "width": 768,
                                                                         "height": 448},
                                prepared=prep, end_prepared=None, model_id="ltx25-q8", engine_name="demo", seed=1,
                                max_frames=481, frame_rule="8k+1", emit=lambda d: None, cancel=None)
    assert res["frames"] == 121 and res["extra"]["ic_topology"] == "single"
    assert res["extra"]["pipeline"] == "ic-lora" and res["prompt"].startswith("Reference sheet:")


# --- composición en alta resolución ----------------------------------------------------------------

def test_hq_size():
    from ascv2 import imagegen

    w, h = imagegen.hq_size(512, 320)
    assert w % 16 == 0 and h % 16 == 0 and abs(w * h / 2**20 - 1) < 0.05 and abs(w / h - 1.6) < 0.02


def test_composicion_tres_vistas_y_vestuario_fijo(tmp_path, monkeypatch):
    from ascv2 import cast_pipeline, imagegen
    from ascv2 import characters as chars

    calls = []

    def fake_edit(imgs, prompt, out, **kw):
        calls.append({"n": len(imgs), "prompt": prompt, "w": kw["width"], "h": kw["height"]})
        shutil.copy(imgs[0], out)
        return out

    monkeypatch.setattr(imagegen, "edit", fake_edit)
    a = _new("Ana", consent=True)
    for i, v in enumerate(("frontal", "cuerpo", "tres_cuartos", "perfil")):
        chars.add_reference(a["id"], textured(tmp_path / f"{v}.png", seed=i), v)
    assert [p.name for p in cast_pipeline.refs_for(chars.get(a["id"]))] == \
        [r["file"] for v in ("frontal", "cuerpo", "tres_cuartos") for r in chars.get(a["id"])["refs"] if r["view"] == v]
    block = {"cast": [{"id": a["id"], "entrada": "ambos", "accion": ""}], "vestuario": True}
    src = {"inicio": make_image(tmp_path / "s.png", 1280, 720), "final": make_image(tmp_path / "e.png", 1280, 720)}
    res, hq = cast_pipeline.compose_frames(tmp_path, block, "en", src, 512, 320, "auto", 7, lambda d: None, None)
    # inicio: base + 3 vistas; final: base + 2 vistas + el inicio compuesto (vestuario fijo)
    assert [c["n"] for c in calls] == [4, 4]
    assert "image 4 exactly" in calls[1]["prompt"] and "images 2 to 3" in calls[1]["prompt"]
    assert "images 2 to 4" in calls[0]["prompt"]
    assert (calls[0]["w"], calls[0]["h"]) == imagegen.hq_size(512, 320)
    assert Image.open(res["inicio"]).size == (512, 320) and Image.open(hq["inicio"]).size == imagegen.hq_size(512, 320)
    assert not list(tmp_path.glob("*_paso*"))  # sin restos intermedios
    calls.clear()
    block["vestuario"] = False
    cast_pipeline.compose_frames(tmp_path, block, "en", src, 512, 320, "auto", 7, lambda d: None, None)
    assert [c["n"] for c in calls] == [4, 4] and "image 4 exactly" not in calls[1]["prompt"]


# --- API ---------------------------------------------------------------------------------------------

def test_api_recomendaciones_y_personaje_en_el_estudio(client, tmp_path):
    ana = _character_with_ref(client, tmp_path, "Ana", aspecto_en="a woman with curly red hair, wearing a navy blazer")
    a = _upload(client, make_image(tmp_path / "a.png"))
    r = client.post("/api/characters/recommend", headers=H, json={
        "upload": a, "engine": "demo", "workflow": "i2v", "characters": {"cast": [{"id": ana}]}})
    assert r.status_code == 200, r.text
    assert any(it["id"] == "encuadre" for it in r.json()["items"]) and "sources" in r.json()
    assert client.post("/api/characters/recommend", headers=H, json={"engine": "demo"}).status_code == 400
    # Estudio (i2v) con personaje y motor de prueba: se genera
    r = client.post("/api/generate", headers=H, json={"upload": a, "prompt": "", "engine": "demo",
                                                    "characters": {"cast": [{"id": ana}], "identidad": "anclas"}})
    assert r.status_code == 200, r.text
    t = _wait(client, r.json()["id"])
    assert t["state"] == "done", t
    assert t["result"]["characters"]["pipeline"] == "generate"
    # Componer sin FLUX.2 instalado: error claro antes de encolar
    r = client.post("/api/characters/compose", headers=H, json={"upload": a, "cast": [{"id": ana}]})
    assert r.status_code == 400 and "FLUX.2" in r.json()["detail"]
    assert "topologies" in client.get("/api/characters").json()


def test_api_componer_vista_previa(client, tmp_path, monkeypatch):
    from ascv2 import cast_pipeline, imagegen

    ana = _character_with_ref(client, tmp_path, "Ana")
    a = _upload(client, make_image(tmp_path / "a.png", 1280, 720))
    monkeypatch.setattr(imagegen, "available", lambda: True)
    seen = {}

    def fake_edit(imgs, prompt, out, **kw):
        seen.update(n=len(imgs), w=kw["width"], h=kw["height"])
        Image.open(imgs[0]).save(out)
        return out

    monkeypatch.setattr(imagegen, "edit", fake_edit)
    r = client.post("/api/characters/compose", headers=H, json={
        "upload": a, "cast": [{"id": ana, "accion": "sitting on the sofa"}], "engine": "demo", "seed": 5})
    assert r.status_code == 200, r.text
    t = _wait(client, r.json()["id"])
    assert t["state"] == "done", t
    res = t["result"]
    assert res["upload"].endswith("__con_personajes_5.png") and res["original"] == a and res["seed"] == 5
    assert (res["width"], res["height"]) == (seen["w"], seen["h"]) and seen["n"] == 2  # base + su única foto
    from ascv2.paths import get_paths

    assert (get_paths().projects / "_subidas" / res["upload"]).is_file()
    # La imagen compuesta sirve como imagen del vídeo
    r = client.post("/api/estimate", headers=H, json={"upload": res["upload"], "engine": "demo"})
    assert r.status_code == 200, r.text
    assert cast_pipeline.CastError  # noqa: B018 - el módulo sigue exportando el error
