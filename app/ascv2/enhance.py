"""Mejora automática del texto con *skills* específicas de cada motor (ASCV2 2.1).

Cada modelo de vídeo se entrenó con descripciones de un estilo concreto y rinde mejor
si el prompt se parece a ellas. ASCV2 combina dos capas:

1. Las **instrucciones oficiales** de cada motor (carpeta ``app/prompts``, ver su README
   con procedencia y licencias): Wan2.2 (``I2V_A14B_EN_SYS_PROMPT``) y LTX-2.3/2.5 (ltx-2-mlx).
2. Una **skill** por motor (``app/skills/<id>/SKILL.md``) con lo que distingue a cada uno:
   FastWan (3 pasos sin CFG → una acción y una cámara, 40–70 palabras), Wan 5B
   (movimiento + cámara, 50–100), Wan A14B (MoE: trayectoria global antes que detalle),
   LTX-2.3 (párrafo con sonido, cámara solo si se pide, ≤ 200), LTX-2.5 (150–220 palabras,
   plano/cámara/punto de vista explícitos) y Fotograma a fotograma (transición entre dos
   imágenes). Cada skill documenta su fundamento y fuentes.

A esas instrucciones se añaden la **duración** del clip (cuántas acciones caben y cuántas
palabras de diálogo) y si el vídeo llevará **audio externo** del Estudio (sin diálogos).

Tres vías, de mejor a peor (``auto`` elige la mejor instalada; nunca bloquea la generación):

1. ``vlm``: Qwen3-VL-4B (MLX, 4 bits) **mirando la foto**, como hacen los mejoradores
   oficiales de Wan2.2 y LTX (ambos trabajan con la imagen).
2. ``llm``: Qwen3-4B de texto (sin ver la foto).
3. ``plantilla``: reglas sin modelo, con la longitud y la política de cámara de la skill.

Decodificación voraz (temperatura 0): mismo texto + misma foto → mismo resultado.

2.2 · **Idioma del texto mejorado** (``lang``): inglés (por defecto y recomendado: las guías oficiales
de prompts de Wan2.2 y LTX y las descripciones con que se entrenaron están en inglés) o español
(para leerlo y retocarlo con comodidad; los codificadores de texto de Wan —umT5— y de LTX —Gemma—
son multilingües, así que el modelo lo entiende, aunque puede seguirlo algo peor). Los diálogos
entre comillas se mantienen siempre en el idioma en que se escribieron.
"""

from __future__ import annotations

import json
import re
import subprocess
import threading
from pathlib import Path

from ascv2 import manifest
from ascv2.paths import get_paths

CAMERA_TERMS = [  # (patrón en español, inglés, español)
    (r"\b(se )?acerca\w*|\bzoom in\b|acercamiento|travelling (hacia )?adelante", "the camera slowly dollies in towards the subject",
     "la cámara se acerca lentamente al sujeto"),
    (r"\b(se )?alej\w*|\bzoom out\b|alejamiento", "the camera slowly pulls back, revealing the surroundings",
     "la cámara se aleja despacio y descubre el entorno"),
    (r"paneo a la izquierda|gira a la izquierda|panorámica a la izquierda", "the camera pans smoothly to the left",
     "la cámara hace una panorámica suave hacia la izquierda"),
    (r"paneo a la derecha|gira a la derecha|panorámica a la derecha", "the camera pans smoothly to the right",
     "la cámara hace una panorámica suave hacia la derecha"),
    (r"(la cámara|cámara) sube|grúa arriba|hacia arriba", "the camera cranes up gently", "la cámara sube suavemente"),
    (r"(la cámara|cámara) baja|grúa abajo|hacia abajo", "the camera cranes down gently", "la cámara baja suavemente"),
    (r"órbita|orbita|gira alrededor|rodea", "the camera slowly orbits around the subject",
     "la cámara gira despacio alrededor del sujeto"),
    (r"cámara fija|plano fijo|estática", "the camera remains static", "la cámara permanece fija"),
    (r"cámara en mano|handheld", "subtle handheld camera movement", "ligero movimiento de cámara en mano"),
]

