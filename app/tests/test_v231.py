"""ASCV2 2.3.1 · hoja sin fugas (receta oficial + detector), vídeos de hasta 20 s por tramos y motor en FLF."""
from __future__ import annotations

import json

import numpy as np
import pytest
from PIL import Image

from .conftest import make_image
from .test_v22 import H, _character_with_ref, _new, _upload, _wait, client, textured  # noqa: F401


# --- tramos ------------------------------------------------------------------------------------------

def test_reparto_en_tramos():
    from ascv2 import longvideo as lv

    assert lv.chain_layout(121) == (1, 121)
    assert lv.chain_layout(122) == (2, 241)
    assert lv.chain_layout(241) == (2, 241)
    assert lv.chain_layout(361) == (3, 361)
    assert lv.chain_layout(481) == (4, 481)
    assert lv.chain_layout(9999) == (4, 481)  # nunca más de 20 s


def test_reparto_del_texto_por_frases():
    from ascv2 import longvideo as lv

    t = "One walks in. Two waves hello. Three opens the door. Four steps inside."
    parts = lv.split_text(t, 2)
    assert len(parts) == 2 and all(parts)
    assert parts[0].startswith("One") and parts[1].endswith("inside.")
    assert " ".join(parts) == t  # no se pierde ni se repite nada
    one = lv.split_text("A single long sentence without breaks", 3)
    assert len(one) == 3 and all(p == "A single long sentence without breaks" for p in one)
    assert lv.split_text("", 2) == ["", ""]


# --- detector de hoja --------------------------------------------------------------------------------

