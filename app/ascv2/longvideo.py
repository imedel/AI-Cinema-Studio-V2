"""2.3.1 · Vídeos largos con la hoja de referencia y detector de la hoja dentro del vídeo.

**Por tramos (hasta 20 s).** La IC-LoRA «Ingredients» de LTX-2.5 se entrenó con clips de 121
fotogramas (768×448, 24 fps) y su ficha dice que los clips «mucho más largos» quedan fuera de lo
aprendido. Para llegar a 20 s sin perder la identidad, el vídeo se hace en tramos de 121 fotogramas
(5 s), cada uno con la hoja de referencia completa, y cada tramo continúa desde el anterior:

* su fotograma 0 es el último fotograma del tramo anterior (ancla ``replace``, como el I2V);
* un fotograma anterior de ese tramo va como guía *antes* del clip (índice negativo, ``--image
  PATH -8 1.0 guide``), para que el modelo sepa hacia dónde se movía todo. ltx-2-mlx admite guías
  fuera del clip desde upstream v1.6.2 («a negative index is that many frames before frame 0»,
  docs/PIPELINES.md);
* el fotograma final que eligió la persona (Fotograma a fotograma) solo ancla el último tramo.

Es la misma idea con la que Lightricks alarga vídeos por trozos (``DistilledPipeline`` por
*chunks* con fotogramas arrastrados del trozo anterior, ``next_video_carry_frames``; ltx-2-mlx
``extend --distilled``), pero con la hoja en cada tramo, que es lo que mantiene la cara y la ropa.
Al unir, el fotograma 0 de cada tramo (repetido) se quita: 5 s → 121, 10 s → 241, 15 s → 361,
20 s → 481 fotogramas.

**Detector de la hoja.** Si la IC-LoRA no «agarra», el modelo base trata los fotogramas de la hoja
como guías y los copia en el vídeo (ltx-2-mlx, docs/PIPELINES.md: repetir la hoja «can keep the
sheet visible longer»). Se compara cada fotograma, reducido a 96 px de ancho, con la hoja: correlación
normalizada (ZNCC) de la luminancia y de su gradiente. La hoja (paneles sobre negro) tiene una
estructura que un fotograma real no repite; si ≥ 3 fotogramas seguidos superan el umbral, el tramo se
repite con otra semilla. Es una heurística sin modelo, comprobada con fotogramas sintéticos
(tests/test_v231.py), no con una base de datos de fugas reales.
"""

from __future__ import annotations

import math
import re
import subprocess
from pathlib import Path

import numpy as np

from ascv2 import monitor

SEG_FRAMES = 121  # ficha de Ingredients: 121 fotogramas a 24 fps
CONTEXT_BACK = 8  # guía de movimiento: el fotograma de 1/3 s antes del final del tramo anterior
MAX_FRAMES = 481  # 20 s a 24 fps (ltx-2-mlx: --auto-duration acota a 1–20 s)
LEAK_THRESHOLD = 0.6
LEAK_MIN_RUN = 3
_SMALL_W = 96


def chain_layout(frames: int, seg: int = SEG_FRAMES) -> tuple[int, int]:
    """(nº de tramos, fotogramas totales tras unir). Cada tramo nuevo aporta ``seg - 1`` fotogramas."""
    frames = max(int(frames), seg)
    n = max(1, math.ceil((frames - 1) / (seg - 1)))
    n = min(n, (MAX_FRAMES - 1) // (seg - 1))
    return n, 1 + n * (seg - 1)


def split_text(text: str, n: int) -> list[str]:
    """Reparte la descripción entre ``n`` tramos de igual duración.

    Se supone que el tiempo de cada frase es proporcional a su longitud (como se escribe una acción
    paso a paso). Un tramo recibe las frases cuyo centro cae en su franja; si no le toca ninguna (una
    frase larga que dura varios tramos), recibe la frase que más ocupa su franja: la acción continúa.
    """
    text = " ".join((text or "").split())
    if n <= 1 or not text:
        return [text] * max(n, 1)
    sents = [s for s in re.split(r"(?<=[.!?;])\s+", text) if s.strip()]
    total = sum(len(s) for s in sents) or 1
    spans, c = [], 0
    for s in sents:
        spans.append((c / total, (c + len(s)) / total))
        c += len(s)
    out = []
    for k in range(n):
        a, b = k / n, (k + 1) / n
        mine = [s for s, (x, y) in zip(sents, spans) if a <= (x + y) / 2 < b or (k == n - 1 and (x + y) / 2 == 1)]
        if not mine:
            overlap = [(min(b, y) - max(a, x), s) for s, (x, y) in zip(sents, spans)]
            mine = [max(overlap)[1]]
        out.append(" ".join(mine))
    return out


# --- detector de la hoja ----------------------------------------------------------------------------

def _zncc(a: np.ndarray, b: np.ndarray) -> float:
    a = a - a.mean()
    b = b - b.mean()
    den = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / den) if den > 1e-6 else 0.0


def _grad(g: np.ndarray) -> np.ndarray:
    gx = np.zeros_like(g)
    gy = np.zeros_like(g)
    gx[:, 1:-1] = g[:, 2:] - g[:, :-2]
    gy[1:-1, :] = g[2:, :] - g[:-2, :]
    return np.hypot(gx, gy)


def _luma(rgb: np.ndarray) -> np.ndarray:
    return (rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114).astype(np.float32) / 255.0


