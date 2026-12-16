"""Ejecución de una generación imagen + texto → vídeo, con trazabilidad completa.

Cada vídeo se guarda junto a un JSON con modelo, versión exacta de pesos, semilla,
pasos, resolución, tiempo y pico de memoria (apartado 5 del plan), de forma que
``ascv2 regenerate video.json`` lo vuelva a producir con los mismos parámetros.
"""

from __future__ import annotations

import math
import os
import random
import re
import shutil
import signal
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from ascv2 import __version__, config, controls, envs, longvideo, manifest, monitor, sysinfo
from ascv2.engines import GenRequest, get_engine
from ascv2.preprocess import fit_image, image_size, sha256_of, snap, snap_frames
from ascv2.paths import get_paths

ProgressCB = Callable[[dict], None]

SWAP_LIMIT_BYTES = 5 * 1024**3  # regla de decisión del apartado 8
_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


class GenerationError(RuntimeError):
    pass


class GenerationCancelled(GenerationError):
    pass


@dataclass
class GenParams:
    image: str
    prompt: str
    engine: str | None = None
    preset: str = "draft"  # draft | final | smoke
    model_id: str | None = None
    width: int | None = None
    height: int | None = None
    frames: int | None = None
    steps: int | None = None
    guide_scale: float | str | None = None
    seed: int | None = None
    negative_prompt: str | None = None
    fit_mode: str = "auto"
    enhance: bool = False
    enhance_backend: str = "auto"
    prompt_is_final: bool = False  # regeneración: usar el prompt tal cual
    end_image: str | None = None
    workflow: str = "i2v"  # i2v (foto → vídeo) | flf (fotograma inicial → fotograma final, Fase 2)
    end_strength: float = 1.0  # flf: fidelidad al fotograma final (1.0 alta · 0.7 media)
    aspect: str | None = "auto"  # auto | 16:9 | 9:16 | 1:1 | 4:5 | 2:3 | 21:9 (formats.json)
    resolution: str | None = None  # área de: smoke | draft | final (por defecto la del preset)
    duration_s: float | None = None  # alternativa a frames: se ajusta a la regla del motor
    exports: list[str] = field(default_factory=list)  # ids de formats.json a crear al terminar
    mode: str | None = None  # LTX: distilled | two-stage | one-stage | two-stages-hq
    low_ram: bool | None = None
    project: str | None = None  # subcarpeta en projects/
    out_dir: str | None = None
    tag: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)
    # 2.1 · Estudio: audio propio, narración con voz guardada y subtítulos (ver ascv2/postaudio.py)
    audio: dict[str, Any] | None = None
    subtitles: dict[str, Any] | None = None
    save_to: str | None = None  # 2.1: «predeterminada» | «propia» (ascv2/projects_dirs.py)
    # 2.2 · Personajes en «Fotograma a fotograma» (ascv2/cast_pipeline.py) e idioma del texto mejorado
    characters: dict[str, Any] | None = None
    enhance_lang: str = "en"  # en | es


def resolve_engine(p: GenParams) -> str:
    if p.engine:
        return p.engine
    cfg = config.load()
    preset = p.preset if p.preset in ("draft", "final") else "draft"
    return cfg.get("defaults", {}).get(preset) or manifest.load_manifest()["presets"][preset]["engine"]


def resolved_settings(p: GenParams, engine_name: str) -> dict:
    """Ajustes finales: los del preset salvo lo que el usuario cambió, validado con los límites del motor."""
    spec = manifest.engine(engine_name)
    preset = spec["presets"].get(p.preset) or spec["presets"]["draft"]
    area = spec["presets"].get(p.resolution or "") or preset
    iw, ih = image_size(Path(p.image))
    mult = int(spec["res_multiple"])
    if p.aspect not in (None, "", "auto") and p.aspect not in controls.aspects():
        raise GenerationError(f"Proporción desconocida: {p.aspect}")
    if p.width and p.height:
        w, h = snap(p.width, mult), snap(p.height, mult)
    elif p.resolution == "personaje" and p.resolution in spec["presets"]:
        w, h = controls.trained_size(p.aspect, iw, ih, area["width"], area["height"], mult)
    else:
        w, h = controls.aspect_size(p.aspect, iw, ih, area["width"], area["height"], mult)
    fps = int(spec.get("fps", 24))
    if p.duration_s is not None:
        if not math.isfinite(float(p.duration_s)) or float(p.duration_s) <= 0:
            raise GenerationError(f"Duración no válida: {p.duration_s}")
        frames = controls.clamp_frames(engine_name, controls.frames_for_seconds(float(p.duration_s), fps,
                                                                               spec["frame_rule"]), p.workflow)
    elif p.frames and p.prompt_is_final:
        frames = snap_frames(p.frames, spec["frame_rule"])  # regeneración: exactamente los de la traza
    elif p.frames:
        frames = controls.clamp_frames(engine_name, p.frames, p.workflow)
    else:
        frames = snap_frames(preset["frames"], spec["frame_rule"])
        if p.workflow == "flf":
            frames = controls.clamp_frames(engine_name, frames, "flf")
    mode = p.mode or preset.get("mode")
    if p.prompt_is_final:  # regeneración: valores de la traza sin volver a validar rangos
        steps, guide = p.steps, p.guide_scale
    else:
        try:
            steps = controls.validate_steps(engine_name, p.steps, mode)
            guide = controls.validate_guide(engine_name, p.guide_scale)
        except controls.ParamError as e:
            raise GenerationError(str(e)) from e
    return {
        "width": w,
        "height": h,
        "frames": frames,
        "duration_s": round(frames / fps, 2),
        "steps": steps if steps is not None else preset.get("steps"),
        "guide_scale": guide if guide is not None else preset.get("guide_scale"),
        "mode": mode,
        "low_ram": preset.get("low_ram", True) if p.low_ram is None else p.low_ram,
        "fps": fps,
        "aspect": p.aspect or "auto",
        "memory_risk": controls.memory_risk(engine_name, w, h, frames),
    }