def _sheet(w=192, h=112):
    """Hoja sintética: paneles sobre fondo negro, como la de Ingredients."""
    a = np.zeros((h, w, 3), np.uint8)
    rng = np.random.default_rng(3)
    for i in range(3):
        x0 = 8 + i * (w // 3)
        a[10:h - 10, x0:x0 + w // 3 - 16] = (rng.random((h - 20, w // 3 - 16, 3)) * 255).astype(np.uint8)
    return a


def test_detector_distingue_hoja_de_escena():
    from ascv2 import longvideo as lv

    sheet = _sheet()
    rng = np.random.default_rng(9)
    scene = [np.clip(rng.normal(128, 40, sheet.shape), 0, 255).astype(np.uint8) for _ in range(6)]
    noisy = np.clip(sheet.astype(float) + rng.normal(0, 12, sheet.shape), 0, 255).astype(np.uint8)
    blend = (0.5 * sheet + 0.5 * scene[0]).astype(np.uint8)
    frames = np.stack(scene + [sheet, noisy, blend] + scene[:2])
    s = lv.leak_scores(frames, sheet)
    assert s[:6].max() < 0.3 and s[6:9].min() > 0.8
    rep = lv.leak_report(s, 24)
    assert rep["leak"] and rep["frames"] == 3 and rep["threshold"] == lv.LEAK_THRESHOLD
    # Dos fotogramas sueltos no bastan (hace falta una racha de 3)
    rep2 = lv.leak_report(np.array([0.1, 0.9, 0.1, 0.9, 0.1]), 24)
    assert not rep2["leak"]


# --- comando LTX: receta oficial y guía de contexto ----------------------------------------------------

def _cmd(tmp_path, **extra):
    from ascv2.engines import get_engine
    from ascv2.engines.base import GenRequest

    return get_engine("ltx").command(GenRequest(
        image=tmp_path / "a.png", prompt="p", output=tmp_path / "o.mp4", width=768, height=448, frames=121, seed=1,
        model_dir=tmp_path, model_id="ltx25-q8", negative_prompt="text, watermark",
        extra={"pipeline": "ic-lora", "ic_lora": "l.safetensors", "sheet": "s.png", **extra}))


def test_ltx_receta_oficial_cfgpp_y_negativo(tmp_path):
    from ascv2.engines.ltx import INGREDIENTS_NEGATIVE

    c = _cmd(tmp_path, ic_topology="single")
    assert "--single-stage" in c
    assert c[c.index("--sampler") + 1] == "euler_ancestral_cfg_pp"
    neg = c[c.index("--negative-prompt") + 1]
    assert neg.startswith(INGREDIENTS_NEGATIVE) and neg.endswith("text, watermark")
    assert "reference sheet" in neg and "worst quality" in neg  # texto de la ficha + anti-hoja
    c = _cmd(tmp_path, ic_topology="single", ic_sampler="euler")
    assert "--sampler" not in c and "--negative-prompt" not in c
    c = _cmd(tmp_path, ic_topology="standard")  # cfg_pp solo existe en una pasada (ltx-2-mlx)
    assert "--sampler" not in c and "--single-stage" not in c


def test_ltx_guia_de_contexto_en_indice_negativo(tmp_path):
    c = _cmd(tmp_path, ic_topology="single", context_frames=[[str(tmp_path / "ctx.png"), -8, 1.0]])
    i = c.index(str(tmp_path / "ctx.png"))
    assert c[i - 1] == "--image" and c[i + 1:i + 4] == ["-8", "1", "guide"]


def _with_ref(tmp_path, name, seed, **kw):
    from ascv2 import characters as chars

    a = _new(name, consent=True, **kw)
    chars.add_reference(a["id"], textured(tmp_path / f"{name}.png", seed=seed), "frontal")
    return a


def test_valores_por_defecto_de_la_hoja(tmp_path):
    from ascv2 import cast_pipeline

    a = _with_ref(tmp_path, "Ana", 1)
    b = cast_pipeline.validate({"cast": [{"id": a["id"]}]})
    assert b["topologia"] == "single" and b["muestreador"] == "cfgpp" and b["reintentar"] is True
    with pytest.raises(cast_pipeline.CastError):
        cast_pipeline.validate({"cast": [{"id": a["id"]}], "muestreador": "raro"})


# --- texto por tramo -----------------------------------------------------------------------------------

def test_texto_de_cada_tramo(tmp_path, monkeypatch):
    from ascv2 import cast_pipeline, manifest

    real = manifest.is_installed
    monkeypatch.setattr(manifest, "is_installed", lambda m: True if m == cast_pipeline.INGREDIENTS_ID else real(m))
    a = _with_ref(tmp_path, "Ana", 1, aspecto_en="a woman with curly red hair, wearing a navy blazer")
    b = _with_ref(tmp_path, "Luis", 2, aspecto_en="a man with a grey beard, wearing a green sweater")
    block = cast_pipeline.validate({"cast": [{"id": a["id"]}, {"id": b["id"], "entrada": "final"}],
                                    "identidad": "ingredients"})
    prompt = "She opens the glass door and waves. She walks down the hallway. She pulls the brass handle and steps in."
    pl = cast_pipeline.plan_for(block, prompt, 241 / 24, 241, 24, "ltx25-q8")
    ps = cast_pipeline.chain_prompts(block, prompt, pl, 2, 24, "ltx25-q8")
    assert len(ps) == 2 and all(p.startswith("Reference sheet: ") for p in ps)
    gen = [p.split("Generated video:")[1] for p in ps]
    assert "glass door" in gen[0] and "glass door" not in gen[1] and "brass handle" in gen[1]
    assert "final frame" not in gen[0] and "keeps going smoothly" in gen[0]  # el cierre solo en el último tramo
    assert "final frame" in gen[1]
    assert "walks into the frame" in gen[1] and "walks into the frame" not in gen[0]  # Luis entra al final
    for p in ps:  # la hoja describe siempre a todo el reparto
        assert "curly red hair" in p.split("Generated video:")[0] and "grey beard" in p.split("Generated video:")[0]


# --- de punta a punta con el motor de prueba ---------------------------------------------------------

def _gen(client, tmp_path, monkeypatch, sec, **chars_extra):
    from ascv2 import cast_pipeline, manifest

    real = manifest.is_installed
    monkeypatch.setattr(manifest, "is_installed", lambda m: True if m == cast_pipeline.INGREDIENTS_ID else real(m))
    ana = _character_with_ref(client, tmp_path, "Ana", aspecto_en="a woman with curly red hair, wearing a navy blazer")
    a = _upload(client, make_image(tmp_path / "ini.png", 640, 352))
    z = _upload(client, make_image(tmp_path / "fin.png", 640, 352))
    r = client.post("/api/generate", headers=H, json={
        "upload": a, "end_upload": z, "workflow": "flf", "engine": "demo", "seed": 11, "duration_s": sec,
        "prompt": "She opens the door and waves. She walks down the hallway. She steps into the room.",
        "characters": {"cast": [{"id": ana}], "identidad": "ingredients", **chars_extra}})
    assert r.status_code == 200, r.text
    t = _wait(client, r.json()["id"], timeout=240)
    assert t["state"] == "done", (t.get("error"), t.get("message"))
    from ascv2 import projects_dirs

    return t, t["result"], projects_dirs.job_dir(t["result"]["job"])


def test_flf_10_s_con_hoja_en_dos_tramos(client, tmp_path, monkeypatch):
    t, tr, job = _gen(client, tmp_path, monkeypatch, 10)
    ch = tr["chain"]
    assert len(ch["segments"]) == 2 and ch["joined"]["frames"] == 241
    s1, s2 = ch["segments"]
    assert s1["end_image"] is None and s2["end_image"]  # el fotograma final solo en el último tramo
    assert s1["context"] == [] and s2["context"] == ["tramo_1_contexto.png"]
    assert s2["start_image"] == "tramo_1_ultimo.png"
    assert abs(tr["output"]["duration_s"] - 241 / 24) < 0.05  # 2 × 121 − 1 fotograma repetido en la unión
    assert (job / "tramo_1.mp4").is_file() and (job / "tramo_2.mp4").is_file()
    assert tr["characters"]["chain_plan"]["segments"] == 2
    assert all(s["sheet_check"] and not s["sheet_check"]["leak"] for s in ch["segments"])


def test_hoja_visible_se_repite_con_otra_semilla(client, tmp_path, monkeypatch):
    monkeypatch.setenv("ASCV2_DEMO_LEAK_SEEDS", "11")
    t, tr, job = _gen(client, tmp_path, monkeypatch, 5)
    sc = tr["characters"]["sheet_check"]
    assert sc["retried"] and sc["kept"] == "reintento" and sc["seed_used"] == 11 + 7919
    assert sc["first"]["leak"] and sc["first"]["frames"] >= 3 and not sc["leak"]
    assert any(job.glob("*_con_hoja.mp4"))  # el primer intento se guarda para compararlo


def test_hoja_visible_sin_reintento_solo_avisa(client, tmp_path, monkeypatch):
    monkeypatch.setenv("ASCV2_DEMO_LEAK_SEEDS", "11")
    t, tr, job = _gen(client, tmp_path, monkeypatch, 5, reintentar=False)
    sc = tr["characters"]["sheet_check"]
    assert sc["leak"] and not sc["retried"] and sc["frames"] >= 3
    assert not any(job.glob("*_con_hoja.mp4"))


# --- Fotograma a fotograma con Wan2.2 A14B (experimental) ----------------------------------------------

def _wan_flf():
    import importlib.util

    from ascv2.paths import get_paths

    spec = importlib.util.spec_from_file_location("wan_flf", get_paths().engine_scripts / "wan_flf.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_wan_flf_parches_con_numpy(tmp_path):
    m = _wan_flf()
    end, rest = m.split_end_arg(["--model-dir", "d", "--end-image", "z.png", "--seed", "3"])
    assert end == "z.png" and rest == ["--model-dir", "d", "--seed", "3"]
    # Imagen final: cubrir + centrar, [-1, 1], [3, H, W]
    Image.new("RGB", (200, 100), (255, 0, 0)).save(tmp_path / "z.png")
    e = m.end_frame_array(tmp_path / "z.png", 64, 48)
    assert e.shape == (3, 48, 64) and np.allclose(e[0], 1.0) and np.allclose(e[1], -1.0)
    # Vídeo de condición [1, 3, F, H, W]: solo cambia el último fotograma
    v = np.zeros((1, 3, 9, 48, 64), np.float32)
    v[:, :, 0] = 0.5
    out = m.put_last_frame(np, v, e)
    assert out.shape == v.shape and np.allclose(out[:, :, 0], 0.5) and np.allclose(out[:, :, 1:-1], 0)
    assert np.allclose(out[0, :, -1], e)
    assert m.is_concat_video(v.shape) and not m.is_concat_video((1, 1, 48, 64, 3))
    # Máscara (como Wan2.1 FLF2V y ComfyUI WanFirstLastFrameToVideo): último fotograma de píxel = canal 3 del
    # último paso latente; el resto de la condición no cambia
    y = np.zeros((20, 3, 6, 8), np.float32)
    y[:4, 0] = 1  # primer fotograma (mlx-video)
    y[4:] = 0.3
    z = m.mark_last(np, y)
    assert z.shape == y.shape and np.allclose(z[3, -1], 1) and np.allclose(z[:3, -1], 0)
    assert np.allclose(z[:4, 0], 1) and np.allclose(z[:, 1:-1], y[:, 1:-1]) and np.allclose(z[4:], 0.3)


def test_wan14b_comando_con_fotograma_final(tmp_path):
    from ascv2.engines import get_engine
    from ascv2.engines.base import GenRequest

    e = get_engine("wan14b")
    base = dict(image=tmp_path / "a.png", prompt="p", output=tmp_path / "o.mp4", width=512, height=320, frames=81,
                seed=1, model_dir=tmp_path, model_id="wan14b-q4")
    c = e.command(GenRequest(**base, end_image=tmp_path / "z.png"))
    assert c[1].endswith("wan_flf.py") and c[c.index("--end-image") + 1] == str(tmp_path / "z.png")
    assert c[1:].count("--num-frames") == 1
    c = e.command(GenRequest(**base))
    assert c[1].endswith("wan_run.py") and "--end-image" not in c


def test_motores_de_fotograma_a_fotograma(client, tmp_path):
    from ascv2 import controls, manifest

    assert "flf" in manifest.engine("wan14b")["capabilities"]
    assert not {"flf", "end_frame"} & set(manifest.engine("fastwan")["capabilities"])
    assert not {"flf", "end_frame"} & set(manifest.engine("wan5b")["capabilities"])
    lim = controls.frame_limits("wan14b", "flf")
    assert lim["min_frames"] == lim["max_frames"] == 81 and lim["fps"] == 16
    a = _upload(client, make_image(tmp_path / "a.png"))
    z = _upload(client, make_image(tmp_path / "z.png"))
    r = client.post("/api/generate", headers=H, json={"upload": a, "end_upload": z, "workflow": "flf",
                                                    "engine": "fastwan", "prompt": "x"})
    assert r.status_code == 400 and "no admite" in r.json()["detail"]