def leak_scores(frames: np.ndarray, sheet: np.ndarray) -> np.ndarray:
    """Parecido de cada fotograma con la hoja, en [-1, 1]. ``frames`` (N, H, W, 3), ``sheet`` (H, W, 3)."""
    s = _luma(sheet)
    sg = _grad(s)
    out = np.empty(len(frames), dtype=np.float32)
    for i, f in enumerate(frames):
        g = _luma(f)
        out[i] = max(_zncc(g, s), _zncc(_grad(g), sg))
    return out


def leak_report(scores: np.ndarray, fps: float, threshold: float = LEAK_THRESHOLD,
                min_run: int = LEAK_MIN_RUN) -> dict:
    """Tramos de ≥ ``min_run`` fotogramas seguidos por encima del umbral."""
    runs, start = [], None
    for i, v in enumerate([*scores.tolist(), -1.0]):
        if v >= threshold and start is None:
            start = i
        elif v < threshold and start is not None:
            if i - start >= min_run:
                runs.append((start, i - 1))
            start = None
    return {"leak": bool(runs), "max": round(float(scores.max()) if len(scores) else 0.0, 3),
            "threshold": threshold,
            "seconds": [[round(a / fps, 2), round(b / fps, 2)] for a, b in runs],
            "frames": sum(b - a + 1 for a, b in runs)}


def small_size(width: int, height: int) -> tuple[int, int]:
    h = max(2, int(round(_SMALL_W * height / width / 2)) * 2)
    return _SMALL_W, h


def check_sheet_leak(video: Path, sheet: Path, fps: float) -> dict:
    """Busca la hoja de referencia dentro del vídeo (ver la cabecera del módulo)."""
    from PIL import Image

    from ascv2 import runner

    info = monitor.video_info(video)
    w, h = small_size(info.get("width") or 768, info.get("height") or 448)
    frames = runner.decode_frames(video, w, h)
    with Image.open(sheet) as im:
        sh = np.asarray(im.convert("RGB").resize((w, h), Image.Resampling.BOX))
    return leak_report(leak_scores(frames, sh), fps)


# --- fotogramas y unión ---------------------------------------------------------------------------

def extract_frame(video: Path, index: int, dst: Path) -> Path:
    """Fotograma ``index`` (0 = primero, -1 = último) a PNG, sin pérdidas."""
    from PIL import Image

    from ascv2 import runner

    frames = runner.decode_frames(video)
    Image.fromarray(frames[index]).save(dst, "PNG")
    return dst


def concat_command(segments: list[Path], out: Path, fps: float, with_audio: bool,
                   durations: list[float] | None = None, ends: list[int | None] | None = None) -> list[str]:
    """ffmpeg: une los tramos quitando el fotograma 0 (repetido) de cada tramo a partir del segundo.

    El audio de cada tramo se recorta igual (1/fps) y se funde 10 ms en cada unión para que no chasquee.
    2.3.2: ``ends[i]`` = último fotograma que se conserva del tramo i (el de relevo, elegido por parecido de la
    cara entre los últimos); el tramo siguiente empieza exactamente en ese fotograma.
    """
    from ascv2 import export

    exe = monitor.ffmpeg_exe()
    cmd = [exe, "-y", "-hide_banner", "-loglevel", "error"]
    for s in segments:
        cmd += ["-i", str(s)]
    parts, labels = [], []
    n = len(segments)
    for i in range(n):
        cut = 0 if i == 0 else 1
        end = ends[i] if ends and i < len(ends) else None
        vend = f":end_frame={int(end) + 1}" if end is not None else ""
        parts.append(f"[{i}:v]trim=start_frame={cut}{vend},setpts=PTS-STARTPTS[v{i}]")
        labels.append(f"[v{i}]")
        if with_audio:
            aend = f":end={(int(end) + 1) / fps:.6f}" if end is not None else ""
            a = f"[{i}:a]atrim=start={cut / fps:.6f}{aend},asetpts=PTS-STARTPTS"
            if i > 0:
                a += ",afade=t=in:d=0.01"
            dur = (int(end) + 1) / fps if end is not None else (durations[i] if durations else None)
            if i < n - 1 and dur:
                a += f",afade=t=out:st={max(0.0, dur - cut / fps - 0.01):.4f}:d=0.01"
            parts.append(a + f"[a{i}]")
            labels.append(f"[a{i}]")
    parts.append("".join(labels) + f"concat=n={n}:v=1:a={1 if with_audio else 0}[v]" + ("[a]" if with_audio else ""))
    cmd += ["-filter_complex", ";".join(parts), "-map", "[v]"]
    if with_audio:
        cmd += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
    enc = export.pick_encoder("h264") or "libx264"
    cmd += export._video_args(enc, 1280, 720, fps) + ["-r", f"{fps:g}", str(out)]
    return cmd


def concat(segments: list[Path], out: Path, fps: float, ends: list[int | None] | None = None) -> dict:
    infos = [monitor.video_info(s) for s in segments]
    with_audio = all(i.get("has_audio") for i in infos)
    cmd = concat_command(segments, out, fps, with_audio, [i.get("duration_s") or 0.0 for i in infos], ends)
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not out.exists():
        raise RuntimeError(f"No se pudieron unir los tramos: {(r.stderr or '')[-300:]}")
    return {"segments": len(segments), "audio": with_audio}
