"""Coherencia de personajes en un vídeo (ASCV2 2.2, entorno ``envs/eval``).

Para cada personaje: embedding DINOv2 (token CLS) de cada imagen de referencia. Para cada fotograma
muestreado (2 por segundo, máx. 40): embeddings del fotograma entero y de recortes en rejilla 2×2 y
3×3. Parecido del personaje en ese instante = máximo, sobre referencias y recortes, de la similitud
coseno (el recorte donde mejor «está»). DINOv2 (Oquab et al., 2023, arXiv:2304.07193) es la red que
VBench usa para la consistencia del sujeto.

Se marca un instante si cae más de ``DROP`` por debajo de la mediana del propio personaje: señal de
deriva de identidad. Sin detector de caras es una aproximación; no sustituye a mirar el vídeo.

Entrada (stdin): {"video": ruta, "refs": {"Nombre": [rutas]}}. Salida: una línea JSON.
"""

from __future__ import annotations

import argparse
import json
import sys

import numpy as np
from PIL import Image

from eval_metrics import Embedder, read_frames

DROP = 0.12
SAMPLES_PER_S = 2
MAX_SAMPLES = 40


def crops(img: Image.Image) -> list[Image.Image]:
    w, h = img.size
    out = [img]
    for n in (2, 3):
        cw, ch = w / n, h / n
        for i in range(n):
            for j in range(n):
                # ventanas un 30 % mayores que la celda, para no partir a una persona por la mitad
                x0, y0 = max(0, (j - 0.15) * cw), max(0, (i - 0.15) * ch)
                x1, y1 = min(w, (j + 1.15) * cw), min(h, (i + 1.15) * ch)
                out.append(img.crop((int(x0), int(y0), int(x1), int(y1))))
    return out


def norm(x: np.ndarray) -> np.ndarray:
    return x / (np.linalg.norm(x, axis=-1, keepdims=True) + 1e-8)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dino", required=True)
    ap.add_argument("--fps", type=float, default=24.0)
    a = ap.parse_args()
    job = json.loads(sys.stdin.read())
    emb = Embedder(a.dino, None)
    frames = read_frames(job["video"])
    n = len(frames)
    step = max(1, int(round(a.fps / SAMPLES_PER_S)))
    idx = list(range(0, n, step))[:MAX_SAMPLES]
    if idx and idx[-1] != n - 1:
        idx.append(n - 1)
    times = [round(i / a.fps, 2) for i in idx]
    frame_feats = []
    for i in idx:
        cs = crops(Image.fromarray(frames[i]))
        frame_feats.append(norm(emb.dino_feats(cs)))  # (13 + 1, d)
    out = {"samples": len(idx), "times_s": times, "characters": {}, "method": "DINOv2 CLS, mejor recorte (rejilla 2×2 y 3×3)",
           "drop_threshold": DROP}
    for name, paths in job["refs"].items():
        refs = norm(emb.dino_feats([Image.open(p).convert("RGB") for p in paths]))
        curve = [float((ff @ refs.T).max()) for ff in frame_feats]
        med = float(np.median(curve)) if curve else 0.0
        flagged = [t for t, v in zip(times, curve) if v < med - DROP]
        out["characters"][name] = {"curve": [round(v, 3) for v in curve], "median": round(med, 3),
                                   "min": round(min(curve), 3) if curve else None,
                                   "min_at_s": times[int(np.argmin(curve))] if curve else None,
                                   "flagged": flagged}
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
