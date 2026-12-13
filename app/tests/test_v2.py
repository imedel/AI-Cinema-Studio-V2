"""ASCV2 2.0: opciones explicadas, duración, proporciones, exportación, mejora por motor y Fase 2."""
from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from .conftest import make_image

H = {"X-ASCV2": "1"}


@pytest.fixture
def client():
    from ascv2.web.server import create_test_app

    return TestClient(create_test_app(), base_url="http://127.0.0.1:7861")


def _wait(client, tid, timeout=120):
    for _ in range(timeout * 2):
        t = client.get(f"/api/tasks/{tid}").json()
        if t["state"] in ("done", "error", "cancelled"):
            return t
        time.sleep(0.5)
    raise AssertionError("la tarea no terminó")


def _upload(client, path):
    r = client.post("/api/upload", headers=H, files={"file": (path.name, path.read_bytes(), "image/png")})
    assert r.status_code == 200, r.text
    return r.json()["upload"]


# --- límites y proporciones ---------------------------------------------------------------

def test_limites_de_duracion_por_motor():
    from ascv2 import controls

    assert controls.frame_limits("wan5b") == {**controls.frame_limits("wan5b"), "min_frames": 73, "max_frames": 121}
    assert controls.frame_limits("fastwan")["max_frames"] == 121
    w14 = controls.frame_limits("wan14b")
    assert (w14["fps"], w14["min_frames"], w14["max_frames"]) == (16, 49, 81)
    ltx = controls.frame_limits("ltx")
    assert (ltx["min_frames"], ltx["max_frames"]) == (73, 481)  # 3 s … 20 s
    assert controls.frame_limits("ltx", "flf")["min_frames"] == 121  # 5 s
    for e in ("wan5b", "wan14b", "ltx"):
        lim = controls.frame_limits(e)
        assert lim["min_seconds"] >= 3.0
        step = lim["step"]
        assert (lim["min_frames"] - 1) % step == 0 and (lim["max_frames"] - 1) % step == 0


def test_clamp_y_segundos():
    from ascv2 import controls

    assert controls.clamp_frames("ltx", 10) == 73
    assert controls.clamp_frames("ltx", 9999) == 481
    assert controls.clamp_frames("wan5b", 100) % 4 == 1
    assert controls.frames_for_seconds(5, 24, "8k+1") == 121
    assert controls.frames_for_seconds(3, 16, "4n+1") == 49


@pytest.mark.parametrize("aspect,ratio", [("16:9", 16 / 9), ("9:16", 9 / 16), ("1:1", 1.0), ("4:5", 0.8),
                                          ("2:3", 2 / 3), ("21:9", 21 / 9)])
def test_proporciones_conservan_area(aspect, ratio):
    from ascv2 import controls

    w, h = controls.aspect_size(aspect, 1000, 1000, 1280, 704, 32)
    assert w % 32 == 0 and h % 32 == 0
    assert w * h <= 1280 * 704
    assert abs(w / h - ratio) / ratio < 0.08


def test_riesgo_de_memoria():
    from ascv2 import controls

    assert controls.memory_risk("wan5b", 832, 480, 73)["level"] == "ok"
    assert controls.memory_risk("ltx", 704, 448, 481)["level"] == "high"


def test_rangos_validados(image):
    from ascv2 import runner

    with pytest.raises(runner.GenerationError, match="Pasos fuera de rango"):
        runner.resolved_settings(runner.GenParams(image=str(image), prompt="x", engine="wan5b", steps=500), "wan5b")
    with pytest.raises(runner.GenerationError, match="Guía fuera de rango"):
        runner.resolved_settings(runner.GenParams(image=str(image), prompt="x", engine="wan5b", guide_scale=50), "wan5b")
    st = runner.resolved_settings(runner.GenParams(image=str(image), prompt="x", engine="wan14b", guide_scale=4), "wan14b")
    assert st["guide_scale"] == "4,4"  # Wan A14B: par alto,bajo
    st = runner.resolved_settings(runner.GenParams(image=str(image), prompt="x", engine="ltx", aspect="9:16",
                                                   duration_s=12), "ltx")
    assert st["height"] > st["width"] and st["frames"] == 289 and st["duration_s"] == pytest.approx(12.04, 0.01)


