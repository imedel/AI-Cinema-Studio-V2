"""Mejora de prompt (opcional, apartado 5 del plan).

Los modelos de vídeo responden mejor a descripciones con la estructura
«sujeto + acción + cámara + luz», en inglés. Dos vías:

* ``llm``: un LLM local pequeño en MLX (Qwen3-4B-Instruct 4-bit) en el entorno
  ``enhance``; decodificación voraz (temperatura 0) → resultado reproducible.
* ``plantilla``: sin modelo; reconoce movimientos de cámara habituales en español
  y los traduce a la terminología que esperan estos modelos. Siempre disponible.
"""

from __future__ import annotations

import json
import re
import subprocess

from ascv2 import manifest
from ascv2.paths import get_paths

CAMERA_TERMS = [
    (r"\b(se )?acerca\w*|\bzoom in\b|acercamiento|travelling (hacia )?adelante", "slow dolly-in towards the subject"),
    (r"\b(se )?alej\w*|\bzoom out\b|alejamiento", "slow dolly-out revealing the surroundings"),
    (r"paneo a la izquierda|gira a la izquierda|panorámica a la izquierda", "smooth pan to the left"),
    (r"paneo a la derecha|gira a la derecha|panorámica a la derecha", "smooth pan to the right"),
    (r"(la cámara|cámara) sube|grúa arriba|hacia arriba", "gentle crane up"),
    (r"(la cámara|cámara) baja|grúa abajo|hacia abajo", "gentle crane down"),
    (r"órbita|orbita|gira alrededor|rodea", "slow orbit around the subject"),
    (r"cámara fija|plano fijo|estática", "static locked-off camera"),
    (r"cámara en mano|handheld", "subtle handheld camera movement"),
]

ACTION_TERMS = [
    (r"sonr[ií]\w*", "smiles naturally"),
    (r"parpade\w*", "blinks softly"),
    (r"camina\w*|anda\w*", "walks forward"),
    (r"gira la cabeza|mira hacia", "turns the head"),
    (r"saluda\w*", "waves hello"),
    (r"r[ií]e|r[ií]en|riendo|carcajada\w*", "laughs"),
    (r"habla\w*", "talks"),
    (r"viento|brisa", "hair and clothes moving in the wind"),
    (r"agua|olas", "water rippling with natural motion"),
    (r"humo|niebla", "smoke drifting slowly"),
]

SYSTEM_PROMPT = (
    "You rewrite short video ideas into one precise English prompt for an image-to-video model. "
    "The first frame is a given photo, so do not describe things that contradict it. "
    "Structure: subject, concrete action/motion, camera movement, lighting/atmosphere. "
    "Keep it under 70 words, present tense, no lists, no quotes, no preamble. "
    "Translate from Spanish or any language to English."
)


def _has(pat: str, text: str) -> bool:
    # Palabras completas: «trabaja» no es «baja», «experiencia» no es «ríe».
    return re.search(rf"\b(?:{pat})\b", text) is not None


def template_enhance(text: str) -> str:
    t = text.strip()
    low = t.lower()
    cams = [en for pat, en in CAMERA_TERMS if _has(pat, low)]
    acts = [en for pat, en in ACTION_TERMS if _has(pat, low)]
    parts = [t.rstrip(".")]
    if acts:
        parts.append("Motion: " + ", ".join(dict.fromkeys(acts)))
    parts.append("Camera: " + (", ".join(dict.fromkeys(cams)) if cams else "slow, steady cinematic movement"))
    parts.append("Natural, temporally consistent motion, realistic lighting, high detail, no flicker")
    return ". ".join(parts) + "."


def llm_available() -> bool:
    return manifest.is_installed("prompt-llm") and get_paths().env_python("enhance").exists()


def llm_enhance(text: str, timeout: int = 300) -> str:
    paths = get_paths()
    script = paths.engine_scripts / "enhance_prompt.py"
    model_dir = manifest.model_path("prompt-llm")
    r = subprocess.run(
        [str(paths.env_python("enhance")), str(script), "--model", str(model_dir), "--system", SYSTEM_PROMPT],
        input=json.dumps({"prompt": text}), capture_output=True, text=True, timeout=timeout,
        env=paths.environ(),
    )
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[-500:] or "Falló el LLM local")
    data = json.loads(r.stdout.strip().splitlines()[-1])
    out = (data.get("text") or "").strip().strip('"')
    if not out:
        raise RuntimeError("El LLM devolvió un texto vacío")
    return out


def enhance(text: str, backend: str = "auto") -> tuple[str, dict]:
    """Devuelve (prompt_mejorado, info)."""
    if backend in ("auto", "llm") and llm_available():
        try:
            return llm_enhance(text), {"backend": "llm", "model": manifest.model("prompt-llm")["repo"],
                                       "commit": (manifest.installed_entry("prompt-llm") or {}).get("commit"),
                                       "temperature": 0.0}
        except Exception as e:  # el LLM es opcional: nunca bloquea la generación
            if backend == "llm":
                raise
            return template_enhance(text), {"backend": "plantilla", "llm_error": str(e)[:300]}
    if backend == "llm":
        raise RuntimeError("El LLM de mejora de prompt no está instalado (Gestor de modelos → «prompt-llm»).")
    return template_enhance(text), {"backend": "plantilla"}
