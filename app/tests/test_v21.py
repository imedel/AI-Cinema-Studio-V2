"""ASCV2 2.1: audio y subtítulos, carpeta de proyectos propia, cola, memoria, voces y actualizar."""
from __future__ import annotations

import json
import subprocess
import time
import zipfile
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


def _ff(*args):
    from ascv2 import monitor

    subprocess.run([monitor.ffmpeg_exe(), "-y", "-hide_banner", "-loglevel", "error", *args], check=True)


def make_video(path: Path, seconds=2.0, audio=False, size="320x240"):
    args = ["-f", "lavfi", "-i", f"testsrc=duration={seconds}:size={size}:rate=24"]
    if audio:
        args += ["-f", "lavfi", "-i", f"sine=frequency=220:duration={seconds}", "-c:a", "aac", "-shortest"]
    _ff(*args, "-pix_fmt", "yuv420p", "-c:v", "libx264", str(path))
    return path


def make_audio(path: Path, seconds=3.0):
    _ff("-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}", str(path))
    return path


def _streams(path: Path) -> str:
    from ascv2 import monitor

    r = subprocess.run([monitor.ffmpeg_exe(), "-hide_banner", "-i", str(path)], capture_output=True, text=True)
    return r.stderr


# --- subtítulos -----------------------------------------------------------------------------

def test_subtitulos_normas_de_legibilidad():
    from ascv2 import postaudio as pa

    text = ("Hoy vamos a ver cómo una fotografía se convierte en vídeo. La cámara se acerca despacio, "
            "la luz cambia y todo cobra vida, con calma, paso a paso, sin prisas y con mucho detalle.")
    cues = pa.cues_from_text(text, 0.0, 12.0)
    assert cues and cues[0]["start"] == 0.0 and cues[-1]["end"] <= 12.0
    for c in cues:
        lines = c["text"].split("\n")
        assert len(lines) <= 2 and all(len(x) <= 42 for x in lines)
        assert c["end"] - c["start"] >= pa.MIN_CUE_S - 1e-6
    for a, b in zip(cues, cues[1:]):
        assert a["end"] <= b["start"]  # sin solapes
    srt = pa.to_srt(cues)
    assert srt.startswith("1\n00:00:00,000 --> ") and "-->" in srt
    segs = [{"start": 0.5, "end": 2.0, "text": "Hola."}, {"start": 2.2, "end": 9.0, "text": text}]
    cs = pa.cues_from_segments(segs, 8.0)
    assert cs[0]["text"] == "Hola." and all(c["end"] <= 8.0 for c in cs)


def test_png_de_subtitulo_en_zona_segura(tmp_path):
    from PIL import Image

    from ascv2 import postaudio as pa

    p = pa.render_cue_png("Una línea de prueba\ncon dos líneas", 720, 1280, tmp_path / "s.png")
    im = Image.open(p)
    assert im.size == (720, 1280) and im.mode == "RGBA"
    bbox = im.getbbox()
    assert bbox and bbox[3] <= 1280 * (1 - 0.16) + 2  # vertical: por encima de los botones de TikTok/Reels


# --- montaje de audio ------------------------------------------------------------------------

def test_audio_propio_alarga_el_video_y_graba_subtitulos(tmp_path):
    from ascv2 import monitor, postaudio as pa

    job = tmp_path / "job"
    job.mkdir()
    make_video(job / "video.mp4", 2.0)
    a = make_audio(tmp_path / "voz.wav", 3.0)
    rec = pa.process(job, "video.mp4", {"source": "file", "file": str(a), "mode": "replace", "fit": "extend"},
                     {"source": "text", "text": "Hola a todos. Esto es una prueba de subtítulos.", "burn": True})
    info = monitor.video_info(job / "video_final.mp4")
    assert info["has_audio"] and abs(info["duration_s"] - 3.0) < 0.25
    assert rec["audio"]["video_extended_s"] == pytest.approx(1.0, abs=0.1)
    assert rec["subtitles"]["burned"] and (job / "subtitulos.srt").exists()
    assert (job / "video.mp4").exists()  # el vídeo del motor se conserva


