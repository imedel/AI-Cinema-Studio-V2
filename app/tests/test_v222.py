"""ASCV2 2.2.2 · ffprobe para ltx-2-mlx (IC-LoRA con la hoja de personajes) y DINOv2 en el Gestor de modelos."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from .test_v22 import H, client  # noqa: F401

APP = Path(__file__).resolve().parents[1]
LITE = APP / "engine_scripts" / "ffprobe_lite.py"


def _ffmpeg():
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()  # el mismo ffmpeg portátil (sin ffprobe) que usa ASCV2


def _media(tmp_path):
    ff = _ffmpeg()
    v = tmp_path / "v.mp4"
    subprocess.run([ff, "-v", "error", "-f", "lavfi", "-i", "testsrc=size=768x512:rate=24", "-f", "lavfi", "-i",
                    "sine=d=2", "-t", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(v)], check=True)
    n = tmp_path / "ntsc.mp4"
    subprocess.run([ff, "-v", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=30000/1001", "-t", "1",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(n)], check=True)
    png = tmp_path / "hoja.png"
    subprocess.run([ff, "-v", "error", "-f", "lavfi", "-i", "testsrc=size=1024x576", "-frames:v", "1", str(png)],
                   check=True)
    return v, n, png


def _probe(*args):
    r = subprocess.run([sys.executable, "-I", str(LITE), "--ffmpeg", _ffmpeg(), *args], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_ffprobe_lite_responde_como_ffprobe_a_ltx(tmp_path):
    v, n, png = _media(tmp_path)
    # La llamada exacta de ltx_core_mlx.utils.ffmpeg.probe_video_info
    j = json.loads(_probe("-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(v)))
    vs = [s for s in j["streams"] if s["codec_type"] == "video"][0]
    assert (vs["width"], vs["height"], vs["r_frame_rate"], vs["nb_frames"]) == (768, 512, "24/1", "48")
    assert any(s["codec_type"] == "audio" for s in j["streams"])
    assert abs(float(j["format"]["duration"]) - 2.0) < 0.05
    j = json.loads(_probe("-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(n)))
    assert j["streams"][0]["r_frame_rate"] == "30000/1001" and j["streams"][0]["nb_frames"] in ("29", "30")
    # Hoja de referencia (imagen fija): 1 fotograma, sin audio
    j = json.loads(_probe("-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(png)))
    assert j["streams"][0]["codec_name"] == "png" and j["streams"][0]["nb_frames"] == "1"
    assert (j["streams"][0]["width"], j["streams"][0]["height"]) == (1024, 576)
    # Variantes habituales
    assert _probe("-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0",
                  str(v)).strip() == "768,512"
    r = subprocess.run([sys.executable, "-I", str(LITE), "--ffmpeg", _ffmpeg(), str(tmp_path / "no.mp4")],
                       capture_output=True, text=True)
    assert r.returncode == 1


def test_lanzador_ffprobe_en_runtime_bin(tmp_path):
    from ascv2 import setup_steps
    from ascv2.paths import get_paths

    v, _, png = _media(tmp_path)
    setup_steps.ensure_ffmpeg(log=lambda _m: None)
    fp = setup_steps.ensure_ffprobe(log=lambda _m: None)
    assert fp == get_paths().runtime_bin / "ffprobe" and os.access(fp, os.X_OK)
    body = fp.read_text()
    msgs = []
    setup_steps.ensure_ffprobe(log=msgs.append)
    assert msgs == [] and fp.read_text() == body  # idempotente
    # Lo que hace ltx-2-mlx: shutil.which("ffprobe") con el PATH de ASCV2 y la llamada JSON
    env = get_paths().environ()
    import shutil

    assert shutil.which("ffprobe", path=env["PATH"]) == str(fp)
    out = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(png)],
                         capture_output=True, text=True, env={**env, "PATH": f"{get_paths().runtime_bin}:/usr/bin:/bin"})
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout)["streams"][0]["nb_frames"] == "1"
    # Un ffprobe real del usuario no se sobrescribe
    fp.write_text("#!/bin/sh\necho real\n")
    setup_steps.ensure_ffprobe(log=lambda _m: None)
    assert fp.read_text() == "#!/bin/sh\necho real\n"


def test_rutas_relativas_si_estan_en_el_disco_de_ascv2(tmp_path):
    from ascv2 import setup_steps
    from ascv2.paths import get_paths

    base = get_paths().runtime_bin
    assert setup_steps._rel_or_abs(get_paths().root / "envs" / "core" / "bin" / "python", base) == \
        "$D/../../envs/core/bin/python"
    assert setup_steps._rel_or_abs(Path("/opt/otro/python"), base) == "/opt/otro/python"


def test_pista_si_falta_ffprobe():
    from ascv2 import runner

    tail = 'RuntimeError: ffprobe not found on PATH. Install it with: brew install ffmpeg'
    assert "ffprobe" in runner._diagnose(tail)


def test_dinov2_visible_y_descargable(client):
    ms = {m["id"]: m for m in client.get("/api/models").json()}
    d = ms["eval-dinov2"]
    assert d["show_in_manager"] is True and not d["installed"] and "coherencia" in d["label"]
    js = (APP / "ascv2" / "web" / "static" / "app.js").read_text(encoding="utf-8")
    assert "m.show_in_manager" in js and 'id="dldino"' in js and '"eval-dinov2"' in js
    st = client.get("/api/characters").json()
    assert st["models"]["dino"] is False
