"""Planificador de escenas con personajes (ASCV2 2.2) para «Fotograma a fotograma».

Convierte lo que pide el usuario (qué personajes, cuándo aparecen, qué hacen, qué dicen y en qué
orden) en un **plan por tramos** (*beats*) que el motor LTX entiende:

* En el modo normal (``generate``) cada tramo es un ``--segment`` de **Prompt Relay**: un texto
  local limitado a una franja de la línea de tiempo (vídeo y audio). Así «Ana habla» ocurre en su
  franja y «Luis responde» en la siguiente, en vez de mezclarse. Fuente: ltx-2-mlx
  ``docs/PIPELINES.md`` (``--segment TEXT [LEN]``, LEN en fotogramas latentes; solo en ``generate``).
* En los modos ``ic-lora`` (identidad con «Ingredients») y ``a2v`` (sincronía labial con audio
  propio) no hay Prompt Relay: los tramos se encadenan en un solo texto («Primero… Después…
  Por último…»), que es como piden los prompts de LTX (párrafo cronológico).

**Decisiones por nombre.** El modelo de vídeo no sabe quién es «Ana»: los nombres se sustituyen por
su descripción visual («la mujer de pelo rizado pelirrojo y abrigo verde»). Lo que sí decide el
nombre es *cómo* interactúan: cada personaje guarda sus relaciones con otros **por nombre**
(amigos, pareja, profesional–cliente, rivales…), y cada relación tiene un estilo de interacción
(saludo, distancia, gestos, quién lleva la conversación). Si el texto libre de la interacción
menciona nombres, también se sustituyen.

**Tiempos.** El habla se calcula a ≈2,5 palabras/s (≈150 palabras/min, ritmo de conversación;
mismo valor que las skills de LTX) + 0,4 s de pausa entre turnos. Si el diálogo no cabe, se avisa y
se propone una duración. El reparto en fotogramas latentes respeta la regla de LTX: N fotogramas
= 8k + 1 → (N − 1)/8 + 1 latentes.
"""

from __future__ import annotations

import math
import re
import unicodedata

from ascv2 import characters as chars

WORDS_PER_SECOND = 2.5
TURN_PAUSE_S = 0.4
MIN_BEAT_S = 1.0
ENTRADAS = {
    "inicio": "Está en el fotograma inicial",
    "final": "Está en el fotograma final (aparece durante el vídeo)",
    "ambos": "Está en los dos fotogramas",
    "entra": "Entra en escena durante el vídeo",
    "sale": "Está al principio y sale de escena",
}
VOICE_MODES = {
    "ninguna": "Sin diálogo (solo gestos)",
    "ltx": "Voz generada por LTX a partir del texto (mejor en inglés)",
    "guardada": "Voces guardadas (pestaña Voces) + sincronía labial",
}
IDENTITY_MODES = {
    "auto": "Automático",
    "ingredients": "Hoja de referencia (IC-LoRA Ingredients, LTX-2.5)",
    "anclas": "Fotogramas + descripción (cualquier LTX)",
}

# Estilo de interacción por relación: (inglés, español). «{a}» lleva la conversación.
STYLES = {
    "amigos": ("{a} and {b} greet each other warmly like old friends, relaxed and smiling, with open, natural gestures",
               "{a} y {b} se saludan con cariño como viejos amigos, relajados y sonrientes, con gestos abiertos y naturales"),
    "pareja": ("{a} and {b} stand close to each other, affectionate and tender, sharing soft glances and a gentle touch",
               "{a} y {b} están muy cerca, cariñosos y tiernos, con miradas cómplices y un leve contacto"),
    "familia": ("{a} and {b} interact with warm, familiar ease, comfortable and close",
                "{a} y {b} se tratan con la confianza cálida de una familia, cómodos y cercanos"),
    "companeros": ("{a} and {b} talk like friendly colleagues, attentive and professional, nodding as they listen",
                   "{a} y {b} conversan como compañeros de trabajo, atentos y profesionales, asintiendo al escuchar"),
    "profesional_cliente": ("{a} attends to {b} with a calm, reassuring and professional manner while {b} listens "
                            "attentively and nods",
                            "{a} atiende a {b} con trato tranquilo, profesional y tranquilizador, mientras {b} escucha "
                            "con atención y asiente"),
    "jefe_empleado": ("{a} leads the conversation with confident, composed body language while {b} listens respectfully",
                      "{a} lleva la conversación con lenguaje corporal seguro y sereno mientras {b} escucha con respeto"),
    "profesor_alumno": ("{a} explains patiently with clear hand gestures while {b} listens with curiosity",
                        "{a} explica con paciencia y gestos claros mientras {b} escucha con curiosidad"),
    "rivales": ("{a} and {b} face each other with tense, guarded body language, measured gestures and steady eye contact",
                "{a} y {b} se encaran con lenguaje corporal tenso y a la defensiva, gestos medidos y mirada fija"),
    "desconocidos": ("{a} and {b} exchange a polite, slightly reserved greeting, keeping a respectful distance",
                     "{a} y {b} se saludan con educación y algo de reserva, guardando una distancia respetuosa"),
}
DEFAULT_REL = "desconocidos"
# Relaciones asimétricas: la clave es la de quien lleva la conversación; REVERSE, la del otro lado
LEADS = {"profesional_cliente", "jefe_empleado", "profesor_alumno"}
PAIR_LABELS = {"profesional_cliente": "Profesional y cliente", "jefe_empleado": "Jefe/a y empleado/a",
               "profesor_alumno": "Profesor/a y alumno/a"}