def test_mezcla_con_sonido_del_video_y_pista_de_subtitulos(tmp_path):
    from ascv2 import monitor, postaudio as pa

    job = tmp_path / "job"
    job.mkdir()
    make_video(job / "video.mp4", 3.0, audio=True)
    a = make_audio(tmp_path / "voz.wav", 5.0)
    rec = pa.process(job, "video.mp4", {"source": "file", "file": str(a), "mode": "mix", "fit": "cut"},
                     {"source": "text", "text": "Subtítulo de prueba.", "burn": False, "lang": "en"})
    out = job / "video_final.mp4"
    info = monitor.video_info(out)
    assert abs(info["duration_s"] - 3.0) < 0.25  # recortado a la duración del vídeo
    assert "mov_text" in _streams(out) and rec["subtitles"]["embedded_track"]
    assert "sidechaincompress" in " ".join(rec["command"])


def test_subtitulos_automaticos_sin_whisper_dan_error_claro(tmp_path):
    from ascv2 import postaudio as pa

    job = tmp_path / "job"
    job.mkdir()
    make_video(job / "video.mp4", 2.0)
    with pytest.raises(pa.PostAudioError):
        pa.process(job, "video.mp4", None, {"source": "auto"})


def test_generar_con_audio_desde_la_api_y_liberar_memoria(client, tmp_path):
    up = _upload(client, make_image(tmp_path / "f.png"))
    a = make_audio(tmp_path / "musica.wav", 2.0)
    r = client.post("/api/upload-audio", headers=H, files={"file": ("musica.wav", a.read_bytes(), "audio/wav")})
    assert r.status_code == 200, r.text
    assert r.json()["duration_s"] == pytest.approx(2.0, abs=0.1)
    bad = client.post("/api/upload-audio", headers=H, files={"file": ("x.wav", b"no", "audio/wav")})
    assert bad.status_code == 400
    r = client.post("/api/generate", headers=H, json={
        "upload": up, "prompt": "olas", "engine": "demo", "frames": 25,
        "audio": {"source": "file", "file": r.json()["audio"], "mode": "replace", "fit": "cut"},
        "subtitles": {"source": "text", "text": "Las olas llegan a la orilla.", "burn": True}})
    assert r.status_code == 200, r.text
    t = _wait(client, r.json()["id"])
    assert t["state"] == "done", t
    fin = t["result"]["final"]
    assert fin["file"] == "video_final.mp4" and fin["has_audio"] and fin["subtitles"]["cues"] >= 1
    assert "memory_release" in t["result"]
    p = client.get("/api/projects").json()[0]
    assert p["video_url"].endswith("video_final.mp4") and p["subtitles_url"].endswith("subtitulos.srt")
    assert any("Memoria liberada" in x for x in client.get(f"/api/tasks/{t['id']}").json()["log"])


def test_narracion_con_voz_inexistente_se_rechaza(client, tmp_path):
    up = _upload(client, make_image(tmp_path / "f.png"))
    r = client.post("/api/generate", headers=H, json={"upload": up, "prompt": "x", "engine": "demo",
                                                       "audio": {"source": "voice", "voice": "nada", "text": "hola"}})
    assert r.status_code == 400


# --- carpeta de proyectos propia -------------------------------------------------------------

def test_carpeta_propia_de_proyectos(client, tmp_path, ascv2_root):
    mine = tmp_path / "MisProyectos"
    for bad in ("relativa", str(ascv2_root / "app"), str(ascv2_root / "projects" / "x"), str(ascv2_root.parent)):
        assert client.post("/api/settings/projects", headers=H, json={"custom": bad}).status_code == 400
    r = client.post("/api/settings/projects", headers=H, json={"custom": str(mine), "location": "propia"})
    assert r.status_code == 200, r.text
    assert r.json()["custom_available"] and r.json()["location"] == "propia"
    up = _upload(client, make_image(tmp_path / "f.png"))
    t = _wait(client, client.post("/api/generate", headers=H, json={"upload": up, "prompt": "olas", "engine": "demo",
                                                                    "frames": 25}).json()["id"])
    assert t["state"] == "done", t
    job = t["result"]["job"]
    assert job.startswith("@propia/") and list(mine.glob("**/video.json"))
    # predeterminada para el siguiente, desde el propio Estudio
    t2 = _wait(client, client.post("/api/generate", headers=H, json={"upload": up, "prompt": "olas", "engine": "demo",
                                                                     "frames": 25, "save_to": "predeterminada"}).json()["id"])
    assert not t2["result"]["job"].startswith("@")
    lst = client.get("/api/projects").json()
    assert {x["location"] for x in lst} == {"propia", "predeterminada"}
    v = client.get(lst[-1]["video_url"] if lst[-1]["location"] == "propia" else lst[0]["video_url"])
    assert v.status_code == 200 and len(v.content) > 1000
    assert client.get("/files/@propia/../../etc/passwd").status_code in (400, 404)
    assert client.post("/api/projects/lastframe", headers=H, json={"job": job}).status_code == 200
    assert client.delete(f"/api/projects/{job}", headers=H).status_code == 200
    assert not list(mine.glob("**/video.json"))


