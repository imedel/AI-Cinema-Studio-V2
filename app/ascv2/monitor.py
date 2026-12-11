"""Medidas objetivas durante la generación (protocolo del apartado 8).

* Pico de memoria: informe de ``/usr/bin/time -l`` (macOS): «maximum resident set
  size» y «peak memory footprint» (este último incluye la memoria de GPU/Metal en
  memoria unificada). En Linux se usa ``/usr/bin/time -v`` si existe.
* Presión de memoria: ``kern.memorystatus_vm_pressure_level`` muestreado cada segundo
  (1 = verde, 2 = ámbar, 4 = rojo), el mismo indicador que el Monitor de Actividad.
* Swap: ``vm.swapusage`` muestreado cada segundo (pico y aumento respecto al inicio).
"""

from __future__ import annotations

import os
import re
import shutil
import threading
import time

from ascv2 import sysinfo

_ORDER = {"unknown": -1, "green": 0, "amber": 1, "red": 2}


class MemoryMonitor:
    def __init__(self, interval: float = 1.0):
        self.interval = interval
        self.pressure_max = "unknown"
        self.pressure_samples: dict[str, int] = {}
        self.swap_start = sysinfo.swap_used_bytes()
        self.swap_peak = self.swap_start
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._loop, daemon=True)

    def start(self) -> "MemoryMonitor":
        self._t.start()
        return self

    def _loop(self) -> None:
        while not self._stop.is_set():
            lvl = sysinfo.memory_pressure_level()
            self.pressure_samples[lvl] = self.pressure_samples.get(lvl, 0) + 1
            if _ORDER.get(lvl, -1) > _ORDER.get(self.pressure_max, -1):
                self.pressure_max = lvl
            sw = sysinfo.swap_used_bytes()
            if sw is not None and (self.swap_peak is None or sw > self.swap_peak):
                self.swap_peak = sw
            self._stop.wait(self.interval)

    def stop(self) -> dict:
        self._stop.set()
        self._t.join(timeout=5)
        delta = None
        if self.swap_start is not None and self.swap_peak is not None:
            delta = max(self.swap_peak - self.swap_start, 0)
        return {
            "pressure_max": self.pressure_max,
            "pressure_samples": self.pressure_samples,
            "swap_used_start_bytes": self.swap_start,
            "swap_used_peak_bytes": self.swap_peak,
            "swap_increase_bytes": delta,
        }


def time_wrapper() -> list[str]:
    """Prefijo para medir el pico de memoria del proceso del motor."""
    if os.path.exists("/usr/bin/time"):
        return ["/usr/bin/time", "-l"] if sysinfo.IS_MAC else ["/usr/bin/time", "-v"]
    return []


def keep_awake_wrapper() -> list[str]:
    """Mantiene el Mac despierto mientras dure la generación (apartado 6.1)."""
    if sysinfo.IS_MAC and os.path.exists("/usr/bin/caffeinate"):
        return ["/usr/bin/caffeinate", "-i"]
    return []


_RSS_MAC = re.compile(r"^\s*(\d+)\s+maximum resident set size", re.M)
_FOOT_MAC = re.compile(r"^\s*(\d+)\s+peak memory footprint", re.M)
_RSS_GNU = re.compile(r"Maximum resident set size \(kbytes\):\s*(\d+)")
_WALL_MAC = re.compile(r"^\s*([\d.]+)\s+real\s+([\d.]+)\s+user\s+([\d.]+)\s+sys", re.M)


def parse_time_report(text: str) -> dict:
    out: dict = {}
    m = _RSS_MAC.search(text)
    if m:
        out["max_rss_bytes"] = int(m.group(1))
    m = _FOOT_MAC.search(text)
    if m:
        out["peak_footprint_bytes"] = int(m.group(1))
    m = _RSS_GNU.search(text)
    if m and "max_rss_bytes" not in out:
        out["max_rss_bytes"] = int(m.group(1)) * 1024
    m = _WALL_MAC.search(text)
    if m:
        out["real_s"], out["user_s"], out["sys_s"] = (float(m.group(i)) for i in (1, 2, 3))
    return out


def is_time_report_line(line: str) -> bool:
    return bool(re.match(r"^\s*\d+\s+[a-z][a-z ()/-]+$", line)) or bool(_WALL_MAC.match(line))


def ffmpeg_exe() -> str:
    from ascv2.paths import get_paths

    p = get_paths().runtime_bin / "ffmpeg"
    if p.exists():
        return str(p)
    found = shutil.which("ffmpeg")
    if found:
        return found
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def video_info(path) -> dict:
    """Duración, resolución y fps leyendo la cabecera con ffmpeg."""
    import subprocess

    try:
        r = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", str(path)], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return {}
    txt = r.stderr
    info: dict = {}
    m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", txt)
    if m:
        info["duration_s"] = round(int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)), 3)
    m = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", txt)
    if m:
        info["width"], info["height"] = int(m.group(1)), int(m.group(2))
    m = re.search(r"([\d.]+)\s*fps", txt)
    if m:
        info["fps"] = float(m.group(1))
    info["has_audio"] = "Audio:" in txt
    return info


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")