ACTION_TERMS = [
    (r"sonr[ií]\w*", "is smiling naturally", "sonríe con naturalidad"),
    (r"parpade\w*", "is blinking softly", "parpadea suavemente"),
    (r"camina\w*|anda\w*", "is walking forward", "camina hacia delante"),
    (r"gira la cabeza|mira hacia", "is turning the head", "gira la cabeza"),
    (r"saluda\w*", "is waving hello", "saluda con la mano"),
    (r"r[ií]e|r[ií]en|riendo|carcajada\w*", "is laughing", "se ríe"),
    (r"habla\w*", "is talking", "habla"),
    (r"viento|brisa", "hair and clothes are moving in the wind", "el pelo y la ropa se mueven con el viento"),
    (r"agua|olas", "water is rippling with natural motion", "el agua ondula con un movimiento natural"),
    (r"humo|niebla", "smoke is drifting slowly", "el humo se desplaza lentamente"),
]
LANGS = ("en", "es")
# Frases de la plantilla sin modelo: (inglés, español)
TPL = {
    "flf_open": ("A smooth, continuous transition from the first frame to the last frame",
                 "Una transición suave y continua del primer fotograma al último"),
    "subject": ("The subject ", "El sujeto "),
    "then": (", then ", ", después "),
    "while": (", while ", ", mientras "),
    "flf_cam": ("The camera moves only as needed to match the final framing",
                "La cámara se mueve solo lo necesario para llegar al encuadre final"),
    "flf_end": ("No cuts, no morphing; the shot ends exactly on the last frame",
                "Sin cortes ni deformaciones; el plano termina exactamente en el último fotograma"),
    "ltx_open": ("The scene comes to life with subtle natural movement",
                 "La escena cobra vida con un movimiento sutil y natural"),
    "ltx_static": ("the camera remains static, holding the framing of the first frame",
                   "la cámara permanece fija y mantiene el encuadre del primer fotograma"),
    "sound_quiet": ("only quiet ambient sound in the background", "solo un leve sonido ambiente de fondo"),
    "sound_soft": ("a soft ambient soundscape that matches the scene", "un sonido ambiente suave acorde con la escena"),
    "ltx_close": ("Natural, understated motion with consistent lighting and {sound}",
                  "Movimiento natural y contenido, con iluminación coherente y {sound}"),
    "wan_open": ("The subject moves naturally and subtly", "El sujeto se mueve de forma natural y sutil"),
    "wan_steady": ("the camera remains steady", "la cámara se mantiene estable"),
    "wan_close": ("smooth, natural, temporally consistent motion", "movimiento suave, natural y coherente en el tiempo"),
}


def _tpl(key: str, lang: str) -> str:
    return TPL[key][1 if lang == "es" else 0]

# Vías y skills
BACKENDS = ("auto", "vlm", "llm", "plantilla")
SKILL_IDS = ("fastwan", "wan5b", "wan14b", "ltx23", "ltx25", "flf")
# Ritmo de habla para el presupuesto de diálogo (≈150 palabras/min; ver skills/ltx23/SKILL.md)
WORDS_PER_SECOND_SPEECH = 2.5
MODEL_SECTIONS = ("instrucciones para el modelo", "ejemplos")


def _has(pat: str, text: str) -> bool:
    # Palabras completas: «trabaja» no es «baja», «experiencia» no es «ríe».
    return re.search(rf"\b(?:{pat})\b", text) is not None


def skills_dir() -> Path:
    p = get_paths().app / "skills"
    if not p.exists():  # pruebas: junto al paquete
        p = Path(__file__).resolve().parents[1] / "skills"
    return p


def prompts_dir() -> Path:
    p = get_paths().app / "prompts"
    if not p.exists():  # pruebas: junto al paquete
        p = Path(__file__).resolve().parents[1] / "prompts"
    return p


