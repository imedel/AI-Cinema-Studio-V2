"""Personajes en «Fotograma a fotograma» (ASCV2 2.2): de la petición al comando del motor.

Pasos (todos dentro de la misma tarea de la GPU, cada uno en su proceso, que libera la memoria
al terminar):

1. **Validar** la petición: personajes guardados (máx. 4), cuándo aparecen, qué hacen, diálogo por
   turnos, modo de voz, método de identidad.
2. **Elegir la vía del motor** (``choose_pipeline``):

   =============  ===================================================================  ==========
   vía            cuándo                                                               tramos
   =============  ===================================================================  ==========
   ``a2v``        voces guardadas: TTS por frase → pista de diálogo → ``a2v
                  --distilled`` (vídeo guiado por el audio = sincronía labial), con
                  los dos fotogramas como anclas                                       texto único
   ``ic-lora``    identidad «Ingredients» (LTX-2.5 + IC-LoRA Ingredients instalada):
                  hoja de referencia como condición + los dos fotogramas como anclas   texto único
   ``generate``   el resto: dos fotogramas como anclas + Prompt Relay por tramos       ``--segment``
   =============  ===================================================================  ==========

   ltx-2-mlx (docs/PIPELINES.md, tabla de opciones): ``--segment`` solo existe en ``generate``;
   ``--image`` (anclas en cualquier fotograma) en ``generate``, ``ic-lora`` y ``a2v``.
3. **Colocar personajes** en los fotogramas con FLUX.2 [klein] (opcional): si la foto inicial o
   final no los contiene, el vídeo empezaría o acabaría sin ellos.
4. **Planificar** la escena (``scene_plan``): nombres → aspecto, relaciones por nombre → estilo de
   interacción, diálogo → tramos con tiempos.
5. **Comprobar la coherencia** después (opcional, entorno ``eval``): parecido de cada personaje
   con sus referencias a lo largo del vídeo (DINOv2), para detectar derivas de identidad.
"""

from __future__ import annotations

import json
import math
import subprocess
import threading
import wave
from pathlib import Path
from typing import Callable

import numpy as np

from ascv2 import characters as chars
from ascv2 import manifest, monitor, scene_plan
from ascv2.paths import get_paths

INGREDIENTS_ID = "ltx25-ingredients"
# 2.3 · La IC-LoRA Ingredients se entrenó con clips de 121 fotogramas (768×448, 24 fps) y su ficha pide
# una referencia de ≥ 121 fotogramas («shorter references break the reference-encoding bucket»).
INGREDIENTS_MIN_FRAMES = 121
# Cómo se refina la imagen con la hoja (ltx-2-mlx ``ic-lora``):
#   single   ``--single-stage``: una pasada a resolución completa con la hoja en todos los pasos (la
#            topología del flujo oficial de Lightricks «LTX-2.5_ICLoRA_Ingredients_Single_Stage_Distilled»)
#   stage2   ``--stage-2-ic-lora``: dos etapas, y el refinado conserva la IC-LoRA y la hoja (como upstream)
#   standard dos etapas; el refinado a resolución completa no ve la hoja (lo más rápido)
TOPOLOGIES = {
    "single": "Una pasada a resolución completa (flujo oficial de Lightricks)",
    "stage2": "Dos etapas con la hoja también en el refinado",
    "standard": "Dos etapas estándar (más rápido)",
}
# 2.3.1 · Muestreador de la pasada única con la hoja: el del flujo oficial (``euler_ancestral_cfg_pp`` a CFG 1,
# con texto negativo; ltx-2-mlx ``ic-lora --sampler``) o Euler determinista (la mitad de tiempo).
SAMPLERS = {
    "cfgpp": "Euler ancestral CFG++ con texto negativo (flujo oficial de Lightricks)",
    "euler": "Euler (más rápido, sin texto negativo)",
}
# 2.3.2 · Cómo empieza el vídeo en «Animar imagen» con la hoja. La IC-LoRA Ingredients se entrenó SIN condicionar
# el primer fotograma (ficha: «first_frame_conditioning_p 0.0») y el flujo oficial no ancla ninguna imagen: la hoja
# es la única referencia («bypass» activado). Con «referencia» la imagen del usuario entra en la hoja como panel
# del escenario («one clean location panel», ficha) y nada fija el fotograma 0: es lo entrenado.
STARTS = {
    "referencia": "Desde la hoja: tu imagen es el escenario (como se entrenó Ingredients)",
    "imagen": "Exactamente tu imagen como primer fotograma",
}
# 2.3.2 · Fuerza de la IC-LoRA (``--lora RUTA FUERZA``). La ficha recomienda 1,0 («the weights ship pre-scaled»);
# el flujo oficial de ComfyUI de Lightricks para Ingredients la carga a 1,3 (LTXICLoRALoaderModelOnly,
# strength_model 1.3). Se recomienda 1,3 cuando la cara deriva; el rango es el de un ajuste fino razonable.
DEFAULT_LORA_STRENGTH = 1.3
LORA_STRENGTH_MIN, LORA_STRENGTH_MAX = 0.8, 1.6
DEFAULT_TOPOLOGY = "single"  # 2.3.1: la del flujo oficial; «standard» a media resolución dejaba ver la hoja
COMPOSE_ORDER = ("frontal", "cuerpo", "tres_cuartos", "perfil", "expresion", "espalda")
DIALOGUE_SR = 24000
MAX_LINES = 12
MAX_LINE_CHARS = 300
Emit = Callable[[dict], None]