def _job_dir(p: GenParams, engine_name: str, seed: int) -> Path:
    if p.out_dir:
        d = Path(p.out_dir)
    else:
        from ascv2 import projects_dirs

        try:
            root, _loc = projects_dirs.output_root(p.save_to)
        except projects_dirs.ProjectsDirError as e:
            raise GenerationError(str(e)) from e
        base = root / (p.project or time.strftime("%Y-%m-%d"))
        d = base / f"{time.strftime('%H%M%S')}_{engine_name}_{p.preset}_s{seed}"
        i = 1
        while d.exists():
            d = d.with_name(f"{d.name}_{i}")
            i += 1
    d.mkdir(parents=True, exist_ok=True)
    return d


def _env_lock_info(env_name: str) -> dict:
    return {"env": env_name, "uv_lock_sha256": envs.lock_hash(env_name)}


def _iter_output(stream) -> Any:
    """Separa por \\n y por \\r (las barras de progreso reescriben la línea con \\r)."""
    buf = ""
    while True:
        ch = stream.read(1)
        if not ch:
            if buf:
                yield buf
            return
        if ch in ("\n", "\r"):
            if buf:
                yield buf
            buf = ""
        else:
            buf += ch


def generate(p: GenParams, on_progress: ProgressCB | None = None,
             cancel: threading.Event | None = None) -> dict:
    cancel = cancel or threading.Event()
    emit = on_progress or (lambda d: None)
    paths = get_paths()
    paths.ensure()
    t_start = time.time()

    engine_name = resolve_engine(p)
    spec = manifest.engine(engine_name)
    engine = get_engine(engine_name)
    if spec.get("dev_only") and not manifest.dev_mode():
        raise GenerationError(f"El motor {engine_name} no está disponible")

    model_id = None
    model_dir = None
    if engine_name != "demo":
        model_id = manifest.engine_model(engine_name, p.model_id)
        if not model_id:
            raise GenerationError(
                f"No hay ningún modelo instalado para el motor «{spec['label']}». Instálalo desde el Gestor de modelos.")
        model_dir = manifest.model_path(model_id)
        if not envs.is_ready(engine.env):
            emit({"phase": "env", "message": f"Preparando el entorno {engine.env}…"})
            envs.sync(engine.env, log=lambda s: emit({"phase": "env", "log": s}))
        try:  # 2.2.2: ltx-2-mlx necesita ffprobe (IC-LoRA); el ffmpeg portátil no lo trae
            from ascv2 import setup_steps

            setup_steps.ensure_ffmpeg(log=lambda _m: None)
            setup_steps.ensure_ffprobe(log=lambda _m: None)
        except Exception:  # noqa: BLE001 - si falla, el motor lo dirá con su propio error
            pass

    seed = p.seed if p.seed is not None and p.seed >= 0 else random.randint(0, 2**31 - 1)
    job = _job_dir(p, engine_name, seed)
    log_path = job / "log.txt"

    # 1) Copia de la imagen de entrada (para poder regenerar) y preprocesado
    src = Path(p.image)
    if not src.exists():
        raise GenerationError(f"No existe la imagen {src}")
    input_copy = job / f"input{src.suffix.lower() or '.png'}"
    if src.resolve() != input_copy.resolve():
        shutil.copy2(src, input_copy)
    st = resolved_settings(p, engine_name)
    allowed_modes = manifest.model(model_id).get("modes") if model_id else None
    if allowed_modes and st.get("mode") and st["mode"] not in allowed_modes:
        # p. ej. LTX-2.3 int4 solo trae el transformer destilado
        emit({"phase": "preprocess", "log": f"El modelo {model_id} solo admite el modo {allowed_modes[0]}: se usa ese."})
        st["mode"] = allowed_modes[0]
    emit({"phase": "preprocess", "message": "Preparando la imagen…"})
    prepared = job / "input_prepared.png"
    prep_info = fit_image(input_copy, prepared, st["width"], st["height"], p.fit_mode)
    end_prepared = None
    if p.workflow not in ("i2v", "flf"):
        raise GenerationError(f"Flujo desconocido: {p.workflow}")
    if p.workflow == "flf":
        if not p.end_image:
            raise GenerationError("Falta el fotograma final.")
        if "flf" not in spec.get("capabilities", []):
            raise GenerationError("Este motor no admite «Fotograma a fotograma»: elige LTX-2.5 (recomendado) o Wan2.2 A14B "
                                  "(experimental) e instálalo en el Gestor de modelos.")
        if not 0.1 <= float(p.end_strength) <= 1.0:
            raise GenerationError("La fidelidad al fotograma final debe estar entre 0,1 y 1,0.")
    if p.end_image:
        if "end_frame" not in spec.get("capabilities", []):
            raise GenerationError("Este motor no admite fotograma final; usa LTX-2.5 o Wan2.2 A14B.")
        end_src = Path(p.end_image)
        end_copy = job / f"end{end_src.suffix.lower() or '.png'}"
        if end_src.resolve() != end_copy.resolve():
            shutil.copy2(end_src, end_copy)
        end_prepared = job / "end_prepared.png"
        fit_image(end_copy, end_prepared, st["width"], st["height"], p.fit_mode)

    if p.characters and "characters" not in spec.get("capabilities", []):  # 2.3: también en el Estudio (i2v)
        raise GenerationError("Los personajes necesitan el motor LTX: elígelo en «Motor».")

    # 2) Prompt (mejora opcional). Con personajes, la mejora solo toca la descripción de la escena:
    # el diálogo y las acciones los escribe el planificador (por eso se pide «sin diálogos»).
    prompt_used = p.prompt.strip()
    enhance_info: dict = {"backend": None}
    if p.enhance and not p.prompt_is_final and (prompt_used or not p.characters):
        emit({"phase": "enhance", "message": "Mejorando el prompt…"})
        from ascv2.enhance import enhance as do_enhance

        prompt_used, enhance_info = do_enhance(
            prompt_used, p.enhance_backend, engine=engine_name, model_id=model_id, workflow=p.workflow,
            images=[str(prepared)] + ([str(end_prepared)] if end_prepared else []),
            duration_s=st.get("duration_s"), external_audio=_external_audio(p),
            lang=p.enhance_lang)

    # 2b) 2.2 · Personajes: colocar en los fotogramas, planificar, voces, hoja de referencia
    cast_res = None
    scene_text = prompt_used
    if p.characters and not p.prompt_is_final:
        from ascv2 import cast_pipeline

        try:
            cast_res = cast_pipeline.prepare(
                job, p.characters, prompt=prompt_used, st=st, prepared=prepared, end_prepared=end_prepared,
                model_id=model_id, engine_name=engine_name, seed=seed, max_frames=int(spec.get("max_frames") or 481),
                frame_rule=spec["frame_rule"], emit=emit, cancel=cancel,
                sources={"inicio": input_copy, "final": end_copy if p.end_image else None}, fit_mode=p.fit_mode)
        except Exception as e:
            if cancel.is_set():
                raise GenerationCancelled("Generación cancelada") from e
            if isinstance(e, GenerationError):
                raise
            raise GenerationError(f"Personajes: {e}") from e
        prepared, end_prepared = cast_res["prepared"], cast_res["end_prepared"]
        prompt_used = cast_res["prompt"]
        if cast_res["frames"] != st["frames"]:
            st["frames"] = cast_res["frames"]
            st["duration_s"] = round(st["frames"] / st["fps"], 2)
            st["memory_risk"] = controls.memory_risk(engine_name, st["width"], st["height"], st["frames"])
        if cast_res["extra"].get("pipeline") == "ic-lora" and st["frames"] > longvideo.SEG_FRAMES:
            # 2.3.1: por tramos, la memoria es la de un tramo de 5 s
            st["memory_risk"] = controls.memory_risk(engine_name, st["width"], st["height"], longvideo.SEG_FRAMES)
    if not prompt_used:
        raise GenerationError("Escribe un texto que describa el movimiento.")

    # 3) Comando del motor
    out_mp4 = job / "video.mp4"
    # Ficheros de personajes de una regeneración: se copian al trabajo nuevo (la traza solo guarda el nombre)
    run_extra = dict(p.extra)
    for k in ("audio", "sheet"):
        v = run_extra.get(k)
        if v and Path(v).parent.resolve() != job.resolve():
            if not Path(v).is_file():
                raise GenerationError(f"Falta el fichero {Path(v).name} del vídeo original: no se puede regenerar.")
            shutil.copy2(v, job / Path(v).name)
            run_extra[k] = str(job / Path(v).name)
    if str(run_extra.get("ic_lora") or "").startswith("@"):
        raise GenerationError("Falta la IC-LoRA «Ingredients»: instálala en el Gestor de modelos para regenerar "
                              "este vídeo.")
    req = GenRequest(
        image=prepared, prompt=prompt_used, output=out_mp4, width=st["width"], height=st["height"],
        frames=st["frames"], seed=seed, steps=st["steps"], guide_scale=st["guide_scale"], fps=st["fps"],
        negative_prompt=p.negative_prompt, model_id=model_id, model_dir=model_dir, end_image=end_prepared,
        extra={**run_extra, "mode": st["mode"], "low_ram": st["low_ram"],
               "end_strength": float(p.end_strength) if end_prepared else None,
               **(cast_res["extra"] if cast_res else {})},
    )
    env = paths.environ()
    env["PYTHONUNBUFFERED"] = "1"
    env.update(engine.env_overrides(req))
    if engine_name == "demo":
        env["PYTHONPATH"] = os.pathsep.join([str(paths.app), env.get("PYTHONPATH", "")])
    chain = None
    leak = None
    identity = None
    mon = monitor.MemoryMonitor().start()
    t_gen = time.time()
    try:
        with open(log_path, "w", encoding="utf-8") as logf:
            if req.extra.get("pipeline") == "ic-lora" and req.frames > longvideo.SEG_FRAMES:
                # 2.3.1 · Más de 5 s con la hoja: tramos de 5 s encadenados, la hoja en cada uno
                chain = _run_ic_chain(engine, req, env, job, logf, emit, cancel)
                req.extra["chain_prompts"] = chain["prompts"]
                chain_cmds = chain.pop("commands")
                engine_cmd = chain_cmds[0]
                chain["commands"] = [[_redact(x, paths) for x in c] for c in chain_cmds]
                step_times, tail = chain.pop("step_times"), chain.pop("tail")
            else:
                emit({"phase": "generate", "message": "Generando vídeo…", "step": 0, "total": None,
                      "job_dir": str(job)})
                engine_cmd = engine.command(req)
                rc, tail, step_times = _run_engine(engine, engine_cmd, env, job, logf, emit, cancel)
                if cancel.is_set():
                    raise GenerationCancelled("Generación cancelada")
                if rc != 0 or not out_mp4.exists() or out_mp4.stat().st_size == 0:
                    hint = _diagnose("\n".join(tail[-80:]))
                    raise GenerationError(f"El motor terminó con error (código {rc}). {hint} Registro: {log_path}")
                if req.extra.get("pipeline") == "ic-lora" and req.extra.get("sheet"):
                    leak, identity = _guard(engine, req, env, job, logf, emit, cancel, out_mp4, tail, step_times)
    finally:
        mem = mon.stop()
    t_gen_end = time.time()
    time_report = monitor.parse_time_report("\n".join(tail[-60:]))

    vinfo = monitor.video_info(out_mp4)
    per_step = _per_step(step_times)
    mem_flags = []
    if mem["pressure_max"] == "red":
        mem_flags.append("presion_roja")
    if (mem.get("swap_increase_bytes") or 0) > SWAP_LIMIT_BYTES:
        mem_flags.append("swap_mayor_5GB")

    lock_entry = manifest.installed_entry(model_id) if model_id else None
    model_spec = manifest.model(model_id) if model_id else None
    trace = {
        "ascv2_version": __version__,
        "created_at": monitor.now_iso(),
        "status": "ok",
        "engine": engine_name,
        "engine_label": spec["label"],
        "workflow": p.workflow,
        "preset": p.preset,
        "model": None if not model_id else {
            "id": model_id,
            "repo": model_spec["repo"],
            "revision_commit": (lock_entry or {}).get("commit"),
            "subfolder": model_spec.get("subfolder"),
            "quant": model_spec.get("quant"),
            "license": model_spec.get("license"),
            "converted_with": (lock_entry or {}).get("converted_with"),
        },
        "engine_software": _engine_software(engine_name),
        "environment": _env_lock_info(engine.env),
        "params": {
            "seed": seed,
            "width": st["width"],
            "height": st["height"],
            "frames": st["frames"],
            "fps": st["fps"],
            "steps": engine.effective_steps(req),
            "guide_scale": req.guide_scale,
            "mode": st["mode"],
            "low_ram": st["low_ram"] if engine_name == "ltx" else None,
            "negative_prompt": p.negative_prompt,
            "fit_mode": prep_info["mode"],
            "aspect": st["aspect"],
            "resolution": p.resolution,
            "duration_s": st["duration_s"],
            "end_strength": float(p.end_strength) if end_prepared else None,
            "memory_risk": st["memory_risk"],
            "extra": _extra_for_trace(req.extra, job, p.extra),
        },
        "prompt": {
            "original": p.prompt,
            "used": prompt_used,
            "enhanced": bool(p.enhance and not p.prompt_is_final),
            "enhancer": enhance_info,
        },
        "input_image": {"file": input_copy.name, "prepared_file": prepared.name, **prep_info},
        "end_image": end_prepared.name if end_prepared else None,
        "timing": {
            "total_s": round(t_gen_end - t_start, 2),
            "generation_s": round(t_gen_end - t_gen, 2),
            "per_step_s": per_step,
            "steps_observed": step_times[-1][2] if step_times else None,
        },
        "memory": {**time_report, **mem, "flags": mem_flags},
        "system": sysinfo.system_summary(),
        "output": {"file": out_mp4.name, "sha256": sha256_of(out_mp4), "bytes": out_mp4.stat().st_size, **vinfo},
        "command": [_redact(x, paths) for x in engine_cmd],
        "tag": p.tag,
        "job": _rel_job(job, paths),
    }
    if chain:
        trace["chain"] = chain
    if cast_res:
        trace["characters"] = cast_res["trace"]
        if leak is not None:
            trace["characters"]["sheet_check"] = leak
        if identity is not None:
            trace["characters"]["identity"] = identity
        elif chain and any(sg.get("identity") for sg in chain["segments"]):
            from ascv2 import faceid

            try:  # 2.3.2: identidad del vídeo unido (la curva completa, para la vista del resultado)
                trace["characters"]["identity"] = faceid.video_identity(out_mp4, chain["cast_ids"], st["fps"],
                                                                        cancel=cancel)
            except Exception as e:  # noqa: BLE001
                trace["characters"]["identity"] = {"error": str(e)[:200]}
        trace["prompt"]["scene"] = scene_text  # descripción de la escena (mejorada si se pidió) antes del plan
        if p.characters.get("comprobar"):
            from ascv2 import cast_pipeline

            try:
                trace["characters"]["check"] = cast_pipeline.check(job, out_mp4, p.characters, emit, fps=st["fps"],
                                                                     cancel=cancel)
            except Exception as e:  # noqa: BLE001 - la comprobación nunca hace perder el vídeo
                trace["characters"]["check"] = {"error": str(e)[:300]}
    config.write_json_atomic(job / "video.json", trace)

    # 4) 2.1 · Audio propio / narración y subtítulos (el motor ya terminó: su memoria está libre)
    from ascv2 import postaudio

    if postaudio.wanted(p.audio, p.subtitles):
        if cancel.is_set():
            raise GenerationCancelled("Generación cancelada")
        try:
            final = postaudio.process(job, out_mp4.name, p.audio, p.subtitles, emit, cancel)
        except Exception as e:  # noqa: BLE001 - el vídeo del motor ya está guardado
            if cancel.is_set():
                raise GenerationCancelled("Generación cancelada") from e
            final = {"error": str(e)[:500]}
            emit({"phase": "audio", "log": f"No se pudo añadir el audio o los subtítulos: {e}"})
        trace["final"] = final
        trace["params"]["audio"] = _audio_params_for_trace(p.audio)
        trace["params"]["subtitles"] = p.subtitles
        config.write_json_atomic(job / "video.json", trace)

    # 5) Exportaciones pedidas (redes sociales, edición…): un fallo aquí no pierde el vídeo
    if p.exports:
        from ascv2 import export as exporter

        for i, eid in enumerate(dict.fromkeys(p.exports), 1):
            if cancel.is_set():
                break
            emit({"phase": "export", "message": f"Exportando {eid} ({i}/{len(p.exports)})…"})
            try:
                exporter.export_video(job, eid, st["aspect"])
            except Exception as e:  # noqa: BLE001
                emit({"phase": "export", "log": f"No se pudo exportar {eid}: {e}"})
                err = {"id": eid, "error": str(e)[:300]}
                exporter.update_trace(job, lambda t, err=err: t.setdefault("export_errors", []).append(err))
        trace = config.read_json(job / "video.json") or trace
    emit({"phase": "done", "message": "Vídeo listo", "job_dir": str(job), "trace": trace})
    return trace


