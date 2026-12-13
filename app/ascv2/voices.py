"""Biblioteca de voces (ASCV2 2.1): clonar, crear predefinidas, narrar y transcribir.

Modelos (Gestor de modelos, entorno ``tts`` con mlx-audio 0.6.10):

* ``tts-clone``  Qwen3-TTS-12Hz-1.7B **Base** 8 bits: clona una voz a partir de 5–20 s de audio y su
  transcripción, y narra cualquier texto con ella (español, inglés y otros 8 idiomas).
* ``tts-design`` Qwen3-TTS-12Hz-1.7B **VoiceDesign** 8 bits: crea una voz a partir de una descripción.
  Las voces predefinidas (``app/voices_presets.json``) se crean con él y se guardan como referencia.
* ``stt-whisper`` Whisper large-v3-turbo: transcribe la grabación al clonar y los subtítulos.

Cada voz vive en ``ASCV2/voces/<id>/``: ``ref.wav`` (24 kHz mono), ``meta.json`` (nombre, idioma,
género, tipo, transcripción, consentimiento) y, si se ha probado, ``prueba.wav``. Una voz guardada
se puede usar en cualquier proyecto del Estudio.

Cada operación corre en un proceso aparte (``engine_scripts/tts.py``) que al terminar devuelve toda
la memoria al sistema, igual que los motores de vídeo.
"""

from __future__ import annotations

import json
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
import unicodedata
from pathlib import Path
from typing import Callable

from ascv2 import config, manifest, monitor
from ascv2.paths import get_paths

Log = Callable[[str], None]
LANGS = {"es": "spanish", "en": "english"}
WHISPER_LANG = {"es": "es", "en": "en"}
REF_MIN_S, REF_MAX_S = 3.0, 20.0
MAX_NARRATION_CHARS = 5000


class VoiceError(RuntimeError):
    pass


# --- catálogo y biblioteca --------------------------------------------------------------------

def presets() -> list[dict]:
    p = get_paths().app / "voices_presets.json"
    if not p.exists():
        p = Path(__file__).resolve().parents[1] / "voices_presets.json"
    return json.loads(p.read_text(encoding="utf-8"))["presets"]


def preset(pid: str) -> dict:
    for p in presets():
        if p["id"] == pid:
            return p
    raise VoiceError("Voz predefinida desconocida")


def library() -> Path:
    d = get_paths().voices
    d.mkdir(parents=True, exist_ok=True)
    return d


def _slug(name: str) -> str:
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40]
    return s or "voz"


def _new_id(name: str) -> str:
    base = f"{_slug(name)}-{time.strftime('%Y%m%d%H%M%S')}-{secrets.token_hex(2)}"
    vid, i = base, 1
    while (library() / vid).exists():
        vid = f"{base}-{i}"
        i += 1
    return vid


def voice_dir(vid: str) -> Path:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,80}", vid or ""):
        raise VoiceError("Identificador de voz no válido")
    return library() / vid


def get_voice(vid: str) -> dict:
    d = voice_dir(vid)
    meta = config.read_json(d / "meta.json")
    if not meta or not (d / "ref.wav").exists():
        raise VoiceError("La voz no existe (¿se borró?)")
    return meta