# --- cola ------------------------------------------------------------------------------------

def test_cola_reordenable():
    import threading

    from ascv2.tasks import TaskManager

    m = TaskManager()
    gate = threading.Event()
    order = []
    m.submit("x", "bloqueo", lambda t: gate.wait(10), lane="gpu")
    time.sleep(0.2)
    ts = [m.submit("x", f"t{i}", (lambda i: lambda t: order.append(i))(i), lane="gpu") for i in range(3)]
    assert [t.title for t in m.pending("gpu")] == ["t0", "t1", "t2"]
    assert m.move(ts[2].id, "first")
    assert m.move(ts[0].id, "down")
    assert [t.title for t in m.pending("gpu")] == ["t2", "t1", "t0"]
    m.cancel(ts[1].id)
    gate.set()
    for _ in range(50):
        if len(order) == 2:
            break
        time.sleep(0.1)
    assert order == [2, 0]


def test_api_cola(client):
    r = client.get("/api/queue")
    assert r.status_code == 200 and set(r.json()) == {"running", "waiting", "recent"}
    assert client.post("/api/queue/nada/move", headers=H, json={"where": "up"}).status_code == 400


# --- voces -----------------------------------------------------------------------------------

def test_voces_predefinidas_catalogo():
    from ascv2 import voices

    ps = voices.presets()
    combos = {(p["lang"], p["gender"]) for p in ps}
    assert combos == {("es", "femenina"), ("es", "masculina"), ("en", "femenina"), ("en", "masculina")}
    for p in ps:
        if p["lang"] == "es":
            assert "Spain" in p["instruct"] and "Castilian" in p["instruct"]  # español de España
        assert len(p["sample"].split()) >= 12


def test_clonar_y_disenar_voz_con_tts_simulado(client, tmp_path, monkeypatch):
    from ascv2 import manifest, voices

    monkeypatch.setattr(manifest, "is_installed", lambda m: True)
    monkeypatch.setattr(manifest, "model_path", lambda m: tmp_path / m)
    calls = []

    def fake_run(args, log=None, cancel=None, on_progress=None, timeout=0):
        calls.append(args[0])
        out = Path(args[args.index("--out") + 1])
        if args[0] == "transcribe":
            out.write_text(json.dumps({"text": "hola esto es una prueba", "segments": []}))
        else:
            make_audio(out, 4.0)
        return {"ok": True, "duration_s": 4.0}

    monkeypatch.setattr(voices, "run_tts", fake_run)
    a = make_audio(tmp_path / "yo.wav", 6.0)
    # sin consentimiento → rechazo
    r = client.post("/api/voices/clone", headers=H, data={"name": "Yo", "lang": "es"},
                    files={"file": ("yo.wav", a.read_bytes(), "audio/wav")})
    assert r.status_code == 400
    r = client.post("/api/voices/clone", headers=H, data={"name": "Yo", "lang": "es", "consent": "1"},
                    files={"file": ("yo.wav", a.read_bytes(), "audio/wav")})
    assert r.status_code == 200, r.text
    t = _wait(client, r.json()["id"])
    assert t["state"] == "done", t
    v = t["result"]["voice"]
    assert v["kind"] == "clonada" and v["ref_text"] == "hola esto es una prueba" and "transcribe" in calls
    # voz predefinida: borrador → volver a crear → guardar
    t = _wait(client, client.post("/api/voices/design", headers=H, json={"preset": "es-javier"}).json()["id"])
    d1 = t["result"]["voice"]
    assert d1["draft"] and d1["lang"] == "es" and d1["gender"] == "masculina"
    t = _wait(client, client.post("/api/voices/design", headers=H, json={"preset": "es-javier", "replace": d1["id"]}).json()["id"])
    d2 = t["result"]["voice"]
    ids = {x["id"] for x in client.get("/api/voices").json()["voices"]}
    assert d1["id"] not in ids and d2["id"] in ids
    assert client.post(f"/api/voices/{d2['id']}/keep", headers=H).json().get("draft") is None
    assert client.get(f"/voces/{d2['id']}/ref.wav").status_code == 200
    assert client.get("/voces/../config.json").status_code == 404
    # narración en un proyecto con esa voz
    out = voices.speak(d2["id"], "Hola. Adiós.", tmp_path / "n.wav")
    assert out["voice_name"] == "Javier"
    assert client.delete(f"/api/voices/{v['id']}", headers=H).status_code == 200