class CastError(RuntimeError):
    pass


def ingredients_available(model_id: str | None) -> bool:
    return bool(model_id and model_id.startswith("ltx25") and manifest.is_installed(INGREDIENTS_ID))


def validate(block, workflow: str = "i2v") -> dict | None:
    """Petición de la interfaz → bloque limpio (o ``None`` si no hay personajes)."""
    if not block:
        return None
    if not isinstance(block, dict):
        raise CastError("Petición de personajes no válida")
    cast = block.get("cast") or []
    if not isinstance(cast, list) or not cast:
        return None
    if len(cast) > chars.MAX_CAST:
        raise CastError(f"Como máximo {chars.MAX_CAST} personajes por vídeo")
    clean_cast, ids = [], set()
    for c in cast:
        if not isinstance(c, dict):
            raise CastError("Personaje no válido")
        try:
            meta = chars.get(str(c.get("id") or ""))
        except chars.CharacterError as e:
            raise CastError(str(e)) from e
        if meta["id"] in ids:
            raise CastError(f"«{meta['name']}» está repetido")
        if not meta.get("refs"):
            raise CastError(f"«{meta['name']}» no tiene imágenes de referencia: añade al menos un primer plano")
        ent = c.get("entrada") or "ambos"
        if ent not in scene_plan.ENTRADAS:
            raise CastError("Momento de aparición no válido")
        ids.add(meta["id"])
        clean_cast.append({"id": meta["id"], "entrada": ent, "accion": " ".join(str(c.get("accion") or "").split())[:200]})
    dlg = block.get("dialogo") or []
    if not isinstance(dlg, list) or len(dlg) > MAX_LINES:
        raise CastError(f"Diálogo no válido (máximo {MAX_LINES} frases)")
    clean_dlg = []
    for d in dlg:
        if not isinstance(d, dict) or d.get("id") not in ids:
            raise CastError("Cada frase debe ser de un personaje de la escena")
        t = " ".join(str(d.get("texto") or "").split())
        if len(t) > MAX_LINE_CHARS:
            raise CastError(f"Una frase supera {MAX_LINE_CHARS} caracteres")
        if t:
            clean_dlg.append({"id": d["id"], "texto": t})
    voz = block.get("voz") or ("ltx" if clean_dlg else "ninguna")
    if voz not in scene_plan.VOICE_MODES:
        raise CastError("Modo de voz desconocido")
    ident = block.get("identidad") or "auto"
    if ident not in scene_plan.IDENTITY_MODES:
        raise CastError("Método de identidad desconocido")
    if voz == "guardada":
        if not clean_dlg:
            raise CastError("Para usar voces guardadas escribe al menos una frase")
        from ascv2 import voices

        if not voices.models_status().get("tts-clone"):
            raise CastError("Las voces guardadas necesitan el modelo Qwen3-TTS Base (pestaña Voces)")
        for sid in {d["id"] for d in clean_dlg}:
            meta = chars.get(sid)
            if not meta.get("voice_id"):
                raise CastError(f"«{meta['name']}» no tiene voz asignada: elígela en su ficha (pestaña Voces)")
            try:
                voices.get_voice(meta["voice_id"])
            except voices.VoiceError as e:
                raise CastError(f"La voz de «{meta['name']}» ya no existe: elige otra") from e
    if bool(block.get("integrar")):
        from ascv2 import imagegen

        if not imagegen.available():
            raise CastError("Colocar personajes en los fotogramas necesita FLUX.2 [klein] 4B (Gestor de modelos)")
    topo = block.get("topologia") or DEFAULT_TOPOLOGY
    if topo not in TOPOLOGIES:
        raise CastError("Modo de refinado de la hoja desconocido")
    sampler = block.get("muestreador") or "cfgpp"
    if sampler not in SAMPLERS:
        raise CastError("Muestreador de la hoja desconocido")
    inicio = block.get("inicio") or "imagen"
    if inicio not in STARTS:
        raise CastError("Inicio del vídeo desconocido")
    if workflow == "flf":
        inicio = "imagen"  # Fotograma a fotograma: los dos fotogramas son anclas por definición
    fuerza = block.get("fuerza")
    try:
        fuerza = DEFAULT_LORA_STRENGTH if fuerza in (None, "") else round(float(fuerza), 2)
    except (TypeError, ValueError) as e:
        raise CastError("Fuerza de la IC-LoRA no válida") from e
    if not LORA_STRENGTH_MIN <= fuerza <= LORA_STRENGTH_MAX:
        raise CastError(f"La fuerza de la IC-LoRA debe estar entre {LORA_STRENGTH_MIN:g} y {LORA_STRENGTH_MAX:g}")
    return {"cast": clean_cast, "dialogo": clean_dlg,
            "interaccion": " ".join(str(block.get("interaccion") or "").split())[:500],
            "voz": voz, "identidad": ident, "integrar": bool(block.get("integrar")),
            "comprobar": bool(block.get("comprobar")),
            "topologia": topo, "vestuario": bool(block.get("vestuario", True)),
            "muestreador": sampler, "reintentar": bool(block.get("reintentar", True)),
            "inicio": inicio, "fuerza": fuerza, "vigilar": bool(block.get("vigilar")),
            "lang": block.get("lang") if block.get("lang") in ("en", "es") else "en"}


