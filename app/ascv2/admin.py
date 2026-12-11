"""Acciones del sistema que se lanzan desde la interfaz, sin abrir la terminal.

Las que necesitan permisos de administrador se piden con el diálogo gráfico de
macOS (``osascript … with administrator privileges``): el usuario solo escribe su
contraseña en la ventana del sistema; ASCV2 nunca la ve.
"""

from __future__ import annotations

import shlex
import subprocess
from pathlib import Path

from ascv2 import sysinfo
from ascv2.paths import get_paths


class AdminError(RuntimeError):
    pass


def _osascript_admin(shell_cmd: str, prompt: str) -> None:
    if not sysinfo.IS_MAC:
        raise AdminError("Solo disponible en macOS")
    script = (f'do shell script {_aq(shell_cmd)} with prompt {_aq(prompt)} with administrator privileges')
    r = subprocess.run(["/usr/bin/osascript", "-e", script], capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        if "-128" in r.stderr:
            raise AdminError("Cancelado por el usuario")
        raise AdminError(r.stderr.strip() or "No se pudo completar la acción")


def _aq(s: str) -> str:
    """Cadena literal de AppleScript."""
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def gpu_limit_bounds() -> tuple[int, int, int]:
    total_mb = sysinfo.total_memory_bytes() // 1024**2
    lo = 8 * 1024
    hi = max(total_mb - 3 * 1024, lo)  # deja al menos 3 GB al sistema
    suggested = max(total_mb - 5 * 1024, lo)  # 24 GB → 19 GB
    return lo, hi, suggested


def set_gpu_wired_limit(mb: int | None) -> int:
    lo, hi, suggested = gpu_limit_bounds()
    mb = suggested if mb is None else int(mb)
    if mb != 0 and not (lo <= mb <= hi):
        raise AdminError(f"El valor debe estar entre {lo} y {hi} MB (0 = valor por defecto de macOS)")
    _osascript_admin(f"/usr/sbin/sysctl iogpu.wired_limit_mb={int(mb)}",
                     "ASCV2 quiere ampliar la memoria que puede usar la GPU (se restablece al reiniciar).")
    return mb


def prepare_disk() -> dict:
    """Excluye ASCV2 de Spotlight y de Time Machine."""
    root = get_paths().root
    res = {"spotlight": False, "time_machine": False}
    try:
        (root / ".metadata_never_index").touch(exist_ok=True)
    except OSError:
        pass
    if not sysinfo.IS_MAC:
        raise AdminError("Solo disponible en macOS")
    r = subprocess.run(["/usr/bin/tmutil", "addexclusion", str(root)], capture_output=True, text=True)
    res["time_machine"] = r.returncode == 0
    mount = sysinfo.mount_point(root)
    if str(mount) != "/":
        try:
            _osascript_admin(f"/usr/bin/mdutil -i off {shlex.quote(str(mount))}",
                             "ASCV2 quiere desactivar Spotlight en el disco de modelos para que no indexe cientos de GB.")
            res["spotlight"] = True
        except AdminError as e:
            res["spotlight_error"] = str(e)
    else:
        res["spotlight_error"] = "ASCV2 está en el disco interno: no se desactiva Spotlight del sistema."
    return res


def reveal_in_finder(path: Path) -> None:
    p = Path(path).resolve()
    root = get_paths().root.resolve()
    if root not in p.parents and p != root:
        raise AdminError("Ruta fuera de ASCV2")
    if sysinfo.IS_MAC:
        subprocess.run(["/usr/bin/open", "-R", str(p)], check=False)
