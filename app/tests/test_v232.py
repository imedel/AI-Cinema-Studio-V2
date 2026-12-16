"""ASCV2 2.3.2 · identidad del personaje en «Animar imagen»: inicio desde la hoja, fuerza de la IC-LoRA,
hoja v2 (cara en grande + giro + escenario), identidad facial (YuNet + SFace) y relevo entre tramos."""
from __future__ import annotations

import importlib.util

import numpy as np
import pytest
from PIL import Image

from .conftest import make_image
from .test_v22 import H, _character_with_ref, _new, _upload, _wait, client, textured  # noqa: F401
from .test_v23 import ALL, _ids, _st


def _with_ref(tmp_path, name, seed, views=("frontal",), **kw):
    from ascv2 import characters as chars

    a = _new(name, consent=True, **kw)
    for i, v in enumerate(views):
        size = (900, 1100) if v in ("frontal", "tres_cuartos", "perfil") else (600, 1100)
        chars.add_reference(a["id"], textured(tmp_path / f"{name}_{v}.png", *size, seed=seed * 10 + i), v)
    return chars.get(a["id"])


# --- validación -------------------------------------------------------------------------------------

def test_inicio_y_fuerza(tmp_path):
    from ascv2 import cast_pipeline as cp

    a = _with_ref(tmp_path, "Ana", 1)
    b = cp.validate({"cast": [{"id": a["id"]}], "inicio": "referencia", "vigilar": True})
    assert b["inicio"] == "referencia" and b["fuerza"] == cp.DEFAULT_LORA_STRENGTH == 1.3 and b["vigilar"]
    assert cp.uses_setting(b)
    # Fotograma a fotograma: siempre se anclan los dos fotogramas
    f = cp.validate({"cast": [{"id": a["id"]}], "inicio": "referencia"}, workflow="flf")
    assert f["inicio"] == "imagen" and not cp.uses_setting(f)
    assert cp.validate({"cast": [{"id": a["id"]}], "fuerza": "1.15"})["fuerza"] == 1.15
    for bad in (0.5, 2, "x"):
        with pytest.raises(cp.CastError):
            cp.validate({"cast": [{"id": a["id"]}], "fuerza": bad})
    with pytest.raises(cp.CastError):
        cp.validate({"cast": [{"id": a["id"]}], "inicio": "otro"})
    # Compatibilidad: sin el campo, como en 2.3.1 (la imagen es el fotograma 0)
    assert cp.validate({"cast": [{"id": a["id"]}]})["inicio"] == "imagen"


# --- comando LTX ------------------------------------------------------------------------------------

def _cmd(tmp_path, **extra):
    from ascv2.engines import get_engine
    from ascv2.engines.base import GenRequest

    return get_engine("ltx").command(GenRequest(
        image=tmp_path / "a.png", prompt="p", output=tmp_path / "o.mp4", width=768, height=448, frames=121, seed=1,
        model_dir=tmp_path, model_id="ltx25-q8",
        extra={"pipeline": "ic-lora", "ic_lora": "l.safetensors", "sheet": "s.png", "ic_topology": "single",
               **extra}))


def test_ltx_sin_ancla_en_el_fotograma_0_y_fuerza(tmp_path):
    c = _cmd(tmp_path, start_anchor=False, ic_strength=1.3)
    assert str(tmp_path / "a.png") not in c  # como se entrenó Ingredients: nada fija el fotograma 0
    i = c.index("--lora")
    assert c[i + 1:i + 3] == ["l.safetensors", "1.3"]
    assert c[c.index("--video-conditioning") + 1] == "s.png"
    c = _cmd(tmp_path, ic_strength=1)  # por defecto, la imagen sí es el fotograma 0
    i = c.index(str(tmp_path / "a.png"))
    assert c[i - 1] == "--image" and c[c.index("--lora") + 2] == "1.0"
    # Con ancla desactivada siguen entrando las guías de contexto (relevo entre tramos)
    c = _cmd(tmp_path, start_anchor=False, context_frames=[[str(tmp_path / "ctx.png"), -8, 1.0]])
    assert str(tmp_path / "ctx.png") in c and str(tmp_path / "a.png") not in c


