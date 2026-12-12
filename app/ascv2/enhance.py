"""Mejora automática del texto, adaptada al motor elegido (ASCV2 2.0).

Cada modelo de vídeo se entrenó con descripciones de un estilo concreto y rinde mejor
si el prompt se parece a ellas, así que ASCV2 usa las instrucciones oficiales de cada
uno (carpeta ``app/prompts``, ver su README con procedencia y licencias):

* **Wan 2.2** (FastWan, 5B, A14B): ``I2V_A14B_EN_SYS_PROMPT`` de Wan-Video/Wan2.2 —
  inglés, ≤ 100 palabras, solo lo dinámico (acción del sujeto y movimientos de cámara),
  sin describir lo que ya se ve en la foto.
* **LTX-2.3 / LTX-2.5**: instrucciones del mejorador de LTX (ltx-2-mlx) — un párrafo
  cronológico en presente continuo, con capa de **sonido** integrada, sin inventar
  movimientos de cámara; LTX-2.5 (Gemma 4) espera descripciones largas (150–220 palabras).
* **Fotograma a fotograma** (Fase 2): instrucciones propias de ASCV2 con las mismas reglas,
  que narran la transición del fotograma 1 al 2.

Tres vías, de mejor a peor (``auto`` elige la mejor instalada; nunca bloquea la generación):

1. ``vlm``: Qwen3-VL-4B (MLX, 4 bits) **mirando la foto**, como hacen los mejoradores
   oficiales de Wan2.2 y LTX (ambos trabajan con la imagen).
2. ``llm``: Qwen3-4B de texto (sin ver la foto).
3. ``plantilla``: reglas sin modelo, con la estructura preferida por cada motor.

Decodificación voraz (temperatura 0): mismo texto + misma foto → mismo resultado.
"""

from __future__ import annotations

import json
import re
import subprocess
import threading
from pathlib import Path

from ascv2 import manifest
from ascv2.paths import get_paths

CAMERA_TERMS = [
    (r"\b(se )?acerca\w*|\bzoom in\b|acercamiento|travelling (hacia )?adelante", "the camera slowly dollies in towards the subject"),
    (r"\b(se )?alej\w*|\bzoom out\b|alejamiento", "the camera slowly pulls back, revealing the surroundings"),
    (r"paneo a la izquierda|gira a la izquierda|panorámica a la izquierda", "the camera pans smoothly to the left"),
    (r"paneo a la derecha|gira a la derecha|panorámica a la derecha", "the camera pans smoothly to the right"),
    (r"(la cámara|cámara) sube|grúa arriba|hacia arriba", "the camera cranes up gently"),
    (r"(la cámara|cámara) baja|grúa abajo|hacia abajo", "the camera cranes down gently"),
    (r"órbita|orbita|gira alrededor|rodea", "the camera slowly orbits around the subject"),
    (r"cámara fija|plano fijo|estática", "the camera remains static"),
    (r"cámara en mano|handheld", "subtle handheld camera movement"),
]

ACTION_TERMS = [
    (r"sonr[ií]\w*", "is smiling naturally"),
    (r"parpade\w*", "is blinking softly"),
    (r"camina\w*|anda\w*", "is walking forward"),
    (r"gira la cabeza|mira hacia", "is turning the head"),
    (r"saluda\w*", "is waving hello"),
    (r"r[ií]e|r[ií]en|riendo|carcajada\w*", "is laughing"),
    (r"habla\w*", "is talking"),
    (r"viento|brisa", "hair and clothes are moving in the wind"),
    (r"agua|olas", "water is rippling with natural motion"),
    (r"humo|niebla", "smoke is drifting slowly"),
]

# Vías y estilos
BACKENDS = ("auto", "vlm", "llm", "plantilla")
STYLE_FILES = {
    "wan": "wan_i2v.txt",
    "wan_vacio": "wan_i2v_vacio.txt",
    "ltx23": "ltx23_i2v.txt",
    "ltx25": "ltx25_i2v.txt",
    "flf": "flf.txt",
}
MAX_TOKENS = {"wan": 200, "wan_vacio": 200, "ltx23": 320, "ltx25": 420, "flf": 320}
STYLE_LABELS = {
    "wan": "Wan 2.2 (oficial): inglés, ≤ 100 palabras, solo movimiento y cámara",
    "wan_vacio": "Wan 2.2 (oficial, sin texto): imagina el movimiento a partir de la foto",
    "ltx23": "LTX-2.3 (oficial): párrafo cronológico con sonido, sin inventar cámara",
    "ltx25": "LTX-2.5 (oficial): descripción audiovisual larga y detallada",
    "flf": "Fotograma a fotograma: transición del fotograma 1 al 2",
}