def _parse_skill(text: str) -> dict:
    """``SKILL.md`` = cabecera ``clave: valor`` entre ``---`` + secciones ``## Título``."""
    meta: dict = {}
    body = text
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, flags=re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line and not line.lstrip().startswith("#"):
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        body = m.group(2)
    sections: dict[str, str] = {}
    title = ""
    cur = None
    for line in body.splitlines():
        if line.startswith("# ") and not title:
            title = line[2:].strip()
            continue
        if line.startswith("## "):
            cur = line[3:].strip().lower()
            sections[cur] = ""
            continue
        if cur is not None:
            sections[cur] += line + "\n"
    for k in ("palabras_min", "palabras_max", "max_tokens"):
        meta[k] = int(meta.get(k) or 0)
    for k in ("motores", "modelos"):
        meta[k] = [x.strip() for x in (meta.get(k) or "").split(",") if x.strip()]
    meta["audio"] = (meta.get("audio") or "no").lower() in ("si", "sí", "yes", "true")
    return {**meta, "titulo": title, "secciones": {k: v.strip() for k, v in sections.items()}}


def load_skill(skill_id: str) -> dict:
    if skill_id not in SKILL_IDS:
        raise KeyError(skill_id)
    f = skills_dir() / skill_id / "SKILL.md"
    sk = _parse_skill(f.read_text(encoding="utf-8"))
    sk["id"] = skill_id
    sk["fichero"] = f"skills/{skill_id}/SKILL.md"
    return sk


def list_skills() -> list[dict]:
    out = []
    for sid in SKILL_IDS:
        try:
            sk = load_skill(sid)
        except (OSError, KeyError):
            continue
        out.append({k: sk.get(k) for k in ("id", "nombre", "resumen", "motores", "modelos", "flujo", "palabras_min",
                                            "palabras_max", "camara", "audio", "fichero")})
    return out


def skill_for(engine: str | None, model_id: str | None = None, workflow: str = "i2v") -> str:
    """Qué skill usa cada motor (y modelo, en LTX)."""
    if workflow == "flf":
        return "flf"
    if engine == "ltx":
        if model_id is None:
            model_id = manifest.engine_model("ltx")
        return "ltx25" if (model_id or "").startswith("ltx25") else "ltx23"
    if engine in ("fastwan", "wan14b"):
        return engine
    return "wan5b"  # wan5b, demo y cualquier motor futuro con estilo Wan


def style_for(engine: str | None, model_id: str | None = None, workflow: str = "i2v", text: str = "") -> str:
    """Compatibilidad 2.0: ahora devuelve el id de la skill."""
    return skill_for(engine, model_id, workflow)


def base_file(skill: dict, has_text: bool) -> str:
    return (skill.get("base_sin_texto") if not has_text and skill.get("base_sin_texto") else skill["base"])


def system_prompt(skill_id: str, has_text: bool = True, duration_s: float | None = None,
                  external_audio: bool = False, lang: str = "en") -> str:
    """Instrucciones oficiales del motor + skill de ASCV2 + datos de esta generación."""
    sk = load_skill(skill_id)
    base = (prompts_dir() / base_file(sk, has_text)).read_text(encoding="utf-8").strip()
    sec = sk["secciones"]
    parts = [base, f"#### ASCV2 engine skill: {sk.get('nombre') or skill_id}",
             sec.get("instrucciones para el modelo", "")]
    extra = [f"- Length: {sk['palabras_min']} to {sk['palabras_max']} words."]
    if duration_s:
        d = float(duration_s)
        beats = 1 if d <= 4 else 2 if d <= 7 else 3 if d <= 12 else 4
        extra.append(f"- Clip duration: about {d:.0f} seconds. Describe at most {beats} distinct action beat(s); "
                     "do not pack in more events than can physically happen in that time.")
        if sk["audio"] and not external_audio:
            extra.append(f"- Dialogue budget: at most {max(3, int(d * WORDS_PER_SECOND_SPEECH))} spoken words in total.")
    if sk["audio"] and external_audio == "dialogue":
        extra.append("- The characters' dialogue and actions are added separately, each in its own moment of the clip: "
                     "do NOT write any dialogue or character actions; describe the setting, light, camera and a "
                     "natural ambient sound that leaves room for the voices.")
    elif sk["audio"] and external_audio:
        extra.append("- The final video will carry its own voice-over or music track: do NOT write any dialogue, "
                     "singing or music; keep only quiet ambient sounds and soft effects.")
    if not sk["audio"]:
        extra.append("- The model is silent: never mention sounds, music or speech.")
    if lang == "es":
        extra.append("- Output language: write the final prompt entirely in Spanish (Spain), with the same structure, "
                     "level of detail and camera terminology you would use in English. Keep any quoted dialogue in "
                     "the language it was written in.")
    else:
        extra.append("- Output language: write the final prompt in English, even if the user wrote in another "
                     "language. Keep any quoted dialogue in the language it was written in.")
    parts.append("\n".join(extra))
    if sec.get("ejemplos"):
        parts.append("#### Style examples (match the form, never copy the content)\n" + sec["ejemplos"])
    return "\n\n".join(p for p in parts if p.strip())