def _run_engine(engine, cmd: list[str], env: dict, job: Path, logf, emit, cancel: threading.Event,
                prefix: str = "") -> tuple[int, list[str], list[tuple[float, int, int]]]:
    """Ejecuta un comando del motor (con el envoltorio de memoria) y vuelca su salida al registro."""
    full_cmd = monitor.keep_awake_wrapper() + monitor.time_wrapper() + cmd
    logf.write("$ " + " ".join(full_cmd) + "\n")
    logf.flush()
    step_times: list[tuple[float, int, int]] = []
    tail: list[str] = []
    rc = -1
    proc = subprocess.Popen(full_cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            env=env, cwd=str(job), start_new_session=True, bufsize=1,
                            encoding="utf-8", errors="replace")
    with _LIVE_LOCK:
        _LIVE.add(proc)
    killer = threading.Thread(target=_watch_cancel, args=(proc, cancel), daemon=True)
    killer.start()
    assert proc.stdout is not None
    try:
        for raw in _iter_output(proc.stdout):
            line = _ANSI.sub("", raw).rstrip()
            if not line:
                continue
            logf.write(line + "\n")
            tail.append(line)
            if len(tail) > 400:
                del tail[:200]
            pr = engine.parse_progress(line)
            if pr:
                step, total = pr
                if not step_times or step_times[-1][1:] != (step, total):
                    step_times.append((time.time(), step, total))
                emit({"phase": "generate", "step": step, "total": total, "line": (prefix + line)[-200:]})
            elif not monitor.is_time_report_line(line):
                emit({"phase": "generate", "line": (prefix + line)[-200:]})
        rc = proc.wait()
    finally:
        if proc.poll() is None:
            _kill(proc)
        with _LIVE_LOCK:
            _LIVE.discard(proc)
    return rc, tail, step_times


