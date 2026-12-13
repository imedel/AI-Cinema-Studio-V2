"""Exportar un vídeo generado a otros formatos y tamaños (ASCV2 2.0).

Los formatos, tamaños y redes sociales están en ``app/formats.json``. Se usa el ffmpeg
portátil de ASCV2 (imageio-ffmpeg, enlazado en runtime/bin) y se comprueba qué
codificadores trae antes de usarlos: si falta el preferido se usa el alternativo
(p. ej. libx264 → h264_videotoolbox, el codificador por hardware de Apple).

Criterios de calidad (documentados):
* H.264 y HEVC con libx264/libx265 por calidad constante (CRF 18 y 20: «visualmente sin
  pérdidas» según la guía de FFmpeg para H.264; HEVC ≈ mitad de bitrate a igual calidad,
  Sullivan et al., IEEE TCSVT 2012). Píxel 4:2:0 y ``+faststart`` para que las webs puedan
  reproducir mientras descargan (lo exigen o recomiendan YouTube e Instagram).
* Con VideoToolbox (hardware) se fija un bitrate: 1,5 × el recomendado por YouTube para
  SDR a 24–30 fps (8 Mb/s en 1080p, 5 Mb/s en 720p), escalado por píxeles.
* ProRes 422 HQ (perfil 3, 10 bits 4:2:2) para edición.
* GIF con paleta propia (palettegen + paletteuse), 15 fps.
* Escalado Lanczos. Si la proporción elegida es exacta (p. ej. 9:16), se recorta el
  pequeño sobrante (≤ 3 %) que deja la regla de múltiplos del modelo para entregar
  exactamente 1080×1920, 1080×1350, etc.
"""

from __future__ import annotations

import re
import subprocess
import threading
import time
from functools import lru_cache
from pathlib import Path

from ascv2 import config, monitor
from ascv2.controls import formats
from ascv2.preprocess import sha256_of

_LOCK = threading.Lock()


class ExportError(RuntimeError):
    pass


