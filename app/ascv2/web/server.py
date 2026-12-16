"""Interfaz web local de ASCV2 (solo 127.0.0.1, en español, modo oscuro).

Seguridad (servidor local):
  * Solo escucha en 127.0.0.1: nadie fuera del Mac puede conectarse.
  * Comprueba la cabecera Host (evita ataques de «DNS rebinding»).
  * Toda petición que modifica algo exige la cabecera ``X-ASCV2: 1`` y, si el
    navegador envía Origin, que sea la propia interfaz. Una web externa no puede
    añadir esa cabecera sin una verificación previa (CORS) que este servidor no
    concede, así que no puede lanzar acciones aunque conozca el puerto.
"""

from __future__ import annotations

import hashlib
import subprocess
import os
import re
import math
import secrets
import shutil
import signal
import socket
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any

from starlette.concurrency import run_in_threadpool
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image

from ascv2 import __version__, admin, config, controls, downloader, envs, keychain, manifest, setup_steps, sysinfo
from ascv2 import projects_dirs
from ascv2.bench import blind, decide, metrics, protocol
from ascv2.paths import get_paths
from ascv2.runner import GenerationError, GenParams, extract_last_frame, generate, resolved_settings
from ascv2.tasks import Task, manager

STATIC = Path(__file__).parent / "static"
MAX_UPLOAD = 60 * 1024 * 1024
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".heic"}
MAX_AUDIO = 200 * 1024 * 1024
HELP_DIR = Path(__file__).resolve().parents[2] / "help"

