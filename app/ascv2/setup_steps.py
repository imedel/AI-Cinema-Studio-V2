"""Lógica de los pasos 5 y 6 del asistente: preparación y prueba automática."""

from __future__ import annotations

import math
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable

from ascv2 import config, envs, manifest
from ascv2.downloader import update_lock_entry
from ascv2.paths import get_paths

Log = Callable[[str], None]

SMOKE_PROMPT = "The camera slowly moves closer while the sun sets over the hills and the clouds drift gently."


def ensure_ffmpeg(log: Log = print) -> Path:
    """ffmpeg portátil: el binario estático de imageio-ffmpeg enlazado en runtime/bin."""
    paths = get_paths()
    target = paths.runtime_bin / "ffmpeg"
    if target.exists():
        return target
    if target.is_symlink():  # enlace roto (el disco se montó en otra ruta)
        target.unlink()
    import imageio_ffmpeg

    exe = Path(imageio_ffmpeg.get_ffmpeg_exe())
    paths.runtime_bin.mkdir(parents=True, exist_ok=True)
    try:
        # Enlace RELATIVO: sigue siendo válido aunque el disco cambie de punto de montaje.
        target.symlink_to(os.path.relpath(exe, paths.runtime_bin))
    except (OSError, ValueError):
        shutil.copy2(exe, target)
    log(f"ffmpeg disponible en {target}")
    return target


_FFPROBE_MARK = "# ASCV2 ffprobe-lite"


def _rel_or_abs(p: Path, base: Path) -> str:
    """Ruta relativa a ``base`` si está en el mismo disco de ASCV2 (sobrevive a otro punto de montaje)."""
    root = get_paths().root.absolute()
    rp = p.absolute()
    try:
        rp.relative_to(root)
    except ValueError:
        return str(rp)
    return '$D/' + os.path.relpath(rp, base)


def ensure_ffprobe(log: Log = print) -> Path:
    """2.2.2 · ``ffprobe`` para ltx-2-mlx (IC-LoRA, hoja de personajes): el ffmpeg portátil no lo trae.

    En ``runtime/bin/ffprobe`` se escribe un lanzador que ejecuta ``engine_scripts/ffprobe_lite.py`` con
    el Python de ASCV2 y el ffmpeg portátil. Un ``ffprobe`` real puesto ahí por el usuario no se toca.
    """
    import sys

    paths = get_paths()
    target = paths.runtime_bin / "ffprobe"
    if target.exists() and not target.is_symlink():
        try:
            if _FFPROBE_MARK not in target.read_text(errors="ignore")[:400]:
                return target  # ffprobe real del usuario
        except OSError:
            return target
    paths.runtime_bin.mkdir(parents=True, exist_ok=True)
    base = paths.runtime_bin.absolute()
    py = _rel_or_abs(Path(sys.executable), base)
    script = _rel_or_abs(paths.engine_scripts.absolute() / "ffprobe_lite.py", base)
    body = (f"#!/bin/sh\n{_FFPROBE_MARK} (2.2.2): ffprobe mínimo con el ffmpeg portátil. Se regenera solo.\n"
            'D=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)\n'
            f'PY="{py}"\n'
            '[ -x "$PY" ] || PY=$(command -v python3)\n'
            f'exec "$PY" -I "{script}" --ffmpeg "$D/ffmpeg" "$@"\n')
    if target.is_symlink():
        target.unlink()
    if not target.exists() or target.read_text() != body:
        tmp = target.with_suffix(".tmp")
        tmp.write_text(body)
        tmp.chmod(0o755)
        os.replace(tmp, target)
        log(f"ffprobe disponible en {target}")
    return target


def envs_for_models(model_ids: list[str]) -> list[str]:
    out: list[str] = []
    for m in model_ids:
        e = manifest.model(m).get("env")
        if e and e not in out:
            out.append(e)
    return out


def convert_model(model_id: str, log: Log, cancel: threading.Event | None = None) -> None:
    """Conversión/cuantización a MLX para modelos sin versión MLX publicada."""
    spec = manifest.model(model_id)
    conv = spec.get("convert")
    if not conv:
        return
    paths = get_paths()
    src = paths.model_dir(model_id)
    out = src / conv.get("output_subdir", "mlx")
    if (out / "config.json").exists():
        log(f"{model_id}: ya convertido")
    else:
        envs.sync(spec["env"], log=log)
        cmd = [str(paths.env_python(spec["env"])), "-m", f"mlx_video.models.wan_2.{conv['module']}",
               "--checkpoint-dir", str(src), "--output-dir", str(out), *conv.get("args", [])]
        log("Convirtiendo y cuantizando (puede tardar 10–30 min)…")
        log("$ " + " ".join(cmd))
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                env=paths.environ(), bufsize=1)
        assert proc.stdout is not None
        for line in proc.stdout:
            log(line.rstrip())
            if cancel is not None and cancel.is_set():
                proc.terminate()
                raise RuntimeError("Conversión cancelada")
        if proc.wait() != 0:
            raise RuntimeError(f"Falló la conversión de {model_id}")
    update_lock_entry(model_id, status="ok", ready_subdir=out.name,
                      converted_with={"tool": "mlx_video.models.wan_2." + conv["module"], "args": conv.get("args", []),
                                      **manifest.engine_packages().get("mlx-video", {})})
    if conv.get("delete_source_after"):
        for p in src.iterdir():
            if p != out and p.is_file():
                p.unlink()