def _identity(req: GenRequest, video: Path, cancel: threading.Event, tail: int = 0) -> dict | None:
    """2.3.2 · Parecido de la cara con las referencias a lo largo del vídeo (``ascv2/faceid.py``)."""
    if not req.extra.get("face_guard"):
        return None
    from ascv2 import faceid

    try:
        return faceid.video_identity(video, list(req.extra.get("cast_ids") or []), req.fps, cancel=cancel, tail=tail)
    except Exception as e:  # noqa: BLE001 - la medida nunca hace perder el vídeo
        return {"error": str(e)[:200]}


def _identity_bad(ident: dict | None) -> bool:
    """¿Algún personaje con cara visible no parece la misma persona (mediana < umbral de SFace)?"""
    from ascv2 import faceid

    if not ident or ident.get("error"):
        return False
    return any(c.get("median") is not None and c["median"] < faceid.SAME_ID_COS
               for c in (ident.get("characters") or {}).values())


def _attempt_key(leak: dict | None, ident: dict | None) -> tuple:
    """Para elegir entre dos intentos: menos fotogramas de hoja y, a igualdad, cara más parecida."""
    from ascv2 import faceid

    return ((leak or {}).get("frames") or 0, -faceid.score(ident) if ident and not ident.get("error") else 0.0)