app = FastAPI(title="ASCV2", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
_PORT = {"value": 7861}
_DL_PROGRESS: dict[str, downloader.Progress] = {}


# --- seguridad ---------------------------------------------------------------------------

@app.middleware("http")
async def local_only(request: Request, call_next):
    host = (request.headers.get("host") or "").split(":")[0]
    if host not in ("127.0.0.1", "localhost"):
        return JSONResponse({"detail": "Host no permitido"}, status_code=403)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        if request.headers.get("x-ascv2") != "1":
            return JSONResponse({"detail": "Petición no permitida"}, status_code=403)
        origin = request.headers.get("origin")
        if origin and origin not in (f"http://127.0.0.1:{_PORT['value']}", f"http://localhost:{_PORT['value']}"):
            return JSONResponse({"detail": "Origen no permitido"}, status_code=403)
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["X-Frame-Options"] = "DENY"
    return resp


def _safe_in(base: Path, rel: str) -> Path:
    p = (base / rel).resolve()
    b = base.resolve()
    if p != b and b not in p.parents:
        raise HTTPException(400, "Ruta no válida")
    return p


def _job(job: str) -> Path:
    """Carpeta de un vídeo (predeterminada o carpeta propia, ``@propia/…``)."""
    try:
        return projects_dirs.job_dir(job)
    except projects_dirs.ProjectsDirError as e:
        raise HTTPException(400, str(e)) from e


def _task_or_404(tid: str) -> Task:
    t = manager().get(tid)
    if not t:
        raise HTTPException(404, "Tarea no encontrada")
    return t


# --- estado general --------------------------------------------------------------------------

@app.get("/api/ping")
def ping():
    return {"app": "ascv2", "version": __version__}


@app.get("/api/status")
def status():
    cfg = config.load()
    m = manifest.load_manifest()
    engs = {}
    for name, spec in manifest.engines().items():
        engs[name] = {
            "label": spec["label"], "available": manifest.engine_available(name),
            "model": manifest.engine_model(name), "models": spec.get("models", []),
            "capabilities": spec.get("capabilities", []), "presets": spec["presets"],
            "res_multiple": spec["res_multiple"], "frame_rule": spec["frame_rule"], "fps": spec.get("fps", 24),
            "controls": controls.control_specs(name), "max_frames": spec.get("max_frames"),
            "enabled": cfg.get("engines", {}).get(name, {}).get("enabled", True),
            "smoke_test": cfg.get("engines", {}).get(name, {}).get("smoke_test"),
        }
    return {
        "version": __version__, "first_run": not config.exists() or not cfg["wizard"]["completed"],
        "config": cfg, "engines": engs, "presets": m["presets"], "dev": manifest.dev_mode(),
        "root": str(get_paths().root), "is_mac": sysinfo.IS_MAC,
        "llm_installed": manifest.is_installed("prompt-llm"),
        "enhance": _enhance_status(),
        "active_tasks": [t.as_dict(0) for t in manager().active()],
        "queue": len(manager().pending("gpu")),
        "projects_dirs": projects_dirs.status(),
        "voices_models": _voices_models(),
        "characters_models": _characters_models(),
    }


def _characters_models() -> dict:
    from ascv2 import cast_pipeline, imagegen

    from ascv2 import faceid

    return {"flux": imagegen.available(), "ingredients": manifest.is_installed(cast_pipeline.INGREDIENTS_ID),
            "dino": manifest.is_installed("eval-dinov2"), "ltx25": manifest.is_installed("ltx25-q8"),
            "faceid": faceid.available()}


def _voices_models() -> dict:
    from ascv2 import voices

    return voices.models_status()


def _enhance_status() -> dict:
    from ascv2 import enhance

    return enhance.status()


@app.get("/api/formats")
def api_formats():
    from ascv2 import export

    return export.catalog()


@app.post("/api/config")
async def set_config(request: Request):
    body = await request.json()
    allowed = {"prompt_enhance", "enhance_backend", "seed_policy", "fixed_seed", "defaults", "engines",
               "default_exports", "default_aspect", "projects_location", "enhance_lang"}
    if "projects_location" in body and body["projects_location"] not in projects_dirs.LOCATIONS:
        raise HTTPException(400, "Ubicación no válida")
    if "enhance_lang" in body and body["enhance_lang"] not in ("en", "es"):
        raise HTTPException(400, "Idioma no válido")
    patch = {k: v for k, v in body.items() if k in allowed}
    return config.update(patch)


@app.post("/api/wizard")
async def wizard(request: Request):
    body = await request.json()
    cfg = config.load()
    if "step" in body:
        cfg["wizard"]["step"] = max(1, min(int(body["step"]), 7))
    if "package" in body:
        if body["package"] not in manifest.packages():
            raise HTTPException(400, "Paquete desconocido")
        cfg["package"] = body["package"]
        cfg["selected_models"] = manifest.package_models(body["package"], bool(body.get("with_llm")))
        cfg["prompt_enhance"] = bool(body.get("with_llm"))
    if "checks" in body:
        cfg["wizard"]["checks"] = body["checks"]
    if body.get("completed"):
        cfg["wizard"]["completed"] = True
        cfg["wizard"]["step"] = 7
    config.save(cfg)
    return cfg


# --- sistema -----------------------------------------------------------------------------------

@app.get("/api/system/checks")
def system_checks(package: str | None = None, with_llm: bool = False):
    """Sin prueba de velocidad: un GET no debe escribir en disco (lo podría disparar cualquier web)."""
    req = manifest.package_size_gb(package, with_llm) if package in manifest.packages() else None
    return sysinfo.run_checks(required_gb=req, speed_test=False)


@app.post("/api/system/checks")
async def system_checks_full(request: Request):
    """Comprobación completa con prueba de lectura del disco (POST: exige la cabecera X-ASCV2)."""
    b = await request.json()
    package, with_llm = b.get("package"), bool(b.get("with_llm"))
    req = manifest.package_size_gb(package, with_llm) if package in manifest.packages() else None
    return await run_in_threadpool(sysinfo.run_checks, req, True)


@app.post("/api/system/netspeed")
def net_speed():
    sp = downloader.network_speed_test(keychain.get_token())
    out = {"mb_s": sp, "packages": {}}
    for name in manifest.packages():
        gb = manifest.package_size_gb(name)
        out["packages"][name] = {"size_gb": gb, "eta_min": round(gb * 1000 / sp / 60) if sp else None}
    return out


@app.get("/api/packages")
def packages():
    out = {}
    for name, p in manifest.packages().items():
        ids = manifest.package_models(name)
        out[name] = {**p, "size_gb": manifest.package_size_gb(name), "size_gb_with_llm": manifest.package_size_gb(name, True),
                     "models": [{"id": m, **manifest.model(m), "installed": manifest.is_installed(m)} for m in ids]}
    return out


@app.get("/api/licenses")
def licenses(package: str | None = None, with_llm: bool = False):
    cfg = config.load()
    ids = manifest.package_models(package, with_llm) if package in manifest.packages() else (cfg.get("selected_models") or [])
    used: dict[str, list[str]] = {}
    gated = []
    for m in ids:
        spec = manifest.model(m)
        used.setdefault(spec["license"], []).append(spec["label"])
        if spec.get("gated"):
            gated.append({"id": m, "repo": spec["repo"], "label": spec["label"]})
    lic = manifest.licenses()
    return {"licenses": [{"id": k, **lic.get(k, {"name": k}), "models": v,
                          "accepted": k in cfg.get("licenses_accepted", {})} for k, v in used.items()],
            "gated": gated, "has_token": keychain.has_token()}


@app.post("/api/licenses/accept")
async def accept_licenses(request: Request):
    body = await request.json()
    cfg = config.load()
    for k in body.get("licenses", []):
        if k in manifest.licenses():
            cfg.setdefault("licenses_accepted", {})[k] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    config.save(cfg)
    return cfg["licenses_accepted"]


@app.get("/api/token")
def token_status():
    return {"has_token": keychain.has_token()}


@app.post("/api/token")
async def token_set(request: Request):
    body = await request.json()
    try:
        keychain.set_token(body.get("token", ""))
    except (ValueError, RuntimeError) as e:
        raise HTTPException(400, str(e)) from e
    return {"has_token": True}


@app.delete("/api/token")
def token_delete():
    keychain.delete_token()
    return {"has_token": False}


@app.post("/api/admin/gpu-limit")
async def gpu_limit(request: Request):
    body = await request.json()
    try:
        # Espera el diálogo de contraseña (hasta minutos): fuera del bucle de eventos.
        mb = await run_in_threadpool(admin.set_gpu_wired_limit, body.get("mb"))
    except admin.AdminError as e:
        raise HTTPException(400, str(e)) from e
    return {"mb": mb}


@app.post("/api/admin/prepare-disk")
def prepare_disk():
    try:
        return admin.prepare_disk()
    except admin.AdminError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/admin/reveal")
async def reveal(request: Request):
    body = await request.json()
    try:
        admin.reveal_in_finder(_job(body.get("job", "")))
    except admin.AdminError as e:
        raise HTTPException(400, str(e)) from e
    return {"ok": True}


@app.post("/api/shutdown")
def shutdown():
    def _bye():
        time.sleep(0.5)
        _stop_everything()
        os._exit(0)

    threading.Thread(target=_bye, daemon=True).start()
    return {"ok": True}


@app.get("/api/envs")
def envs_status():
    return envs.all_status()


# --- tareas ------------------------------------------------------------------------------------

def _task_view(t: Task) -> dict:
    d = t.as_dict()
    if t.kind == "download":
        d["progress"]["models"] = {m: p.as_dict() for m, p in _DL_PROGRESS.items() if m in t.progress.get("ids", [])}
    return d


@app.get("/api/tasks")
def tasks(kind: str | None = None):
    return [_task_view(t) for t in manager().list(kind)[:50]]


@app.get("/api/tasks/{tid}")
def task(tid: str):
    return _task_view(_task_or_404(tid))


@app.post("/api/tasks/{tid}/cancel")
def task_cancel(tid: str):
    return {"cancelled": manager().cancel(tid)}


# --- modelos -----------------------------------------------------------------------------------

@app.get("/api/models")
def models():
    lk = downloader.read_lock()["models"]
    out = []
    for mid, m in manifest.models().items():
        e = lk.get(mid) or {}
        out.append({"id": mid, **m, "installed": manifest.is_installed(mid), "status": e.get("status"),
                    "commit": e.get("commit"), "installed_at": e.get("installed_at"),
                    "size_bytes": e.get("size_bytes"), "license_info": manifest.licenses().get(m["license"])})
    return out


def _start_download(ids: list[str], refresh: bool = False) -> Task:
    ids = manifest.expand_requirements(ids)
    # No duplicar lo que ya se está descargando, pero sí encolar el resto (carril «io», uno a uno).
    busy: set[str] = set()
    last = None
    for t in manager().active("download"):
        busy |= set(t.progress.get("ids", []))
        last = t
    pending = [m for m in ids if m not in busy]
    if not pending and last is not None:
        return last
    ids = pending

    def run(task: Task):
        task.update(ids=ids)
        for mid in ids:
            if task.cancel.is_set():
                return None
            if manifest.is_installed(mid) and not refresh:
                prog = downloader.Progress(mid, state="done", message="Ya instalado")
                _DL_PROGRESS[mid] = prog
                continue
            prog = downloader.Progress(mid)
            _DL_PROGRESS[mid] = prog
            task.update(message=f"Descargando {manifest.model(mid)['label']}…", current=mid)
            try:
                downloader.download_model(mid, prog, task.cancel, refresh=refresh)
            except downloader.Cancelled:
                prog.state = "cancelled"
                return None
            except Exception as e:
                prog.state = "error"
                prog.message = str(e)
                raise
        task.update(message="Descargas completadas y verificadas")
        to_prepare = [m for m in ids if (downloader.read_lock()["models"].get(m) or {}).get("status") == "needs_prepare"]
        if to_prepare:  # p. ej. wan5b-q4-conv: convertir a MLX en cuanto termina la descarga
            _submit_prepare(to_prepare)
        return {"ids": ids}

    return manager().submit("download", f"Descarga de {len(ids)} modelo(s)", run, lane="io")


@app.post("/api/models/download")
async def models_download(request: Request):
    body = await request.json()
    ids = body.get("ids") or []
    if body.get("package"):
        ids = manifest.package_models(body["package"], bool(body.get("with_llm")))
    if not ids:
        raise HTTPException(400, "No hay modelos seleccionados")
    for m in ids:
        manifest.model(m)
    return _task_view(_start_download(ids, bool(body.get("refresh"))))


@app.post("/api/models/{mid}/verify")
def models_verify(mid: str):
    manifest.model(mid)

    def run(task: Task):
        bad = downloader.verify_model(mid, task.cancel, on_file=lambda f: task.update(message=f"Verificando {f}…"))
        if bad:
            downloader.mark_corrupt(mid, bad)
            raise RuntimeError(f"Ficheros dañados: {', '.join(bad)}. Pulsa Descargar para repararlos.")
        task.update(message="Todo correcto")
        return {"ok": True}

    return _task_view(manager().submit("verify", f"Verificar {mid}", run, lane="io"))


@app.delete("/api/models/{mid}")
def models_delete(mid: str):
    manifest.model(mid)
    if manager().active("download") or manager().active("generate"):
        raise HTTPException(409, "Espera a que terminen las descargas y generaciones en curso")
    return {"freed_bytes": downloader.remove_model(mid)}


@app.post("/api/prepare")
async def prepare(request: Request):
    body = await request.json()
    ids = list(body.get("ids") or config.load().get("selected_models") or
               [m for m in manifest.models() if manifest.lock()["models"].get(m)])
    # Incluir siempre los modelos descargados que esperan conversión (también los ocultos).
    ids += [m for m, e in manifest.lock()["models"].items() if e.get("status") == "needs_prepare" and m not in ids]
    return _task_view(_submit_prepare(ids))


def _submit_prepare(ids: list[str]) -> Task:
    def run(task: Task):
        task.update(ids=ids)
        return setup_steps.prepare(ids, log=lambda s: task.update(log=s, message=s[:120] if s.startswith("—") else None),
                                   cancel=task.cancel)

    return manager().submit("prepare", "Preparación de motores", run, lane="gpu")


@app.post("/api/smoke")
async def smoke(request: Request):
    body = await request.json()
    engines = body.get("engines") or setup_steps.installed_engines()

    def run(task: Task):
        results = {}
        for i, e in enumerate(engines, 1):
            if task.cancel.is_set():
                break
            task.update(message=f"Probando {manifest.engine(e)['label']} ({i}/{len(engines)})…", engine=e,
                        step=None, total=None)
            results[e] = setup_steps.smoke_test(e, lambda d: task.update(**{k: v for k, v in d.items() if k != "trace"}),
                                                task.cancel)
            task.update(results=results)
        return results

    return _task_view(manager().submit("smoke", "Prueba automática", run, lane="gpu"))


# --- imágenes y generación --------------------------------------------------------------------

def _uploads() -> Path:
    d = get_paths().projects / "_subidas"
    d.mkdir(parents=True, exist_ok=True)
    return d


async def _save_upload(file: UploadFile, dest_dir: Path, name: str | None = None) -> Path:
    ext = Path(file.filename or "").suffix.lower()
    if ext not in IMAGE_EXTS:
        raise HTTPException(400, "Formato no admitido: usa PNG, JPG, WEBP, TIFF o HEIC")
    data = await file.read()
    if len(data) > MAX_UPLOAD:
        raise HTTPException(400, "La imagen supera 60 MB")
    digest = hashlib.sha256(data).hexdigest()[:16]
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{name or digest}{ext}"
    dest.write_bytes(data)
    try:
        with Image.open(dest) as im:
            im.verify()
    except Exception as e:
        dest.unlink(missing_ok=True)
        raise HTTPException(400, "El archivo no es una imagen válida") from e
    return dest


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    p = await _save_upload(file, _uploads())
    with Image.open(p) as im:
        w, h = im.size
    return {"upload": p.name, "url": f"/files/_subidas/{p.name}", "width": w, "height": h}


def _upload_path(name: str | None) -> Path | None:
    if not name:
        return None
    p = _safe_in(_uploads(), name)
    if not p.exists():
        raise HTTPException(400, "La imagen ya no existe: súbela de nuevo")
    return p


def _params_from_body(b: dict, require_prompt: bool = True) -> GenParams:
    """Convierte la petición de la interfaz en GenParams (valida y da errores claros)."""
    img = _upload_path(b.get("upload"))
    if img is None:
        raise HTTPException(400, "Elige una imagen" if b.get("workflow") != "flf" else "Elige el fotograma inicial")
    characters = _characters_from_body(b.get("characters"), b.get("workflow") or "i2v")  # 2.3: también en el Estudio
    if require_prompt and not (b.get("prompt") or "").strip() and not characters:
        raise HTTPException(400, "Escribe qué quieres que pase en el vídeo")
    cfg = config.load()
    seed = b.get("seed")
    if seed in ("", None):
        seed = cfg["fixed_seed"] if cfg.get("seed_policy") == "fixed" else None

    def _num(v, f=int):
        if v in ("", None):
            return None
        try:
            n = f(v)
        except (TypeError, ValueError, OverflowError) as e:
            raise HTTPException(400, f"Valor no válido: {v}") from e
        if not math.isfinite(n):
            raise HTTPException(400, f"Valor no válido: {v}")
        return n

    guide = b.get("guide_scale")
    if guide not in ("", None) and not isinstance(guide, (int, float)):
        guide = str(guide)
    workflow = b.get("workflow") or "i2v"
    if workflow not in ("i2v", "flf"):
        raise HTTPException(400, "Flujo desconocido")
    exports = b.get("exports") or []
    if not isinstance(exports, list) or not all(isinstance(x, str) for x in exports):
        raise HTTPException(400, "Formatos de salida no válidos")
    known = {e["id"] for e in controls.formats()["exports"]}
    if any(x not in known for x in exports):
        raise HTTPException(400, "Formato de salida desconocido")
    backend = b.get("enhance_backend") or cfg.get("enhance_backend", "auto")
    lang = b.get("enhance_lang") or cfg.get("enhance_lang", "en")
    if lang not in ("en", "es"):
        raise HTTPException(400, "Idioma del texto mejorado no válido")
    fit = b.get("fit_mode", "auto")
    if fit not in ("auto", "crop", "pad"):
        raise HTTPException(400, "Ajuste no válido")
    end = _upload_path(b.get("end_upload")) if b.get("end_upload") else None
    if workflow == "flf" and end is None:
        raise HTTPException(400, "Elige el fotograma final")
    return GenParams(image=str(img), prompt=b.get("prompt") or "", engine=b.get("engine") or None,
                     preset=b.get("preset", "draft") if b.get("preset") in ("draft", "final") else "draft",
                     model_id=b.get("model") or None, width=_num(b.get("width")), height=_num(b.get("height")),
                     frames=_num(b.get("frames")), steps=_num(b.get("steps")), guide_scale=guide,
                     seed=_num(seed), negative_prompt=(b.get("negative_prompt") or "").strip() or None, fit_mode=fit,
                     enhance=bool(b.get("enhance")), enhance_backend=backend,
                     prompt_is_final=False,
                     end_image=str(end) if end else None, workflow=workflow,
                     end_strength=_num(b.get("end_strength"), float) or 1.0,
                     aspect=b.get("aspect") or "auto", resolution=b.get("resolution") or None,
                     duration_s=_num(b.get("duration_s"), float), exports=exports,
                     mode=b.get("mode") or None, low_ram=b.get("low_ram"),
                     audio=_audio_from_body(b.get("audio")), subtitles=_subs_from_body(b.get("subtitles")),
                     save_to=_save_to(b.get("save_to")), characters=characters, enhance_lang=lang)


def _characters_from_body(block, workflow: str = "i2v") -> dict | None:
    from ascv2 import cast_pipeline

    try:
        return cast_pipeline.validate(block, workflow)
    except cast_pipeline.CastError as e:
        raise HTTPException(400, str(e)) from e


def _save_to(v) -> str | None:
    if v in (None, ""):
        return None
    if v not in projects_dirs.LOCATIONS:
        raise HTTPException(400, "Ubicación de proyectos no válida")
    if v == "propia" and projects_dirs.custom_root() is None:
        raise HTTPException(400, "La carpeta propia de proyectos no está disponible: revísala en Ajustes")
    return v


def _purge_old(d: Path, max_age_s: float) -> None:
    """Borra ficheros sueltos más antiguos que *max_age_s* (subidas que nadie llegó a usar)."""
    import time as _t

    try:
        for f in d.iterdir():
            if f.is_file() and _t.time() - f.stat().st_mtime > max_age_s:
                f.unlink(missing_ok=True)
    except OSError:
        pass


def _num(v, default: float, what: str) -> float:
    if v in (None, ""):
        return default
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise HTTPException(400, f"Valor no válido para el {what}") from None
    if x != x or x in (float("inf"), float("-inf")):
        raise HTTPException(400, f"Valor no válido para el {what}")
    return x


def _audio_from_body(a) -> dict | None:
    """Audio del Estudio: fichero subido (``/api/upload-audio``) o narración con una voz guardada."""
    if not a or not isinstance(a, dict) or not a.get("source"):
        return None
    from ascv2 import voices

    out = {"mode": a.get("mode") if a.get("mode") in ("replace", "mix") else "replace",
           "fit": a.get("fit") if a.get("fit") in ("cut", "extend") else "extend",
           "volume": min(max(_num(a.get("volume"), 1.0, "volumen del audio"), 0.1), 2.0),
           "lang": a.get("lang") if a.get("lang") in ("es", "en") else "es"}
    if a["source"] == "file":
        f = _audio_upload_path(a.get("file"))
        return {**out, "source": "file", "file": str(f), "name": str(a.get("name") or f.name)[:120]}
    if a["source"] == "voice":
        text = (a.get("text") or "").strip()
        if not text:
            raise HTTPException(400, "Escribe el texto que debe leer la voz")
        if len(text) > voices.MAX_NARRATION_CHARS:
            raise HTTPException(400, f"La narración supera {voices.MAX_NARRATION_CHARS} caracteres")
        try:
            meta = voices.get_voice(a.get("voice") or "")
        except voices.VoiceError as e:
            raise HTTPException(400, str(e)) from e
        if not voices.models_status().get("tts-clone"):
            raise HTTPException(400, "Para narrar hace falta el modelo de voz Qwen3-TTS Base (pestaña Voces)")
        return {**out, "source": "voice", "voice": meta["id"], "text": text, "lang": meta.get("lang", "es")}
    raise HTTPException(400, "Origen de audio desconocido")


def _subs_from_body(sb) -> dict | None:
    if not sb or not isinstance(sb, dict) or not sb.get("source"):
        return None
    if sb["source"] not in ("auto", "text"):
        raise HTTPException(400, "Origen de subtítulos desconocido")
    text = (sb.get("text") or "").strip()
    if sb["source"] == "text" and not text:
        raise HTTPException(400, "Escribe el texto de los subtítulos")
    return {"source": sb["source"], "text": text[:5000], "burn": bool(sb.get("burn")),
            "lang": sb.get("lang") if sb.get("lang") in ("es", "en") else None}  # None: Whisper detecta el idioma


def _engine_for(p: GenParams) -> str:
    from ascv2.runner import resolve_engine

    name = resolve_engine(p)
    try:
        manifest.engine(name)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"Motor desconocido: {name}") from e
    return name