def choose_pipeline(block: dict, model_id: str | None) -> tuple[str, str]:
    """(vía, motivo)."""
    if block["voz"] == "guardada":
        return "a2v", ("Voces guardadas: el vídeo se genera guiado por la pista de diálogo (a2v), así la boca "
                       "sigue el audio.")
    if block["identidad"] == "ingredients":
        if not (model_id or "").startswith("ltx25"):
            raise CastError("La hoja de referencia (Ingredients) es para LTX-2.5: instala y elige LTX-2.5 q8")
        if not manifest.is_installed(INGREDIENTS_ID):
            raise CastError("Falta la IC-LoRA «Ingredients» de LTX-2.5 (Gestor de modelos, 1,3 GB, requiere aceptar "
                            "la licencia en Hugging Face)")
        return "ic-lora", "Identidad con la hoja de referencia de todos los personajes (IC-LoRA Ingredients)."
    if block["identidad"] == "auto" and ingredients_available(model_id):
        return "ic-lora", "Automático: LTX-2.5 con Ingredients instalado → hoja de referencia para la identidad."
    return "generate", ("Fotogramas como anclas + descripción por tramos (Prompt Relay): cada momento de la escena "
                        "en su franja de tiempo.")


_VIEW_EN = {"frontal": "a front-facing face close-up", "tres_cuartos": "a three-quarter view", "perfil": "a side profile",
            "cuerpo": "a full-body view", "espalda": "a back view", "expresion": "a smiling close-up"}
_TURN_EN = {"frontal": "front close-up", "tres_cuartos": "three-quarter view", "perfil": "side profile",
            "cuerpo": "full-body front view", "espalda": "back view", "expresion": "smiling close-up"}
SETTING_EN = ("the location of the scene, shown as one clean wide view of the environment (same place, light and "
              "decor in which the video happens)")


def sheet_description(metas: list[dict], setting: bool = False, width: int = 768, height: int = 448) -> str:
    """Descripción de los paneles de la hoja con su posición, como en los ejemplos de la ficha de Ingredients
    («**Top Row Left (Character):** …»). 2.3.2: cara en grande + giro (turnaround) + escenario opcional."""
    lay = chars.sheet_layout(metas, width, height, setting)
    parts = []
    for c in lay["chars"]:
        m = c["meta"]
        desc = scene_plan.descriptor(m, "en")
        desc = desc[0].upper() + desc[1:]
        if c["turn"]:
            parts.append(f"**{c['where_face']} (Character):** {desc}, shown as a large, sharp front-facing face "
                         "close-up.")
            views = [_TURN_EN.get(r["view"], "another view") for _p, r, _b in c["turn"]]
            parts.append(f"**{c['where_turn']} (Character):** turnaround of the same person (same face, hair and "
                         f"clothing): {', '.join(views)}.")
        else:
            parts.append(f"**{c['where_face']} (Character):** {desc}, shown as a front-facing face close-up.")
    if setting:
        parts.append(f"**Bottom Row (Setting):** {SETTING_EN}.")
    return " ".join(parts) + " Plain black background, no text."


def ingredients_prompt(metas: list[dict], generated: str, setting: bool = False, width: int = 768,
                       height: int = 448) -> str:
    """Formato de dos partes con el que se entrenó la IC-LoRA (ficha de Lightricks, «How It Works»):
    ``Reference sheet: <paneles>`` y ``Generated video: <lo que pasa>``."""
    return (f"Reference sheet: {sheet_description(metas, setting, width, height)}\n\n"
            f"Generated video: {generated.strip()}")


def plan_for(block: dict, prompt: str, duration_s: float, frames: int, fps: int, model_id: str | None,
             final: bool = True, width: int = 768, height: int = 448) -> dict:
    metas = [chars.get(c["id"]) for c in block["cast"]]
    pipeline, why = choose_pipeline(block, model_id)
    pl = scene_plan.plan(metas, block["cast"], block["dialogo"], block["interaccion"], prompt, duration_s, frames,
                         fps, block["lang"], block["voz"], relay=(pipeline == "generate"), final=final)
    pl["pipeline"], pl["pipeline_why"] = pipeline, why
    if pipeline == "ic-lora":  # 2.3: el formato de texto con el que se entrenó Ingredients
        pl["global_prompt"] = ingredients_prompt(metas, pl["global_prompt"], uses_setting(block), width, height)
        pl["inicio"] = block.get("inicio") or "imagen"
        pl["ic_topology"] = block.get("topologia") or DEFAULT_TOPOLOGY
    return pl