# --- actualizar desde ZIP ---------------------------------------------------------------------

def _zip(path: Path, version: str, extra: dict | None = None, top="AI-Cinema-Studio-V2-x"):
    with zipfile.ZipFile(path, "w") as zf:
        files = {"Instalar ASCV2.command": "#!/bin/bash\n", "instalador/instalar.sh": "#!/bin/bash\nexit 0\n",
                 "app/ascv2/__init__.py": f'__version__ = "{version}"\n', **(extra or {})}
        for name, data in files.items():
            zi = zipfile.ZipInfo(f"{top}/{name}")
            zi.external_attr = (0o100755 if name.endswith((".sh", ".command")) else 0o100644) << 16
            zf.writestr(zi, data)
    return path


def test_actualizador_valida_el_zip(tmp_path, ascv2_root):
    from ascv2 import __version__, updater

    assert updater.vercmp("2.10.0", "2.9.9") == 1 and updater.vercmp("2.1", "2.1.0") == 0
    ok = updater.stage(_zip(tmp_path / "ok.zip", "99.0.0"))
    staged = Path(ok["staged"])
    assert ok["newer"] and (staged / "instalador" / "instalar.sh").stat().st_mode & 0o111
    with pytest.raises(updater.UpdateError):
        updater.stage(_zip(tmp_path / "viejo.zip", "0.0.1"))
    with pytest.raises(updater.UpdateError):
        updater.inspect(_zip(tmp_path / "malo.zip", "99.0.0", {"../../fuera.txt": "x"}))
    with zipfile.ZipFile(tmp_path / "otro.zip", "w") as zf:
        zf.writestr("cosa/leeme.txt", "x")
    with pytest.raises(updater.UpdateError):
        updater.inspect(tmp_path / "otro.zip")
    assert updater.inspect(_zip(tmp_path / "igual.zip", __version__))["same"]
    script = updater.write_apply_script(staged)
    txt = script.read_text()
    assert "ASCV2_AUTO=1" in txt and str(ascv2_root) in txt and script.stat().st_mode & 0o111
    with pytest.raises(updater.UpdateError):
        updater.write_apply_script(tmp_path)  # fuera de runtime/update


def test_api_actualizar(client, tmp_path):
    z = _zip(tmp_path / "AI-Cinema-Studio-V2.zip", "99.0.0")
    assert client.post("/api/update/apply", headers=H).status_code == 400  # sin ZIP
    r = client.post("/api/update/upload", headers=H, files={"file": (z.name, z.read_bytes(), "application/zip")})
    assert r.status_code == 200, r.text
    assert r.json()["version"] == "99.0.0" and r.json()["newer"]
    r = client.post("/api/update/apply", headers=H)
    assert r.status_code == 200 and r.json()["script"].endswith("aplicar.command")
    r = client.post("/api/update/upload", headers=H, files={"file": ("x.txt", b"hola", "text/plain")})
    assert r.status_code == 400


# --- ayuda -----------------------------------------------------------------------------------

def test_ayuda_por_herramientas(client):
    idx = client.get("/api/help").json()["sections"]
    ids = [s["id"] for s in idx]
    for need in ("primeros-pasos", "estudio", "fotogramas", "cola", "proyectos", "voces", "modelos",
                 "evaluacion", "ajustes", "problemas"):
        assert need in ids
    for sid in ids:
        md = client.get(f"/api/help/{sid}").json()["markdown"]
        assert md.startswith("# ") and len(md) > 1500
        for img in __import__("re").findall(r"!\[[^\]]*\]\(([^)]+)\)", md):
            assert client.get(f"/help/{img}").status_code == 200, img
    assert client.get("/api/help/..%2Fserver").status_code == 404