@app.post("/api/estimate")
async def api_estimate(request: Request):
    """Ajustes resultantes (tamaño, fotogramas, duración) y riesgo de memoria, sin generar."""
    b = await request.json()
    # El audio y los subtítulos no cambian el tamaño ni la duración del motor, y mientras el usuario
    # los rellena estarían incompletos: no se validan aquí (sí al generar).
    b = {k: v for k, v in b.items() if k not in ("audio", "subtitles")}
    p = _params_from_body(b, require_prompt=False)
    name = _engine_for(p)
    try:
        st = await run_in_threadpool(resolved_settings, p, name)
    except GenerationError as e:
        raise HTTPException(400, str(e)) from e
    return {"engine": name, **st}


@app.post("/api/generate")
async def api_generate(request: Request):
    b = await request.json()
    p = _params_from_body(b)
    name = _engine_for(p)
    if p.workflow == "flf" and "flf" not in manifest.engine(name).get("capabilities", []):
        raise HTTPException(400, "Este motor no admite «Fotograma a fotograma»: elige LTX-2.5 (recomendado) o Wan2.2 A14B "
                                 "(experimental)")
    if p.characters and "characters" not in manifest.engine(name).get("capabilities", []):
        raise HTTPException(400, "Los personajes necesitan el motor LTX: elígelo en «Motor» (o pulsa «Aplicar "
                                 "recomendaciones»)")
    try:  # errores de rango antes de encolar
        await run_in_threadpool(resolved_settings, p, name)
    except GenerationError as e:
        raise HTTPException(400, str(e)) from e
    if p.characters:  # la vía (Ingredients exige LTX-2.5…) se comprueba antes de esperar en la cola
        from ascv2 import cast_pipeline

        try:
            cast_pipeline.choose_pipeline(p.characters, manifest.engine_model(name, p.model_id) if name != "demo" else "ltx25-demo")
        except cast_pipeline.CastError as e:
            raise HTTPException(400, str(e)) from e

    def run(task: Task):
        return _with_release(task, lambda: generate(p, lambda d: task.update(**d), task.cancel))

    label = "Fotograma a fotograma" if p.workflow == "flf" else name
    title = f"{label}: {(p.prompt or _cast_title(p))[:50]}"
    meta = {"workflow": p.workflow, "engine": name, "prompt": (p.prompt or _cast_title(p))[:300], "preset": p.preset,
            "characters": [c["id"] for c in (p.characters or {}).get("cast", [])],
            "image_url": f"/files/_subidas/{Path(p.image).name}", "save_to": p.save_to or projects_dirs.location_default(),
            "audio": (p.audio or {}).get("source"), "subtitles": bool(p.subtitles),
            "duration_s": p.duration_s, "aspect": p.aspect}
    return _task_view(manager().submit("generate", title, run, lane="gpu", meta=meta))


def _cast_title(p: GenParams) -> str:
    from ascv2 import characters as chars

    names = []
    for c in (p.characters or {}).get("cast", []):
        try:
            names.append(chars.get(c["id"])["name"])
        except chars.CharacterError:
            pass
    return ("con " + ", ".join(names)) if names else ""


def _with_release(task: Task, fn):
    """Ejecuta un trabajo de la GPU y, pase lo que pase, libera la memoria antes del siguiente."""
    from ascv2 import memrelease

    res = None
    try:
        res = fn()
        return res
    finally:
        try:
            rel = memrelease.release(lambda d: task.update(**d))
            if isinstance(res, dict) and res.get("job"):
                res["memory_release"] = rel
                vj = projects_dirs.job_dir(res["job"]) / "video.json"
                if vj.exists():
                    t = config.read_json(vj) or {}
                    t["memory_release"] = rel
                    config.write_json_atomic(vj, t)
        except Exception:  # noqa: BLE001 - nunca impide terminar el trabajo
            pass