def list_voices() -> list[dict]:
    out = []
    for d in sorted(library().iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        meta = config.read_json(d / "meta.json") if d.is_dir() else None
        if meta and (d / "ref.wav").exists():
            meta = {**meta, "ref_url": f"/voces/{d.name}/ref.wav",
                    "preview_url": f"/voces/{d.name}/prueba.wav" if (d / "prueba.wav").exists() else None}
            out.append(meta)
    return out


def delete_voice(vid: str) -> None:
    d = voice_dir(vid)
    if not (d / "meta.json").exists():
        raise VoiceError("La voz no existe")
    shutil.rmtree(d)


def rename_voice(vid: str, name: str) -> dict:
    meta = get_voice(vid)
    name = (name or "").strip()[:60]
    if not name:
        raise VoiceError("Escribe un nombre")
    meta["name"] = name
    config.write_json_atomic(voice_dir(vid) / "meta.json", meta)
    return meta


def models_status() -> dict:
    ids = ("tts-clone", "tts-design", "stt-whisper")
    return {m: manifest.is_installed(m) for m in ids}


# --- ejecución -------------------------------------------------------------------------------

_ENV_LOCK = threading.Lock()


def _ensure_env(log: Log) -> None:
    from ascv2 import envs

    with _ENV_LOCK:
        if not envs.is_ready("tts"):
            log("Preparando el entorno de voz (solo la primera vez, unos minutos)…")
            envs.sync("tts", log=log)


def _need(model_id: str, what: str) -> Path:
    if not manifest.is_installed(model_id):
        label = manifest.model(model_id)["label"]
        raise VoiceError(f"Para {what} hace falta el modelo «{label}». Descárgalo en la pestaña Voces "
                         "o en el Gestor de modelos.")
    return manifest.model_path(model_id)


def run_tts(args: list[str], log: Log = lambda _m: None, cancel: threading.Event | None = None,
            on_progress: Callable[[int, int], None] | None = None, timeout: int = 3600) -> dict:
    """Ejecuta ``engine_scripts/tts.py`` en el entorno ``tts`` y devuelve su JSON final."""
    _ensure_env(log)
    paths = get_paths()
    cmd = [str(paths.env_python("tts")), str(paths.engine_scripts / "tts.py"), *args]
    env = paths.environ()
    env["PYTHONUNBUFFERED"] = "1"
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env,
                            start_new_session=True, encoding="utf-8", errors="replace")
    from ascv2 import runner

    with runner._LIVE_LOCK:  # así «Cerrar ASCV2», SIGHUP y la actualización también lo detienen
        runner._LIVE.add(proc)
    last: dict | None = None
    tail: list[str] = []
    timed_out = threading.Event()
    stop = cancel if cancel is not None else threading.Event()

    def watch() -> None:  # cancela o corta por tiempo aunque el proceso no escriba nada
        deadline = time.time() + timeout
        while proc.poll() is None:
            if stop.wait(0.5):
                runner._kill(proc)
                return
            if time.time() > deadline:
                timed_out.set()
                runner._kill(proc)
                return

    threading.Thread(target=watch, daemon=True).start()
    rc = None
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.rstrip()
            if stop.is_set() or timed_out.is_set():
                break
            m = re.match(r"PROGRESS (\d+)/(\d+)", line)
            if m and on_progress:
                on_progress(int(m.group(1)), int(m.group(2)))
            elif line.startswith("{"):
                try:
                    last = json.loads(line)
                except ValueError:
                    pass
            elif line:
                tail.append(line)
                del tail[:-40]
        if not (stop.is_set() or timed_out.is_set()):
            rc = proc.wait(timeout=30)
    finally:
        if proc.poll() is None:
            runner._kill(proc)
        with runner._LIVE_LOCK:
            runner._LIVE.discard(proc)
    if cancel is not None and cancel.is_set():
        raise VoiceError("Cancelado")
    if timed_out.is_set():
        raise VoiceError("La voz tardó demasiado")
    if rc != 0 or not last or not last.get("ok"):
        raise VoiceError("El modelo de voz falló: " + (" | ".join(tail[-6:]) or f"código {rc}"))
    return last


def to_ref_wav(src: Path, dst: Path, max_s: float = REF_MAX_S) -> float:
    """24 kHz mono, sin silencios al principio/final, como mucho ``max_s`` segundos."""
    flt = ("silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.1,"
           "areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.1,areverse,"
           "highpass=f=60")
    r = subprocess.run([monitor.ffmpeg_exe(), "-y", "-hide_banner", "-loglevel", "error", "-i", str(src),
                        "-vn", "-af", flt, "-ac", "1", "-ar", "24000", "-t", str(max_s), str(dst)],
                       capture_output=True, text=True, timeout=300)
    if r.returncode != 0 or not dst.exists():
        raise VoiceError("No se pudo leer el audio: " + r.stderr.strip()[-300:])
    return float(monitor.video_info(dst).get("duration_s") or 0.0)


def transcribe(audio: Path, lang: str | None, out_json: Path, log: Log = lambda _m: None,
               cancel: threading.Event | None = None) -> dict:
    model = _need("stt-whisper", "transcribir el audio")
    args = ["transcribe", "--model", str(model), "--audio", str(audio), "--out", str(out_json)]
    if lang in WHISPER_LANG:
        args += ["--lang", WHISPER_LANG[lang]]
    run_tts(args, log, cancel)
    return json.loads(out_json.read_text(encoding="utf-8"))


def speak(vid: str, text: str, out_wav: Path, log: Log = lambda _m: None, cancel: threading.Event | None = None,
          on_progress: Callable[[int, int], None] | None = None) -> dict:
    """Narra ``text`` con una voz guardada (Qwen3-TTS Base, clonación ICL)."""
    text = (text or "").strip()
    if not text:
        raise VoiceError("Escribe el texto de la narración")
    if len(text) > MAX_NARRATION_CHARS:
        raise VoiceError(f"La narración supera {MAX_NARRATION_CHARS} caracteres")
    meta = get_voice(vid)
    model = _need("tts-clone", "narrar con una voz")
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
        fh.write(text)
        tf = fh.name
    try:
        res = run_tts(["speak", "--model", str(model), "--ref-audio", str(voice_dir(vid) / "ref.wav"),
                       "--ref-text=" + meta["ref_text"], "--lang", LANGS.get(meta.get("lang"), "spanish"),
                       "--text-file", tf, "--out", str(out_wav)], log, cancel, on_progress)
    finally:
        Path(tf).unlink(missing_ok=True)
    return {"file": str(out_wav), "duration_s": res.get("duration_s"), "voice": vid, "voice_name": meta.get("name"),
            "model": manifest.model("tts-clone")["repo"],
            "model_commit": (manifest.installed_entry("tts-clone") or {}).get("commit")}


