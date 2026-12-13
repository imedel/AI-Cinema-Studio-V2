"""Mejora de prompt mirando la foto, con un modelo de visión y lenguaje en MLX (``envs/enhance``).

Uso (lo llama ascv2/enhance.py):
    python enhance_vlm.py --model DIR (--system TEXTO | --system-file FICHERO) --image a.png [--image b.png]
Entrada por stdin: {"prompt": "..."}; salida: una línea JSON {"text": "..."}.

Igual que los «prompt extenders» oficiales de Wan2.2 y LTX, el modelo recibe la imagen
(o las dos imágenes en «Fotograma a fotograma») y las instrucciones de sistema del motor.
Las instrucciones van al principio del mensaje del usuario (formato válido para cualquier
plantilla de chat de mlx-vlm). Decodificación voraz (temperatura 0) → reproducible.
API de mlx-vlm 0.8.x: load / apply_chat_template(num_images=…) / generate(...).text
"""

from __future__ import annotations

import argparse
import json
import re
import sys


def clean(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    text = text.replace("```", " ").strip()
    text = re.sub(r"^(?:\*\*)?(?:prompt|rewritten prompt|output|caption)\s*:\s*(?:\*\*)?", "", text, flags=re.I)
    text = " ".join(line.strip() for line in text.splitlines() if line.strip())
    return text.strip().strip('"').strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--system", help="instrucciones ya compuestas (oficiales + skill del motor)")
    ap.add_argument("--system-file")
    ap.add_argument("--image", action="append", default=[])
    ap.add_argument("--max-tokens", type=int, default=400)
    a = ap.parse_args()
    user = json.loads(sys.stdin.read()).get("prompt", "").strip()
    if a.system:
        system = a.system.strip()
    else:
        if not a.system_file:
            ap.error("falta --system o --system-file")
        with open(a.system_file, encoding="utf-8") as fh:
            system = fh.read().strip()

    from mlx_vlm import generate, load
    from mlx_vlm.prompt_utils import apply_chat_template
    from mlx_vlm.utils import load_config

    model, processor = load(a.model)
    config = load_config(a.model)
    if len(a.image) == 2:
        refs = "Image 1 is the FIRST FRAME and image 2 is the LAST FRAME of the video."
    elif a.image:
        refs = "The image is the FIRST FRAME of the video."
    else:
        refs = "No image is available: rely only on the user's text."
    text = f"{system}\n\n{refs}\n\nUser Raw Input Prompt: {user or '(empty: imagine natural motion for this image)'}"
    formatted = apply_chat_template(processor, config, text, num_images=len(a.image))
    res = generate(model, processor, formatted, a.image or None, max_tokens=a.max_tokens, temperature=0.0,
                   verbose=False)
    out = clean(getattr(res, "text", res))
    print(json.dumps({"text": out}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
