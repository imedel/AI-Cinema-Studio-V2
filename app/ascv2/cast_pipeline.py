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
DIALOGUE_SR = 24000
MAX_LINES = 12
MAX_LINE_CHARS = 300
Emit = Callable[[dict], None]


class CastError(RuntimeError):
    pass


def ingredients_available(model_id: str | None) -> bool:
    return bool(model_id and model_id.startswith("ltx25") and manifest.is_installed(INGREDIENTS_ID))


def validate(block) -> dict | None:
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
    return {"cast": clean_cast, "dialogo": clean_dlg,
            "interaccion": " ".join(str(block.get("interaccion") or "").split())[:500],
            "voz": voz, "identidad": ident, "integrar": bool(block.get("integrar")),
            "comprobar": bool(block.get("comprobar")),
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


def plan_for(block: dict, prompt: str, duration_s: float, frames: int, fps: int, model_id: str | None) -> dict:
    metas = [chars.get(c["id"]) for c in block["cast"]]
    pipeline, why = choose_pipeline(block, model_id)
    pl = scene_plan.plan(metas, block["cast"], block["dialogo"], block["interaccion"], prompt, duration_s, frames,
                         fps, block["lang"], block["voz"], relay=(pipeline == "generate"))
    pl["pipeline"], pl["pipeline_why"] = pipeline, why
    return pl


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

def compose_frames(job: Path, block: dict, lang: str, prepared: Path, end_prepared: Path | None, width: int,
                   height: int, seed: int, emit: Emit, cancel: threading.Event | None) -> dict:
    from ascv2 import imagegen

    res = {}
    for which, src, entr in (("inicio", prepared, ("inicio", "ambos", "sale")),
                             ("final", end_prepared, ("final", "ambos", "entra"))):
        if src is None:
            continue
        cast = [c for c in block["cast"] if c["entrada"] in entr]
        if not cast:
            continue
        metas = [chars.get(c["id"]) for c in cast]
        refs = []
        for m in metas:
            r = chars.best_ref(m, ("cuerpo", "frontal", "tres_cuartos"))
            if r is None:
                raise CastError(f"«{m['name']}» ya no tiene imágenes de referencia: añade al menos una.")
            refs.append(chars.char_dir(m["id"]) / r["file"])
        where = "standing in the scene" if which == "inicio" else "in their final positions"
        out = job / f"{'input' if which == 'inicio' else 'end'}_con_personajes.png"
        # FLUX.2 [klein] admite la imagen base + 3 referencias por pasada: con 4 personajes, dos pasadas
        per = imagegen.MAX_REFS_EDIT - 1
        base = src
        for i in range(0, len(metas), per):
            grp, grefs = metas[i:i + per], refs[i:i + per]
            emit({"phase": "compose",
                  "message": f"Colocando {', '.join(m['name'] for m in grp)} en el fotograma {which}…"})
            imagegen.edit([base, *grefs], imagegen.compose_prompt([scene_plan.descriptor(m, "en") for m in grp], where),
                          out, seed=seed, width=width, height=height,
                          log=lambda m: emit({"phase": "compose", "log": m}), cancel=cancel)
            base = out
        res[which] = out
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
            emit: Emit, cancel: threading.Event | None) -> dict:
    """Prepara todo lo de los personajes. Devuelve prompt, extra del motor, fotogramas y traza."""
    trace: dict = {"request": block}
    fps = st["fps"]
    frames = st["frames"]
    if engine_name == "demo":  # motor de prueba: sin IC-LoRA ni a2v reales
        model_id = model_id or "demo"
    composed = {}
    if block["integrar"]:
        composed = compose_frames(job, block, block["lang"], prepared, end_prepared, st["width"], st["height"], seed,
                                  emit, cancel)
        if composed.get("inicio"):
            prepared = composed["inicio"]
        if composed.get("final"):
            end_prepared = composed["final"]
        trace["composed"] = {k: v.name for k, v in composed.items()}
    emit({"phase": "plan", "message": "Planificando la escena con los personajes…"})
    pl = plan_for(block, prompt, frames / fps, frames, fps, model_id)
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
        sheet = chars.build_sheet(metas, job / "hoja_personajes.png", st["width"], st["height"])
        extra["sheet"] = str(job / sheet["file"])
        extra["ic_lora"] = str(manifest.model_path(INGREDIENTS_ID) / manifest.model(INGREDIENTS_ID)["file"]) \
            if engine_name != "demo" else "demo"
        trace["sheet"] = sheet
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
