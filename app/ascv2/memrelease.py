"""Liberar la memoria entre un vídeo y el siguiente (ASCV2 2.1).

En un Mac con memoria unificada, CPU y GPU comparten los mismos 24 GB: si el siguiente vídeo de la
cola empieza mientras el anterior todavía no ha devuelto su memoria, el sistema recurre al *swap* y
todo va mucho más lento. ASCV2 hace tres cosas al terminar cada trabajo de la cola de la GPU:

1. **Aislamiento por proceso**: cada modelo (vídeo, mejora de texto, voz, subtítulos) corre en un
   proceso propio que termina al acabar. Cuando un proceso termina, macOS recupera *toda* su memoria,
   incluidos los búferes de Metal de MLX (más fiable que ``mx.clear_cache()`` dentro de un proceso
   que sigue vivo). Aquí se comprueba que no queda ninguno vivo y, si queda, se detiene.
2. Recolección de basura en el propio servidor (``gc.collect``), que es ligero.
3. **Espera activa**: se mide la presión de memoria (``kern.memorystatus_vm_pressure_level``, el
   indicador del Monitor de Actividad) y la memoria disponible (``vm_stat``: páginas libres +
   inactivas + purgables + especulativas) hasta que la presión vuelve a verde y la memoria disponible
   deja de crecer (dos lecturas seguidas con < 2 % de diferencia), con un máximo de 60 s.

El resultado («Memoria liberada: 17,8 GB disponibles, presión verde, 3 s») queda en el registro de
la tarea y en ``video.json`` → ``memory_release``.
"""

from __future__ import annotations

import gc
import re
import subprocess
import sys
import time
from typing import Callable

from ascv2 import sysinfo

Emit = Callable[[dict], None]


def available_bytes() -> int | None:
    """Memoria que macOS puede dar sin swap (libres + inactivas + purgables + especulativas)."""
    if sys.platform == "darwin":
        try:
            out = subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.TimeoutExpired):
            return None
        m = re.search(r"page size of (\d+) bytes", out)
        page = int(m.group(1)) if m else 16384
        total = 0
        for key in ("Pages free", "Pages inactive", "Pages purgeable", "Pages speculative"):
            mm = re.search(rf"{key}:\s+(\d+)", out)
            if mm:
                total += int(mm.group(1))
        return total * page
    try:  # Linux (pruebas)
        with open("/proc/meminfo") as fh:
            for line in fh:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024
    except OSError:
        return None
    return None


def release(emit: Emit = lambda _d: None, timeout: float = 60.0, interval: float = 1.0) -> dict:
    from ascv2.runner import kill_all_engines

    t0 = time.time()
    emit({"phase": "release", "message": "Liberando memoria antes del siguiente trabajo…"})
    stray = kill_all_engines()
    gc.collect()
    prev = available_bytes()
    pressure = sysinfo.memory_pressure_level()
    stable = 0
    while sys.platform == "darwin" and time.time() - t0 < timeout:
        time.sleep(interval)
        cur = available_bytes()
        pressure = sysinfo.memory_pressure_level()
        if cur is None or prev is None:
            break
        grew = (cur - prev) / max(prev, 1)
        prev = cur
        stable = stable + 1 if abs(grew) < 0.02 else 0
        if stable >= 2 and pressure in ("green", "unknown"):
            break
        # Con presión ámbar/roja por otras apps, esperar más no libera nada: si la memoria disponible
        # lleva ~5 s sin cambiar, el motor ya la ha devuelto y se sigue (no se bloquea la cola 60 s).
        if stable >= 5:
            break
    avail = available_bytes()
    rec = {"available_bytes": avail, "pressure": pressure, "seconds": round(time.time() - t0, 1),
           "stray_processes_stopped": stray}
    gbs = f"{avail / 1024**3:.1f}".replace(".", ",") + " GB disponibles" if avail else "memoria disponible desconocida"
    pz = {"green": "presión verde", "amber": "presión ámbar", "red": "presión roja"}.get(pressure, "presión —")
    msg = f"Memoria liberada: {gbs}, {pz}, {rec['seconds']:.0f} s" + (f" ({stray} proceso(s) detenidos)" if stray else "")
    emit({"phase": "release", "log": msg, "message": msg})
    return rec