def prepare(model_ids: list[str], log: Log = print, cancel: threading.Event | None = None) -> dict:
    """Paso 5: entornos de cada motor + conversiones necesarias."""
    ensure_ffmpeg(log)
    ensure_ffprobe(log)
    done = {"envs": [], "converted": []}
    for env_name in envs_for_models(model_ids):
        if cancel is not None and cancel.is_set():
            raise RuntimeError("Cancelado")
        log(f"— Entorno «{env_name}» —")
        envs.sync(env_name, log=log)
        done["envs"].append(env_name)
    for m in model_ids:
        entry = manifest.lock()["models"].get(m) or {}
        if manifest.model(m).get("convert") and entry.get("status") == "needs_prepare":
            log(f"— Preparando {m} —")
            convert_model(m, log, cancel)
            done["converted"].append(m)
    return done


def test_image() -> Path:
    """Imagen de prueba generada (paisaje sencillo) para la prueba automática."""
    from PIL import Image, ImageDraw, ImageFilter

    p = get_paths().app / "assets" / "prueba.png"
    if p.exists():
        return p
    W, H = 1280, 720
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):  # cielo de atardecer
        t = y / H
        d.line([(0, y), (W, y)], fill=(int(250 - 120 * t), int(150 - 60 * t), int(90 + 80 * t)))
    d.ellipse([W * 0.62, H * 0.28, W * 0.62 + 140, H * 0.28 + 140], fill=(255, 220, 140))
    for k, (col, amp, base) in enumerate([((70, 60, 90), 60, 0.62), ((40, 45, 60), 45, 0.72), ((20, 25, 35), 30, 0.84)]):
        pts = [(x, H * base - amp * math.sin(x / (180 + 60 * k) + k) - 20 * math.sin(x / 47.0)) for x in range(0, W + 10, 10)]
        d.polygon(pts + [(W, H), (0, H)], fill=col)
    for i in range(5):  # nubes
        cx, cy = 150 + i * 240, 120 + (i % 2) * 50
        d.ellipse([cx - 90, cy - 22, cx + 90, cy + 22], fill=(255, 205, 185))
    img = img.filter(ImageFilter.GaussianBlur(1.2))
    p.parent.mkdir(parents=True, exist_ok=True)
    img.save(p)
    return p


def smoke_test(engine_name: str, on_progress: Callable[[dict], None] | None = None,
               cancel: threading.Event | None = None) -> dict:
    """Paso 6: clip corto a baja resolución con cada motor instalado."""
    from ascv2.runner import GenParams, generate

    t0 = time.time()
    try:
        trace = generate(GenParams(image=str(test_image()), prompt=SMOKE_PROMPT, engine=engine_name, preset="smoke",
                                   seed=42, project="prueba_automatica"), on_progress, cancel)
        res = {"ok": True, "time_s": trace["timing"]["total_s"],
               "peak_memory_bytes": trace["memory"].get("peak_footprint_bytes") or trace["memory"].get("max_rss_bytes"),
               "pressure_max": trace["memory"].get("pressure_max"),
               "swap_increase_bytes": trace["memory"].get("swap_increase_bytes"),
               "model": (trace.get("model") or {}).get("id"), "job": trace["job"], "at": trace["created_at"]}
    except Exception as e:
        res = {"ok": False, "error": str(e), "time_s": round(time.time() - t0, 1), "hint": failure_hint(engine_name, str(e))}
    cfg = config.load()
    eng = cfg.setdefault("engines", {}).setdefault(engine_name, {})
    eng["smoke_test"] = res
    eng["enabled"] = bool(res["ok"]) or eng.get("enabled", False)
    config.save(cfg)
    return res


def failure_hint(engine_name: str, err: str) -> str:
    low = err.lower()
    if "memoria" in low or "memory" in low:
        return "Falta memoria. Cierra otras aplicaciones y pulsa Reintentar; si persiste, desactiva este motor."
    if engine_name == "wan5b" and manifest.is_installed("wan5b-q4") and not manifest.is_installed("wan5b-q4-conv"):
        return ("Si el error indica pesos que no coinciden, la conversión q4 publicada no es compatible con esta versión de "
                "mlx-video: instala «wan5b-q4-conv» en el Gestor de modelos (descarga los pesos oficiales y los convierte).")
    if "licencia" in low or "token" in low:
        return "Acepta la licencia del modelo en Hugging Face y guarda tu token en el paso de Licencias."
    return "Pulsa Reintentar. Si vuelve a fallar, desactiva este motor y consulta el registro (logs/)."


def installed_engines() -> list[str]:
    return [e for e in manifest.engines(include_dev=False) if manifest.engine_available(e)]