# --- hoja v2 ----------------------------------------------------------------------------------------

def test_pack_llena_la_caja_sin_solaparse():
    from ascv2.characters import _pack

    boxes = _pack([1.0, 0.55, 0.55, 0.8], 100, 0, 400, 300, 8)
    assert len(boxes) == 4
    for x, y, w, h in boxes:
        assert 100 <= x and x + w <= 500 + 1 and 0 <= y and y + h <= 300 + 1
    for i, a in enumerate(boxes):  # sin solapes
        for b in boxes[i + 1:]:
            assert a[0] + a[2] <= b[0] + 1 or b[0] + b[2] <= a[0] + 1 or a[1] + a[3] <= b[1] + 1 or b[1] + b[3] <= a[1] + 1
    assert _pack([], 0, 0, 10, 10, 1) == []


def test_hoja_v2_un_personaje_con_escenario(tmp_path):
    from ascv2 import characters as chars

    a = _with_ref(tmp_path, "Ana", 2, views=("frontal", "cuerpo", "tres_cuartos", "perfil", "espalda"))
    scene = make_image(tmp_path / "escena.png", 1280, 720)
    out = tmp_path / "hoja.png"
    info = chars.build_sheet([a], out, 768, 448, setting=scene)
    assert info["layout"] == "v2" and info["setting"]
    panels = info["panels"]
    face = [p for p in panels if p["panel"] == "face"]
    turn = [p for p in panels if p["panel"] == "turn"]
    sett = [p for p in panels if p["panel"] == "setting"]
    assert len(face) == 1 and face[0]["view"] == "frontal" and face[0]["where"] == "Top Row Left"
    assert {p["view"] for p in turn} == {"cuerpo", "tres_cuartos", "perfil", "espalda"}
    assert all(p["where"] == "Top Row Right" for p in turn)
    assert sett and sett[0]["where"] == "Bottom Row"
    # la cara es el panel más grande de los del personaje («bigger panels carry over better»)
    area = lambda p: p["box"][2] * p["box"][3]  # noqa: E731
    assert area(face[0]) >= max(area(p) for p in turn)
    im = Image.open(out)
    assert im.size == (768, 448)
    # el escenario ocupa buena parte de la franja inferior (recorte panorámico ≤ 2,4:1)
    a_ = np.asarray(im.convert("L"))[int(448 * 0.66) + 10:-10]
    cols = np.where(a_.max(axis=0) > 0)[0]
    assert cols.size and (cols[-1] - cols[0]) > 300


def test_hoja_v2_dos_personajes_y_texto(tmp_path, monkeypatch):
    from ascv2 import cast_pipeline as cp
    from ascv2 import characters as chars
    from ascv2 import manifest

    a = _with_ref(tmp_path, "Ana", 3, views=("frontal", "cuerpo"), aspecto_en="a woman with curly red hair")
    b = _with_ref(tmp_path, "Luis", 4, views=("frontal", "perfil"), aspecto_en="a man with a grey beard")
    lay = chars.sheet_layout([a, b], 768, 448, setting=True)
    assert [c["where_face"] for c in lay["chars"]] == ["Left Column Top", "Right Column Top"]
    assert lay["setting"] == (0, int(round(448 * (1 - chars.SETTING_FRAC))), 768, 448 - int(round(448 * 0.66)))
    d = cp.sheet_description([a, b], setting=True)
    assert "**Left Column Top (Character):** A woman with curly red hair" in d
    assert "**Right Column Bottom (Character):** turnaround of the same person" in d and "side profile" in d
    assert "**Bottom Row (Setting):**" in d and d.endswith("no text.")
    # Sin escenario no se nombra
    assert "Setting" not in cp.sheet_description([a, b])
    real = manifest.is_installed
    monkeypatch.setattr(manifest, "is_installed", lambda m: True if m == cp.INGREDIENTS_ID else real(m))
    blk = cp.validate({"cast": [{"id": a["id"]}], "identidad": "ingredients", "inicio": "referencia"})
    pl = cp.plan_for(blk, "She waves.", 121 / 24, 121, 24, "ltx25-q8")
    assert pl["inicio"] == "referencia" and "Bottom Row (Setting)" in pl["global_prompt"]


