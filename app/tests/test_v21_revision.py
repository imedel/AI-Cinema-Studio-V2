"""Pruebas de los hallazgos de la revisión de código de la 2.1."""
from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from .test_v21 import H, _streams, _upload, _wait, _zip, client, make_audio, make_video  # noqa: F401
from .conftest import make_image


def test_carpeta_propia_rechaza_carpetas_del_sistema_y_la_raiz():
    from ascv2 import projects_dirs as pd

    home = Path.home()
    for bad in ("/Library/Algo", "/System", "/Applications/Videos", str(home / "Library" / "Videos"),
                "/Volumes/DiscoX", "/usr/local/videos"):
        with pytest.raises(pd.ProjectsDirError):
            pd.validate_custom(bad)
    for job in ("", ".", "a/..", "../fuera"):
        with pytest.raises(pd.ProjectsDirError):
            pd.job_dir(job)


def test_zip_danado_da_error_claro(tmp_path):
    from ascv2 import updater

    z = _zip(tmp_path / "ok.zip", "99.0.0")
    roto = tmp_path / "roto.zip"
    roto.write_bytes(z.read_bytes()[: len(z.read_bytes()) // 2])
    with pytest.raises(updater.UpdateError):
        updater.inspect(roto)
    # cuerpo de __init__.py corrupto (cabeceras intactas)
    with zipfile.ZipFile(tmp_path / "c.zip", "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in {"Instalar ASCV2.command": "#!/bin/bash\n", "instalador/instalar.sh": "#!/bin/bash\n",
                           "app/ascv2/__init__.py": '__version__ = "99.0.0"\n' * 50}.items():
            zf.writestr(f"T/{name}", data)
    raw = bytearray((tmp_path / "c.zip").read_bytes())
    i = raw.find(b"T/app/ascv2/__init__.py") + len("T/app/ascv2/__init__.py")
    for k in range(i + 2, i + 12):
        raw[k] ^= 0xFF
    (tmp_path / "c.zip").write_bytes(bytes(raw))
    with pytest.raises(updater.UpdateError):
        updater.stage(tmp_path / "c.zip")


def test_audio_final_48k_estereo_aunque_la_voz_sea_mono(tmp_path):
    from ascv2 import postaudio as pa

    job = tmp_path / "job"
    job.mkdir()
    make_video(job / "video.mp4", 2.0, audio=True)
    a = make_audio(tmp_path / "voz.wav", 1.5)  # 44,1 kHz mono
    pa.process(job, "video.mp4", {"source": "file", "file": str(a), "mode": "mix", "fit": "extend"}, None)
    s = _streams(job / "video_final.mp4")
    assert "48000 Hz, stereo" in s, s


def test_grabacion_webm_sin_duracion_se_convierte(client, tmp_path):
    from ascv2 import monitor
    import subprocess

    webm = tmp_path / "grabacion.webm"
    r = subprocess.run([monitor.ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                        "sine=frequency=300:duration=2", "-c:a", "libopus", "-f", "webm", "pipe:1"],
                       capture_output=True)
    if r.returncode != 0:
        pytest.skip("ffmpeg sin libopus")
    webm.write_bytes(r.stdout)  # escrito por tubería: sin duración en la cabecera, como MediaRecorder
    r = client.post("/api/upload-audio", headers=H, files={"file": (webm.name, webm.read_bytes(), "audio/webm")})
    assert r.status_code == 200, r.text
    assert r.json()["duration_s"] and abs(r.json()["duration_s"] - 2.0) < 0.3


def test_valores_no_validos_dan_400(client, tmp_path):
    up = _upload(client, make_image(tmp_path / "f.png"))
    a = make_audio(tmp_path / "v.wav", 1.0)
    au = client.post("/api/upload-audio", headers=H, files={"file": (a.name, a.read_bytes(), "audio/wav")}).json()
    r = client.post("/api/generate", headers=H, json={"upload": up, "prompt": "x", "engine": "demo", "frames": 25,
                                                      "audio": {"source": "file", "file": au["audio"],
                                                                "volume": "mucho"}})
    assert r.status_code == 400
    r = client.post("/api/voices/design", headers=H, json={"preset": "es-lucia", "replace": {"x": 1}})
    assert r.status_code == 400