def _guard(engine, req: GenRequest, env: dict, job: Path, logf, emit, cancel: threading.Event,
           video: Path, tail: list[str], step_times: list, prefix: str = "",
           id_tail: int = 0) -> tuple[dict | None, dict | None]:
    """2.3.1/2.3.2 · Revisión del resultado: ¿se ve la hoja de referencia? (2.3.1) ¿sigue siendo la misma cara?
    (2.3.2, con «Vigilar la cara»). Si falla algo, se repite una vez con otra semilla y se queda el mejor
    intento: menos fotogramas de hoja y, a igualdad, cara más parecida. Devuelve (hoja, identidad)."""
    leak = None
    if req.extra.get("sheet"):
        try:
            leak = longvideo.check_sheet_leak(video, Path(req.extra["sheet"]), req.fps)
        except Exception as e:  # noqa: BLE001 - el detector nunca hace perder el vídeo
            leak = {"error": str(e)[:200]}
    ident = _identity(req, video, cancel, id_tail)
    bad_leak = bool(leak and leak.get("leak"))
    bad_id = _identity_bad(ident)
    reasons = (["hoja"] if bad_leak else []) + (["cara"] if bad_id else [])
    if not reasons or cancel.is_set() or not req.extra.get("leak_retry", True):
        if bad_leak:
            emit({"phase": "generate", "log": f"{prefix}Aviso: la hoja de referencia aparece en el vídeo "
                  f"({leak['frames']} fotogramas, desde el segundo {leak['seconds'][0][0] if leak.get('seconds') else 0:.1f})."})
        if bad_id:
            emit({"phase": "generate", "log": f"{prefix}Aviso: la cara se aleja del personaje "
                  f"({'; '.join(ident['verdict']['lines'])})"})
        return (None if leak is None else {**leak, "retried": False, "reason": reasons}), ident
    why = " y ".join({"hoja": f"la hoja de referencia aparece en el vídeo ({leak['frames']} fotogramas)" if bad_leak else "",
                      "cara": "la cara no se parece lo bastante al personaje"}[r] for r in reasons)
    emit({"phase": "generate", "message": f"{prefix}{why[0].upper() + why[1:]}: se repite con otra semilla…",
          "step": 0, "total": None})
    first = video.with_name(video.stem + "_intento1.mp4")
    video.replace(first)
    seed2 = (req.seed + 7919) % (2**31 - 1)
    req2 = GenRequest(**{**req.__dict__, "seed": seed2, "output": video, "extra": dict(req.extra)})
    rc, tail2, st2 = _run_engine(engine, engine.command(req2), env, job, logf, emit, cancel, prefix)
    tail.extend(tail2)
    step_times.extend(st2)
    if cancel.is_set():
        raise GenerationCancelled("Generación cancelada")
    if rc != 0 or not video.exists() or video.stat().st_size == 0:
        first.replace(video)
        return ({**(leak or {}), "retried": True, "retry_failed": True, "reason": reasons}, ident)
    leak2 = None
    if req.extra.get("sheet"):
        try:
            leak2 = longvideo.check_sheet_leak(video, Path(req.extra["sheet"]), req.fps)
        except Exception as e:  # noqa: BLE001
            leak2 = {"error": str(e)[:200]}
    ident2 = _identity(req, video, cancel, id_tail)
    if _attempt_key(leak2, ident2) > _attempt_key(leak, ident):  # el primero era mejor
        video.replace(video.with_name(video.stem + "_reintento.mp4"))
        first.replace(video)
        return ({**(leak or {}), "retried": True, "retry": leak2, "kept": "primero", "seed_used": req.seed,
                 "reason": reasons}, {**(ident or {}), "retry": ident2} if ident else ident)
    first.replace(first.with_name(video.stem + "_con_hoja.mp4") if bad_leak else first)
    return ({**(leak2 or {}), "retried": True, "first": leak, "kept": "reintento", "seed_used": seed2,
             "reason": reasons}, {**(ident2 or {}), "first": ident} if ident2 else ident2)