def skill_label(skill_id: str) -> str:
    try:
        sk = load_skill(skill_id)
        return f"{sk.get('nombre')}: {sk.get('resumen')}"
    except (OSError, KeyError):
        return skill_id


def _limits(skill_id: str) -> tuple[int, str, int]:
    try:
        sk = load_skill(skill_id)
        return sk["palabras_max"] or 100, sk.get("camara") or "enfatizar", sk["max_tokens"] or 300
    except (OSError, KeyError):
        return 100, "enfatizar", 300


LEGACY_STYLES = {"wan": "wan5b", "wan_vacio": "wan5b"}  # ids de 2.0


def template_enhance(text: str, style: str = "wan5b", external_audio: bool = False, lang: str = "en") -> str:
    """Sin modelo: reorganiza la idea con la estructura de la skill del motor.

    Conserva el texto del usuario (los codificadores de texto de Wan —umT5— y de LTX
    —Gemma— son multilingües) y añade en inglés la terminología de cámara y movimiento
    que reconoce. Respeta el límite de palabras y la política de cámara de la skill.
    """
    style = LEGACY_STYLES.get(style, style)
    max_words, camera, _ = _limits(style)
    t = text.strip().rstrip(".")
    low = t.lower()
    li = 2 if lang == "es" else 1
    cams = list(dict.fromkeys(row[li] for row in CAMERA_TERMS if _has(row[0], low)))
    acts = list(dict.fromkeys(row[li] for row in ACTION_TERMS if _has(row[0], low)))
    if style == "flf":
        parts = [_tpl("flf_open", lang) + (f": {t}" if t else "")]
        if acts:
            parts.append(_tpl("subject", lang) + ", ".join(acts))
        parts.append(", ".join(cams) if cams else _tpl("flf_cam", lang))
        parts.append(_tpl("flf_end", lang))
        return ". ".join(p[0].upper() + p[1:] for p in parts) + "."
    if style.startswith("ltx"):
        # LTX: un párrafo cronológico en presente continuo; 2.3 no inventa cámara, 2.5 la dice siempre
        parts = [t] if t else [_tpl("ltx_open", lang)]
        if acts:
            parts.append(_tpl("subject", lang) + _tpl("then", lang).join(acts))
        if cams:
            parts.append(_tpl("while", lang).join(cams))
        elif camera == "siempre":
            parts.append(_tpl("ltx_static", lang))
        sound = _tpl("sound_quiet" if external_audio is True else "sound_soft", lang)
        parts.append(_tpl("ltx_close", lang).format(sound=sound))
        return " ".join((". ".join(p[0].upper() + p[1:] for p in parts) + ".").split()[:max_words])
    # Wan (5B, A14B) y FastWan: solo lo dinámico (acción + cámara)
    if camera == "una":  # FastWan: una sola acción y un solo movimiento de cámara
        acts, cams = acts[:1], cams[:1]
    parts = [t] if t else [_tpl("wan_open", lang)]
    if acts:
        parts.append(_tpl("subject", lang) + ", ".join(acts))
    parts.append(", ".join(cams) if cams else _tpl("wan_steady", lang))
    parts.append(_tpl("wan_close", lang))
    out = ". ".join(p[0].upper() + p[1:] for p in parts) + "."
    return " ".join(out.split()[:max_words])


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