def _save(vid: str, meta: dict) -> dict:
    meta = {**meta, "id": vid, "created_at": monitor.now_iso()}
    config.write_json_atomic(voice_dir(vid) / "meta.json", meta)
    return meta


def clone_voice(name: str, lang: str, gender: str, src: Path, ref_text: str | None, consent: bool,
                log: Log = lambda _m: None, cancel: threading.Event | None = None) -> dict:
    """Guarda una voz a partir de una grabación (subida o del micrófono)."""
    if not consent:
        raise VoiceError("Confirma que tienes permiso de la persona cuya voz vas a clonar")
    if lang not in LANGS:
        raise VoiceError("Idioma no admitido (español o inglés)")
    name = (name or "").strip()[:60] or "Mi voz"
    vid = _new_id(name)
    d = voice_dir(vid)
    d.mkdir(parents=True)
    try:
        log("Preparando la grabación (24 kHz, mono, sin silencios)…")
        dur = to_ref_wav(Path(src), d / "ref.wav")
        if dur < REF_MIN_S:
            raise VoiceError(f"La grabación útil dura {dur:.1f} s: hacen falta al menos {REF_MIN_S:.0f} s de voz "
                             "(mejor 8–15 s, una sola persona, sin música).")
        text = (ref_text or "").strip()
        if not text:
            log("Transcribiendo la grabación con Whisper…")
            text = transcribe(d / "ref.wav", lang, d / "transcripcion.json", log, cancel).get("text", "").strip()
            if not text:
                raise VoiceError("No se entiende lo que se dice en la grabación: escribe la transcripción")
        return _save(vid, {"name": name, "lang": lang, "gender": gender or "", "kind": "clonada",
                           "ref_text": text, "ref_seconds": round(dur, 2), "consent": True,
                           "source": "grabación del usuario"})
    except BaseException:
        shutil.rmtree(d, ignore_errors=True)
        raise


def design_voice(pid: str | None = None, *, instruct: str | None = None, name: str | None = None,
                 lang: str | None = None, gender: str | None = None, sample: str | None = None,
                 log: Log = lambda _m: None, cancel: threading.Event | None = None) -> dict:
    """Crea una voz con VoiceDesign (predefinida o descrita por el usuario) y la guarda como borrador.

    Queda con ``draft: true`` hasta que el usuario pulse «Guardar» (puede «Volver a crear» antes).
    """
    if pid:
        p = preset(pid)
        instruct, name, lang, gender, sample = p["instruct"], p["name"], p["lang"], p["gender"], p["sample"]
    instruct = (instruct or "").strip()
    if not instruct:
        raise VoiceError("Describe la voz que quieres crear")
    if lang not in LANGS:
        raise VoiceError("Idioma no admitido (español o inglés)")
    sample = (sample or ("Hola, esta es mi voz. La usaré para narrar mis vídeos con naturalidad y claridad."
                         if lang == "es" else
                         "Hello, this is my voice. I will use it to narrate my videos clearly and naturally.")).strip()
    model = _need("tts-design", "crear voces")
    vid = _new_id(name or "voz")
    d = voice_dir(vid)
    d.mkdir(parents=True)
    try:
        log("Creando la voz con Qwen3-TTS VoiceDesign…")
        run_tts(["design", "--model", str(model), "--instruct=" + instruct, "--lang", LANGS[lang], "--text=" + sample,
                 "--out", str(d / "ref.wav")], log, cancel)
        return _save(vid, {"name": (name or "Voz").strip()[:60], "lang": lang, "gender": gender or "",
                           "kind": "predefinida" if pid else "diseñada", "preset": pid, "instruct": instruct,
                           "ref_text": sample, "draft": True, "source": "Qwen3-TTS VoiceDesign"})
    except BaseException:
        shutil.rmtree(d, ignore_errors=True)
        raise


def keep_voice(vid: str) -> dict:
    meta = get_voice(vid)
    meta.pop("draft", None)
    config.write_json_atomic(voice_dir(vid) / "meta.json", meta)
    return meta


def discard_drafts(older_than_s: float = 0) -> int:
    n = 0
    for v in list_voices():
        if v.get("draft"):
            d = voice_dir(v["id"])
            if time.time() - d.stat().st_mtime >= older_than_s:
                shutil.rmtree(d, ignore_errors=True)
                n += 1
    return n


def preview(vid: str, text: str | None, log: Log = lambda _m: None, cancel: threading.Event | None = None) -> dict:
    meta = get_voice(vid)
    text = (text or "").strip() or ("Esta es una prueba de mi voz en ASCV2." if meta.get("lang") == "es"
                                    else "This is a test of my voice in ASCV2.")
    res = speak(vid, text[:600], voice_dir(vid) / "prueba.wav", log, cancel)
    res["url"] = f"/voces/{vid}/prueba.wav?t={int(time.time())}"
    return res