def _vlm_image(path: Path | None) -> str | None:
    """Copia PNG reducida (≤ 1024 px) para el modelo de visión: menos tokens y HEIC legible."""
    if path is None:
        return None
    from ascv2.preprocess import _load_rgb

    out = _uploads() / "_vlm" / f"{path.stem}.png"
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        img = _load_rgb(path)
        img.thumbnail((1024, 1024))
        img.save(out, "PNG")
    return str(out)


@app.get("/api/skills")
def api_skills():
    """Skills de mejora del texto (una por motor) para la interfaz."""
    from ascv2 import enhance as enh

    return {"skills": enh.list_skills()}


@app.get("/api/skills/{skill_id}")
def api_skill(skill_id: str):
    from ascv2 import enhance as enh

    if skill_id not in enh.SKILL_IDS:
        raise HTTPException(404, "Skill desconocida")
    sk = enh.load_skill(skill_id)
    md = (enh.skills_dir() / skill_id / "SKILL.md").read_text(encoding="utf-8")
    body = md.split("\n---", 1)[-1] if md.startswith("---") else md
    return {"id": skill_id, "nombre": sk.get("nombre"), "resumen": sk.get("resumen"), "markdown": body.strip(),
            "base": sk.get("base"), "system_prompt": enh.system_prompt(skill_id, True, 5.0, False)}


@app.post("/api/enhance")
async def api_enhance(request: Request):
    b = await request.json()
    from ascv2 import enhance as enh
    from ascv2.runner import resolve_engine

    workflow = b.get("workflow") or "i2v"
    engine = b.get("engine") or None
    if engine is None:
        engine = resolve_engine(GenParams(image="", prompt="", preset=b.get("preset", "draft")))
    if workflow == "flf":
        engine = "ltx"
    images = [x for x in (await run_in_threadpool(_vlm_image, _upload_path(b.get("upload"))),
                          await run_in_threadpool(_vlm_image, _upload_path(b.get("end_upload")))) if x]
    backend = b.get("backend") or config.load().get("enhance_backend", "auto")
    try:
        # El modelo local puede tardar: se ejecuta en un hilo para no congelar el servidor.
        dur = b.get("duration_s")
        dur = float(dur) if isinstance(dur, (int, float)) and 0 < float(dur) < 120 else None
        lang = b.get("lang") or config.load().get("enhance_lang", "en")
        text, info = await run_in_threadpool(enh.enhance, b.get("prompt", ""), backend, engine,
                                             b.get("model") or None, workflow, images, dur,
                                             bool(b.get("external_audio")), lang if lang in ("en", "es") else "en")
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"No se pudo mejorar el texto: {e}") from e
    return {"prompt": text, "info": info}


@app.post("/api/export")
async def api_export(request: Request):
    """Exporta un vídeo ya generado a uno o varios formatos (tarea en segundo plano)."""
    b = await request.json()
    job = _job(b.get("job", ""))
    if not (job / "video.json").exists():
        raise HTTPException(404, "No encontrado")
    ids = b.get("formats") or []
    known = {e["id"] for e in controls.formats()["exports"]}
    if not ids or not isinstance(ids, list) or any(not isinstance(x, str) or x not in known for x in ids):
        raise HTTPException(400, "Elige al menos un formato válido")
    aspect = b.get("aspect")
    if aspect is not None and (not isinstance(aspect, str) or aspect not in controls.aspects()):
        raise HTTPException(400, "Proporción desconocida")
    from ascv2 import export

    def run(task: Task):
        done = []
        for i, fid in enumerate(ids, 1):
            if task.cancel.is_set():
                break
            task.update(message=f"Exportando {fid} ({i}/{len(ids)})…")
            done.append(export.export_video(job, fid, aspect))
        task.update(message="Exportación terminada")
        return {"exports": done, "job": b.get("job")}

    return _task_view(manager().submit("export", f"Exportar {b.get('job')}", run, lane="cpu"))


# --- proyectos ---------------------------------------------------------------------------------

def _job_entry(vjson: Path) -> dict | None:
    t = config.read_json(vjson)
    if not t:
        return None
    rel = projects_dirs.job_id(vjson.parent)
    final = t.get("final") or {}
    vfile = final["file"] if final.get("file") and (vjson.parent / final["file"]).exists() else t["output"]["file"]
    return {
        "location": "propia" if rel.startswith(projects_dirs.CUSTOM_PREFIX) else "predeterminada",
        "final": final or None, "subtitles_url": (f"/files/{rel}/{final['subtitles']['file']}"
                                                  if (final.get("subtitles") or {}).get("file") else None),
        "job": str(rel), "created_at": t.get("created_at"), "engine": t.get("engine"), "preset": t.get("preset"),
        "prompt": (t.get("prompt") or {}).get("original"), "prompt_used": (t.get("prompt") or {}).get("used"),
        "seed": (t.get("params") or {}).get("seed"),
        "size": f"{t['params']['width']}×{t['params']['height']}" if t.get("params") else "",
        "frames": (t.get("params") or {}).get("frames"), "time_s": (t.get("timing") or {}).get("total_s"),
        "peak_memory_bytes": (t.get("memory") or {}).get("peak_footprint_bytes") or (t.get("memory") or {}).get("max_rss_bytes"),
        "pressure_max": (t.get("memory") or {}).get("pressure_max"),
        "video_url": f"/files/{rel}/{vfile}", "json_url": f"/files/{rel}/video.json",
        "engine_video_url": f"/files/{rel}/{t['output']['file']}",
        "image_url": f"/files/{rel}/{t['input_image']['prepared_file']}",
        "comparison": t.get("comparison_with_original"), "has_audio": (t.get("output") or {}).get("has_audio"),
        "workflow": t.get("workflow", "i2v"), "duration_s": (t.get("params") or {}).get("duration_s"),
        "aspect": (t.get("params") or {}).get("aspect"),
        "end_image_url": f"/files/{rel}/{t['end_image']}" if t.get("end_image") else None,
        "exports": [{**e, "url": f"/files/{rel}/{e['file']}"} for e in t.get("exports", [])],
        "enhancer": ((t.get("prompt") or {}).get("enhancer") or {}).get("backend"),
    }


@app.get("/api/projects")
def projects(limit: int = 200, include_bench: bool = False):
    files = []
    for loc, root in projects_dirs.roots():
        if not root.exists():
            continue
        files += [p for p in root.glob("**/video.json")
                  if loc != "predeterminada" or include_bench or "benchmark" not in p.relative_to(root).parts[:1]]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return [e for e in (_job_entry(f) for f in files[:limit]) if e]


@app.delete("/api/projects/{job:path}")
def project_delete(job: str):
    p = _job(job)
    if not (p / "video.json").exists():
        raise HTTPException(404, "No encontrado")
    shutil.rmtree(p)
    return {"deleted": job}


@app.post("/api/projects/regenerate")
async def project_regenerate(request: Request):
    b = await request.json()
    trace = _job(b.get("job", "")) / "video.json"
    if not trace.exists():
        raise HTTPException(404, "No encontrado")
    from ascv2.runner import regenerate

    def run(task: Task):
        return _with_release(task, lambda: regenerate(trace, lambda d: task.update(**d), task.cancel))

    wf = ((config.read_json(trace) or {}).get("params") or {}).get("workflow") or "i2v"
    return _task_view(manager().submit("generate", f"Regenerar {b.get('job')}", run, lane="gpu",
                                       meta={"workflow": wf}))


@app.post("/api/projects/lastframe")
async def project_lastframe(request: Request):
    b = await request.json()
    job = _job(b.get("job", ""))
    t = config.read_json(job / "video.json")
    if not t:
        raise HTTPException(404, "No encontrado")
    name = f"ultimo_{hashlib.sha256(str(job).encode()).hexdigest()[:12]}.png"
    out = extract_last_frame(job / t["output"]["file"], _uploads() / name)
    with Image.open(out) as im:
        w, h = im.size
    return {"upload": out.name, "url": f"/files/_subidas/{out.name}", "width": w, "height": h,
            "prompt": t["prompt"]["original"]}


# --- evaluación (Etapa 5) ----------------------------------------------------------------------

@app.get("/api/bench")
def bench_status():
    protocol.init_testset()
    return {"testset": protocol.testset_status(), "runs": protocol.list_runs(),
            "matrix_default": protocol.default_matrix(),
            "available_engines": setup_steps.installed_engines(), "seeds": protocol.protocol()["seeds"]}


@app.post("/api/bench/image")
async def bench_image(item: str = Form(...), file: UploadFile = File(...)):
    ids = {it["id"] for it in protocol.protocol()["items"]}
    if item not in ids:
        raise HTTPException(400, "Elemento desconocido")
    d = protocol.init_testset()
    tmp = await _save_upload(file, d / "_tmp", name=item)
    try:
        # Se normaliza a PNG (HEIC, TIFF, BMP… también se ven en el navegador y las encuentra el plan)
        from ascv2.preprocess import _load_rgb

        img = await run_in_threadpool(_load_rgb, tmp)
        for old in d.glob(f"{item}.*"):
            old.unlink()
        out = d / f"{item}.png"
        await run_in_threadpool(img.save, out, "PNG")
    finally:
        shutil.rmtree(d / "_tmp", ignore_errors=True)
    return {"image": out.name}


@app.post("/api/bench/plan")
async def bench_plan(request: Request):
    b = await request.json()
    runs = protocol.plan(b.get("matrix"), b.get("seeds"), b.get("kinds"), b.get("items"))
    return {"count": len(runs), "runs": runs[:300]}