# --- exportación --------------------------------------------------------------------------

def test_tamanos_de_exportacion():
    from ascv2 import export

    assert export.output_size(480, 832, 1080, "9:16") == (1080, 1920, True)
    assert export.output_size(832, 480, 1080, "16:9") == (1920, 1080, True)
    assert export.output_size(544, 704, 1080, "4:5") == (1080, 1350, True)
    assert export.output_size(832, 480, None, None) == (832, 480, False)
    w, h, crop = export.output_size(800, 600, 720, "auto")
    assert h == 720 and not crop


def test_generar_con_exportaciones(client, tmp_path):
    up = _upload(client, make_image(tmp_path / "f.png", 600, 900))
    r = client.post("/api/generate", headers=H, json={
        "upload": up, "prompt": "olas", "engine": "demo", "preset": "draft", "seed": 3, "aspect": "9:16",
        "frames": 73, "exports": ["h264@1080", "gif@480", "prores@native"]})
    assert r.status_code == 200, r.text
    t = _wait(client, r.json()["id"])
    assert t["state"] == "done", t
    tr = t["result"]
    assert tr["params"]["aspect"] == "9:16" and tr["params"]["height"] > tr["params"]["width"]
    assert tr["params"]["duration_s"] == pytest.approx(73 / 24, 0.01)
    ex = {e["id"]: e for e in tr["exports"]}
    assert (ex["h264@1080"]["width"], ex["h264@1080"]["height"]) == (1080, 1920)
    assert ex["gif@480"]["file"].endswith(".gif")
    assert ex["prores@native"]["file"].endswith(".mov")
    p = client.get("/api/projects").json()[0]
    assert len(p["exports"]) == 3 and p["exports"][0]["url"].startswith("/files/")
    # Exportar después, en otra proporción
    r = client.post("/api/export", headers=H, json={"job": p["job"], "formats": ["h264@720"], "aspect": "1:1"})
    assert r.status_code == 200, r.text
    t = _wait(client, r.json()["id"])
    assert t["state"] == "done", t
    e = t["result"]["exports"][0]
    assert (e["width"], e["height"]) == (720, 720)


def test_formatos_y_rechazos(client, tmp_path):
    cat = client.get("/api/formats").json()
    assert {"16:9", "9:16", "1:1", "4:5", "2:3", "21:9", "auto"} <= set(cat["aspects"])
    assert any("TikTok" in n for n in cat["aspects"]["9:16"]["networks"])
    assert all(x["networks"] for x in cat["exports"])
    up = _upload(client, make_image(tmp_path / "f.png"))
    bad = client.post("/api/generate", headers=H, json={"upload": up, "prompt": "x", "engine": "demo", "exports": ["mp9@8k"]})
    assert bad.status_code == 400
    bad = client.post("/api/generate", headers=H, json={"upload": up, "prompt": "x", "engine": "demo", "steps": 99})
    assert bad.status_code == 400 and "Pasos" in bad.json()["detail"]
    est = client.post("/api/estimate", headers=H, json={"upload": up, "engine": "demo", "aspect": "1:1", "frames": 9999})
    assert est.status_code == 200
    assert est.json()["frames"] == 241 and est.json()["width"] == est.json()["height"]


# --- Fase 2: fotograma a fotograma ---------------------------------------------------------