def test_recorte_de_la_cara_en_la_hoja(tmp_path):
    """Con el análisis hecho, el panel grande es el recorte de la cara (y se invalida si cambian las fotos)."""
    from ascv2 import characters as chars

    a = _with_ref(tmp_path, "Eva", 5, views=("frontal", "cuerpo"))
    files = [r["file"] for r in a["refs"]]
    crop = chars.char_dir(a["id"]) / chars.FACE_PANEL
    Image.new("RGB", (300, 400), (200, 150, 120)).save(crop)
    chars.set_face_info(a["id"], {"panel": True, "panel_source": files[0],
                                  "refs": {f: {"faces": 1, "sim": 0.9} for f in files}})
    meta = chars.get(a["id"])
    assert chars.face_panel(meta) == crop
    info = chars.build_sheet([meta], tmp_path / "h.png", 768, 448)
    face = next(p for p in info["panels"] if p["panel"] == "face")
    assert face["crop"] and face["file"] == files[0]
    # el recorte se sirve como imagen del personaje
    assert chars.ref_path(a["id"], chars.FACE_PANEL) == crop
    # una foto nueva invalida el análisis
    chars.add_reference(a["id"], textured(tmp_path / "Eva_x.png", seed=99), "perfil")
    assert chars.face_panel(chars.get(a["id"])) is None
    kit = chars.kit_status(chars.get(a["id"]))
    assert kit["missing"] == ["tres_cuartos", "espalda"] and not kit["complete"]


# --- identidad facial: funciones puras ----------------------------------------------------------------