def _has(pat: str, text: str) -> bool:
    # Palabras completas: «trabaja» no es «baja», «experiencia» no es «ríe».
    return re.search(rf"\b(?:{pat})\b", text) is not None


def style_for(engine: str | None, model_id: str | None = None, workflow: str = "i2v", text: str = "") -> str:
    if workflow == "flf":
        return "flf"
    if engine == "ltx":
        if model_id is None:
            model_id = manifest.engine_model("ltx")
        return "ltx25" if (model_id or "").startswith("ltx25") else "ltx23"
    return "wan" if text.strip() else "wan_vacio"


def prompts_dir() -> Path:
    p = get_paths().app / "prompts"
    if not p.exists():  # pruebas: junto al paquete
        p = Path(__file__).resolve().parents[1] / "prompts"
    return p


def system_prompt(style: str) -> str:
    return (prompts_dir() / STYLE_FILES[style]).read_text(encoding="utf-8").strip()


def template_enhance(text: str, style: str = "wan") -> str:
    """Sin modelo: reorganiza la idea con la estructura preferida por cada motor.

    Conserva el texto del usuario (los codificadores de texto de Wan —umT5— y de LTX
    —Gemma— son multilingües) y añade en inglés la terminología de cámara y movimiento
    que reconoce.
    """
    t = text.strip().rstrip(".")
    low = t.lower()
    cams = list(dict.fromkeys(en for pat, en in CAMERA_TERMS if _has(pat, low)))
    acts = list(dict.fromkeys(en for pat, en in ACTION_TERMS if _has(pat, low)))
    if style == "flf":
        parts = ["A smooth, continuous transition from the first frame to the last frame" + (f": {t}" if t else "")]
        if acts:
            parts.append("The subject " + ", ".join(acts))
        parts.append(", ".join(cams) if cams else "The camera moves only as needed to match the final framing")
        parts.append("No cuts, no morphing; the shot ends exactly on the last frame")
        return ". ".join(p[0].upper() + p[1:] for p in parts) + "."
    if style.startswith("ltx"):
        # LTX: un párrafo cronológico en presente continuo; no inventar cámara
        parts = [t] if t else ["The scene comes to life with subtle natural movement"]
        if acts:
            parts.append("The subject " + ", then ".join(acts))
        if cams:
            parts.append(", while ".join(cams))
        parts.append("Natural, understated motion with consistent lighting and a soft ambient soundscape that matches the scene")
        return ". ".join(p[0].upper() + p[1:] for p in parts) + "."
    # Wan: solo lo dinámico (acción + cámara), ≤ 100 palabras
    parts = [t] if t else ["The subject moves naturally and subtly"]
    if acts:
        parts.append("The subject " + ", ".join(acts))
    parts.append(", ".join(cams) if cams else "the camera remains steady")
    parts.append("smooth, natural, temporally consistent motion")
    out = ". ".join(p[0].upper() + p[1:] for p in parts) + "."
    return " ".join(out.split()[:100])


def vlm_available() -> bool:
    # El entorno «enhance» se crea o actualiza solo en el primer uso (_ensure_env)
    return manifest.is_installed("prompt-vlm")


def llm_available() -> bool:
    return manifest.is_installed("prompt-llm")


def _clean(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).replace("```", " ")
    text = re.sub(r"^(?:\*\*)?(?:prompt|rewritten prompt|output|caption)\s*:\s*(?:\*\*)?", "", text.strip(), flags=re.I)
    return " ".join(x.strip() for x in text.splitlines() if x.strip()).strip().strip('"').strip()


_ENV_LOCK = threading.Lock()


def _ensure_env() -> None:
    """2.0 añadió mlx-vlm al entorno «enhance»: tras actualizar se reinstala solo desde su uv.lock.
    El cerrojo evita dos «uv sync» a la vez sobre el mismo entorno (petición web + cola de la GPU)."""
    from ascv2 import envs

    with _ENV_LOCK:
        if not envs.is_ready("enhance"):
            envs.sync("enhance", log=lambda _m: None)