@app.post("/api/bench/run")
async def bench_run(request: Request):
    b = await request.json()
    if b.get("run"):
        run_dir = _safe_in(protocol.runs_dir(), b["run"])
    else:
        runs = protocol.plan(b.get("matrix"), b.get("seeds"), b.get("kinds"), b.get("items"))
        if not runs:
            raise HTTPException(400, "No hay nada que generar: sube las imágenes y comprueba que hay motores instalados.")
        name = (b.get("name") or "").strip() or None
        if name and not re.fullmatch(r"[\w-]{1,64}", name):
            raise HTTPException(400, "Nombre no válido: usa letras, números, guiones o guiones bajos")
        try:
            run_dir = protocol.create_run(runs, name)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e

    def run(task: Task):
        task.update(run=run_dir.name)
        return protocol.execute(run_dir, lambda d: task.update(**{k: v for k, v in d.items() if k != "trace"}),
                                task.cancel)

    return _task_view(manager().submit("bench", f"Evaluación {run_dir.name}", run, lane="gpu"))


@app.post("/api/bench/metrics")
async def bench_metrics(request: Request):
    b = await request.json()
    run_dir = _safe_in(protocol.runs_dir(), b.get("run", ""))

    def run(task: Task):
        task.update(run=run_dir.name)
        return metrics.compute(run_dir, lambda d: task.update(**d), task.cancel)

    return _task_view(manager().submit("metrics", f"Métricas {run_dir.name}", run, lane="gpu"))


@app.get("/api/bench/blind")
def bench_blind(run: str, rater: str):
    run_dir = _safe_in(protocol.runs_dir(), run)
    if not rater.strip():
        raise HTTPException(400, "Indica tu nombre")
    return blind.queue_for(run_dir, rater)


@app.post("/api/bench/rate")
async def bench_rate(request: Request):
    b = await request.json()
    run_dir = _safe_in(protocol.runs_dir(), b.get("run", ""))
    try:
        return blind.rate(run_dir, b.get("rater", ""), b.get("anon", ""), int(b.get("adherence", 0)),
                          int(b.get("quality", 0)), b.get("notes", ""))
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/bench/report")
async def bench_report(request: Request):
    b = await request.json()
    run_dir = _safe_in(protocol.runs_dir(), b.get("run", ""))
    res = decide.report(run_dir)
    res["markdown"] = (run_dir / "informe.md").read_text(encoding="utf-8")
    res["csv_url"] = f"/files/benchmark/runs/{run_dir.name}/tabla.csv"
    res["md_url"] = f"/files/benchmark/runs/{run_dir.name}/informe.md"
    if b.get("apply"):
        dd = res["decision"]
        res["defaults"] = protocol.set_defaults((dd.get("draft") or {}).get("engine"),
                                                (dd.get("final") or {}).get("engine"))
    return res


# --- estáticos ---------------------------------------------------------------------------------
# --- 2.1 · audio del Estudio --------------------------------------------------------------------

def _audio_dir() -> Path:
    d = _uploads() / "_audio"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _audio_upload_path(name: str | None) -> Path:
    if not name:
        raise HTTPException(400, "Elige un audio")
    p = _safe_in(_audio_dir(), name)
    if not p.exists():
        raise HTTPException(400, "El audio ya no existe: súbelo de nuevo")
    return p


async def _save_audio(file: UploadFile, dest_dir: Path) -> tuple[Path, dict]:
    from ascv2 import monitor, postaudio

    ext = Path(file.filename or "").suffix.lower()
    if ext not in postaudio.AUDIO_EXTS:
        raise HTTPException(400, "Formato de audio no admitido: usa WAV, MP3, M4A, AAC, FLAC, OGG o AIFF")
    data = await file.read()
    if len(data) > MAX_AUDIO:
        raise HTTPException(400, "El audio supera 200 MB")
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{hashlib.sha256(data).hexdigest()[:16]}{ext}"
    dest.write_bytes(data)
    info = await run_in_threadpool(monitor.video_info, dest)
    if info.get("has_audio") and not info.get("duration_s"):
        # Las grabaciones WebM del micrófono (MediaRecorder de Chrome) no llevan la duración en la
        # cabecera: se pasan a WAV (sin pérdidas) para poder medirlas y usarlas.
        wav = dest.with_name(dest.stem + "_pcm.wav")
        r = await run_in_threadpool(lambda: subprocess.run(
            [monitor.ffmpeg_exe(), "-y", "-hide_banner", "-loglevel", "error", "-i", str(dest), "-vn",
             "-c:a", "pcm_s16le", str(wav)], capture_output=True, text=True))
        if r.returncode == 0 and wav.is_file():
            dest.unlink(missing_ok=True)
            dest = wav
            info = await run_in_threadpool(monitor.video_info, dest)
    if not info.get("duration_s") or not info.get("has_audio"):
        dest.unlink(missing_ok=True)
        raise HTTPException(400, "El archivo no contiene audio legible")
    return dest, info


@app.post("/api/upload-audio")
async def upload_audio(file: UploadFile = File(...)):
    p, info = await _save_audio(file, _audio_dir())
    return {"audio": p.name, "url": f"/files/_subidas/_audio/{p.name}", "name": file.filename,
            "duration_s": info.get("duration_s")}


# --- 2.1 · cola de la GPU ------------------------------------------------------------------------

@app.get("/api/queue")
def queue_list():
    m = manager()
    running = [t.as_dict(5) for t in m.list() if t.lane == "gpu" and t.state == "running"]
    waiting = [t.as_dict(0) for t in m.pending("gpu")]
    recent = [t.as_dict(0) for t in m.list() if t.lane == "gpu" and t.state in ("done", "error", "cancelled")][:15]
    return {"running": running, "waiting": waiting, "recent": recent}


@app.post("/api/queue/{tid}/move")
async def queue_move(tid: str, request: Request):
    b = await request.json()
    if b.get("where") not in ("up", "down", "first", "last"):
        raise HTTPException(400, "Movimiento no válido")
    if not manager().move(tid, b["where"]):
        raise HTTPException(400, "Ese trabajo ya no está esperando en la cola")
    return queue_list()


# --- 2.1 · carpeta de proyectos ------------------------------------------------------------------

@app.get("/api/settings/projects")
def settings_projects():
    return projects_dirs.status()


@app.post("/api/settings/projects")
async def settings_projects_set(request: Request):
    b = await request.json()
    cfg = config.load()
    if "custom" in b:
        if b["custom"] in (None, ""):
            cfg["projects_dir"] = None
            cfg["projects_location"] = "predeterminada"
        else:
            try:
                cfg["projects_dir"] = str(projects_dirs.validate_custom(str(b["custom"])))
            except projects_dirs.ProjectsDirError as e:
                raise HTTPException(400, str(e)) from e
    if "location" in b:
        if b["location"] not in projects_dirs.LOCATIONS:
            raise HTTPException(400, "Ubicación no válida")
        if b["location"] == "propia" and not cfg.get("projects_dir"):
            raise HTTPException(400, "Primero elige tu carpeta propia")
        cfg["projects_location"] = b["location"]
    config.save(cfg)
    return projects_dirs.status()


@app.post("/api/settings/choose-folder")
async def choose_folder(request: Request):
    """Abre el selector de carpetas de macOS (el servidor corre en el propio Mac del usuario)."""
    if not sysinfo.IS_MAC:
        raise HTTPException(400, "El selector de carpetas solo está disponible en macOS: escribe la ruta")
    try:
        b = await request.json()
    except Exception:  # noqa: BLE001 - cuerpo vacío: selector de proyectos
        b = {}
    what = "tus avatares" if isinstance(b, dict) and b.get("para") == "avatares" else "tus proyectos"
    script = f'POSIX path of (choose folder with prompt "Elige la carpeta donde ASCV2 guardará {what}")'
    r = await run_in_threadpool(lambda: subprocess.run(["osascript", "-e", script], capture_output=True, text=True,
                                                       timeout=600))
    if r.returncode != 0:
        return {"path": None, "cancelled": True}
    return {"path": r.stdout.strip().rstrip("/") or None, "cancelled": False}


@app.get("/files/@propia/{path:path}")
def custom_files(path: str):
    root = projects_dirs.custom_root()
    if root is None:
        raise HTTPException(404, "La carpeta propia no está disponible")
    p = _safe_in(root, path)
    if not p.is_file():
        raise HTTPException(404, "No encontrado")
    return FileResponse(p)


# --- 2.1 · voces ---------------------------------------------------------------------------------

def _voice_err(e: Exception) -> HTTPException:
    return HTTPException(400, str(e))


@app.get("/api/voices")
def voices_list():
    from ascv2 import voices

    return {"voices": voices.list_voices(), "presets": voices.presets(), "models": voices.models_status(),
            "env_ready": envs.is_ready("tts")}


@app.post("/api/voices/clone")
async def voices_clone(name: str = Form(""), lang: str = Form("es"), gender: str = Form(""),
                       ref_text: str = Form(""), consent: str = Form(""), file: UploadFile = File(...)):
    from ascv2 import voices

    if consent not in ("1", "true", "on", "si", "sí"):
        raise HTTPException(400, "Confirma que tienes permiso de la persona cuya voz vas a clonar")
    if lang not in voices.LANGS:
        raise HTTPException(400, "Idioma no admitido")
    if not voices.models_status().get("tts-clone"):
        raise HTTPException(400, "Para clonar voces hace falta el modelo Qwen3-TTS Base (descárgalo arriba)")
    if not ref_text.strip() and not voices.models_status().get("stt-whisper"):
        raise HTTPException(400, "Escribe lo que se dice en la grabación o instala Whisper para transcribirla solo")
    subidas = get_paths().voices / "_subidas"
    _purge_old(subidas, 24 * 3600)  # grabaciones de clonaciones canceladas antes de empezar
    src, _info = await _save_audio(file, subidas)

    def run(task: Task):
        try:
            v = voices.clone_voice(name, lang, gender, src, ref_text, True, lambda m: task.update(message=m),
                                   task.cancel)
        finally:
            src.unlink(missing_ok=True)
        return {"voice": v}

    return _task_view(manager().submit("voice", f"Clonar voz «{name or 'Mi voz'}»",
                                       lambda t: _with_release(t, lambda: run(t)), lane="gpu",
                                       meta={"voice_op": "clone", "prompt": name}))