def _face_script():
    from ascv2.paths import get_paths

    spec = importlib.util.spec_from_file_location("face_id", get_paths().engine_scripts / "face_id.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_caja_de_recorte_de_la_cara():
    m = _face_script()
    x, y, w, h = m.crop_box([400, 300, 100, 120], 1000, 1200, 0.75, 2.3)
    assert abs(h - 276) <= 1 and abs(w - 207) <= 1 and abs(w / h - 0.75) < 0.01
    assert x <= 400 and x + w >= 500 and y <= 300 and y + h >= 420  # la cara cabe entera
    assert (y + h / 2) < 360  # centrado algo por encima (pelo y frente)
    # junto al borde: la caja no se sale
    x, y, w, h = m.crop_box([0, 0, 100, 120], 300, 300, 0.75, 2.3)
    assert x >= 0 and y >= 0 and x + w <= 300 and y + h <= 300


class _StubFace:
    """Sustituto de YuNet + SFace: una «cara» por fotograma con un vector según el brillo medio."""

    def detect(self, img, sizes=None):
        return [{"box": [10.0, 10.0, 40.0, 50.0], "score": 0.99, "row": None}] if img.mean() > 5 else []

    def embed(self, img, face):
        v = np.array([1.0, img.mean() / 255.0 * 3 - 1.5, 0.0], np.float32)
        return v / np.linalg.norm(v)


def test_identidad_a_lo_largo_del_video(tmp_path, monkeypatch):
    m = _face_script()
    frames = [np.full((64, 64, 3), 128, np.uint8)] * 30 + [np.full((64, 64, 3), 250, np.uint8)] * 18
    frames += [np.zeros((64, 64, 3), np.uint8)] * 2  # sin cara al final
    monkeypatch.setattr(m, "read_video", lambda p: frames)
    monkeypatch.setattr(m, "read_bgr", lambda p: np.full((64, 64, 3), 128, np.uint8))
    res = m.op_video(_StubFace(), {"video": "v.mp4", "fps": 24, "refs": {"Ana": ["r.png"]}, "per_s": 4, "tail": 9})
    c = res["characters"]["Ana"]
    assert res["frames"] == 50 and c["samples"] == len(c["curve"]) and c["with_face"] < c["samples"]
    assert c["median"] > 0.9 and c["min"] < c["median"] and c["face_h_median"] == 50.0
    assert len(res["tail"]) == 9 and res["tail"][0]["i"] == 41
    assert res["tail"][-1]["per"]["Ana"]["sim"] is None  # último fotograma: sin cara


def test_veredicto_relevo_y_candidatas():
    from ascv2 import faceid

    res = {"characters": {"Ana": {"with_face": 10, "median": 0.62, "face_h_median": 70, "low_times": [3.5]},
                          "Luis": {"with_face": 0, "median": None}}}
    v = faceid.verdict(res)
    assert v["ok"] and "misma persona" in v["lines"][0] and "96 px" in v["lines"][0] and "3.5 s" in v["lines"][0]
    assert "no se ve su cara" in v["lines"][1]
    assert faceid.score(res) == 0.0  # sin cara visible cuenta como 0
    assert faceid.score({"characters": {"A": {"median": 0.5}, "B": {"median": 0.7}}}) == 0.5
    bad = faceid.verdict({"characters": {"Ana": {"with_face": 5, "median": 0.2, "face_h_median": 150}}})
    assert not bad["ok"] and "no parece" in bad["lines"][0]
    # Relevo: la mejor cara entre los últimos fotogramas; a igualdad, la más tardía
    tail = [{"i": i, "per": {"Ana": {"sim": s}}} for i, s in
            zip(range(112, 121), [0.5, 0.7, 0.71, 0.55, 0.6, 0.6, 0.69, 0.4, None])]
    assert faceid.handoff_index({"tail": tail}, 121, 9) == 118
    assert faceid.handoff_index({"tail": []}, 121, 9) == 120
    assert faceid.handoff_index({"tail": [{"i": 3, "per": {"Ana": {"sim": 0.9}}}]}, 121, 9) == 112  # nunca antes
    # Candidatas de vistas: la más parecida; sin cara, la primera
    i, why = faceid.pick_candidate([{"sim": 0.3}, {"sim": 0.55}], "frontal")
    assert i == 1 and "0.55" in why
    i, why = faceid.pick_candidate([{"sim": 0.2}, {"sim": 0.3}], "frontal")
    assert i == 1 and "revísala" in why
    assert faceid.pick_candidate([{}, {}], "espalda") == (0, "sin cara visible")


def test_resumen_del_analisis(tmp_path):
    from ascv2 import faceid

    a = _with_ref(tmp_path, "Ana", 6, views=("frontal", "cuerpo", "espalda"))
    f = [r["file"] for r in a["refs"]]
    assert faceid.summary(None, a)["level"] == "todo"
    ok = {"panel": True, "refs": {f[0]: {"faces": 1, "sim": 1.0}, f[1]: {"faces": 1, "sim": 0.5},
                                  f[2]: {"faces": 0}}}
    assert faceid.summary(ok, a)["level"] == "ok"  # la espalda sin cara es normal
    low = {**ok, "refs": {**ok["refs"], f[1]: {"faces": 1, "sim": 0.2}}}
    s = faceid.summary(low, a)
    assert s["level"] == "warn" and "2 (0.20)" in s["text"]
    assert faceid.summary({**ok, "panel": False}, a)["level"] == "warn"
    assert faceid.summary({"panel": True, "refs": {f[0]: {}}}, a)["level"] == "todo"  # análisis viejo


# --- unión de tramos con relevo --------------------------------------------------------------------

def test_union_recorta_en_el_fotograma_de_relevo(tmp_path):
    from ascv2 import longvideo as lv

    segs = [tmp_path / "1.mp4", tmp_path / "2.mp4", tmp_path / "3.mp4"]
    cmd = lv.concat_command(segs, tmp_path / "o.mp4", 24, True, [121 / 24] * 3, [116, None, None])
    fc = cmd[cmd.index("-filter_complex") + 1]
    assert "[0:v]trim=start_frame=0:end_frame=117," in fc
    assert "[1:v]trim=start_frame=1," in fc and "[1:v]trim=start_frame=1:end" not in fc
    assert f"[0:a]atrim=start=0.000000:end={117 / 24:.6f}" in fc
    assert f"afade=t=out:st={117 / 24 - 0.01:.4f}" in fc
    # Sin relevos: igual que en 2.3.1
    fc2 = lv.concat_command(segs, tmp_path / "o.mp4", 24, False)[cmd.index("-filter_complex") + 1]
    assert "end_frame" not in fc2


# --- de punta a punta con el motor de prueba ---------------------------------------------------------

def _fake_identity(seq):
    """``faceid.video_identity`` falso: devuelve los parecidos de ``seq`` en orden (uno por llamada)."""
    calls = []

    def f(video, cast_ids, fps, emit=None, cancel=None, tail=0):
        s = seq[min(len(calls), len(seq) - 1)]
        calls.append({"video": str(video), "tail": tail})
        res = {"frames": 121, "fps": fps, "characters": {"Ana": {"with_face": 10, "samples": 10, "median": s,
                                                                   "p10": s, "min": s, "face_h_median": 120,
                                                                   "low_times": [], "curve": [[0, s]]}},
               "tail": [{"i": i, "per": {"Ana": {"sim": 0.9 if i == 116 else 0.5}}} for i in range(121 - tail, 121)]}
        from ascv2 import faceid

        res["verdict"] = faceid.verdict(res)
        return res
    f.calls = calls
    return f


def _gen_i2v(client, tmp_path, monkeypatch, sec, seq, **chars_extra):
    from ascv2 import cast_pipeline, faceid, manifest

    real = manifest.is_installed
    monkeypatch.setattr(manifest, "is_installed", lambda m: True if m == cast_pipeline.INGREDIENTS_ID else real(m))
    monkeypatch.setattr(faceid, "available", lambda: True)
    fake = _fake_identity(seq)
    monkeypatch.setattr(faceid, "video_identity", fake)
    ana = _character_with_ref(client, tmp_path, "Ana", aspecto_en="a woman with curly red hair, wearing a navy blazer")
    a = _upload(client, make_image(tmp_path / "ini.png", 640, 352))
    r = client.post("/api/generate", headers=H, json={
        "upload": a, "workflow": "i2v", "engine": "demo", "seed": 21, "duration_s": sec,
        "prompt": "She walks to the window and smiles. She turns around and waves.",
        "characters": {"cast": [{"id": ana}], "identidad": "ingredients", "inicio": "referencia", "fuerza": 1.3,
                       "vigilar": True, **chars_extra}})
    assert r.status_code == 200, r.text
    t = _wait(client, r.json()["id"], timeout=240)
    assert t["state"] == "done", (t.get("error"), t.get("message"))
    from ascv2 import projects_dirs

    return t["result"], projects_dirs.job_dir(t["result"]["job"]), fake


def test_animar_imagen_desde_la_hoja_y_cara_que_deriva(client, tmp_path, monkeypatch):
    tr, job, fake = _gen_i2v(client, tmp_path, monkeypatch, 5, [0.2, 0.6])
    ch = tr["characters"]
    assert ch["inicio"] == "referencia" and ch["ic_strength"] == 1.3 and ch["face_guard"]
    sheet = ch["sheet"]
    assert sheet["layout"] == "v2" and any(p["panel"] == "setting" for p in sheet["panels"])
    sc = ch["sheet_check"]
    assert sc["retried"] and sc["reason"] == ["cara"] and sc["kept"] == "reintento" and sc["seed_used"] == 21 + 7919
    ident = ch["identity"]
    assert ident["characters"]["Ana"]["median"] == 0.6 and ident["first"]["characters"]["Ana"]["median"] == 0.2
    assert len(fake.calls) == 2


def test_reintento_peor_se_queda_el_primero(client, tmp_path, monkeypatch):
    tr, job, fake = _gen_i2v(client, tmp_path, monkeypatch, 5, [0.3, 0.1])
    sc = tr["characters"]["sheet_check"]
    assert sc["retried"] and sc["kept"] == "primero" and sc["seed_used"] == 21
    assert any(job.glob("*_reintento.mp4"))


def test_tramos_con_relevo_por_la_cara(client, tmp_path, monkeypatch):
    tr, job, fake = _gen_i2v(client, tmp_path, monkeypatch, 10, [0.7])
    seg = tr["chain"]["segments"]
    assert len(seg) == 2
    assert seg[0]["start_anchor"] is False and seg[1]["start_anchor"] is True  # el relevo sí es ancla
    assert seg[0]["handoff_frame"] == 116 and seg[0]["frames"] == 117
    assert seg[1]["start_image"] == "tramo_1_relevo.png" and (job / "tramo_1_relevo.png").is_file()
    assert seg[0]["identity"]["characters"]["Ana"]["median"] == 0.7
    assert tr["chain"]["joined"]["frames"] == 117 + 121 - 1
    assert fake.calls[0]["tail"] == 9 and fake.calls[1]["tail"] == 0  # el último tramo no necesita relevo
    assert tr["characters"]["identity"]  # medida del vídeo completo


# --- asesor ------------------------------------------------------------------------------------------

def test_recomendaciones_2_3_2(tmp_path):
    from ascv2 import fidelity

    a = _with_ref(tmp_path, "Ana", 7, aspecto_en="a woman with curly red hair")
    block = {"cast": [{"id": a["id"]}], "identidad": "auto", "topologia": "single"}
    r = fidelity.recommend(workflow="i2v", engine="ltx", model_id="ltx25-q8", st=_st(768, 448, 121), block=block,
                           installed={**ALL, "faceid": True})
    it = _ids(r)
    assert it["inicio"]["state"] == "todo" and r["patch"]["inicio"] == "referencia"
    assert it["fuerza"]["state"] == "ok"  # sin valor = 1,3 por defecto
    assert it["vigilar"]["patch"] == {"vigilar": True}
    assert it[f"refs:{a['id']}"]["action"] == f"kit:{a['id']}"
    assert it[f"caras:{a['id']}"]["state"] == "todo"
    assert r["best"]["inicio"] == "referencia" and r["best"]["fuerza"] == 1.3 and r["best"]["vigilar"] is True
    for x in r["items"]:
        assert x["sources"] and all(s in r["sources"] for s in x["sources"])
    r2 = fidelity.recommend(workflow="i2v", engine="ltx", model_id="ltx25-q8", st=_st(768, 448, 121),
                            block={**block, "fuerza": 1.0}, installed=ALL)
    it2 = _ids(r2)
    assert it2["fuerza"]["patch"] == {"fuerza": 1.3}
    assert it2["vigilar"]["state"] == "unavailable" and "vigilar" not in r2["best"]
    # En Fotograma a fotograma no hay elección de inicio
    r3 = fidelity.recommend(workflow="flf", engine="ltx", model_id="ltx25-q8", st=_st(768, 448, 121),
                            block=block, installed=ALL)
    assert "inicio" not in _ids(r3) and "inicio" not in r3["best"]


# --- API ---------------------------------------------------------------------------------------------

def test_api_caras_y_kit_sin_modelos(client, tmp_path):
    cid = _character_with_ref(client, tmp_path, "Ana", consent=True)
    r = client.post(f"/api/characters/{cid}/faces", headers=H)
    assert r.status_code == 400 and "Identidad facial" in r.json()["detail"]
    r = client.post(f"/api/characters/{cid}/kit", headers=H, json={})
    assert r.status_code == 400 and "FLUX.2" in r.json()["detail"]
    assert client.post("/api/characters/nadie/faces", headers=H).status_code == 404
    c = client.get("/api/characters").json()
    assert set(c["starts"]) == {"referencia", "imagen"}
    assert c["strength"] == {"default": 1.3, "min": 0.8, "max": 1.6}
    assert "faceid" in c["models"]
    me = next(x for x in c["characters"] if x["id"] == cid)
    assert me["face"]["level"] == "todo" and me["face"]["kit"]["missing"][0] == "tres_cuartos"
    # El modelo aparece en el Gestor (y arrastra al detector)
    m = {x["id"]: x for x in client.get("/api/models").json()}
    assert m["face-sface"]["requires"] == ["face-yunet"] and m["face-yunet"]["license_info"]