def warm_up_env() -> None:
    """Tras una actualización, pone al día el entorno de mejora en segundo plano al arrancar, para que
    el primer «✨ Mejorar» no espere a la reinstalación. Solo si hay algún modelo de mejora instalado."""
    if not (vlm_available() or llm_available()):
        return

    def _go():
        try:
            _ensure_env()
        except Exception:  # noqa: BLE001 - se reintentará en el primer uso
            pass

    threading.Thread(target=_go, name="ascv2-enhance-env", daemon=True).start()


def _run(cmd: list[str], text: str, timeout: int) -> str:
    _ensure_env()
    paths = get_paths()
    r = subprocess.run(cmd, input=json.dumps({"prompt": text}), capture_output=True, text=True, timeout=timeout,
                       env=paths.environ())
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[-500:] or "Falló el modelo local")
    lines = [x for x in r.stdout.strip().splitlines() if x.startswith("{")]
    out = _clean(json.loads(lines[-1]).get("text", "")) if lines else ""
    if not out:
        raise RuntimeError("El modelo devolvió un texto vacío")
    return out


def vlm_enhance(text: str, style: str, images: list[str], timeout: int = 600) -> str:
    paths = get_paths()
    cmd = [str(paths.env_python("enhance")), str(paths.engine_scripts / "enhance_vlm.py"),
           "--model", str(manifest.model_path("prompt-vlm")),
           "--system-file", str(prompts_dir() / STYLE_FILES[style]), "--max-tokens", str(MAX_TOKENS[style])]
    for im in images:
        cmd += ["--image", str(im)]
    return _run(cmd, text, timeout)


def llm_enhance(text: str, style: str = "wan", timeout: int = 300) -> str:
    paths = get_paths()
    system = system_prompt(style) + (
        "\n\nNote: you cannot see the image(s). Rely only on the user's text and do not invent "
        "visual details (colors, clothing, places) that the user did not mention.")
    cmd = [str(paths.env_python("enhance")), str(paths.engine_scripts / "enhance_prompt.py"),
           "--model", str(manifest.model_path("prompt-llm")), "--system", system,
           "--max-tokens", str(MAX_TOKENS[style])]
    return _run(cmd, text or "(no text: describe natural, subtle motion)", timeout)


def _model_info(mid: str) -> dict:
    return {"model": manifest.model(mid)["repo"], "commit": (manifest.installed_entry(mid) or {}).get("commit")}


def enhance(text: str, backend: str = "auto", engine: str | None = None, model_id: str | None = None,
            workflow: str = "i2v", images: list[str] | None = None) -> tuple[str, dict]:
    """Devuelve (prompt_mejorado, info). ``images``: [inicio] o [inicio, final]."""
    if backend not in BACKENDS:
        backend = "auto"
    images = [str(i) for i in (images or []) if i]
    style = style_for(engine, model_id, workflow, text)
    base = {"style": style, "style_label": STYLE_LABELS[style], "engine": engine, "workflow": workflow,
            "system_prompt_file": f"prompts/{STYLE_FILES[style]}", "temperature": 0.0}
    errors: dict[str, str] = {}

    if backend in ("auto", "vlm") and vlm_available() and images:
        try:
            return vlm_enhance(text, style, images), {**base, "backend": "vlm", "sees_image": True,
                                                       **_model_info("prompt-vlm")}
        except Exception as e:  # noqa: BLE001 - opcional: se pasa a la siguiente vía
            if backend == "vlm":
                raise
            errors["vlm"] = str(e)[:300]
    elif backend == "vlm":
        raise RuntimeError("El modelo de visión para mejorar el texto no está instalado "
                           "(Gestor de modelos → «Qwen3-VL-4B», 3,1 GB).")
    if backend in ("auto", "llm") and llm_available():
        try:
            return llm_enhance(text, style), {**base, "backend": "llm", "sees_image": False,
                                              **_model_info("prompt-llm"), **({"errors": errors} if errors else {})}
        except Exception as e:  # noqa: BLE001
            if backend == "llm":
                raise
            errors["llm"] = str(e)[:300]
    elif backend == "llm":
        raise RuntimeError("El LLM de mejora de prompt no está instalado (Gestor de modelos → «prompt-llm»).")
    info = {**base, "backend": "plantilla", "sees_image": False}
    if errors:
        info["errors"] = errors
    return template_enhance(text, style), info


def status() -> dict:
    """Qué vía usará «auto» (para la interfaz)."""
    best = "vlm" if vlm_available() else "llm" if llm_available() else "plantilla"
    return {"best": best, "vlm_installed": manifest.is_installed("prompt-vlm"),
            "llm_installed": manifest.is_installed("prompt-llm"), "styles": STYLE_LABELS}