@app.post("/api/voices/design")
async def voices_design(request: Request):
    from ascv2 import voices

    b = await request.json()
    if not isinstance(b, dict):
        raise HTTPException(400, "Petición no válida")
    for k in ("replace", "preset", "instruct", "name", "lang", "gender", "sample"):
        if b.get(k) is not None and not isinstance(b.get(k), str):
            raise HTTPException(400, f"Valor no válido en «{k}»")
    if not voices.models_status().get("tts-design"):
        raise HTTPException(400, "Para crear voces hace falta el modelo Qwen3-TTS VoiceDesign (descárgalo arriba)")
    pid = b.get("preset") or None
    try:
        label = voices.preset(pid)["name"] if pid else (b.get("name") or "Voz")
    except voices.VoiceError as e:
        raise _voice_err(e) from e
    if b.get("replace"):  # «Volver a crear»: se descarta el borrador anterior
        try:
            if voices.get_voice(b["replace"]).get("draft"):
                voices.delete_voice(b["replace"])
        except voices.VoiceError:
            pass

    def run(task: Task):
        v = voices.design_voice(pid, instruct=b.get("instruct"), name=b.get("name"), lang=b.get("lang"),
                                gender=b.get("gender"), sample=b.get("sample"),
                                log=lambda m: task.update(message=m), cancel=task.cancel)
        return {"voice": v}

    return _task_view(manager().submit("voice", f"Crear voz «{label}»", lambda t: _with_release(t, lambda: run(t)),
                                       lane="gpu", meta={"voice_op": "design", "prompt": label}))


@app.post("/api/voices/{vid}/keep")
def voices_keep(vid: str):
    from ascv2 import voices

    try:
        return voices.keep_voice(vid)
    except voices.VoiceError as e:
        raise _voice_err(e) from e


@app.post("/api/voices/{vid}/rename")
async def voices_rename(vid: str, request: Request):
    from ascv2 import voices

    b = await request.json()
    try:
        return voices.rename_voice(vid, b.get("name", ""))
    except voices.VoiceError as e:
        raise _voice_err(e) from e


@app.post("/api/voices/{vid}/preview")
async def voices_preview(vid: str, request: Request):
    from ascv2 import voices

    b = await request.json()
    try:
        meta = voices.get_voice(vid)
    except voices.VoiceError as e:
        raise _voice_err(e) from e
    if not voices.models_status().get("tts-clone"):
        raise HTTPException(400, "Para escuchar la voz hace falta el modelo Qwen3-TTS Base")

    def run(task: Task):
        return voices.preview(vid, b.get("text"), lambda m: task.update(message=m), task.cancel)

    return _task_view(manager().submit("voice", f"Probar voz «{meta.get('name')}»",
                                       lambda t: _with_release(t, lambda: run(t)), lane="gpu",
                                       meta={"voice_op": "preview", "prompt": meta.get("name")}))


@app.delete("/api/voices/{vid}")
def voices_delete(vid: str):
    from ascv2 import voices

    try:
        voices.delete_voice(vid)
    except voices.VoiceError as e:
        raise _voice_err(e) from e
    return {"deleted": vid}


@app.get("/voces/{vid}/{name}")
def voices_file(vid: str, name: str):
    from ascv2 import voices

    if name not in ("ref.wav", "prueba.wav"):
        raise HTTPException(404, "No encontrado")
    try:
        p = voices.voice_dir(vid) / name
    except voices.VoiceError as e:
        raise HTTPException(404, "No encontrado") from e
    if not p.is_file():
        raise HTTPException(404, "No encontrado")
    return FileResponse(p, media_type="audio/wav", headers={"Cache-Control": "no-store"})


# --- 2.2 · personajes (Fotograma a fotograma) --------------------------------------------------

def _char_err(e: Exception) -> HTTPException:
    msg = str(e)
    return HTTPException(404 if "no existe" in msg else 400, msg)


async def _json_dict(request: Request) -> dict:
    b = await request.json()
    if not isinstance(b, dict):
        raise HTTPException(400, "Petición no válida")
    return b


@app.get("/api/characters")
def characters_list():
    from ascv2 import cast_pipeline, scene_plan
    from ascv2 import characters as chars

    try:
        lst, err = chars.list_characters(), None
    except chars.CharacterError as e:  # carpeta propia de avatares desconectada: la pestaña sigue funcionando
        lst, err = [], str(e)
    return {"characters": lst, "folder": chars.folder_status(), "folder_error": err, "catalog": chars.catalog(),
            "models": _characters_models(), "entradas": scene_plan.ENTRADAS, "voice_modes": scene_plan.VOICE_MODES,
            "identity_modes": scene_plan.IDENTITY_MODES, "topologies": cast_pipeline.TOPOLOGIES,
            "samplers": cast_pipeline.SAMPLERS, "starts": cast_pipeline.STARTS,
            "strength": {"default": cast_pipeline.DEFAULT_LORA_STRENGTH, "min": cast_pipeline.LORA_STRENGTH_MIN,
                         "max": cast_pipeline.LORA_STRENGTH_MAX}}


# --- 2.2.1 · carpeta fija de avatares -----------------------------------------------------------------

@app.get("/api/characters/folder")
def characters_folder():
    from ascv2 import characters as chars

    return chars.folder_status()


@app.post("/api/characters/folder")
async def characters_folder_set(request: Request):
    from ascv2 import characters as chars

    b = await _json_dict(request)
    try:
        return await run_in_threadpool(chars.set_folder, b.get("custom") or None, bool(b.get("copy", True)))
    except chars.CharacterError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/characters/folder/open")
def characters_folder_open():
    """Muestra la carpeta de avatares en el Finder (el servidor corre en el Mac del usuario)."""
    from ascv2 import characters as chars

    if not sysinfo.IS_MAC:
        raise HTTPException(400, "Solo disponible en macOS")
    try:
        d = chars.library()
    except chars.CharacterError as e:
        raise HTTPException(400, str(e)) from e
    subprocess.run(["open", str(d)], capture_output=True, timeout=30)
    return {"ok": True, "path": str(d)}


@app.post("/api/characters")
async def characters_create(request: Request):
    from ascv2 import characters as chars

    b = await _json_dict(request)
    try:
        return chars.create(b)
    except chars.CharacterError as e:
        raise _char_err(e) from e


@app.post("/api/characters/plan")
async def characters_plan(request: Request):
    """Vista previa del plan de la escena (tramos, tiempos, estilo de interacción) sin generar."""
    from ascv2 import cast_pipeline
    from ascv2 import characters as chars

    b = await _json_dict(request)
    try:
        block = cast_pipeline.validate(b.get("characters"), "flf" if b.get("workflow", "flf") == "flf" else "i2v")
    except cast_pipeline.CastError as e:
        raise HTTPException(400, str(e)) from e
    if not block:
        raise HTTPException(400, "Elige al menos un personaje")
    est = {k: v for k, v in b.items() if k not in ("characters", "audio", "subtitles")}
    est["workflow"] = "flf" if b.get("workflow", "flf") == "flf" else "i2v"
    p = _params_from_body(est, require_prompt=False)
    name = _engine_for(p)
    try:
        st = await run_in_threadpool(resolved_settings, p, name)
    except GenerationError as e:
        raise HTTPException(400, str(e)) from e
    model_id = manifest.engine_model(name, p.model_id) if name != "demo" else None
    try:
        pl = cast_pipeline.plan_for(block, b.get("prompt") or "", st["frames"] / st["fps"], st["frames"], st["fps"],
                                    model_id, width=st["width"], height=st["height"])
    except (cast_pipeline.CastError, chars.CharacterError) as e:
        raise HTTPException(400, str(e)) from e
    return {"plan": pl, "frames": st["frames"], "duration_s": st["duration_s"], "model": model_id}


# --- 2.3 · fidelidad de personajes: recomendaciones y composición con vista previa -----------------

def _lenient_block(raw) -> dict:
    """Bloque de personajes sin las validaciones que impiden aconsejar (p. ej. voces sin modelo)."""
    raw = raw if isinstance(raw, dict) else {}
    cast = [c for c in (raw.get("cast") or []) if isinstance(c, dict) and c.get("id")][:8]
    return {"cast": [{"id": str(c["id"])} for c in cast], "voz": raw.get("voz") or "ninguna",
            "identidad": raw.get("identidad") or "auto", "integrar": bool(raw.get("integrar")),
            "comprobar": bool(raw.get("comprobar")), "topologia": raw.get("topologia") or "single",
            "vestuario": bool(raw.get("vestuario", True)), "muestreador": raw.get("muestreador") or "cfgpp",
            "reintentar": bool(raw.get("reintentar", True)), "inicio": raw.get("inicio") or "imagen",
            "fuerza": raw.get("fuerza"), "vigilar": bool(raw.get("vigilar"))}