@lru_cache(maxsize=4)
def _encoders_for(exe: str) -> frozenset[str]:
    try:
        r = subprocess.run([exe, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return frozenset()
    names = set()
    for line in r.stdout.splitlines():
        m = re.match(r"^\s*[VAS][\w.]{5}\s+(\S+)", line)
        if m:
            names.add(m.group(1))
    return frozenset(names)


def available_encoders() -> frozenset[str]:
    return _encoders_for(monitor.ffmpeg_exe())


def pick_encoder(codec: str) -> str | None:
    spec = formats()["codecs"][codec]
    have = available_encoders()
    for enc in spec["encoders"]:
        if enc in have:
            return enc
    return None


def catalog() -> dict:
    """Formatos para la interfaz, indicando si este Mac puede producirlos."""
    f = formats()
    out = []
    for e in f["exports"]:
        c = f["codecs"][e["codec"]]
        s = f["sizes"][e["size"]]
        enc = pick_encoder(e["codec"])
        out.append({**e, "label": f"{c['label']} · {s['label']}", "codec_label": c["label"], "size_label": s["label"],
                    "networks": c["networks"], "help": c["help"], "size_help": s["help"], "ext": c["ext"],
                    "encoder": enc, "available": enc is not None})
    return {"exports": out, "aspects": f["aspects"], "sizes": f["sizes"], "codecs": f["codecs"], "notes": f["notes"]}


def _even(v: float) -> int:
    return max(int(round(v / 2)) * 2, 2)


def output_size(src_w: int, src_h: int, short_side: int | None, aspect: str | None) -> tuple[int, int, bool]:
    """(ancho, alto, recortar) del vídeo exportado."""
    ratio = (formats()["aspects"].get(aspect or "auto") or {}).get("ratio")
    if short_side is None:
        return _even(src_w), _even(src_h), False
    if ratio:
        rw, rh = ratio
        if rw >= rh:
            h = short_side
            w = _even(short_side * rw / rh)
        else:
            w = short_side
            h = _even(short_side * rh / rw)
        return w, h, True
    if src_w >= src_h:
        return _even(src_w * short_side / src_h), _even(short_side), False
    return _even(short_side), _even(src_h * short_side / src_w), False


def _bitrate(w: int, h: int, fps: float) -> str:
    # YouTube SDR 24–30 fps: 1080p 8 Mb/s → ×1,5, escalado por píxeles (mín. 2 Mb/s)
    mbps = max(12.0 * (w * h) / (1920 * 1080) * max(fps, 24) / 30, 2.0)
    return f"{mbps:.1f}M"


def _video_args(enc: str, w: int, h: int, fps: float) -> list[str]:
    if enc == "libx264":
        return ["-c:v", "libx264", "-preset", "slow", "-crf", "18", "-profile:v", "high", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart"]
    if enc == "h264_videotoolbox":
        return ["-c:v", "h264_videotoolbox", "-b:v", _bitrate(w, h, fps), "-profile:v", "high",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    if enc == "libx265":
        return ["-c:v", "libx265", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-tag:v", "hvc1",
                "-x265-params", "log-level=error", "-movflags", "+faststart"]
    if enc == "hevc_videotoolbox":
        return ["-c:v", "hevc_videotoolbox", "-b:v", _bitrate(w, h, fps), "-tag:v", "hvc1", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart"]
    if enc in ("prores_ks", "prores"):
        return ["-c:v", enc, "-profile:v", "3", "-pix_fmt", "yuv422p10le"]
    if enc == "prores_videotoolbox":
        return ["-c:v", "prores_videotoolbox", "-profile:v", "hq"]
    if enc == "libvpx-vp9":
        return ["-c:v", "libvpx-vp9", "-crf", "30", "-b:v", "0", "-row-mt", "1", "-deadline", "good",
                "-cpu-used", "2", "-pix_fmt", "yuv420p"]
    raise ExportError(f"Codificador no soportado: {enc}")


def _audio_args(audio_codec: str | None) -> list[str]:
    if not audio_codec:
        return ["-an"]
    if audio_codec == "aac":
        return ["-c:a", "aac", "-b:a", "192k"]
    if audio_codec in ("libopus", "libvorbis"):
        return ["-c:a", audio_codec, "-b:a", "160k"]
    return ["-c:a", audio_codec]


def build_command(src: Path, dst: Path, export_id: str, src_info: dict, aspect: str | None) -> tuple[list[str], dict]:
    f = formats()
    entry = next((e for e in f["exports"] if e["id"] == export_id), None)
    if entry is None:
        raise ExportError(f"Formato desconocido: {export_id}")
    codec = f["codecs"][entry["codec"]]
    size = f["sizes"][entry["size"]]
    sw, sh = int(src_info.get("width") or 0), int(src_info.get("height") or 0)
    if not sw or not sh:
        raise ExportError("No se pudo leer la resolución del vídeo original")
    fps = float(src_info.get("fps") or 24)
    short = size.get("short_side")
    if codec.get("max_short_side"):
        short = min(short or min(sw, sh), codec["max_short_side"])
    w, h, crop = output_size(sw, sh, short, aspect)
    if crop:
        scale = f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h}"
    else:
        scale = f"scale={w}:{h}:flags=lanczos"
    exe = monitor.ffmpeg_exe()
    base = [exe, "-hide_banner", "-v", "error", "-y", "-i", str(src)]
    if entry["codec"] == "gif":
        gfps = codec.get("fps", 15)
        vf = (f"fps={gfps},{scale},split[a][b];[a]palettegen=stats_mode=diff[p];"
              f"[b][p]paletteuse=dither=sierra2_4a")
        cmd = base + ["-filter_complex", vf, "-loop", "0", str(dst)]
        return cmd, {"encoder": "gif", "width": w, "height": h, "fps": gfps}
    enc = pick_encoder(entry["codec"])
    if enc is None:
        raise ExportError(f"Este ffmpeg no puede crear {codec['label']} (faltan los codificadores "
                          f"{', '.join(codec['encoders'])}).")
    audio = pick_audio_encoder(entry["codec"]) if src_info.get("has_audio") else None
    cmd = base + ["-map", "0:v:0"] + (["-map", "0:a:0"] if audio else []) + ["-vf", scale] + \
        _video_args(enc, w, h, fps) + _audio_args(audio) + [str(dst)]
    return cmd, {"encoder": enc, "audio_encoder": audio, "width": w, "height": h, "fps": fps}


# Alternativas de audio por si el ffmpeg incluido no trae el codificador preferido (p. ej. libopus).
_AUDIO_FALLBACKS = {"libopus": ["libopus", "libvorbis"], "aac": ["aac", "aac_at"],
                    "pcm_s16le": ["pcm_s16le"]}


def pick_audio_encoder(codec: str) -> str | None:
    """Codificador de audio disponible para el formato; None = el vídeo se exporta sin sonido."""
    want = formats()["codecs"][codec].get("audio")
    if not want:
        return None
    have = available_encoders()
    return next((a for a in _AUDIO_FALLBACKS.get(want, [want]) if a in have), None)


def export_video(job_dir: Path, export_id: str, aspect: str | None = None) -> dict:
    """Crea la exportación junto al vídeo y la anota en video.json."""
    job_dir = Path(job_dir)
    trace_path = job_dir / "video.json"
    trace = config.read_json(trace_path)
    if not trace:
        raise ExportError(f"No se encontró {trace_path}")
    final = trace.get("final") or {}
    # 2.1: si hay vídeo final (audio propio, narración o subtítulos) se exporta ese
    src = job_dir / (final["file"] if final.get("file") and (job_dir / final["file"]).exists() else trace["output"]["file"])
    if aspect is None:
        aspect = (trace.get("params") or {}).get("aspect")
    info = monitor.video_info(src)
    f = formats()
    entry = next((e for e in f["exports"] if e["id"] == export_id), None)
    if entry is None:
        raise ExportError(f"Formato desconocido: {export_id}")
    ext = f["codecs"][entry["codec"]]["ext"]
    dst = job_dir / f"video_{export_id.replace('@', '_')}.{ext}"
    cmd, meta = build_command(src, dst, export_id, info, aspect)
    t0 = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    if r.returncode != 0 or not dst.exists() or dst.stat().st_size == 0:
        dst.unlink(missing_ok=True)
        raise ExportError(f"ffmpeg no pudo exportar ({r.stderr.strip()[-400:]})")
    out_info = monitor.video_info(dst) if entry["codec"] != "gif" else {}
    rec = {"id": export_id, "file": dst.name, "codec": entry["codec"], "encoder": meta["encoder"],
           "width": out_info.get("width") or meta["width"], "height": out_info.get("height") or meta["height"],
           "aspect": aspect or "auto", "has_audio": out_info.get("has_audio", False), "bytes": dst.stat().st_size,
           "sha256": sha256_of(dst), "seconds": round(time.time() - t0, 2), "created_at": monitor.now_iso(),
           "command": [Path(cmd[0]).name, *cmd[1:-1], dst.name]}
    rec["command"] = [a.replace(str(job_dir) + "/", "") for a in rec["command"]]
    def _add(t: dict) -> None:
        t["exports"] = [e for e in t.get("exports", []) if e.get("id") != export_id] + [rec]

    if not update_trace(job_dir, _add):
        dst.unlink(missing_ok=True)
        raise ExportError("El vídeo se ha borrado mientras se exportaba")
    return rec


def update_trace(job_dir: Path, fn) -> bool:
    """Modifica video.json bajo el cerrojo común. No hace nada (False) si el vídeo se ha borrado:
    así no se recrea una carpeta fantasma con solo video.json."""
    trace_path = Path(job_dir) / "video.json"
    with _LOCK:  # generar, exportar desde Proyectos y anotar errores pueden coincidir
        if not trace_path.exists():
            return False
        trace = config.read_json(trace_path)
        if not trace:
            return False
        fn(trace)
        config.write_json_atomic(trace_path, trace)
    return True