def _leak_guard(engine, req: GenRequest, env: dict, job: Path, logf, emit, cancel: threading.Event,
                video: Path, tail: list[str], step_times: list, prefix: str = "") -> dict | None:
    """Compatibilidad (2.3.1): solo el resultado de la hoja."""
    return _guard(engine, req, env, job, logf, emit, cancel, video, tail, step_times, prefix)[0]


HANDOFF_WINDOW = 9  # 2.3.2: fotogramas finales entre los que se elige el relevo (≤ 8 se recortan)


def _run_ic_chain(engine, req: GenRequest, env: dict, job: Path, logf, emit, cancel: threading.Event) -> dict:
    """2.3.1 · Vídeo largo con la hoja: tramos de 121 fotogramas encadenados (``ascv2/longvideo.py``)."""
    n, total = longvideo.chain_layout(req.frames)
    prompts = list(req.extra.get("chain_prompts") or [req.prompt] * n)
    if len(prompts) != n:
        prompts = (prompts + [prompts[-1]] * n)[:n]
    segs: list[Path] = []
    info: list[dict] = []
    commands: list[list[str]] = []
    tail_all: list[str] = []
    steps_all: list = []
    start = req.image
    context: list = []
    ends: list = []
    for k in range(n):
        if cancel.is_set():
            raise GenerationCancelled("Generación cancelada")
        last = k == n - 1
        out = job / f"tramo_{k + 1}.mp4"
        sreq = GenRequest(**{**req.__dict__, "image": start, "prompt": prompts[k], "output": out,
                             "frames": longvideo.SEG_FRAMES, "seed": (req.seed + k) % (2**31 - 1),
                             "end_image": req.end_image if last else None,
                             # 2.3.2: del segundo tramo en adelante el relevo es ancla (continuidad del plano)
                             "extra": {**req.extra, "context_frames": context,
                                       "start_anchor": req.extra.get("start_anchor", True) or k > 0}})
        prefix = f"[tramo {k + 1}/{n}] "
        emit({"phase": "generate", "message": f"Generando el tramo {k + 1} de {n} "
              f"({longvideo.SEG_FRAMES / req.fps:.0f} s, con la hoja de referencia)…", "step": 0, "total": None,
              "job_dir": str(job), "segment": k + 1, "segments": n})
        cmd = engine.command(sreq)
        commands.append(cmd)
        logf.write(f"\n# --- tramo {k + 1}/{n} ---\n")
        rc, tail, st = _run_engine(engine, cmd, env, job, logf, emit, cancel, prefix)
        tail_all.extend(tail)
        steps_all.extend(st)
        if cancel.is_set():
            raise GenerationCancelled("Generación cancelada")
        if rc != 0 or not out.exists() or out.stat().st_size == 0:
            hint = _diagnose("\n".join(tail[-80:]))
            raise GenerationError(f"El motor terminó con error en el tramo {k + 1} de {n} (código {rc}). {hint} "
                                  f"Registro: {job / 'log.txt'}")
        leak, ident = _guard(engine, sreq, env, job, logf, emit, cancel, out, tail_all, steps_all, prefix,
                             id_tail=0 if last else HANDOFF_WINDOW)
        segs.append(out)
        end_i = None
        if not last:
            # 2.3.2 · Relevo: entre los últimos fotogramas, el de cara más parecida (sin caras medidas, el último).
            # El tramo se recorta ahí y el siguiente empieza exactamente en ese fotograma.
            end_i = longvideo.SEG_FRAMES - 1
            if ident and not ident.get("error") and ident.get("tail"):
                from ascv2 import faceid

                end_i = faceid.handoff_index(ident, ident.get("frames") or longvideo.SEG_FRAMES, HANDOFF_WINDOW)
            ends.append(end_i if end_i < longvideo.SEG_FRAMES - 1 else None)
        else:
            ends.append(None)
        info.append({"file": out.name, "frames": longvideo.SEG_FRAMES if end_i is None else end_i + 1,
                     "seed": leak.get("seed_used", sreq.seed) if leak else sreq.seed, "prompt": prompts[k],
                     "start_image": Path(start).name, "context": [Path(c[0]).name for c in context],
                     "start_anchor": bool(sreq.extra.get("start_anchor", True)),
                     "end_image": Path(req.end_image).name if last and req.end_image else None, "sheet_check": leak,
                     "identity": _identity_brief(ident), "handoff_frame": end_i})
        if not last:
            name = "ultimo" if end_i == longvideo.SEG_FRAMES - 1 else "relevo"
            start = longvideo.extract_frame(out, end_i, job / f"tramo_{k + 1}_{name}.png")
            ctx = longvideo.extract_frame(out, end_i - longvideo.CONTEXT_BACK, job / f"tramo_{k + 1}_contexto.png")
            context = [[str(ctx), -longvideo.CONTEXT_BACK, 1.0]]
    emit({"phase": "generate", "message": f"Uniendo {n} tramos…", "step": 0, "total": None})
    joined = longvideo.concat(segs, req.output, req.fps, ends)
    frames_out = sum((e + 1 if e is not None else longvideo.SEG_FRAMES) for e in ends) - (n - 1)
    return {"segments": info, "joined": {**joined, "frames": frames_out, "planned_frames": total},
            "commands": commands, "tail": tail_all, "step_times": steps_all, "prompts": prompts,
            "cast_ids": list(req.extra.get("cast_ids") or [])}