REVERSE = {"cliente_profesional": "profesional_cliente", "empleado_jefe": "jefe_empleado",
           "alumno_profesor": "profesor_alumno"}
LEAD_ROLES = ("presentador", "profesional", "protagonista", "anfitri", "jefe", "profesor", "narrador")

T = {  # frases del planificador (inglés, español)
    "consistent": ("Each character keeps exactly the same face, hairstyle, body and clothing throughout the whole shot.",
                   "Cada personaje mantiene exactamente la misma cara, peinado, complexión y ropa durante todo el plano."),
    "cast": ("Characters: ", "Personajes: "),
    "visible": ("{who} {be} in the scene from the first frame", "{who} {be} en escena desde el primer fotograma"),
    "enters": ("{who} walks into the frame from the side", "{who} entra en el plano por un lateral"),
    "leaves": ("{who} turns and walks out of the frame", "{who} se gira y sale del plano"),
    "says": ('{a} looks at {b} and says: "{text}"', '{a} mira a {b} y dice: «{text}»'),
    "says_cam": ('{a} looks at the camera and says: "{text}"', '{a} mira a cámara y dice: «{text}»'),
    "talks": ("{a} talks to {b}, lips moving naturally in sync with the speech", "{a} habla a {b}, moviendo los labios con naturalidad al ritmo de la voz"),
    "talks_cam": ("{a} talks to the camera, lips moving naturally in sync with the speech", "{a} habla a cámara, moviendo los labios con naturalidad al ritmo de la voz"),
    "react": ("while {b} listens and reacts with subtle nods and expressions", "mientras {b} escucha y reacciona con leves gestos y asentimientos"),
    "silent_mouth": ("{a} speaks silently with natural mouth movement", "{a} habla en silencio con un movimiento natural de la boca"),
    "end": ("The shot settles smoothly into the composition of the final frame, with no cuts",
            "El plano llega con suavidad a la composición del fotograma final, sin cortes"),
    "continues": ("The action keeps going smoothly, with no cuts", "La acción sigue con suavidad, sin cortes"),
    "first": ("First, ", "Primero, "), "then": ("Then, ", "Después, "), "finally": ("Finally, ", "Por último, "),
    "person": ("a person", "una persona"),
    "and": (" and ", " y "),
    "is": ("is", "está"), "are": ("are", "están"),
}


_FEM = {"mujer", "chica", "niña", "señora", "joven", "anciana", "doctora", "enfermera", "presentadora", "esteticista",
        "profesora", "clienta", "modelo", "actriz"}
_MASC = {"hombre", "chico", "niño", "señor", "anciano", "doctor", "enfermero", "presentador", "esteticista",
         "profesor", "cliente", "actor", "perro", "gato"}


def _t(key: str, lang: str) -> str:
    return T[key][0 if lang == "en" else 1]


def descriptor(meta: dict, lang: str) -> str:
    """Cómo se nombra al personaje en el prompt: su aspecto, nunca su nombre."""
    d = (meta.get("aspecto_en") if lang == "en" else "") or meta.get("aspecto") or ""
    d = " ".join(d.split()).rstrip(".")
    if not d:
        return _t("person", lang)
    low = d[0].lower() + d[1:]
    if lang == "en" and not re.match(r"^(a|an|the)\b", low):
        low = "the " + low
    if lang == "es" and not re.match(r"^(el|la|los|las|un|una)\b", low):
        first = low.split()[0] if low.split() else ""
        if first in _FEM:
            low = "la " + low
        elif first in _MASC:
            low = "el " + low
        else:
            low = "la persona —" + low + "—"
    return low


