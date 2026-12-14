"""ffprobe mínimo para ASCV2 (2.2.2), solo con la biblioteca estándar y el ffmpeg portátil.

Por qué existe: ASCV2 usa el ffmpeg estático de *imageio-ffmpeg*, que no incluye ``ffprobe``. ltx-2-mlx
(``ltx_core_mlx.utils.ffmpeg.probe_video_info``) llama a ``ffprobe -v quiet -print_format json
-show_format -show_streams <fichero>`` para leer la imagen o el vídeo de referencia de las IC-LoRA
(hoja de personajes), y sin él falla con «ffprobe not found on PATH».

Este script responde a esa llamada (y a variantes habituales: ``-of json``, ``-select_streams v:0``,
``-count_frames``, ``-show_entries``) leyendo la cabecera que imprime ``ffmpeg -i``. ``nb_frames`` se
cuenta de verdad con una copia del flujo a ``-f framecrc`` (rápida: no descodifica). Formato de la salida:
el JSON de ffprobe (https://ffmpeg.org/ffprobe.html, sección «json»). No es un ffprobe completo.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from fractions import Fraction

NTSC = {23.98: "24000/1001", 23.976: "24000/1001", 29.97: "30000/1001", 59.94: "60000/1001", 47.95: "48000/1001",
        119.88: "120000/1001"}


def _rate(txt: str | None) -> str:
    if not txt:
        return "0/0"
    mult = 1000 if txt.endswith("k") else 1
    v = float(txt.rstrip("k")) * mult
    for k, frac in NTSC.items():
        if abs(v - k) < 0.006:
            return frac
    f = Fraction(v).limit_denominator(1001)
    return f"{f.numerator}/{f.denominator}"


def _secs(h: str, m: str, s: str) -> float:
    return int(h) * 3600 + int(m) * 60 + float(s)


def parse_header(stderr: str) -> tuple[dict, list[dict]]:
    """Formato y flujos a partir de la cabecera de ``ffmpeg -i`` (solo la primera entrada)."""
    fmt: dict = {}
    streams: list[dict] = []
    m = re.search(r"Input #0, ([^,]+(?:,[^,\s]+)*), from '(.*)':", stderr)
    if m:
        fmt["format_name"] = m.group(1)
        fmt["filename"] = m.group(2)
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", stderr)
    if m:
        fmt["duration"] = f"{_secs(*m.groups()):.6f}"
    m = re.search(r"bitrate: (\d+) kb/s", stderr)
    if m:
        fmt["bit_rate"] = str(int(m.group(1)) * 1000)
    for line in stderr.splitlines():
        sm = re.match(r"\s*Stream #0:(\d+)[^:]*: (Video|Audio|Subtitle|Data|Attachment): (.*)$", line)
        if not sm:
            continue
        idx, kind, rest = int(sm.group(1)), sm.group(2).lower(), sm.group(3)
        st: dict = {"index": idx, "codec_type": kind, "codec_name": re.split(r"[\s,]", rest, maxsplit=1)[0]}
        if kind == "video":
            wh = re.search(r"(?:^|[\s,(])(\d{1,5})x(\d{1,5})(?=[\s,\[]|$)", rest)
            if wh:
                st["width"], st["height"] = int(wh.group(1)), int(wh.group(2))
            pf = re.search(r", ([a-z0-9_]+)(?:\(|,)", rest)
            if pf:
                st["pix_fmt"] = pf.group(1)
            fps = re.search(r"([\d.]+k?) fps", rest)
            tbr = re.search(r"([\d.]+k?) tbr", rest)
            st["r_frame_rate"] = _rate((tbr or fps).group(1) if (tbr or fps) else None)
            st["avg_frame_rate"] = _rate(fps.group(1)) if fps else st["r_frame_rate"]
        elif kind == "audio":
            hz = re.search(r"(\d+) Hz", rest)
            if hz:
                st["sample_rate"] = hz.group(1)
            ch = re.search(r"Hz, ([^,]+)", rest)
            if ch:
                lay = ch.group(1).strip()
                st["channel_layout"] = lay
                st["channels"] = {"mono": 1, "stereo": 2}.get(lay, int(re.match(r"(\d+)", lay).group(1))
                                                             if re.match(r"(\d+)", lay) else 2)
        if "duration" in fmt:
            st["duration"] = fmt["duration"]
        streams.append(st)
    if streams:
        fmt["nb_streams"] = len(streams)
    return fmt, streams


def count_frames(ffmpeg: str, path: str, stream_index: int) -> int | None:
    """Fotogramas reales del flujo de vídeo: una línea por paquete con ``-c copy -f framecrc`` (sin descodificar).

    (``-f null`` con copia no imprime «frame=» en ffmpeg ≥ 6.)
    """
    try:
        r = subprocess.run([ffmpeg, "-v", "error", "-nostdin", "-i", path, "-map", f"0:{stream_index}", "-c", "copy",
                            "-f", "framecrc", "-"], capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    return sum(1 for ln in r.stdout.splitlines() if ln and not ln.startswith("#"))


def _select(streams: list[dict], spec: str | None) -> list[dict]:
    if not spec:
        return streams
    kind = {"v": "video", "a": "audio", "s": "subtitle", "d": "data"}
    parts = spec.split(":")
    if parts[0].isdigit():
        return [s for s in streams if s["index"] == int(parts[0])]
    sel = [s for s in streams if s["codec_type"] == kind.get(parts[0], parts[0])]
    if len(parts) > 1 and parts[1].isdigit():
        n = int(parts[1])
        sel = sel[n:n + 1]
    return sel


def _entries(spec: str) -> dict[str, list[str] | None]:
    """``stream=width,height:format=duration`` → {"stream": [...], "format": [...]} (None = todas)."""
    out: dict[str, list[str] | None] = {}
    for part in spec.split(":"):
        if not part:
            continue
        sec, _, keys = part.partition("=")
        out[sec] = [k for k in keys.split(",") if k] or None
    return out


def main(argv: list[str]) -> int:
    ffmpeg = None
    of = "default"
    show_format = show_streams = count = False
    select = entries = None
    inp = None
    it = iter(argv)
    for a in it:
        if a == "--ffmpeg":
            ffmpeg = next(it, None)
        elif a in ("-v", "-loglevel"):
            next(it, None)
        elif a in ("-print_format", "-of", "-output_format"):
            of = next(it, "default")
        elif a == "-show_format":
            show_format = True
        elif a == "-show_streams":
            show_streams = True
        elif a == "-select_streams":
            select = next(it, None)
        elif a == "-show_entries":
            entries = _entries(next(it, ""))
        elif a == "-count_frames":
            count = True
        elif a == "-i":
            inp = next(it, None)
        elif a in ("-hide_banner", "-pretty", "-sexagesimal", "-show_error", "-show_data", "-unit", "-prefix"):
            continue
        elif a.startswith("-"):
            continue  # opción desconocida sin valor: se ignora
        else:
            inp = a
    if not inp:
        print("ffprobe (ASCV2 lite): falta el fichero de entrada", file=sys.stderr)
        return 1
    if not ffmpeg or not os.path.exists(ffmpeg):
        here = os.path.dirname(os.path.abspath(sys.argv[0]))
        ffmpeg = next((p for p in (ffmpeg, os.path.join(here, "ffmpeg")) if p and os.path.exists(p)), None) \
            or shutil.which("ffmpeg")
    if not ffmpeg:
        print("ffprobe (ASCV2 lite): no encuentro ffmpeg", file=sys.stderr)
        return 1
    if not os.path.exists(inp):
        print(f"{inp}: No such file or directory", file=sys.stderr)
        return 1
    r = subprocess.run([ffmpeg, "-hide_banner", "-nostdin", "-i", inp], capture_output=True, text=True)
    fmt, streams = parse_header(r.stderr)
    if not streams:
        print(f"{inp}: Invalid data found when processing input", file=sys.stderr)
        return 1
    streams = _select(streams, select)
    for st in streams:
        if st["codec_type"] == "video":
            n = count_frames(ffmpeg, inp, st["index"])
            if n is not None:
                st["nb_frames"] = str(n)
                if count:
                    st["nb_read_frames"] = str(n)
    if entries is not None:
        show_streams = show_streams or "stream" in entries
        show_format = show_format or "format" in entries

        def pick(d: dict, keys: list[str] | None) -> dict:
            return d if keys is None else {k: d[k] for k in keys if k in d}

        streams = [pick(s, entries.get("stream")) for s in streams]
        fmt = pick(fmt, entries.get("format"))
    if of.startswith("json"):
        out: dict = {}
        if show_streams:
            out["streams"] = streams
        if show_format:
            out["format"] = fmt
        print(json.dumps(out, indent=4))
        return 0
    # «csv»: una línea por flujo con los valores separados por comas (como -of csv=p=0)
    blocks = ([list(st.items()) for st in streams] if show_streams else []) + ([list(fmt.items())] if show_format else [])
    if of.startswith("csv"):
        for blk in blocks:
            print(",".join(str(v) for _, v in blk))
        return 0
    # «default» / «flat»: clave=valor por línea (o solo el valor con nokey=1)
    nokey = "nokey=1" in of
    for blk in blocks:
        for k, v in blk:
            print(v if nokey else f"{k}={v}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