@app.post("/api/characters/recommend")
async def characters_recommend(request: Request):
    """Opciones recomendadas para un personaje fiel (se marcan con ★ en la interfaz; el usuario elige)."""
    from ascv2 import fidelity

    b = await _json_dict(request)
    est = {k: v for k, v in b.items() if k not in ("characters", "audio", "subtitles")}
    if not est.get("upload"):
        raise HTTPException(400, "Elige una imagen")
    p = _params_from_body(est, require_prompt=False)
    name = _engine_for(p)
    try:
        st = await run_in_threadpool(resolved_settings, p, name)
    except GenerationError as e:
        raise HTTPException(400, str(e)) from e
    model_id = manifest.engine_model(name, p.model_id) if name != "demo" else None
    return fidelity.recommend(workflow=p.workflow, engine=name, model_id=model_id, st=st,
                              block=_lenient_block(b.get("characters")), composed=bool(b.get("composed")))


@app.post("/api/characters/compose")
async def characters_compose(request: Request):
    """Estudio: coloca uno o varios personajes en la imagen con FLUX.2 (≈1 MP) y devuelve la vista previa.

    La imagen compuesta se guarda como una subida más: si te convence, el Estudio la usa como imagen del
    vídeo; si no, pide otra versión (otra semilla) o vuelve a la original.
    """
    from ascv2 import cast_pipeline, imagegen

    b = await _json_dict(request)
    src = _upload_path(b.get("upload"))
    if src is None:
        raise HTTPException(400, "Elige primero una imagen")
    if not imagegen.available():
        raise HTTPException(400, "Hace falta FLUX.2 [klein] 4B (Gestor de modelos, ≈16 GB, sin cuenta)")
    cast = b.get("cast") or []
    if not isinstance(cast, list) or not cast:
        raise HTTPException(400, "Elige al menos un personaje")
    est = {k: v for k, v in b.items() if k in ("upload", "engine", "preset", "aspect", "resolution", "fit_mode",
                                               "width", "height")}
    est["workflow"] = "i2v"
    p = _params_from_body(est, require_prompt=False)
    name = _engine_for(p)
    try:
        st = await run_in_threadpool(resolved_settings, p, name)
    except GenerationError as e:
        raise HTTPException(400, str(e)) from e
    seed = b.get("seed")
    seed = int(seed) if isinstance(seed, int) and 0 <= seed < 2**31 else int(time.time()) % 2**31
    stem = Path(src.name).stem.split("__con_")[0][:60]
    out = _uploads() / f"{stem}__con_personajes_{seed}.png"

    def run(task: Task):
        try:
            info = cast_pipeline.compose_preview(src, cast, out, width=st["width"], height=st["height"],
                                                 fit_mode=p.fit_mode, seed=seed,
                                                 emit=lambda d: task.update(**{k: v for k, v in d.items()
                                                                               if k in ("message", "log")}),
                                                 cancel=task.cancel)
        except cast_pipeline.CastError as e:
            raise RuntimeError(str(e)) from e
        return {**info, "upload": out.name, "url": f"/files/_subidas/{out.name}", "original": src.name}

    try:  # errores claros antes de encolar
        for c in cast:
            from ascv2 import characters as chars

            m = chars.get(str((c or {}).get("id") or ""))
            if not m.get("refs"):
                raise HTTPException(400, f"«{m['name']}» no tiene imágenes de referencia")
    except Exception as e:  # noqa: BLE001
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(400, str(e)) from e
    return _task_view(manager().submit("compose", "Añadir personaje a la imagen",
                                       lambda t: _with_release(t, lambda: run(t)), lane="gpu",
                                       meta={"kind": "compose", "prompt": "personaje en la imagen"}))


@app.get("/api/characters/{cid}")
def characters_get(cid: str):
    from ascv2 import characters as chars

    try:
        return chars.public(chars.get(cid))
    except chars.CharacterError as e:
        raise _char_err(e) from e


@app.post("/api/characters/{cid}")
async def characters_update(cid: str, request: Request):
    from ascv2 import characters as chars

    b = await _json_dict(request)
    try:
        return chars.update(cid, b)
    except chars.CharacterError as e:
        raise _char_err(e) from e


@app.delete("/api/characters/{cid}")
def characters_delete(cid: str):
    from ascv2 import characters as chars

    try:
        chars.delete(cid)
    except chars.CharacterError as e:
        raise _char_err(e) from e
    return {"deleted": cid}


@app.post("/api/characters/{cid}/refs")
async def characters_add_ref(cid: str, view: str = Form("frontal"), file: UploadFile = File(...)):
    from ascv2 import characters as chars

    try:
        meta = chars.get(cid)
    except chars.CharacterError as e:
        raise _char_err(e) from e
    if not meta.get("consent"):
        raise HTTPException(400, "Marca primero en la ficha que tienes permiso para usar la imagen "
                                 "(si es una persona real) y guarda")
    tmp = get_paths().characters / "_subidas"
    _purge_old(tmp, 24 * 3600)
    src = await _save_upload(file, tmp, name=secrets.token_hex(8))  # nombre único: subidas simultáneas
    try:
        return await run_in_threadpool(chars.add_reference, cid, src, view)
    except chars.CharacterError as e:
        raise _char_err(e) from e
    finally:
        src.unlink(missing_ok=True)


@app.post("/api/characters/{cid}/refs/{name}")
async def characters_ref_view(cid: str, name: str, request: Request):
    from ascv2 import characters as chars

    b = await _json_dict(request)
    try:
        chars.ref_path(cid, name)
        return chars.set_reference_view(cid, name, str(b.get("view") or ""))
    except chars.CharacterError as e:
        raise _char_err(e) from e


@app.delete("/api/characters/{cid}/refs/{name}")
def characters_ref_delete(cid: str, name: str):
    from ascv2 import characters as chars

    try:
        chars.ref_path(cid, name)
        return chars.remove_reference(cid, name)
    except chars.CharacterError as e:
        raise _char_err(e) from e


@app.post("/api/characters/{cid}/advice")
async def characters_advice(cid: str, request: Request):
    """Consejo de referencias para unos usos concretos (sin guardar)."""
    from ascv2 import characters as chars

    b = await _json_dict(request)
    usos = b.get("usos")
    if usos is not None and (not isinstance(usos, list) or any(u not in chars.USES for u in usos)):
        raise HTTPException(400, "Usos no válidos")
    try:
        return chars.advise(chars.get(cid), usos)
    except chars.CharacterError as e:
        raise _char_err(e) from e


@app.post("/api/characters/{cid}/generate")
async def characters_generate(cid: str, request: Request):
    """FLUX.2 [klein]: retrato desde la descripción (``kind=retrato``) o vistas que faltan (``kind=vistas``)."""
    from ascv2 import characters as chars
    from ascv2 import imagegen

    b = await _json_dict(request)
    try:
        meta = chars.get(cid)
    except chars.CharacterError as e:
        raise _char_err(e) from e
    if not imagegen.available():
        raise HTTPException(400, "Hace falta FLUX.2 [klein] 4B (Gestor de modelos, ≈16 GB, sin cuenta)")
    kind = b.get("kind")
    seed = b.get("seed")
    seed = int(seed) if isinstance(seed, int) and 0 <= seed < 2**31 else int(time.time()) % 2**31
    if kind == "retrato":
        if not (meta.get("aspecto") or meta.get("aspecto_en")):
            raise HTTPException(400, "Escribe primero el aspecto del personaje")

        def run(task: Task):
            return {"character": imagegen.create_portrait(cid, seed, lambda m: task.update(message=m), task.cancel)}
        title = f"Retrato de «{meta['name']}»"
    elif kind == "vistas":
        views = b.get("views") or chars.advise(meta)["missing_views"]
        if not isinstance(views, list) or not views or any(v not in chars.VIEWS for v in views):
            raise HTTPException(400, "No hay vistas que crear")
        if not meta.get("refs"):
            raise HTTPException(400, "Sube o crea primero una imagen del personaje")

        def run(task: Task):
            return {"character": imagegen.complete_views(cid, views, seed, lambda m: task.update(message=m),
                                                         task.cancel)}
        title = f"Vistas de «{meta['name']}»"
    else:
        raise HTTPException(400, "Tipo de generación desconocido")
    return _task_view(manager().submit("character", title, lambda t: _with_release(t, lambda: run(t)), lane="gpu",
                                       meta={"character": cid, "kind": kind, "prompt": meta["name"]}))


@app.post("/api/characters/{cid}/faces")
async def characters_faces(cid: str):
    """2.3.2 · Analiza las caras del avatar (YuNet + SFace): misma persona en todas las fotos y recorte de la cara
    para la hoja. Va en la cola de la CPU (no usa la GPU)."""
    from ascv2 import characters as chars
    from ascv2 import faceid

    try:
        meta = chars.get(cid)
    except chars.CharacterError as e:
        raise _char_err(e) from e
    if not faceid.available():
        raise HTTPException(400, "Descarga «Identidad facial (YuNet + SFace)» en el Gestor de modelos (39 MB)")
    if not meta.get("refs"):
        raise HTTPException(400, "Sube primero un primer plano frontal")

    def run(task: Task):
        try:
            res = faceid.analyze_character(cid, lambda d: task.update(**{k: v for k, v in d.items()
                                                                        if k in ("message", "log")}), task.cancel)
            return {"character": chars.public(chars.get(cid)), "result": res}
        except faceid.FaceIDError as e:
            raise RuntimeError(str(e)) from e
    return _task_view(manager().submit("faces", f"Caras de «{meta['name']}»", run, lane="cpu",
                                       meta={"character": cid, "kind": "faces", "prompt": meta["name"]}))


