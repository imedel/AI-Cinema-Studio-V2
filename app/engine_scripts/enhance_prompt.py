"""Mejora de prompt con un LLM local en MLX (entorno ``envs/enhance``).

Entrada: JSON por stdin {"prompt": "..."}; salida: una línea JSON {"text": "..."}.
Decodificación voraz (temperatura 0) para que el resultado sea reproducible.
"""

from __future__ import annotations

import argparse
import json
import re
import sys


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--system", required=True)
    ap.add_argument("--max-tokens", type=int, default=200)
    a = ap.parse_args()
    prompt = json.loads(sys.stdin.read())["prompt"]

    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    model, tokenizer = load(a.model)
    messages = [{"role": "system", "content": a.system}, {"role": "user", "content": prompt}]
    text_in = tokenizer.apply_chat_template(messages, add_generation_prompt=True, tokenize=False)
    out = generate(model, tokenizer, prompt=text_in, max_tokens=a.max_tokens,
                   sampler=make_sampler(temp=0.0), verbose=False)
    out = re.sub(r"<think>.*?</think>", "", out, flags=re.S).replace("```", " ").strip()
    # Un solo párrafo (los estilos LTX piden un párrafo; Wan, una o dos frases)
    out = " ".join(x.strip() for x in out.splitlines() if x.strip())
    print(json.dumps({"text": out}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