def test_flf_minimo_5s_y_trazabilidad(client, tmp_path):
    a = _upload(client, make_image(tmp_path / "a.png"))
    b_img = make_image(tmp_path / "b.png", 900, 600)
    from PIL import Image

    Image.open(b_img).transpose(Image.Transpose.FLIP_LEFT_RIGHT).save(b_img)
    b = _upload(client, b_img)
    # Sin fotograma final → error claro
    r = client.post("/api/generate", headers=H, json={"upload": a, "prompt": "gira", "engine": "demo", "workflow": "flf"})
    assert r.status_code == 400
    r = client.post("/api/generate", headers=H, json={"upload": a, "end_upload": b, "prompt": "gira", "engine": "demo",
                                                    "workflow": "flf", "frames": 49, "end_strength": 0.7})
    assert r.status_code == 200, r.text
    t = _wait(client, r.json()["id"])
    assert t["state"] == "done", t
    tr = t["result"]
    assert tr["workflow"] == "flf" and tr["params"]["end_strength"] == 0.7
    assert tr["params"]["frames"] >= 121 and tr["params"]["duration_s"] >= 5.0  # mínimo 5 s
    assert tr["end_image"] == "end_prepared.png"
    # El último fotograma del vídeo se parece al final más que al inicial (motor demo: fundido)
    from ascv2.runner import decode_frames
    import numpy as np

    job = tr["job"]
    from ascv2.paths import get_paths

    d = get_paths().projects / job
    frames = decode_frames(d / "video.mp4")
    end = np.asarray(Image.open(d / "end_prepared.png").convert("RGB"), dtype=np.float32)
    start = np.asarray(Image.open(d / "input_prepared.png").convert("RGB"), dtype=np.float32)
    last = frames[-1].astype(np.float32)
    assert np.abs(last - end).mean() < np.abs(last - start).mean()


def test_flf_solo_con_motor_que_lo_admite(client, tmp_path):
    a = _upload(client, make_image(tmp_path / "a.png"))
    r = client.post("/api/generate", headers=H, json={"upload": a, "end_upload": a, "prompt": "x", "engine": "wan5b",
                                                    "workflow": "flf"})
    assert r.status_code == 400


def test_ltx_comando_fotograma_final(tmp_path):
    from ascv2.engines import GenRequest, get_engine

    req = GenRequest(image=tmp_path / "a.png", prompt="p", output=tmp_path / "o.mp4", width=512, height=320,
                     frames=121, seed=1, model_dir=tmp_path, end_image=tmp_path / "b.png",
                     extra={"mode": "distilled", "end_strength": 0.7})
    cmd = get_engine("ltx").command(req)
    i = cmd.index(str(tmp_path / "b.png"))
    assert cmd[i + 1:i + 4] == ["last", "0.7", "guide"]
    assert cmd[cmd.index("--image") + 1] == str(tmp_path / "a.png")


# --- mejora del texto por motor ------------------------------------------------------------

def test_estilo_segun_motor():
    from ascv2 import enhance

    assert enhance.skill_for("wan5b") == "wan5b"
    assert enhance.skill_for("demo") == "wan5b"
    assert enhance.skill_for("fastwan") == "fastwan"
    assert enhance.skill_for("wan14b") == "wan14b"
    assert enhance.skill_for("ltx", "ltx25-q8") == "ltx25"
    assert enhance.skill_for("ltx", "ltx23-q4") == "ltx23"
    assert enhance.skill_for("ltx", workflow="flf") == "flf"
    for sid in enhance.SKILL_IDS:
        sk = enhance.load_skill(sid)
        assert sk["nombre"] and sk["resumen"] and 0 < sk["palabras_min"] < sk["palabras_max"] <= 220
        sec = sk["secciones"]
        assert {"qué hace", "fundamento", "instrucciones para el modelo", "ejemplos"} <= set(sec)
        assert "http" in sec["fundamento"] or "github.com" in sec["fundamento"]  # fuentes citadas
        assert len(enhance.system_prompt(sid)) > 600


def test_plantillas_por_motor():
    from ascv2 import enhance

    wan = enhance.template_enhance("ella sonríe, la cámara se acerca", "wan5b")
    assert "dollies in" in wan and len(wan.split()) <= 100
    ltx = enhance.template_enhance("ella sonríe", "ltx23")
    assert "is smiling" in ltx and "camera" not in ltx.lower()  # LTX: no inventar cámara
    flf = enhance.template_enhance("gira", "flf")
    assert "last frame" in flf