def _identity_brief(ident: dict | None) -> dict | None:
    """Identidad de un tramo sin la curva ni los últimos fotogramas (la traza no necesita tanto)."""
    if not ident:
        return None
    if ident.get("error"):
        return {"error": ident["error"]}
    return {"verdict": ident.get("verdict"),
            "characters": {k: {x: v.get(x) for x in ("median", "p10", "with_face", "samples", "face_h_median")}
                           for k, v in (ident.get("characters") or {}).items()}}


def _external_audio(p: "GenParams") -> bool | str:
    """Qué sonido debe pedir la mejora: narración propia (silencio), diálogo del planificador o el del motor."""
    if p.audio:
        return True
    if p.characters:
        # Con voz de LTX el planificador escribe el diálogo: no pedir «solo sonido ambiente leve»
        return "dialogue" if p.characters.get("voz") == "ltx" and p.characters.get("dialogo") else True
    return False


_ENGINE_EXTRA = ("pipeline", "segments", "audio", "sheet", "ic_lora", "ic_topology", "ic_sampler", "leak_retry",
                 "chain_prompts")


def _extra_for_trace(req_extra: dict, job: Path, user_extra: dict) -> dict:
    """Lo que hace falta para regenerar: extra del usuario + vía y ficheros de personajes (relativos al job)."""
    out = dict(user_extra)
    for k in _ENGINE_EXTRA:
        v = req_extra.get(k)
        if v is None:
            continue
        if k in ("audio", "sheet"):
            v = Path(v).name  # están dentro del job
        if k == "ic_lora":
            v = "@ltx25-ingredients"
        out[k] = v
    return out


def _audio_params_for_trace(audio: dict | None) -> dict | None:
    """Parámetros de audio sin rutas absolutas (el fichero se copia dentro del job)."""
    if not audio:
        return None
    a = {k: v for k, v in audio.items() if k != "file"}
    if audio.get("file"):
        a["file_name"] = Path(audio["file"]).name
    return a


def _rel_job(job: Path, paths) -> str:
    from ascv2 import projects_dirs

    try:
        return projects_dirs.job_id(job)
    except ValueError:
        return str(job)


def _engine_software(engine_name: str) -> dict:
    pk = manifest.engine_packages()
    if engine_name in ("wan5b", "fastwan", "wan14b"):
        return {"package": "mlx-video", **pk.get("mlx-video", {})}
    if engine_name == "ltx":
        return {"package": "ltx-2-mlx", **pk.get("ltx-2-mlx", {})}
    return {"package": "ascv2-demo", "version": __version__}


def _redact(arg: str, paths) -> str:
    """Rutas relativas a ASCV2/ en el JSON (portátil entre Macs)."""
    s = str(arg)
    root = str(paths.root)
    return s.replace(root, "${ASCV2_ROOT}") if root in s else s


def _per_step(step_times: list[tuple[float, int, int]]) -> float | None:
    if len(step_times) < 2:
        return None
    # pasos del último bucle (el de mayor total visto al final)
    last_total = step_times[-1][2]
    pts = [(t, s) for t, s, tot in step_times if tot == last_total]
    if len(pts) < 2 or pts[-1][1] == pts[0][1]:
        return None
    return round((pts[-1][0] - pts[0][0]) / (pts[-1][1] - pts[0][1]), 3)


def _diagnose(tail: str) -> str:
    low = tail.lower()
    if "out of memory" in low or "insufficient memory" in low or "metal::malloc" in low or "killed" in low:
        return ("Parece falta de memoria: baja la resolución o los fotogramas, usa q4/int4, cierra otras apps "
                "o amplía el límite de memoria de la GPU.")
    if "no such file" in low and "safetensors" in low:
        return "Faltan ficheros del modelo: verifica el modelo en el Gestor de modelos."
    if "401" in low or "403" in low or "gated" in low:
        return "El modelo exige aceptar la licencia y un token de Hugging Face."
    if "ffprobe not found" in low or "ffmpeg not found" in low:
        return ("Falta ffprobe/ffmpeg para el motor: cierra y vuelve a abrir ASCV2 (2.2.2 o posterior lo prepara "
                "solo en runtime/bin) y repite.")
    if "modulenotfounderror" in low:
        return "El entorno del motor está incompleto: el gestor lo reparará al reintentar."
    return ""


# Procesos de motor vivos (cada uno en su propia sesión): hay que pararlos explícitamente al cerrar
# ASCV2, porque la señal SIGHUP de cerrar la ventana de Terminal no les llega.
_LIVE: set[subprocess.Popen] = set()
_LIVE_LOCK = threading.Lock()


def kill_all_engines() -> int:
    """Detiene todos los motores en marcha (al cerrar ASCV2 o al actualizar). Devuelve cuántos."""
    with _LIVE_LOCK:
        procs = [p for p in _LIVE if p.poll() is None]
    for proc in procs:
        _kill(proc)
    return len(procs)