def uses_setting(block: dict) -> bool:
    """2.3.2 · ¿La imagen del usuario va a la hoja como escenario (en lugar de fijar el fotograma 0)?"""
    return (block.get("inicio") or "imagen") == "referencia"


def _segment_entrada(ent: str, k: int, n: int) -> str:
    """Entrada de un personaje en el tramo k de n (vídeo largo): entra en el primero, sale en el último."""
    if ent == "entra":
        return "entra" if k == 0 else "ambos"
    if ent == "final":
        return "entra" if k == n - 1 else "fuera"
    if ent == "sale":
        return "sale" if k == n - 1 else "ambos"
    return ent


def chain_prompts(block: dict, prompt: str, pl: dict, n: int, fps: int, model_id: str | None,
                  width: int = 768, height: int = 448) -> list[str]:
    """2.3.1 · Texto de cada tramo de un vídeo largo con la hoja (``ascv2/longvideo.py``).

    La descripción se reparte por frases (``longvideo.split_text``); cada frase de diálogo va al tramo en el
    que empieza según el plan del vídeo entero; la entrada y salida de cada personaje, al primer o último
    tramo. Cada tramo lleva el formato de dos partes de Ingredients y la descripción completa del reparto."""
    from ascv2 import longvideo

    texts = longvideo.split_text(prompt, n)
    win = (pl.get("duration_s") or n * longvideo.SEG_FRAMES / fps) / n
    seg_of = {}
    for d in pl.get("dialogue") or []:
        seg_of[(d.get("id"), d.get("text"))] = min(n - 1, int((d.get("start_s") or 0.0) // win)) if win > 0 else 0
    out = []
    for k in range(n):
        sub = {**block,
               "cast": [{**c, "entrada": _segment_entrada(c.get("entrada") or "ambos", k, n)} for c in block["cast"]],
               "dialogo": [ln for ln in block.get("dialogo") or []
                           if seg_of.get((ln.get("id"), " ".join((ln.get("texto") or "").split())), 0) == k]}
        seg = plan_for(sub, texts[k], longvideo.SEG_FRAMES / fps, longvideo.SEG_FRAMES, fps, model_id,
                       final=(k == n - 1), width=width, height=height)
        out.append(seg["global_prompt"])
    return out


# --- pista de diálogo (voces guardadas) ----------------------------------------------------------------

def _read_mono(path: Path) -> np.ndarray:
    r = subprocess.run([monitor.ffmpeg_exe(), "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar",
                        str(DIALOGUE_SR), "-"], capture_output=True, check=True)
    return np.frombuffer(r.stdout, dtype=np.float32)


def _write_wav(path: Path, x: np.ndarray) -> None:
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(DIALOGUE_SR)
        w.writeframes(pcm.tobytes())


def assemble_dialogue(clips: list[tuple[float, np.ndarray]], pause_s: float = scene_plan.TURN_PAUSE_S,
                      lead_in_s: float = 0.3) -> tuple[np.ndarray, list[dict]]:
    """Coloca cada frase en su hora prevista sin solaparlas (si una se alarga, empuja a las siguientes)."""
    t = lead_in_s
    placed = []
    for start, x in clips:
        t0 = max(start, t)
        placed.append((t0, x))
        t = t0 + len(x) / DIALOGUE_SR + pause_s
    total = int(math.ceil((t + 0.3) * DIALOGUE_SR))
    out = np.zeros(total, dtype=np.float32)
    timing = []
    for t0, x in placed:
        i = int(t0 * DIALOGUE_SR)
        out[i:i + len(x)] += x
        timing.append({"start_s": round(t0, 2), "end_s": round(t0 + len(x) / DIALOGUE_SR, 2)})
    return out, timing


def synth_dialogue(job: Path, pl: dict, emit: Emit, cancel: threading.Event | None) -> dict:
    from ascv2 import voices

    d = job / "dialogo"
    d.mkdir(exist_ok=True)
    clips = []
    for i, ln in enumerate(pl["dialogue"]):
        if cancel is not None and cancel.is_set():
            raise CastError("Cancelado")
        meta = chars.get(ln["id"])
        emit({"phase": "voices", "message": f"Voz de {meta['name']} ({i + 1}/{len(pl['dialogue'])})…"})
        wav = d / f"frase_{i + 1:02d}.wav"
        voices.speak(meta["voice_id"], ln["text"], wav, lambda m: emit({"phase": "voices", "log": m}), cancel)
        clips.append((ln["start_s"], _read_mono(wav)))
    track, timing = assemble_dialogue(clips)
    out = job / "dialogo.wav"
    _write_wav(out, track)
    for ln, tm in zip(pl["dialogue"], timing):
        ln.update(audio_start_s=tm["start_s"], audio_end_s=tm["end_s"])
    return {"file": out.name, "path": out, "duration_s": round(len(track) / DIALOGUE_SR, 2)}


# --- colocar personajes en los fotogramas (FLUX.2) -------------------------------------------------------
#
# 2.3 · Composición de alta fidelidad:
# * Se compone a ≈1 MP (``imagegen.hq_size``) y después se reduce al tamaño del vídeo con Lanczos. Antes
#   se componía directamente a 512×320: la cara salía con muy pocos píxeles y FLUX la inventaba.
# * Un personaje por pasada con hasta 3 vistas suyas (frontal, cuerpo, tres cuartos): más información de
#   identidad que una sola foto (DreamBooth, Ruiz et al. 2023: 3–5 imágenes; PhotoMaker, Li et al. 2024).
# * «Vestuario fijo» (Fotograma a fotograma): el fotograma final se compone usando también el inicial ya
#   compuesto como referencia, para que la ropa y el peinado no cambien entre los dos.

def refs_for(meta: dict, k: int = 3) -> list[Path]:
    """Las k mejores referencias en vistas distintas (frontal y cuerpo primero)."""
    refs = list(meta.get("refs") or [])
    chosen: list[dict] = []
    for v in COMPOSE_ORDER:
        cands = [r for r in refs if r["view"] == v and r not in chosen]
        if cands:
            chosen.append(max(cands, key=lambda r: (min(r["width"], r["height"]), r.get("sharpness", 0))))
        if len(chosen) >= k:
            break
    for r in refs:  # vistas repetidas si no hay bastantes distintas
        if len(chosen) >= k:
            break
        if r not in chosen:
            chosen.append(r)
    if not chosen:
        raise CastError(f"«{meta['name']}» no tiene imágenes de referencia: añade al menos una.")
    return [chars.char_dir(meta["id"]) / r["file"] for r in chosen[:k]]


def compose_still(base: Path, people: list[tuple[dict, str]], out: Path, *, seed: int, where: str,
                  emit: Emit, cancel: threading.Event | None, outfit_ref: Path | None = None,
                  label: str = "la imagen") -> Path:
    """Coloca a cada persona en ``base`` (ya a ≈1 MP), una pasada por persona. Devuelve ``out``."""
    from PIL import Image

    from ascv2 import imagegen

    with Image.open(base) as im:
        w, h = im.size
    cur = base
    for i, (meta, accion) in enumerate(people):
        if cancel is not None and cancel.is_set():
            raise CastError("Cancelado")
        k = imagegen.REFS_PER_PERSON - (1 if outfit_ref else 0)
        refs = refs_for(meta, k)
        imgs = [cur, *refs] + ([outfit_ref] if outfit_ref else [])
        desc = scene_plan.descriptor(meta, "en")
        place = (accion.strip().rstrip(".") if accion and accion.strip() else where)
        prompt = imagegen.compose_one_prompt(desc, len(refs), place, keep_others=i > 0,
                                             outfit_image=len(imgs) if outfit_ref else None)
        emit({"phase": "compose", "message": f"Colocando a {meta['name']} en {label} "
                                             f"({len(refs)} vistas de referencia, {w}×{h})…"})
        step = out.with_name(f"{out.stem}_paso{i + 1}{out.suffix}")
        imagegen.edit(imgs, prompt, step, seed=seed + i, width=w, height=h,
                      log=lambda m: emit({"phase": "compose", "log": m}), cancel=cancel)
        cur = step
    if cur == base:
        raise CastError("No hay personajes que colocar")
    cur.replace(out)
    for f in out.parent.glob(f"{out.stem}_paso*{out.suffix}"):
        f.unlink(missing_ok=True)
    return out


def compose_frames(job: Path, block: dict, lang: str, sources: dict, width: int, height: int, fit_mode: str,
                   seed: int, emit: Emit, cancel: threading.Event | None) -> tuple[dict, dict]:
    """Fotogramas con los personajes: ({inicio|final: imagen al tamaño del vídeo}, {…: imagen a ≈1 MP})."""
    from ascv2 import imagegen
    from ascv2.preprocess import fit_image

    res, hq = {}, {}
    hw, hh = imagegen.hq_size(width, height)
    for which, entr in (("inicio", ("inicio", "ambos", "sale")), ("final", ("final", "ambos", "entra"))):
        src = sources.get(which)
        if src is None:
            continue
        cast = [c for c in block["cast"] if c["entrada"] in entr]
        if not cast:
            continue
        people = [(chars.get(c["id"]), c.get("accion") or "") for c in cast]
        base = job / f"{which}_base_hq.png"
        fit_image(Path(src), base, hw, hh, fit_mode)  # el mismo encuadre que el vídeo, a ≈1 MP
        stem = "input" if which == "inicio" else "end"
        out_hq = job / f"{stem}_con_personajes_hq.png"
        outfit = hq.get("inicio") if which == "final" and block.get("vestuario", True) else None
        where = "standing in the scene" if which == "inicio" else "in their final positions"
        compose_still(base, people, out_hq, seed=seed, where=where, emit=emit, cancel=cancel, outfit_ref=outfit,
                      label=f"el fotograma {which}")
        base.unlink(missing_ok=True)
        out = job / f"{stem}_con_personajes.png"
        fit_image(out_hq, out, width, height, "crop")  # reducción Lanczos al tamaño del vídeo
        res[which], hq[which] = out, out_hq
    return res, hq


def compose_preview(src: Path, cast: list[dict], out: Path, *, width: int, height: int, fit_mode: str, seed: int,
                    emit: Emit, cancel: threading.Event | None, score: bool = True) -> dict:
    """2.3 · Estudio: «Añadir el personaje a la imagen» con vista previa.

    ``cast``: [{id, accion}]. Compone a ≈1 MP con el encuadre del vídeo (``width``×``height`` + ajuste) y,
    si DINOv2 está instalado, mide el parecido de cada personaje con sus referencias en la imagen.
    """
    from PIL import Image

    from ascv2 import imagegen
    from ascv2.preprocess import fit_image

    if not imagegen.available():
        raise CastError("Hace falta FLUX.2 [klein] 4B (Gestor de modelos, ≈16 GB, sin cuenta)")
    if not cast:
        raise CastError("Elige al menos un personaje")
    if len(cast) > chars.MAX_CAST:
        raise CastError(f"Como máximo {chars.MAX_CAST} personajes")
    people = []
    for c in cast:
        try:
            meta = chars.get(str(c.get("id") or ""))
        except chars.CharacterError as e:
            raise CastError(str(e)) from e
        if not meta.get("refs"):
            raise CastError(f"«{meta['name']}» no tiene imágenes de referencia: añade al menos un primer plano")
        people.append((meta, " ".join(str(c.get("accion") or "").split())[:200]))
    hw, hh = imagegen.hq_size(width, height)
    base = out.with_name(out.stem + "_base.png")
    fit_image(src, base, hw, hh, fit_mode)
    try:
        compose_still(base, people, out, seed=seed, where="standing in the scene", emit=emit, cancel=cancel)
    finally:
        base.unlink(missing_ok=True)
    with Image.open(out) as im:
        w, h = im.size
    res = {"width": w, "height": h, "seed": seed, "video_size": [width, height],
           "refs": {m["name"]: [p.name for p in refs_for(m)] for m, _ in people}}
    if score and manifest.is_installed("eval-dinov2"):
        try:
            chk = check(out.parent, out, {"cast": [{"id": m["id"]} for m, _ in people]}, emit, fps=1, cancel=cancel)
            res["similarity"] = {n: c.get("median") for n, c in (chk.get("characters") or {}).items()}
        except Exception as e:  # noqa: BLE001 - la medida es opcional
            res["similarity_error"] = str(e)[:200]
    return res


def pad_audio(path: Path, min_s: float) -> float:
    """Alarga con silencio la pista de diálogo hasta ``min_s`` (a2v exige audio ≥ vídeo). Devuelve la duración."""
    with wave.open(str(path), "rb") as w:
        n, sr = w.getnframes(), w.getframerate()
        data = w.readframes(n)
    need = int(math.ceil(min_s * sr))
    if need > n:
        x = np.frombuffer(data, dtype="<i2").astype(np.float32) / 32767
        x = np.concatenate([x, np.zeros(need - n, dtype=np.float32)])
        _write_wav(path, x)
        n = need
    return n / sr


# --- paso completo ----------------------------------------------------------------------------------------

def prepare(job: Path, block: dict, *, prompt: str, st: dict, prepared: Path, end_prepared: Path | None,
            model_id: str | None, engine_name: str, seed: int, max_frames: int, frame_rule: str,
            emit: Emit, cancel: threading.Event | None, sources: dict | None = None,
            fit_mode: str = "auto") -> dict:
    """Prepara todo lo de los personajes. Devuelve prompt, extra del motor, fotogramas y traza."""
    trace: dict = {"request": block}
    fps = st["fps"]
    frames = st["frames"]
    if engine_name == "demo":  # motor de prueba: sin IC-LoRA ni a2v reales (se comporta como LTX-2.5)
        model_id = model_id or "ltx25-demo"
    composed = {}
    if block["integrar"]:
        srcs = sources or {"inicio": prepared, "final": end_prepared}
        composed, composed_hq = compose_frames(job, block, block["lang"], srcs, st["width"], st["height"],
                                               fit_mode, seed, emit, cancel)
        if composed.get("inicio"):
            prepared = composed["inicio"]
        if composed.get("final"):
            end_prepared = composed["final"]
        trace["composed"] = {k: v.name for k, v in composed.items()}
        trace["composed_hq"] = {k: v.name for k, v in composed_hq.items()}
    emit({"phase": "plan", "message": "Planificando la escena con los personajes…"})
    len_chain = 1
    if choose_pipeline(block, model_id)[0] == "ic-lora" and frames < INGREDIENTS_MIN_FRAMES:
        new = min(max_frames, INGREDIENTS_MIN_FRAMES)
        emit({"phase": "plan", "log": f"La hoja de referencia (Ingredients) necesita al menos {INGREDIENTS_MIN_FRAMES} "
                                      f"fotogramas: el vídeo se alarga a {new / fps:.1f} s."})
        frames = new
    elif choose_pipeline(block, model_id)[0] == "ic-lora" and frames > INGREDIENTS_MIN_FRAMES:
        from ascv2 import longvideo

        len_chain, new = longvideo.chain_layout(frames)
        emit({"phase": "plan", "log": f"Más de 5 s con la hoja de referencia: se hará en {len_chain} tramos de 5 s, "
                                      f"cada uno con la hoja (identidad), y se unirán ({new / fps:.1f} s)."})
        frames = new
    if end_prepared is not None:
        block = {**block, "inicio": "imagen"}  # con fotograma final, los dos son anclas
    pl = plan_for(block, prompt, frames / fps, frames, fps, model_id, width=st["width"], height=st["height"])
    extra: dict = {"pipeline": pl["pipeline"]}
    if pl["pipeline"] == "generate":
        extra["segments"] = [[s["text"], s["len_latent"]] for s in pl["segments"]]
    if pl["pipeline"] == "a2v":
        dia = synth_dialogue(job, pl, emit, cancel)
        step = {"4n+1": 4, "8k+1": 8}.get(frame_rule, 1)
        need = step * math.ceil(dia["duration_s"] * fps / step) + 1  # siguiente valor válido ≥ el audio
        if need > frames:
            new = min(need, max_frames)
            if new > frames:
                emit({"phase": "plan", "log": f"El diálogo dura {dia['duration_s']:.1f} s: el vídeo se alarga a "
                                              f"{new / fps:.1f} s para que quepa entero."})
                frames = new
            if need > max_frames:
                pl["warnings"].append(f"El diálogo ({dia['duration_s']:.1f} s) supera la duración máxima "
                                      f"({max_frames / fps:.0f} s); el final se cortará. Acorta las frases.")
        # El audio debe cubrir todo el clip (si no, ltx-2-mlx a2v falla con «Audio is too short»): silencio al final
        total = pad_audio(dia["path"], frames / fps + 0.5)
        extra["audio"] = str(dia["path"])
        trace["dialogue_audio"] = {"file": dia["file"], "duration_s": round(total, 2),
                                   "speech_s": dia["duration_s"]}
    if pl["pipeline"] == "ic-lora":
        metas = [chars.get(c["id"]) for c in block["cast"]]
        setting = None
        if uses_setting(block):  # 2.3.2: la imagen del usuario es el panel del escenario
            setting = Path((sources or {}).get("inicio") or prepared)
        sheet = chars.build_sheet(metas, job / "hoja_personajes.png", st["width"], st["height"], setting=setting)
        if any(p.get("panel") == "face" and not p.get("crop") for p in sheet["panels"]):
            emit({"phase": "plan", "log": "Consejo: analiza las caras del avatar (pestaña Avatares, «Analizar caras») "
                                          "para que la hoja lleve la cara recortada en grande."})
        extra["ic_strength"] = float(block.get("fuerza") or DEFAULT_LORA_STRENGTH)
        extra["start_anchor"] = not uses_setting(block)
        extra["cast_ids"] = [c["id"] for c in block["cast"]]
        from ascv2 import faceid

        extra["face_guard"] = bool(block.get("vigilar")) and faceid.available()
        if block.get("vigilar") and not faceid.available():
            emit({"phase": "plan", "log": "Aviso: «Vigilar la cara» necesita «Identidad facial (YuNet + SFace)» "
                                          "(Gestor de modelos, 39 MB); se genera sin vigilancia."})
        extra["sheet"] = str(job / sheet["file"])
        extra["ic_lora"] = str(manifest.model_path(INGREDIENTS_ID) / manifest.model(INGREDIENTS_ID)["file"]) \
            if engine_name != "demo" else "demo"
        extra["ic_topology"] = block.get("topologia") or DEFAULT_TOPOLOGY
        extra["ic_sampler"] = block.get("muestreador") or "cfgpp"
        extra["leak_retry"] = bool(block.get("reintentar", True))
        if frames > INGREDIENTS_MIN_FRAMES:  # 2.3.1: vídeo largo → tramos de 5 s con la hoja en cada uno
            extra["chain_prompts"] = chain_prompts(block, prompt, pl, len_chain, fps, model_id, st["width"],
                                                   st["height"])
            trace["chain_plan"] = {"segments": len_chain, "frames": frames, "prompts": extra["chain_prompts"]}
        trace["sheet"] = sheet
        trace["ic_topology"] = extra["ic_topology"]
        trace["inicio"] = "referencia" if uses_setting(block) else "imagen"
        trace["ic_strength"] = extra["ic_strength"]
        trace["face_guard"] = extra["face_guard"]
    for w in pl["warnings"]:
        emit({"phase": "plan", "log": "Aviso: " + w})
    trace["plan"] = pl
    trace["pipeline"] = pl["pipeline"]
    return {"prompt": pl["global_prompt"], "extra": extra, "frames": frames, "prepared": prepared,
            "end_prepared": end_prepared, "trace": trace}


# --- comprobación de coherencia --------------------------------------------------------------------------

def check(job: Path, video: Path, block: dict, emit: Emit, fps: int = 24,
          cancel: threading.Event | None = None) -> dict:
    """Parecido de cada personaje con sus referencias a lo largo del vídeo (DINOv2, entorno eval).

    Sin detector de caras: para cada fotograma muestreado (2 por segundo) se compara cada referencia
    con el fotograma entero y con recortes en rejilla 2×2 y 3×3, y se queda el mejor (el recorte
    donde más se parece). Es una aproximación: detecta derivas fuertes (cambio de cara, de ropa o
    de pelo), no diferencias finas. Se marca un instante si cae > 0,12 por debajo de la mediana del
    propio personaje en el vídeo.
    """
    from ascv2 import envs

    if not manifest.is_installed("eval-dinov2"):
        return {"skipped": "Instala DINOv2-small (Gestor de modelos o botón «Descargar DINOv2» en Personajes, 0,1 GB) "
                           "para comprobar la coherencia."}
    paths = get_paths()
    if not envs.is_ready("eval"):
        emit({"phase": "check", "message": "Preparando el entorno de evaluación…"})
        envs.sync("eval", log=lambda m: emit({"phase": "check", "log": m}))
    emit({"phase": "check", "message": "Comprobando la coherencia de los personajes…"})
    refs = {}
    for c in block["cast"]:
        m = chars.get(c["id"])
        refs[m["name"]] = [str(chars.char_dir(m["id"]) / r["file"]) for r in m["refs"]]
    payload = {"video": str(video), "refs": refs}
    cmd = [str(paths.env_python("eval")), str(paths.engine_scripts / "character_check.py"),
           "--dino", str(manifest.model_path("eval-dinov2")), "--fps", str(fps)]
    if cancel is not None and cancel.is_set():
        return {"skipped": "Cancelado"}
    rc, out, err = _run_tracked(cmd, json.dumps(payload), cancel, timeout=1800)
    if cancel is not None and cancel.is_set():
        return {"skipped": "Cancelado"}
    if rc != 0:
        return {"error": (err or "")[-400:]}
    lines = [x for x in out.splitlines() if x.startswith("{")]
    res = json.loads(lines[-1]) if lines else {"error": "sin resultado"}
    res["advice"] = advice_from_check(res)
    return res


def _run_tracked(cmd: list[str], stdin_text: str, cancel: threading.Event | None,
                 timeout: int) -> tuple[int, str, str]:
    """Como subprocess.run, pero registrado en runner._LIVE y cancelable (no bloquea la cola de la GPU)."""
    import tempfile

    from ascv2 import runner

    with tempfile.TemporaryFile("w+", encoding="utf-8") as fo, tempfile.TemporaryFile("w+", encoding="utf-8") as fe:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=fo, stderr=fe, text=True,
                                env=get_paths().environ(), start_new_session=True)
        with runner._LIVE_LOCK:
            runner._LIVE.add(proc)
        killer = threading.Thread(target=runner._watch_cancel, args=(proc, cancel or threading.Event()), daemon=True)
        killer.start()
        try:
            try:
                assert proc.stdin is not None
                proc.stdin.write(stdin_text)
                proc.stdin.close()
            except (BrokenPipeError, OSError):
                pass
            try:
                rc = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                runner._kill(proc)
                return -1, "", "Tiempo de espera agotado"
        finally:
            if proc.poll() is None:
                runner._kill(proc)
            with runner._LIVE_LOCK:
                runner._LIVE.discard(proc)
        fo.seek(0)
        fe.seek(0)
        return rc, fo.read(), fe.read()


def advice_from_check(res: dict) -> list[str]:
    out = []
    for name, c in (res.get("characters") or {}).items():
        if c.get("flagged"):
            ts = ", ".join(f"{t:.1f} s" for t in c["flagged"][:4])
            out.append(f"«{name}» se parece menos a sus referencias hacia {ts}. Prueba otra semilla, añade "
                       "referencias de la vista que falte, activa «Colocar en los fotogramas» o usa la hoja de "
                       "referencia (LTX-2.5 + Ingredients).")
    if not out and res.get("characters"):
        out.append("Sin derivas fuertes de identidad detectadas.")
    return out