def vlm_enhance(text: str, style: str, images: list[str], timeout: int = 600, *, duration_s: float | None = None,
                external_audio: bool = False, lang: str = "en") -> str:
    paths = get_paths()
    system = system_prompt(style, bool(text.strip()), duration_s, external_audio, lang)
    cmd = [str(paths.env_python("enhance")), str(paths.engine_scripts / "enhance_vlm.py"),
           "--model", str(manifest.model_path("prompt-vlm")), "--system", system,
           "--max-tokens", str(_limits(style)[2])]
    for im in images:
        cmd += ["--image", str(im)]
    return _run(cmd, text, timeout)


def llm_enhance(text: str, style: str = "wan5b", timeout: int = 300, *, duration_s: float | None = None,
                external_audio: bool = False, lang: str = "en") -> str:
    paths = get_paths()
    system = system_prompt(style, bool(text.strip()), duration_s, external_audio, lang) + (
        "\n\nNote: you cannot see the image(s). Rely only on the user's text and do not invent "
        "visual details (colors, clothing, places) that the user did not mention.")
    cmd = [str(paths.env_python("enhance")), str(paths.engine_scripts / "enhance_prompt.py"),
           "--model", str(manifest.model_path("prompt-llm")), "--system", system,
           "--max-tokens", str(_limits(style)[2])]
    return _run(cmd, text or "(no text: describe natural, subtle motion)", timeout)


def _model_info(mid: str) -> dict:
    return {"model": manifest.model(mid)["repo"], "commit": (manifest.installed_entry(mid) or {}).get("commit")}


def enhance(text: str, backend: str = "auto", engine: str | None = None, model_id: str | None = None,
            workflow: str = "i2v", images: list[str] | None = None, duration_s: float | None = None,
            external_audio: bool = False, lang: str = "en") -> tuple[str, dict]:
    """Devuelve (prompt_mejorado, info). ``images``: [inicio] o [inicio, final].

    ``duration_s`` ajusta cuántas acciones caben; ``external_audio="dialogue"`` (2.2: el diálogo de los
    personajes lo añade el planificador, sin pedir silencio); ``external_audio`` (narración o música del
    Estudio) evita que las skills con sonido escriban diálogos.
    """
    if backend not in BACKENDS:
        backend = "auto"
    if lang not in LANGS:
        lang = "en"
    images = [str(i) for i in (images or []) if i]
    style = skill_for(engine, model_id, workflow)
    sk = load_skill(style)
    base = {"style": style, "skill": style, "skill_name": sk.get("nombre"), "style_label": skill_label(style),
            "skill_file": sk["fichero"], "engine": engine, "workflow": workflow,
            "system_prompt_file": f"prompts/{base_file(sk, bool(text.strip()))}", "temperature": 0.0,
            "duration_s": duration_s, "external_audio": external_audio if external_audio == "dialogue" else bool(external_audio), "lang": lang}
    kw = {"duration_s": duration_s, "external_audio": external_audio, "lang": lang}
    errors: dict[str, str] = {}

    if backend in ("auto", "vlm") and vlm_available() and images:
        try:
            return vlm_enhance(text, style, images, **kw), {**base, "backend": "vlm", "sees_image": True,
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
            return llm_enhance(text, style, **kw), {**base, "backend": "llm", "sees_image": False,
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
    return template_enhance(text, style, external_audio, lang), info


def status() -> dict:
    """Qué vía usará «auto» y qué skills hay (para la interfaz)."""
    best = "vlm" if vlm_available() else "llm" if llm_available() else "plantilla"
    return {"best": best, "vlm_installed": manifest.is_installed("prompt-vlm"),
            "llm_installed": manifest.is_installed("prompt-llm"),
            "styles": {s["id"]: f"{s['nombre']}: {s['resumen']}" for s in list_skills()},
            "skills": list_skills()}