def _kill(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        return
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def _watch_cancel(proc: subprocess.Popen, cancel: threading.Event) -> None:
    while proc.poll() is None:
        if cancel.wait(0.5):
            _kill(proc)
            return


# --- regeneración y comparación (criterio de aceptación 3) --------------------------

def params_from_trace(trace_path: Path) -> GenParams:
    trace_path = Path(trace_path)
    t = config.read_json(trace_path)
    if not t:
        raise GenerationError(f"No se pudo leer {trace_path}")
    job = trace_path.parent
    pr = t["params"]
    extra = dict(pr.get("extra") or {})
    for k in ("audio", "sheet"):
        if extra.get(k):
            extra[k] = str(job / Path(extra[k]).name)
    if extra.get("ic_lora") == "@ltx25-ingredients":
        from ascv2 import cast_pipeline

        ing = cast_pipeline.INGREDIENTS_ID
        extra["ic_lora"] = (str(manifest.model_path(ing) / manifest.model(ing)["file"])
                            if manifest.is_installed(ing) else "@ltx25-ingredients")
    composed = ((t.get("characters") or {}).get("composed") or {})
    image_file = composed.get("inicio") or t["input_image"]["file"]
    end_file = composed.get("final")
    return GenParams(
        image=str(job / image_file),
        prompt=t["prompt"]["used"],
        prompt_is_final=True,
        engine=t["engine"],
        preset=t.get("preset", "draft"),
        model_id=(t.get("model") or {}).get("id"),
        width=pr["width"], height=pr["height"], frames=pr["frames"],
        steps=pr["steps"] if isinstance(pr.get("steps"), int) else None,
        guide_scale=pr.get("guide_scale"),
        seed=pr["seed"],
        negative_prompt=pr.get("negative_prompt"),
        fit_mode=pr.get("fit_mode", "auto"),
        end_image=(str(job / end_file) if end_file else
                   str(job / t["end_image"].replace("_prepared", "")) if t.get("end_image") else None),
        workflow=t.get("workflow", "i2v"),
        end_strength=pr.get("end_strength") or 1.0,
        aspect=pr.get("aspect") or "auto",
        mode=pr.get("mode"),
        low_ram=pr.get("low_ram"),
        extra=extra,
    )


def regenerate(trace_path: Path, on_progress: ProgressCB | None = None,
               cancel: threading.Event | None = None) -> dict:
    trace_path = Path(trace_path)
    original = config.read_json(trace_path)
    p = params_from_trace(trace_path)
    # La imagen final del primer job ya es la de entrada; el end_image se buscó por nombre.
    if p.end_image and not Path(p.end_image).exists():
        cands = list(trace_path.parent.glob("end.*"))
        p.end_image = str(cands[0]) if cands else None
    p.project = "regeneraciones"
    p.tag = f"regeneracion_de:{trace_path.parent.name}"
    from ascv2 import projects_dirs

    # Se guarda junto al original (predeterminada o carpeta propia). El audio y los subtítulos
    # no se vuelven a añadir: la regeneración compara solo la imagen (reproducibilidad).
    try:
        p.save_to = "propia" if projects_dirs.job_id(trace_path.parent).startswith(projects_dirs.CUSTOM_PREFIX) \
            else "predeterminada"
    except projects_dirs.ProjectsDirError:
        p.save_to = None
    new = generate(p, on_progress, cancel)

    new_job = projects_dirs.job_dir(new["job"])
    new["comparison_with_original"] = compare_videos(trace_path.parent / original["output"]["file"],
                                                     new_job / new["output"]["file"])
    config.write_json_atomic(new_job / "video.json", new)
    return new


def decode_frames(path: Path, width: int | None = None, height: int | None = None):
    import numpy as np

    info = monitor.video_info(path)
    w, h = width or info.get("width"), height or info.get("height")
    if not w or not h:
        raise GenerationError(f"No se pudo leer la resolución de {path}")
    r = subprocess.run([monitor.ffmpeg_exe(), "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "rgb24",
                        "-s", f"{w}x{h}", "-"], capture_output=True, check=True)
    arr = np.frombuffer(r.stdout, dtype=np.uint8)
    return arr.reshape(-1, h, w, 3)


def compare_videos(a: Path, b: Path) -> dict:
    """Identidad bit a bit y, si no lo son, diferencia por píxel y PSNR."""
    import numpy as np

    same_bytes = sha256_of(a) == sha256_of(b)
    fa, fb = decode_frames(a), decode_frames(b)
    n = min(len(fa), len(fb))
    if n == 0 or fa.shape[1:] != fb.shape[1:]:
        return {"identical_bytes": same_bytes, "comparable": False}
    d = np.abs(fa[:n].astype(np.int16) - fb[:n].astype(np.int16))
    mse = float((d.astype(np.float32) ** 2).mean())
    psnr = float("inf") if mse == 0 else 10 * np.log10(255.0**2 / mse)
    return {
        "identical_bytes": same_bytes,
        "identical_pixels": bool(d.max() == 0) and len(fa) == len(fb),
        "frames_compared": n,
        "max_abs_diff": int(d.max()),
        "mean_abs_diff": round(float(d.mean()), 4),
        "psnr_db": None if psnr == float("inf") else round(psnr, 2),
    }


def extract_last_frame(video: Path, dst: Path) -> Path:
    """Último fotograma de un clip → imagen inicial del siguiente (encadenar clips)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([monitor.ffmpeg_exe(), "-v", "error", "-y", "-sseof", "-0.25", "-i", str(video),
                    "-update", "1", "-frames:v", "1", str(dst)], check=True)
    if not dst.exists():
        frames = decode_frames(video)
        from PIL import Image

        Image.fromarray(frames[-1]).save(dst)
    return dst