_CUT = re.compile(r"\s+(?:with|in|wearing|who|de|con|que|vestid[oa])\b|[,;(—]", re.I)


def short_names(full: dict[str, str]) -> dict[str, str]:
    """Forma corta para los tramos («the woman», «la mujer»), solo si no se confunde con otro personaje.

    El texto global ya lleva la descripción completa de todos (``Characters: …``) y se aplica a todo
    el vídeo; repetirla en cada tramo alarga el prompt sin aportar identidad.
    """
    short = {}
    for k, d in full.items():
        m = _CUT.search(d)
        cand = d[:m.start()].strip() if m else d
        short[k] = cand if 1 <= len(cand.split()) <= 4 else d
    counts: dict[str, int] = {}
    for v in short.values():
        counts[v.lower()] = counts.get(v.lower(), 0) + 1
    return {k: (v if counts[v.lower()] == 1 else full[k]) for k, v in short.items()}


def relation(a: dict, b: dict) -> tuple[str, dict, dict]:
    """Relación entre dos personajes por **nombre**; devuelve (tipo, quien_lleva, el_otro)."""
    def rel_of(x, y):
        for k, v in (x.get("relaciones") or {}).items():
            if chars._norm_name(k) == chars._norm_name(y["name"]):
                return v
        return None

    r = rel_of(a, b)  # cada relación está guardada desde el punto de vista de quien la escribió
    if r:
        return (REVERSE[r], b, a) if r in REVERSE else (r, a, b)
    r = rel_of(b, a)
    if r:
        if r in REVERSE:
            return REVERSE[r], a, b
        return (r, b, a) if r in LEADS else (r, a, b)
    return DEFAULT_REL, a, b


def leader(cast: list[dict]) -> dict:
    for role in LEAD_ROLES:
        for c in cast:
            if role in (c.get("rol") or "").lower():
                return c
    return cast[0]


def _fold(text: str) -> str:
    """Minúsculas sin tildes, carácter a carácter (misma longitud: las posiciones sirven en el original)."""
    out = []
    for ch in text:
        f = "".join(c for c in unicodedata.normalize("NFD", ch) if not unicodedata.combining(c)).lower()
        out.append(f if len(f) == 1 else ch.lower() if len(ch.lower()) == 1 else ch)
    return "".join(out)


def replace_names(text: str, cast: list[dict], lang: str, names: dict[str, str] | None = None) -> str:
    """Sustituye los nombres (palabra completa, sin distinguir mayúsculas ni tildes) por su aspecto.

    Una sola pasada con una alternativa de todos los nombres (los más largos primero): lo ya
    sustituido no se vuelve a tocar aunque la descripción contenga otro nombre («camisa rosa» y «Rosa»).
    """
    if not text or not cast:
        return text or ""
    reps: dict[str, str] = {}
    for c in cast:
        key = _fold(c["name"].strip())
        if key and key not in reps:
            reps[key] = (names or {}).get(c["id"]) or descriptor(c, lang)
    if not reps:
        return text
    pat = re.compile(r"(?<!\w)(" + "|".join(re.escape(k) for k in sorted(reps, key=len, reverse=True)) + r")(?!\w)")
    folded = _fold(text)
    out, last = [], 0
    for m in pat.finditer(folded):
        out += [text[last:m.start()], reps[m.group(1)]]
        last = m.end()
    out.append(text[last:])
    return "".join(out)


def speech_seconds(text: str) -> float:
    words = len(re.findall(r"\w+", text or ""))
    return round(words / WORDS_PER_SECOND + TURN_PAUSE_S, 2) if words else 0.0


def _join(names: list[str], lang: str) -> str:
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + _t("and", lang) + names[-1]


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:] if s else s


def latent_lengths(weights: list[float], frames: int) -> list[int]:
    """Reparte (frames−1)/8+1 fotogramas latentes en proporción a ``weights`` (cada tramo ≥ 1)."""
    n_lat = (int(frames) - 1) // 8 + 1
    k = len(weights)
    if k == 0:
        return []
    if k > n_lat:
        raise ValueError(f"Demasiados tramos ({k}) para {n_lat} fotogramas latentes: alarga el vídeo o "
                         "reduce las frases")
    tot = sum(weights) or 1.0
    raw = [max(1.0, w / tot * n_lat) for w in weights]
    lens = [max(1, int(math.floor(x))) for x in raw]
    # ajustar al total exacto: sumar/restar donde el redondeo más se alejó
    while sum(lens) < n_lat:
        i = max(range(k), key=lambda j: raw[j] - lens[j])
        lens[i] += 1
    while sum(lens) > n_lat:
        i = max((j for j in range(k) if lens[j] > 1), key=lambda j: lens[j] - raw[j])
        lens[i] -= 1
    return lens