def test_cadena_de_vias(monkeypatch, tmp_path):
    from ascv2 import enhance

    monkeypatch.setattr(enhance, "vlm_available", lambda: True)
    monkeypatch.setattr(enhance, "llm_available", lambda: False)

    def boom(*a, **k):
        raise RuntimeError("sin memoria")

    monkeypatch.setattr(enhance, "vlm_enhance", boom)
    text, info = enhance.enhance("sonríe", "auto", engine="wan5b", images=[str(tmp_path / "a.png")])
    assert info["backend"] == "plantilla" and "vlm" in info["errors"] and info["skill"] == "wan5b"
    monkeypatch.setattr(enhance, "vlm_enhance", lambda t, s, i, **k: f"OK {s} {len(i)}")
    monkeypatch.setattr(enhance, "_model_info", lambda m: {"model": m})
    text, info = enhance.enhance("x", "auto", engine="ltx", model_id="ltx25-q8", workflow="flf", images=["a", "b"])
    assert text == "OK flf 2" and info["backend"] == "vlm" and info["sees_image"]
    with pytest.raises(RuntimeError):
        enhance.enhance("x", "vlm", engine="wan5b")  # pedido explícito sin imagen → error claro


def test_skills_componen_instrucciones():
    from ascv2 import enhance

    # Wan: sin texto se usan las instrucciones oficiales «vacías»; nunca sonido
    assert "silent" in enhance.system_prompt("wan5b", has_text=False)
    assert enhance.base_file(enhance.load_skill("wan5b"), False) == "wan_i2v_vacio.txt"
    # LTX: la duración fija cuántas acciones y palabras de diálogo caben
    s = enhance.system_prompt("ltx23", True, duration_s=4)
    assert "at most 1 distinct action" in s and "at most 10 spoken words" in s
    s = enhance.system_prompt("ltx25", True, duration_s=10, external_audio=True)
    assert "do NOT write any dialogue" in s and "spoken words" not in s
    # FastWan: una sola acción y una cámara, como mucho 70 palabras
    out = enhance.template_enhance("sonríe y saluda, la cámara se acerca y gira alrededor", "fastwan")
    assert out.count("camera") == 1 and len(out.split()) <= 70
    # LTX-2.5 siempre dice qué hace la cámara; con audio externo no hay «soundscape»
    out = enhance.template_enhance("sonríe", "ltx25", external_audio=True)
    assert "camera remains static" in out and "soundscape" not in out
    assert enhance.template_enhance("sonríe", "wan") == enhance.template_enhance("sonríe", "wan5b")  # ids 2.0


def test_api_skills(client):
    r = client.get("/api/skills")
    assert r.status_code == 200 and {s["id"] for s in r.json()["skills"]} >= {"fastwan", "ltx25", "flf"}
    r = client.get("/api/skills/ltx25")
    assert r.status_code == 200 and "## Fundamento" in r.json()["markdown"] and "---" not in r.json()["markdown"][:3]
    assert client.get("/api/skills/nada").status_code == 404


def test_api_enhance_plantilla(client, tmp_path):
    up = _upload(client, make_image(tmp_path / "f.png"))
    r = client.post("/api/enhance", headers=H, json={"prompt": "ella sonríe", "engine": "ltx", "upload": up})
    assert r.status_code == 200, r.text
    assert r.json()["info"]["skill"] in ("ltx23", "ltx25") and r.json()["info"]["backend"] == "plantilla"
    r = client.post("/api/enhance", headers=H, json={"prompt": "sonríe", "engine": "fastwan", "upload": up,
                                                      "duration_s": 3.4, "external_audio": True})
    info = r.json()["info"]
    assert info["skill"] == "fastwan" and info["duration_s"] == 3.4 and info["external_audio"] is True


