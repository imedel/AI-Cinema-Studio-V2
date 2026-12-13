"""Voz local con mlx-audio (entorno ``envs/tts``, ASCV2 2.1).

Tres órdenes (las llama ``ascv2/voices.py``; cada una en su propio proceso, que al terminar
devuelve toda la memoria al sistema):

    python tts.py speak      --model DIR --ref-audio ref.wav --ref-text "…" --lang spanish --text-file t.txt --out o.wav
    python tts.py design     --model DIR --instruct "…" --lang spanish --text "…" --out o.wav
    python tts.py transcribe --model DIR --audio a.wav [--lang es] --out segmentos.json

* ``speak``: Qwen3-TTS **Base** en modo ICL (clonación): imita la voz de ``ref.wav`` (5–20 s) cuya
  transcripción es ``--ref-text``. El texto se divide en frases (una por línea) y se une con pausas
  breves, para que las narraciones largas no degeneren.
* ``design``: Qwen3-TTS **VoiceDesign**: crea una voz nueva a partir de una descripción
  (``instruct``). ASCV2 guarda ese audio y su texto como referencia y a partir de ahí la voz se usa
  con el modelo Base («Voice Design → Clone», flujo recomendado por Qwen).
* ``transcribe``: Whisper large-v3-turbo con marcas de tiempo por segmento.

Salida: una línea JSON final con el resultado; líneas ``PROGRESS i/n`` mientras trabaja.
API de mlx-audio 0.6.10: ``mlx_audio.tts.utils.load_model`` → ``model.generate(...)`` produce
``GenerationResult(audio, sample_rate)``; ``mlx_audio.stt.utils.load_model`` → ``generate(...)`` da
``STTOutput(text, segments, language)``.
"""

from __future__ import annotations

import argparse
import json
import re
import sys

PAUSE_S = 0.22  # pausa entre frases (≈ pausa breve del habla leída)


def sentences(text: str, max_chars: int = 220) -> list[str]:
    """Frases de longitud razonable para el TTS (sin cortar palabras)."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?…;:])\s+|\n+", text or "") if p.strip()]
    out: list[str] = []
    for p in parts:
        while len(p) > max_chars:
            cut = p.rfind(",", 0, max_chars)
            cut = cut if cut > max_chars // 3 else p.rfind(" ", 0, max_chars)
            cut = cut if cut > 0 else max_chars
            out.append(p[: cut + 1].strip())
            p = p[cut + 1:].strip()
        if p:
            out.append(p)
    return out


def _write(path: str, chunks, sr: int) -> float:
    import numpy as np
    from mlx_audio.audio_io import write

    pause = np.zeros(int(PAUSE_S * sr), dtype=np.float32)
    pieces = []
    for i, c in enumerate(chunks):
        if i:
            pieces.append(pause)
        pieces.append(np.asarray(c, dtype=np.float32).reshape(-1))
    audio = np.concatenate(pieces) if pieces else np.zeros(1, dtype=np.float32)
    peak = float(np.max(np.abs(audio))) or 1.0
    if peak > 0.99:  # evita saturación; la sonoridad final se ajusta con ffmpeg (loudnorm)
        audio = audio * (0.99 / peak)
    write(path, audio, sr)
    return round(len(audio) / sr, 3)


def _collect(gen) -> tuple[list, int]:
    chunks, sr = [], 24000
    for r in gen:
        chunks.append(r.audio)
        sr = int(getattr(r, "sample_rate", sr) or sr)
    return chunks, sr


def cmd_speak(a) -> dict:
    from mlx_audio.tts.utils import load_model

    with open(a.text_file, encoding="utf-8") as fh:
        text = fh.read()
    sents = sentences(text)
    if not sents:
        raise SystemExit("Texto vacío")
    model = load_model(a.model)
    chunks, sr = [], 24000
    for i, s in enumerate(sents, 1):
        print(f"PROGRESS {i}/{len(sents)}", flush=True)
        c, sr = _collect(model.generate(text=s, ref_audio=a.ref_audio, ref_text=a.ref_text, lang_code=a.lang,
                                        split_pattern="\n", verbose=False))
        chunks.extend(c)
    dur = _write(a.out, chunks, sr)
    return {"file": a.out, "duration_s": dur, "sample_rate": sr, "sentences": len(sents)}


def cmd_design(a) -> dict:
    from mlx_audio.tts.utils import load_model

    model = load_model(a.model)
    print("PROGRESS 1/1", flush=True)
    chunks, sr = _collect(model.generate(text=a.text, instruct=a.instruct, lang_code=a.lang, verbose=False))
    dur = _write(a.out, chunks, sr)
    return {"file": a.out, "duration_s": dur, "sample_rate": sr}


def cmd_transcribe(a) -> dict:
    from mlx_audio.stt.utils import load_model

    model = load_model(a.model)
    print("PROGRESS 1/1", flush=True)
    kw = {"return_timestamps": True, "verbose": False}
    if a.lang:
        kw["language"] = a.lang
    res = model.generate(a.audio, **kw)
    segs = [{"start": round(float(s.get("start", 0)), 3), "end": round(float(s.get("end", 0)), 3),
             "text": str(s.get("text", "")).strip()} for s in (getattr(res, "segments", None) or [])
            if str(s.get("text", "")).strip()]
    out = {"text": str(getattr(res, "text", "")).strip(), "language": getattr(res, "language", None), "segments": segs}
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    return {"file": a.out, "segments": len(segs), "language": out["language"], "text": out["text"][:2000]}


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("speak")
    s.add_argument("--model", required=True)
    s.add_argument("--ref-audio", required=True)
    s.add_argument("--ref-text", required=True)
    s.add_argument("--lang", default="spanish")
    s.add_argument("--text-file", required=True)
    s.add_argument("--out", required=True)
    d = sub.add_parser("design")
    d.add_argument("--model", required=True)
    d.add_argument("--instruct", required=True)
    d.add_argument("--lang", default="spanish")
    d.add_argument("--text", required=True)
    d.add_argument("--out", required=True)
    t = sub.add_parser("transcribe")
    t.add_argument("--model", required=True)
    t.add_argument("--audio", required=True)
    t.add_argument("--lang", default=None)
    t.add_argument("--out", required=True)
    a = ap.parse_args()
    res = {"speak": cmd_speak, "design": cmd_design, "transcribe": cmd_transcribe}[a.cmd](a)
    print(json.dumps({"ok": True, **res}, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
