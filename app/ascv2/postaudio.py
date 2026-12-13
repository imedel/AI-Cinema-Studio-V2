"""Audio propio, narración y subtítulos del Estudio (ASCV2 2.1).

Después de generar el vídeo (y de que el motor haya liberado la memoria), ASCV2 puede:

1. **Añadir audio**: un fichero tuyo (voz en español o inglés, música…) o una **narración** leída con
   una voz guardada (pestaña Voces, Qwen3-TTS).
   * *Sustituir*: solo se oye tu audio.
   * *Mezclar*: si el vídeo ya tiene sonido (LTX), se conserva debajo y baja automáticamente cuando
     habla tu audio (*ducking* con ``sidechaincompress``).
   * La sonoridad del audio añadido se normaliza a **−16 LUFS integrados, pico real −1,5 dBTP**
     (ITU-R BS.1770 / EBU R128 con el filtro ``loudnorm``; −16 LUFS es el nivel habitual para vídeo en
     redes y móviles, más alto que el −23 LUFS de televisión).
   * *Ajuste de duración*: **recortar** el audio a la duración del vídeo (con fundido de 0,3 s) o
     **alargar** el vídeo congelando el último fotograma (``tpad``) hasta que acabe el audio (máx. +60 s).
2. **Subtítulos**: a partir de la transcripción automática del audio (Whisper, con marcas de tiempo),
   del texto de la narración o de un texto que escribas. Se reparten en líneas de ≤ 42 caracteres y
   ≤ 2 líneas, con un mínimo de 1 s y un ritmo de lectura ≤ 17 caracteres/s (normas de estilo de
   subtítulos de Netflix para castellano e inglés). Siempre se guarda ``subtitulos.srt``; además:
   * *pista de subtítulos* (``mov_text``) dentro del MP4: se activan o desactivan en el reproductor;
   * *subtítulos grabados en la imagen*: imprescindibles en redes sociales, que ignoran las pistas.
     Se dibujan con Pillow (sin depender de libass) en blanco con contorno negro y se colocan dentro
     de la zona segura (más altos en vertical, donde TikTok/Reels ponen sus botones).

El resultado es ``video_final.mp4``; el ``video.mp4`` del motor se conserva intacto (trazabilidad y
«Regenerar idéntico»). Todo queda anotado en ``video.json`` → ``final``.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Callable

from ascv2 import monitor

Emit = Callable[[dict], None]
AUDIO_EXTS = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".aif", ".aiff", ".caf", ".webm", ".mp4", ".mov"}
MAX_LINE = 42
MAX_LINES = 2
MAX_CPS = 17.0
MIN_CUE_S = 1.0
MAX_CUE_S = 7.0
MAX_EXTEND_S = 60.0
LOUDNORM = "loudnorm=I=-16:TP=-1.5:LRA=11"
LANG_ISO = {"es": "spa", "en": "eng"}


class PostAudioError(RuntimeError):
    pass


# --- subtítulos: texto → líneas y tiempos ------------------------------------------------------

def wrap_lines(text: str, width: int = MAX_LINE) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return lines


def chunks(text: str) -> list[str]:
    """Bloques de como mucho 2 líneas de 42 caracteres, cortando en frases y comas si se puede."""
    text = re.sub(r"\s+", " ", text or "").strip()
    if not text:
        return []
    sents = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", text) if s.strip()]
    out: list[str] = []
    cap = MAX_LINE * MAX_LINES
    for s in sents:
        while len(s) > cap:
            cut = s.rfind(", ", 0, cap)
            cut = s.rfind(" ", 0, cap) if cut < cap // 2 else cut + 1
            if cut <= 0:
                cut = cap
            out.append(s[:cut].strip())
            s = s[cut:].strip(" ,")
        if s:
            out.append(s)
    return out


def _fmt_cue(text: str) -> str:
    lines = wrap_lines(text)
    if len(lines) > MAX_LINES:  # equilibrar en dos líneas
        words = text.split()
        half = len(words) // 2
        lines = [" ".join(words[:half]), " ".join(words[half:])]
    return "\n".join(lines)


def cues_from_text(text: str, start: float, end: float) -> list[dict]:
    """Reparte el texto entre ``start`` y ``end`` en proporción a su número de caracteres."""
    parts = chunks(text)
    if not parts or end <= start:
        return []
    total = sum(len(p) for p in parts)
    span = end - start
    cues, t = [], start
    for p in parts:
        d = span * len(p) / total
        cues.append({"start": t, "end": t + d, "text": _fmt_cue(p)})
        t += d
    return _normalize(cues, end)


def cues_from_segments(segs: list[dict], end_limit: float | None = None) -> list[dict]:
    """Segmentos de Whisper (con tiempos) → bloques legibles (divide los largos en proporción)."""
    cues: list[dict] = []
    for s in segs:
        a, b, txt = float(s.get("start", 0)), float(s.get("end", 0)), str(s.get("text", "")).strip()
        if not txt or b <= a:
            continue
        cues.extend(cues_from_text(txt, a, b))
    return _normalize(cues, end_limit)


def _normalize(cues: list[dict], end_limit: float | None) -> list[dict]:
    """Mínimo 1 s, máximo 7 s, sin solapes, sin pasar del final."""
    out = []
    for i, c in enumerate(cues):
        s, e = c["start"], c["end"]
        e = min(max(e, s + MIN_CUE_S), s + MAX_CUE_S)
        if i + 1 < len(cues):
            e = min(e, cues[i + 1]["start"] - 0.04) if cues[i + 1]["start"] > s + 0.3 else e
        if end_limit is not None:
            e = min(e, end_limit)
        if e - s >= 0.3:
            out.append({"start": round(s, 3), "end": round(e, 3), "text": c["text"]})
    return out


def reading_speed_ok(cue: dict) -> bool:
    chars = len(cue["text"].replace("\n", ""))
    return chars / max(cue["end"] - cue["start"], 0.01) <= MAX_CPS


def _ts(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def to_srt(cues: list[dict]) -> str:
    return "".join(f"{i}\n{_ts(c['start'])} --> {_ts(c['end'])}\n{c['text']}\n\n" for i, c in enumerate(cues, 1))


# --- subtítulos grabados (Pillow) -------------------------------------------------------------

FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/System/Library/Fonts/SFNS.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def _font(size: int):
    from PIL import ImageFont

    for f in FONT_CANDIDATES:
        if Path(f).exists():
            try:
                return ImageFont.truetype(f, size)
            except OSError:
                continue
    return ImageFont.load_default(size=size)


def render_cue_png(text: str, w: int, h: int, out: Path) -> Path:
    """PNG transparente del tamaño del vídeo con el texto abajo, en la zona segura."""
    from PIL import Image, ImageDraw

    vertical = h > w
    size = max(14, int(min(h * (0.045 if vertical else 0.058), w * (0.062 if vertical else 0.05))))
    font = _font(size)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    max_w = int(w * 0.88)
    lines: list[str] = []
    for para in text.split("\n"):  # vuelve a ajustar por ancho real en píxeles
        cur = ""
        for word in para.split():
            test = f"{cur} {word}".strip()
            if cur and dr.textlength(test, font=font) > max_w:
                lines.append(cur)
                cur = word
            else:
                cur = test
        if cur:
            lines.append(cur)
    stroke = max(2, size // 12)
    line_h = int(size * 1.22)
    bottom = int(h * (0.16 if vertical else 0.07))
    y = h - bottom - line_h * len(lines)
    for ln in lines:
        tw = dr.textlength(ln, font=font)
        dr.text(((w - tw) / 2, y), ln, font=font, fill=(255, 255, 255, 255), stroke_width=stroke,
                stroke_fill=(0, 0, 0, 230))
        y += line_h
    img.save(out)
    return out


# --- ffmpeg ------------------------------------------------------------------------------------

def _h264() -> tuple[str, list[str]]:
    from ascv2 import export

    enc = export.pick_encoder("h264") or "libx264"
    return enc, export._video_args(enc, 1280, 720, 24)


def build_command(video: Path, out: Path, *, vinfo: dict, audio: Path | None, mode: str, fit: str,
                  volume: float, extend_s: float, cue_pngs: list[tuple[Path, float, float]],
                  srt: Path | None, lang: str | None, audio_dur: float = 0.0) -> list[str]:
    exe = monitor.ffmpeg_exe()
    cmd = [exe, "-y", "-hide_banner", "-loglevel", "error", "-i", str(video)]
    idx = 1
    a_idx = None
    if audio is not None:
        cmd += ["-i", str(audio)]
        a_idx = idx
        idx += 1
    png_idx = []
    for png, _s, _e in cue_pngs:
        cmd += ["-loop", "1", "-i", str(png)]
        png_idx.append(idx)
        idx += 1
    s_idx = None
    if srt is not None and not cue_pngs:
        cmd += ["-i", str(srt)]
        s_idx = idx
        idx += 1

    v_dur = float(vinfo.get("duration_s") or 0)
    total = v_dur + (extend_s if extend_s > 0 else 0)
    fl: list[str] = []
    vlab = "0:v"
    if extend_s > 0:
        fl.append(f"[0:v]tpad=stop_mode=clone:stop_duration={extend_s:.3f}[vx]")
        vlab = "vx"
    for k, ((_png, s, e), pi) in enumerate(zip(cue_pngs, png_idx)):
        nxt = f"v{k}"
        fl.append(f"[{vlab}][{pi}:v]overlay=0:0:shortest=1:enable='between(t,{s:.3f},{e:.3f})'[{nxt}]")
        vlab = nxt
    alab = None
    has_orig = bool(vinfo.get("has_audio"))
    if a_idx is not None:
        cut = fit == "cut" or audio_dur > total + 0.05  # también si supera el máximo que se puede alargar
        fade = f",afade=t=out:st={max(total - 0.3, 0):.3f}:d=0.3" if cut else ""
        fl.append(f"[{a_idx}:a]{LOUDNORM},aresample=48000,aformat=sample_rates=48000:channel_layouts=stereo,"
                  f"volume={volume:.2f}{fade}[na]")
        if mode == "mix" and has_orig:
            fl.append("[na]asplit=2[n1][n2]")
            fl.append("[0:a]aresample=48000,aformat=sample_rates=48000:channel_layouts=stereo,apad[orig]")
            fl.append("[orig][n1]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[duck]")
            fl.append("[duck][n2]amix=inputs=2:duration=longest:normalize=0[aout]")
            alab = "aout"
        else:
            alab = "na"
    if fl:
        cmd += ["-filter_complex", ";".join(fl)]
    reencode = extend_s > 0 or bool(cue_pngs)
    cmd += ["-map", f"[{vlab}]" if vlab != "0:v" else "0:v"]
    if alab:
        cmd += ["-map", f"[{alab}]"]
    elif has_orig:
        cmd += ["-map", "0:a"]
    if s_idx is not None:
        cmd += ["-map", f"{s_idx}:s", "-c:s", "mov_text",
                "-metadata:s:s:0", f"language={LANG_ISO.get(lang or '', 'und')}"]
    if reencode:
        _enc, vargs = _h264()
        cmd += vargs
    else:
        cmd += ["-c:v", "copy", "-movflags", "+faststart"]
    if alab:
        cmd += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]
    elif has_orig:
        cmd += ["-c:a", "aac", "-b:a", "192k"]
    cmd += ["-t", f"{total:.3f}", str(out)]
    return cmd


def _run(cmd: list[str], cancel: threading.Event | None) -> None:
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    while True:
        try:
            _o, err = proc.communicate(timeout=1.0)
            break
        except subprocess.TimeoutExpired:
            if cancel is not None and cancel.is_set():
                proc.kill()
                proc.wait()
                raise PostAudioError("Cancelado")
    if proc.returncode != 0:
        raise PostAudioError("ffmpeg no pudo montar el audio/subtítulos: " + (err or "").strip()[-500:])


def _extract_audio(video: Path, out: Path) -> Path:
    r = subprocess.run([monitor.ffmpeg_exe(), "-y", "-hide_banner", "-loglevel", "error", "-i", str(video), "-vn",
                        "-ac", "1", "-ar", "16000", str(out)], capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise PostAudioError("No se pudo extraer el audio del vídeo")
    return out


# --- proceso completo ---------------------------------------------------------------------------

def wanted(audio: dict | None, subtitles: dict | None) -> bool:
    return bool((audio and audio.get("source")) or (subtitles and subtitles.get("source")))


def process(job: Path, video_file: str, audio: dict | None, subtitles: dict | None,
            emit: Emit = lambda _d: None, cancel: threading.Event | None = None) -> dict:
    """Crea ``video_final.mp4`` (y ``subtitulos.srt``). Devuelve la entrada ``final`` del trace."""
    from ascv2 import voices

    audio = audio or {}
    subtitles = subtitles or {}
    video = job / video_file
    vinfo = monitor.video_info(video)
    if not vinfo.get("duration_s"):
        raise PostAudioError("No se pudo leer la duración del vídeo")
    log = lambda m: emit({"phase": "audio", "log": m})  # noqa: E731
    rec: dict = {"file": "video_final.mp4"}
    lang = audio.get("lang") or subtitles.get("lang") or "es"

    # 1) audio
    a_path: Path | None = None
    narration_text = None
    if audio.get("source") == "voice":
        emit({"phase": "audio", "message": "Narrando con la voz elegida…", "step": 0, "total": None})
        narration_text = (audio.get("text") or "").strip()
        meta = voices.get_voice(audio.get("voice") or "")
        lang = meta.get("lang") or lang
        res = voices.speak(audio["voice"], narration_text, job / "narracion.wav", log, cancel,
                           on_progress=lambda i, n: emit({"phase": "audio", "step": i, "total": n,
                                                          "message": f"Narrando frase {i} de {n}…"}))
        a_path = job / "narracion.wav"
        rec["audio"] = {"source": "voice", "voice": audio["voice"], "voice_name": meta.get("name"),
                        "voice_kind": meta.get("kind"), "text": narration_text, "synthetic": True,
                        "model": res.get("model"), "model_commit": res.get("model_commit")}
    elif audio.get("source") == "file":
        src = Path(audio.get("file") or "")
        if not src.exists():
            raise PostAudioError("El audio ya no existe: súbelo de nuevo")
        a_path = job / f"audio_original{src.suffix.lower()}"
        shutil.copy2(src, a_path)
        rec["audio"] = {"source": "file", "file": a_path.name, "name": audio.get("name")}
    a_dur = float(monitor.video_info(a_path).get("duration_s") or 0) if a_path else 0.0
    if a_path is not None and a_dur <= 0:
        raise PostAudioError("El audio está vacío o no se puede leer")
    mode = audio.get("mode") if audio.get("mode") in ("replace", "mix") else "replace"
    fit = audio.get("fit") if audio.get("fit") in ("cut", "extend") else "extend"
    volume = min(max(float(audio.get("volume") or 1.0), 0.1), 2.0)
    v_dur = float(vinfo["duration_s"])
    extend = min(max(a_dur - v_dur, 0.0), MAX_EXTEND_S) if (a_path and fit == "extend" and a_dur > v_dur + 0.05) else 0.0
    total = v_dur + extend
    if rec.get("audio"):
        rec["audio"].update({"mode": mode, "fit": fit, "volume": volume, "duration_s": round(a_dur, 3),
                             "loudness": LOUDNORM, "video_extended_s": round(extend, 3)})

    # 2) subtítulos
    srt_path = None
    pngs: list[tuple[Path, float, float]] = []
    src_kind = subtitles.get("source")
    if src_kind:
        emit({"phase": "audio", "message": "Preparando los subtítulos…", "step": 0, "total": None})
        cues: list[dict] = []
        how = ""
        if src_kind == "text":
            span_end = a_dur if a_path else total
            cues = cues_from_text(subtitles.get("text") or "", 0.0, min(span_end, total))
            how = "texto escrito, repartido en proporción a su longitud"
        else:  # auto (transcripción) o narración
            target = a_path if a_path else (video if vinfo.get("has_audio") else None)
            if target is None:
                raise PostAudioError("No hay audio que transcribir: añade un audio o escribe el texto de los subtítulos")
            if voices.models_status().get("stt-whisper"):
                wav = target if target.suffix == ".wav" else _extract_audio(target, job / "_stt.wav")
                # Con audio añadido se conoce su idioma; con el sonido propio del vídeo (LTX) se deja
                # que Whisper lo detecte, salvo que se haya indicado.
                stt_lang = lang if a_path else subtitles.get("lang")
                tr = voices.transcribe(wav, stt_lang, job / "transcripcion.json", log, cancel)
                det = str(tr.get("language") or "").lower()
                if not a_path and det:
                    lang = {"spanish": "es", "english": "en"}.get(det, det[:2] if det[:2] in ("es", "en") else lang)
                (job / "_stt.wav").unlink(missing_ok=True)
                cues = cues_from_segments(tr.get("segments") or [], total)
                how = "transcripción automática (Whisper large-v3-turbo)"
            elif narration_text:
                cues = cues_from_text(narration_text, 0.0, min(a_dur, total))
                how = "texto de la narración repartido en proporción (instala Whisper para tiempos exactos)"
            else:
                raise PostAudioError("Para subtítulos automáticos instala «Whisper large-v3-turbo» (pestaña Voces)")
        if not cues:
            raise PostAudioError("No hay texto para los subtítulos")
        srt_path = job / "subtitulos.srt"
        srt_path.write_text(to_srt(cues), encoding="utf-8")
        burn = bool(subtitles.get("burn"))
        if burn:
            w, h = int(vinfo.get("width") or 0), int(vinfo.get("height") or 0)
            d = job / "_subs"
            d.mkdir(exist_ok=True)
            for i, c in enumerate(cues[:200]):
                pngs.append((render_cue_png(c["text"], w, h, d / f"{i:03d}.png"), c["start"], c["end"]))
        rec["subtitles"] = {"file": srt_path.name, "cues": len(cues), "burned": burn, "embedded_track": not burn,
                            "source": src_kind, "method": how, "lang": lang,
                            "reading_speed_ok": all(reading_speed_ok(c) for c in cues)}

    # 3) montaje
    emit({"phase": "audio", "message": "Montando el vídeo final…", "step": 0, "total": None})
    out = job / "video_final.mp4"
    cmd = build_command(video, out, vinfo=vinfo, audio=a_path, mode=mode, fit=fit, volume=volume, extend_s=extend,
                        cue_pngs=pngs, srt=srt_path, lang=lang, audio_dur=a_dur)
    _run(cmd, cancel)
    shutil.rmtree(job / "_subs", ignore_errors=True)
    if not out.exists() or out.stat().st_size == 0:
        raise PostAudioError("No se creó el vídeo final")
    info = monitor.video_info(out)
    rec.update({"duration_s": info.get("duration_s"), "has_audio": info.get("has_audio"),
                "width": info.get("width"), "height": info.get("height"), "bytes": out.stat().st_size,
                "command": [Path(cmd[0]).name, *[a.replace(str(job) + "/", "") for a in cmd[1:]]]})
    return rec


def subtitles_json(cues: list[dict]) -> str:
    return json.dumps(cues, ensure_ascii=False)