def test_regeneracion_conserva_fotogramas_antiguos(image):
    """Trazas de 1.x con 49 fotogramas (< 3 s) se regeneran con esos mismos fotogramas."""
    from ascv2 import runner

    st = runner.resolved_settings(runner.GenParams(image=str(image), prompt="x", engine="wan5b", frames=49,
                                                   prompt_is_final=True, steps=20, guide_scale=5.0), "wan5b")
    assert st["frames"] == 49


def test_paquete_con_mejora_incluye_vlm():
    from ascv2 import manifest

    assert "prompt-vlm" in manifest.package_models("basico", True)
    m = manifest.model("prompt-vlm")
    assert m["env"] == "enhance" and m["repo"] == "mlx-community/Qwen3-VL-4B-Instruct-4bit"


def test_enhance_vlm_script_limpia_salida():
    import importlib.util

    p = Path(__file__).resolve().parents[1] / "engine_scripts" / "enhance_vlm.py"
    spec = importlib.util.spec_from_file_location("enhance_vlm", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.clean("<think>hm</think>\n**Prompt:** A woman\nsmiles.") == "A woman smiles."


# --- correcciones de la revisión de código -------------------------------------------------

def test_entradas_malformadas_dan_400(client, tmp_path):
    up = _upload(client, make_image(tmp_path / "f.png"))
    r = client.post("/api/estimate", headers=H, json={"upload": up, "engine": "wan5b", "guide_scale": "abc"})
    assert r.status_code == 400 and "Guía" in r.json()["detail"]
    r = client.post("/api/estimate", headers=H, json={"upload": up, "engine": "demo", "duration_s": "inf"})
    assert r.status_code == 400
    r = client.post("/api/estimate", headers=H, json={"upload": up, "engine": "demo", "steps": "muchos"})
    assert r.status_code == 400


def test_semilla_aleatoria_explicita_y_tareas_por_pestana(client, tmp_path):
    from ascv2 import config, export

    config.update({"seed_policy": "fixed", "fixed_seed": 4242})
    up = _upload(client, make_image(tmp_path / "f.png"))
    r = client.post("/api/generate", headers=H, json={"upload": up, "prompt": "olas", "engine": "demo",
                                                       "seed": -1, "frames": 73})
    assert r.status_code == 200, r.text
    assert r.json()["meta"]["workflow"] == "i2v" and r.json()["meta"]["engine"] == "demo"
    t = _wait(client, r.json()["id"])
    assert t["state"] == "done", t
    assert t["result"]["params"]["seed"] != 4242  # «Aleatoria» gana a la política global
    job = client.get("/api/projects").json()[0]["job"]
    bad = client.post("/api/export", headers=H, json={"job": job, "formats": [1]})
    assert bad.status_code == 400
    # Si el vídeo se borra mientras se exporta no se recrea una carpeta fantasma
    gone = tmp_path / "borrado"
    assert export.update_trace(gone, lambda tr: tr.update(x=1)) is False
    assert not gone.exists()


def test_cerrar_detiene_motores_en_marcha():
    import subprocess

    from ascv2 import runner

    proc = subprocess.Popen(["sleep", "60"], start_new_session=True)
    with runner._LIVE_LOCK:
        runner._LIVE.add(proc)
    try:
        assert runner.kill_all_engines() == 1
        assert proc.wait(timeout=15) is not None
    finally:
        with runner._LIVE_LOCK:
            runner._LIVE.discard(proc)


def test_audio_con_alternativa(monkeypatch):
    from ascv2 import export

    monkeypatch.setattr(export, "available_encoders", lambda: frozenset({"libvpx-vp9", "libvorbis", "aac"}))
    assert export.pick_audio_encoder("vp9") == "libvorbis"
    assert export.pick_audio_encoder("h264") == "aac"
    monkeypatch.setattr(export, "available_encoders", lambda: frozenset({"libvpx-vp9"}))
    assert export.pick_audio_encoder("vp9") is None  # se exporta sin sonido en vez de fallar
    assert export.pick_audio_encoder("gif") is None
