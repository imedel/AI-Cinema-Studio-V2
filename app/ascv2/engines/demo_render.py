"""Renderizador del motor de demostración: zoom/paneo suave determinista + H.264."""

from __future__ import annotations

import argparse
import random
import subprocess
import sys
import time

import numpy as np
from PIL import Image


def ffmpeg_exe() -> str:
    import shutil

    found = shutil.which("ffmpeg")
    if found:
        return found
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--prompt", default="")
    ap.add_argument("--width", type=int, required=True)
    ap.add_argument("--height", type=int, required=True)
    ap.add_argument("--frames", type=int, required=True)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--steps", type=int, default=4)
    ap.add_argument("--output", required=True)
    ap.add_argument("--step-delay", type=float, default=0.15)
    ap.add_argument("--end-image", help="fundido hacia este fotograma (prueba de «Fotograma a fotograma»)")
    ap.add_argument("--audio", help="pista de audio a incrustar (prueba de personajes con voz)")
    ap.add_argument("--sheet", help="2.3.1: hoja de referencia; con ASCV2_DEMO_LEAK_SEEDS simula que se ve en el vídeo")
    a = ap.parse_args(argv)

    rng = random.Random(a.seed)
    zoom_end = 1.0 + rng.uniform(0.08, 0.18)
    pan_x = rng.uniform(-0.04, 0.04)
    pan_y = rng.uniform(-0.03, 0.03)
    prompt = a.prompt.lower()
    if any(w in prompt for w in ("aleja", "zoom out", "pull back")):
        zoom_start, zoom_end = zoom_end, 1.0
    else:
        zoom_start = 1.0

    print(f"Seed: {a.seed}", flush=True)
    for i in range(a.steps):  # simula los pasos de difusión para la barra de progreso
        time.sleep(a.step_delay)
        print(f"Diffusion: {int(100 * (i + 1) / a.steps)}%| {i + 1}/{a.steps} [00:00<00:00]", flush=True)

    src = Image.open(a.image).convert("RGB").resize((a.width, a.height), Image.Resampling.LANCZOS)
    big = src.resize((a.width * 2, a.height * 2), Image.Resampling.LANCZOS)
    W, H = big.size
    end = None
    if a.end_image:
        end = np.asarray(Image.open(a.end_image).convert("RGB").resize((a.width, a.height), Image.Resampling.LANCZOS),
                         dtype=np.float32)
    cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{a.width}x{a.height}", "-r", str(a.fps), "-i", "-",
           *(["-i", a.audio, "-map", "0:v", "-map", "1:a", "-af", "apad", "-c:a", "aac", "-shortest"] if a.audio else []),
           "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
           "-threads", "1", "-fflags", "+bitexact", "-flags:v", "+bitexact", "-map_metadata", "-1",
           "-movflags", "+faststart", a.output]
    import os

    leak = None
    if a.sheet and str(a.seed) in (os.environ.get("ASCV2_DEMO_LEAK_SEEDS") or "").split(","):
        leak = np.asarray(Image.open(a.sheet).convert("RGB").resize((a.width, a.height)), dtype=np.float32)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    n = max(a.frames, 1)
    for f in range(n):
        t = f / max(n - 1, 1)
        e = t * t * (3 - 2 * t)  # suavizado
        z = zoom_start + (zoom_end - zoom_start) * e
        cw, ch = W / z, H / z
        cx = W / 2 + pan_x * W * e
        cy = H / 2 + pan_y * H * e
        box = (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2)
        frame = np.asarray(big.resize((a.width, a.height), Image.Resampling.BICUBIC, box=box), dtype=np.float32)
        if end is not None:
            frame = frame * (1 - e) + end * e
        if leak is not None and 0.3 <= t <= 0.6:  # prueba del detector de la hoja (solo demo)
            frame = leak
        proc.stdin.write(np.clip(frame + 0.5, 0, 255).astype(np.uint8).tobytes())
    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        print("ffmpeg falló", file=sys.stderr)
        return rc
    print(f"Saved video to {a.output}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