@app.post("/api/characters/{cid}/kit")
async def characters_kit(cid: str, request: Request):
    """2.3.2 · Kit de identidad para vídeo: crea con FLUX.2 las vistas del giro que faltan (dos versiones por
    vista, se queda la más parecida si «Identidad facial» está instalada) y analiza las caras."""
    from ascv2 import characters as chars
    from ascv2 import imagegen

    b = await _json_dict(request)
    try:
        meta = chars.get(cid)
    except chars.CharacterError as e:
        raise _char_err(e) from e
    kit = chars.kit_status(meta)
    if kit["missing"] and not imagegen.available():
        raise HTTPException(400, "Hace falta FLUX.2 [klein] 4B (Gestor de modelos, ≈16 GB, sin cuenta) para crear "
                                 "las vistas que faltan")
    if "frontal" in kit["missing"]:
        raise HTTPException(400, "Falta el primer plano frontal: súbelo antes de completar el kit")
    room = chars.MAX_REFS - len(meta.get("refs") or [])
    if len(kit["missing"]) > room:
        raise HTTPException(400, f"Faltan {len(kit['missing'])} vistas y solo caben {room} imágenes más (máximo "
                                 f"{chars.MAX_REFS}): borra las que sobren")
    seed = b.get("seed")
    seed = int(seed) if isinstance(seed, int) and 0 <= seed < 2**31 else int(time.time()) % 2**31

    def run(task: Task):
        try:
            return {"character": imagegen.complete_kit(cid, seed, lambda m: task.update(message=m), task.cancel)}
        except imagegen.ImageGenError as e:
            raise RuntimeError(str(e)) from e
    return _task_view(manager().submit("character", f"Kit de identidad de «{meta['name']}»",
                                       lambda t: _with_release(t, lambda: run(t)), lane="gpu",
                                       meta={"character": cid, "kind": "kit", "prompt": meta["name"]}))


@app.get("/personajes/{cid}/{name}")
def characters_file(cid: str, name: str):
    from ascv2 import characters as chars

    try:
        p = chars.ref_path(cid, name)
    except chars.CharacterError as e:
        raise HTTPException(404, "No encontrado") from e
    if not p.is_file():
        raise HTTPException(404, "No encontrado")
    return FileResponse(p, media_type="image/png", headers={"Cache-Control": "no-store"})


# --- 2.1 · actualizar desde un ZIP -------------------------------------------------------------

_UPDATE: dict[str, Any] = {}


@app.post("/api/update/upload")
async def update_upload(file: UploadFile = File(...)):
    from ascv2 import updater

    if not (file.filename or "").lower().endswith(".zip"):
        raise HTTPException(400, "Elige el fichero .zip de la nueva versión")
    tmp = updater.update_dir() / "_subida.zip"
    size = 0
    with open(tmp, "wb") as out:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > updater.MAX_ZIP:
                out.close()
                tmp.unlink(missing_ok=True)
                raise HTTPException(400, "El fichero es demasiado grande para ser una actualización de ASCV2")
            out.write(chunk)
    try:
        info = await run_in_threadpool(updater.stage, tmp)
    except updater.UpdateError as e:
        raise HTTPException(400, str(e)) from e
    finally:
        tmp.unlink(missing_ok=True)
    _UPDATE.clear()
    _UPDATE.update(info)
    return info


@app.post("/api/update/apply")
def update_apply():
    from ascv2 import updater

    if not _UPDATE.get("staged"):
        raise HTTPException(400, "Primero elige el ZIP de la nueva versión")
    active = [t for t in manager().active() if t.lane in ("gpu", "io")]
    if active:
        raise HTTPException(400, f"Hay {len(active)} trabajo(s) en curso o en cola (vídeos, voces o descargas): "
                                 "espera a que terminen o cancélalos")
    try:
        r = updater.launch(Path(_UPDATE["staged"]))
    except updater.UpdateError as e:
        raise HTTPException(400, str(e)) from e
    return {**r, "version": _UPDATE.get("version")}


# --- 2.1 · ayuda por herramientas --------------------------------------------------------------

@app.get("/api/help")
def help_index():
    idx = HELP_DIR / "indice.json"
    data = config.read_json(idx) or {"sections": []}
    return data


@app.get("/api/help/{sid}")
def help_section(sid: str):
    if not re.fullmatch(r"[a-z0-9_-]{1,40}", sid):
        raise HTTPException(404, "No encontrado")
    f = HELP_DIR / f"{sid}.md"
    if not f.is_file():
        raise HTTPException(404, "No encontrado")
    return {"id": sid, "markdown": f.read_text(encoding="utf-8")}


@app.get("/help/{path:path}")
def help_files(path: str):
    p = _safe_in(HELP_DIR, path)
    if not p.is_file() or p.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif"):
        raise HTTPException(404, "No encontrado")
    return FileResponse(p, headers={"Cache-Control": "max-age=3600"})



_ASSET_V: dict = {}


def _asset_version() -> str:
    """Huella de app.js + styles.css: cambia con cada versión, así el navegador nunca usa la interfaz vieja."""
    key = tuple((STATIC / f).stat().st_mtime_ns for f in ("app.js", "styles.css"))
    if _ASSET_V.get("key") != key:
        h = hashlib.sha256()
        for f in ("app.js", "styles.css"):
            h.update((STATIC / f).read_bytes())
        _ASSET_V.update(key=key, v=h.hexdigest()[:12])
    return _ASSET_V["v"]


@app.get("/")
def index():
    v = _asset_version()
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    html = html.replace('/static/app.js"', f'/static/app.js?v={v}"').replace('/static/styles.css"',
                                                                            f'/static/styles.css?v={v}"')
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


class _RevalidatedStatic(StaticFiles):
    """Estáticos que el navegador guarda pero siempre comprueba (ETag) antes de usar: tras actualizar
    ASCV2 nunca se queda con el app.js de la versión anterior (2.2.1)."""

    async def get_response(self, path, scope):
        r = await super().get_response(path, scope)
        r.headers["Cache-Control"] = "no-cache"
        return r


app.mount("/static", _RevalidatedStatic(directory=STATIC), name="static")


def _mount_files() -> None:
    projects_dir = get_paths().projects
    projects_dir.mkdir(parents=True, exist_ok=True)
    if not any(getattr(r, "path", None) == "/files" for r in app.routes):
        app.mount("/files", StaticFiles(directory=projects_dir), name="files")


def _port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def _already_running(port: int) -> bool:
    import httpx

    try:
        r = httpx.get(f"http://127.0.0.1:{port}/api/ping", timeout=1.5)
        return r.status_code == 200 and r.json().get("app") == "ascv2"
    except Exception:
        return False


def serve(port: int | None = None, open_browser: bool = True) -> None:
    import uvicorn

    paths = get_paths()
    paths.ensure()
    port = port or int(config.load().get("port", 7861))
    if _already_running(port):
        if open_browser:
            webbrowser.open(f"http://127.0.0.1:{port}/")
        print(f"ASCV2 ya está abierto en http://127.0.0.1:{port}/")
        return
    while not _port_free(port):
        port += 1
    _PORT["value"] = port
    _mount_files()
    try:
        from .. import setup_steps

        setup_steps.ensure_ffmpeg(log=lambda _m: None)
        setup_steps.ensure_ffprobe(log=lambda _m: None)  # 2.2.2: IC-LoRA de LTX
    except Exception as exc:  # noqa: BLE001 - no impide arrancar la interfaz
        print(f"Aviso: no se pudo preparar ffmpeg ({exc})")
    try:
        from ascv2 import updater

        updater.cleanup()
    except Exception:  # noqa: BLE001
        pass
    try:
        from ascv2 import enhance

        enhance.warm_up_env()
    except Exception:  # noqa: BLE001
        pass
    url = f"http://127.0.0.1:{port}/"
    print(f"ASCV2 {__version__} en {url}  (Ctrl+C para cerrar)")
    if open_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    # El lanzador (ascv2.sh estado/cerrar, «Abrir ASCV2.command») lee estos ficheros.
    _RUN_FILES[:] = _write_run_files(paths.runtime, port)
    # Cerrar la ventana de Terminal envía SIGHUP: hay que parar también los motores, que corren en
    # su propia sesión y si no seguirían ocupando la GPU y el disco (uvicorn ya gestiona SIGINT/SIGTERM).
    def _on_hup(_sig, _frm):
        _stop_everything()
        os._exit(0)

    try:
        signal.signal(signal.SIGHUP, _on_hup)
    except (ValueError, AttributeError):  # fuera del hilo principal (pruebas) o sin SIGHUP
        pass
    try:
        uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning", access_log=False)
    finally:
        _stop_everything()


def _stop_everything() -> None:
    """Cancela las tareas, detiene los motores en marcha y borra los ficheros de estado."""
    try:
        for t in manager().list():
            if t.state in ("queued", "running"):
                t.cancel.set()
        from ascv2.runner import kill_all_engines

        kill_all_engines()
    except Exception:  # noqa: BLE001 - cerrar siempre
        pass
    _remove_run_files(_RUN_FILES)


_RUN_FILES: list[Path] = []


def _write_run_files(runtime: Path, port: int) -> list[Path]:
    runtime.mkdir(parents=True, exist_ok=True)
    files = [(runtime / "servidor.pid", str(os.getpid())), (runtime / "servidor.port", str(port))]
    for f, value in files:
        try:
            f.write_text(value + "\n", encoding="utf-8")
        except OSError as exc:
            print(f"Aviso: no se pudo escribir {f} ({exc})")
    return [f for f, _ in files]


def _remove_run_files(files: list[Path]) -> None:
    for f in files:
        try:
            if f.read_text(encoding="utf-8").strip() in (str(os.getpid()), str(_PORT["value"])):
                f.unlink()
        except OSError:
            pass


def create_test_app() -> Any:
    """Para las pruebas automáticas."""
    _mount_files()
    return app