def plan(cast_metas: list[dict], cast_opts: list[dict], dialogo: list[dict], interaccion: str,
         prompt: str, duration_s: float, frames: int, fps: int, lang: str = "en",
         voz: str = "ninguna", relay: bool = True, final: bool = True) -> dict:
    """Plan de la escena.

    ``cast_opts``: [{id, entrada, accion}] en el mismo orden que ``cast_metas``.
    ``dialogo``: [{id, texto}] en orden de turno. ``relay``: True → tramos para Prompt Relay.
    ``final``: False en los tramos intermedios de un vídeo largo (2.3.1): no se cierra la escena.
    """
    if lang not in ("en", "es"):
        lang = "en"
    if voz not in VOICE_MODES:
        raise chars.CharacterError("Modo de voz desconocido")
    by_id = {m["id"]: m for m in cast_metas}
    opts = {o["id"]: o for o in cast_opts}
    full_desc = {m["id"]: descriptor(m, lang) for m in cast_metas}
    desc = short_names(full_desc)  # en los tramos; la descripción completa va en el texto global
    warnings: list[str] = []

    beats: list[dict] = []  # {text, weight_s, speaker, line}
    # 1) Quién está al principio y quién entra
    present = [m for m in cast_metas if opts[m["id"]].get("entrada", "ambos") in ("inicio", "ambos", "sale")]
    entering = [m for m in cast_metas if opts[m["id"]].get("entrada") in ("entra", "final")]
    leaving = [m for m in cast_metas if opts[m["id"]].get("entrada") == "sale"]
    opening = []
    if present:
        opening.append(_t("visible", lang).format(who=_join([desc[m["id"]] for m in present], lang),
                                                  be=_t("is" if len(present) == 1 else "are", lang)))
    for m in entering:
        opening.append(_t("enters", lang).format(who=desc[m["id"]]))
    for m in cast_metas:
        acc = (opts[m["id"]].get("accion") or "").strip()
        if acc:
            opening.append(f"{desc[m['id']]} {replace_names(acc, cast_metas, lang, desc).rstrip('.')}")
    # 2) Estilo de la interacción (relaciones por nombre)
    styles = []
    lead = leader(cast_metas)
    if len(cast_metas) >= 2:
        others = [m for m in cast_metas if m["id"] != lead["id"]]
        for o in others:
            rel, a, b = relation(lead, o)
            styles.append({"between": [lead["name"], o["name"]], "relation": rel,
                           "relation_label": PAIR_LABELS.get(rel) or chars.RELATIONS.get(rel, rel), "leads": a["name"],
                           "text": STYLES[rel][0 if lang == "en" else 1].format(a=desc[a["id"]], b=desc[b["id"]])})
    free = replace_names((interaccion or "").strip(), cast_metas, lang, desc).rstrip(".")
    if opening or styles or free:
        txt = "; ".join([*opening, *(s["text"] for s in styles[:1])] + ([free] if free else []))
        beats.append({"text": _cap(txt), "weight_s": MIN_BEAT_S * (1 + 0.5 * bool(entering)), "speaker": None})
    # 3) Diálogo por turnos
    speech_total = 0.0
    for i, ln in enumerate(dialogo or []):
        sp = by_id.get(ln.get("id"))
        text = " ".join((ln.get("texto") or "").split())
        if not sp or not text:
            continue
        listeners = [m for m in cast_metas if m["id"] != sp["id"]]
        # habla al último que habló o, si no, al siguiente del reparto
        prev = next((by_id[d["id"]] for d in reversed((dialogo or [])[:i]) if d.get("id") in by_id
                     and d.get("id") != sp["id"]), None)
        to = prev or (listeners[0] if listeners else None)
        a, b = desc[sp["id"]], desc[to["id"]] if to else None
        if voz == "ltx":
            t = (_t("says", lang).format(a=a, b=b, text=text) if b else _t("says_cam", lang).format(a=a, text=text))
        elif voz == "guardada":
            t = _t("talks", lang).format(a=a, b=b) if b else _t("talks_cam", lang).format(a=a)
        else:
            t = _t("silent_mouth", lang).format(a=a)
        if to and len(cast_metas) >= 2:
            t += ", " + _t("react", lang).format(b=b)
        sec = speech_seconds(text)
        speech_total += sec
        beats.append({"text": _cap(t), "weight_s": max(MIN_BEAT_S, sec), "speaker": sp["id"],
                      "speaker_name": sp["name"], "line": text, "speech_s": sec})
    if dialogo and voz == "ninguna":
        warnings.append("Has escrito frases pero elegiste «Sin diálogo»: se verán hablar sin voz. Elige un modo "
                        "de voz para que se oigan.")
    # 4) Cierre
    closing = [_t("leaves", lang).format(who=desc[m["id"]]) for m in leaving]
    closing.append(_t("end" if final else "continues", lang))
    beats.append({"text": _cap("; ".join(closing)), "weight_s": MIN_BEAT_S, "speaker": None})

    # Tiempos
    need_s = sum(b["weight_s"] for b in beats)
    suggested = None
    if need_s > duration_s + 0.01:
        suggested = math.ceil(need_s + 0.5)
        warnings.append(f"Lo que has pedido necesita unos {need_s:.1f} s y el vídeo dura {duration_s:.1f} s: "
                        f"alarga la duración a {suggested} s o acorta las frases (≈{WORDS_PER_SECOND:g} palabras "
                        "por segundo).")
    if voz == "ltx" and lang == "es" and dialogo:
        warnings.append("LTX genera la voz mejor en inglés; en español puede sonar con acento o pronunciar "
                        "peor. Para voces fieles usa «Voces guardadas».")
    if voz == "guardada" and len({b.get("speaker") for b in beats if b.get("speaker")}) > 1:
        warnings.append("Sincronía labial con varios personajes: el audio dicta el ritmo y el texto indica "
                        "quién habla en cada turno, pero el modelo no garantiza que mueva solo la boca "
                        "correcta. Funciona mejor con quien habla de cara a la cámara.")
    try:
        lens = latent_lengths([b["weight_s"] for b in beats], frames)
    except ValueError as e:
        raise chars.CharacterError(str(e)) from e
    t0 = 0.0
    spf = 8.0 / fps  # segundos por fotograma latente
    for b, n in zip(beats, lens):
        b["len_latent"] = n
        b["start_s"] = round(t0, 2)
        t0 += n * spf
        b["end_s"] = round(min(t0, frames / fps), 2)

    cast_line = _t("cast", lang) + "; ".join(full_desc[m["id"]] for m in cast_metas) + "."
    scene = replace_names(prompt.strip(), cast_metas, lang, full_desc).rstrip(".")  # el modelo no conoce los nombres
    base = " ".join(x for x in [scene + "." if scene else "", cast_line,
                                _t("consistent", lang)] if x)
    if relay:
        global_prompt = base
    else:
        parts = []
        for i, b in enumerate(beats):
            lead_in = _t("first", lang) if i == 0 else _t("finally", lang) if i == len(beats) - 1 else _t("then", lang)
            parts.append(lead_in + b["text"][:1].lower() + b["text"][1:])
        global_prompt = base + " " + ". ".join(p.rstrip(".") for p in parts) + "."
    return {
        "lang": lang,
        "voz": voz,
        "relay": relay,
        "global_prompt": global_prompt,
        "segments": [{"text": b["text"], "len_latent": b["len_latent"], "start_s": b["start_s"], "end_s": b["end_s"],
                      "speaker": b.get("speaker_name")} for b in beats],
        "dialogue": [{"id": b["speaker"], "name": b["speaker_name"], "text": b["line"], "start_s": b["start_s"],
                      "end_s": b["end_s"], "speech_s": b["speech_s"]} for b in beats if b.get("speaker")],
        "cast": [{"id": m["id"], "name": m["name"], "descriptor": full_desc[m["id"]], "short": desc[m["id"]], "rol": m.get("rol") or "",
                  "entrada": opts[m["id"]].get("entrada", "ambos")} for m in cast_metas],
        "styles": styles,
        "leader": lead["name"],
        "needed_s": round(need_s, 2),
        "speech_s": round(speech_total, 2),
        "duration_s": round(duration_s, 2),
        "suggested_duration_s": suggested,
        "warnings": warnings,
        "words_per_second": WORDS_PER_SECOND,
    }
