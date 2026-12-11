"""Comprobación del equipo (paso 1 del asistente, apartado 6.4).

Cada comprobación devuelve un semáforo (``green`` | ``amber`` | ``red``), un texto
sin jerga y qué hacer en cada caso. En sistemas que no son macOS (p. ej. CI en
Linux) las comprobaciones devuelven rojo con una explicación en lugar de fallar.
"""

from __future__ import annotations

import os
import platform
import plistlib
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from ascv2 import manifest
from ascv2.paths import get_paths

GB = 1024**3
IS_MAC = platform.system() == "Darwin"
IS_APPLE_SILICON = IS_MAC and platform.machine() == "arm64"

F_NOCACHE = 48  # fcntl de macOS: lecturas/escrituras sin pasar por la caché del sistema


def _run(cmd: list[str], timeout: float = 15) -> str | None:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode != 0:
        return None
    return out.stdout.strip()


def sysctl(name: str) -> str | None:
    return _run(["/usr/sbin/sysctl", "-n", name]) if IS_MAC else None


def check(cid: str, title: str, status: str, value: str, advice: str = "", **extra: Any) -> dict:
    return {"id": cid, "title": title, "status": status, "value": value, "advice": advice, **extra}


# --- datos básicos --------------------------------------------------------------

def chip_name() -> str:
    if IS_MAC:
        return sysctl("machdep.cpu.brand_string") or platform.processor() or "Apple"
    return platform.processor() or platform.machine()


def macos_version() -> str | None:
    if not IS_MAC:
        return None
    return _run(["/usr/bin/sw_vers", "-productVersion"])


def total_memory_bytes() -> int:
    if IS_MAC:
        v = sysctl("hw.memsize")
        if v and v.isdigit():
            return int(v)
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (ValueError, OSError, AttributeError):
        return 0


def gpu_wired_limit_mb() -> int | None:
    v = sysctl("iogpu.wired_limit_mb")
    return int(v) if v and v.isdigit() else None


def gpu_cores() -> int | None:
    if not IS_MAC:
        return None
    out = _run(["/usr/sbin/system_profiler", "SPDisplaysDataType"], timeout=20)
    if out:
        m = re.search(r"Total Number of Cores:\s*(\d+)", out)
        if m:
            return int(m.group(1))
    return None


def memory_pressure_level() -> str:
    """green | amber | red según kern.memorystatus_vm_pressure_level (1/2/4)."""
    v = sysctl("kern.memorystatus_vm_pressure_level")
    return {"1": "green", "2": "amber", "4": "red"}.get(v or "", "unknown")


def swap_used_bytes() -> int | None:
    v = sysctl("vm.swapusage")  # "total = 2048.00M  used = 1022.25M  free = 1025.75M  (encrypted)"
    if not v:
        return None
    m = re.search(r"used\s*=\s*([\d.]+)([KMG])", v)
    if not m:
        return None
    mult = {"K": 1024, "M": 1024**2, "G": 1024**3}[m.group(2)]
    return int(float(m.group(1)) * mult)


def mount_point(path: Path) -> Path:
    p = Path(path).resolve()
    while not os.path.ismount(p) and p != p.parent:
        p = p.parent
    return p


def disk_info(path: Path) -> dict[str, Any]:
    """Información del volumen (diskutil) donde vive ASCV2."""
    mp = mount_point(path)
    info: dict[str, Any] = {"mount_point": str(mp)}
    if not IS_MAC:
        return info
    try:
        raw = subprocess.run(["/usr/sbin/diskutil", "info", "-plist", str(mp)], capture_output=True,
                             timeout=20, check=False).stdout
        pl = plistlib.loads(raw) if raw else {}
    except (OSError, subprocess.TimeoutExpired, plistlib.InvalidFileException):
        pl = {}
    info.update(
        fs_type=(pl.get("FilesystemType") or "").lower(),
        fs_name=pl.get("FilesystemName") or pl.get("FilesystemUserVisibleName") or "",
        internal=pl.get("Internal"),
        removable=pl.get("RemovableMediaOrExternalDevice", pl.get("Ejectable")),
        protocol=pl.get("BusProtocol") or "",
        solid_state=pl.get("SolidState"),
        volume_name=pl.get("VolumeName") or mp.name,
    )
    return info


# --- pruebas de velocidad ---------------------------------------------------------

def disk_read_speed(path: Path, size_mb: int = 512) -> float | None:
    """MB/s de lectura secuencial sin caché (F_NOCACHE en macOS)."""
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    test = path / ".ascv2_speedtest.bin"
    chunk = os.urandom(8 * 1024 * 1024)
    try:
        fd = os.open(test, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
        try:
            if IS_MAC:
                import fcntl
                fcntl.fcntl(fd, F_NOCACHE, 1)
            for _ in range(size_mb // 8):
                os.write(fd, chunk)
            os.fsync(fd)
        finally:
            os.close(fd)
        fd = os.open(test, os.O_RDONLY)
        try:
            if IS_MAC:
                import fcntl
                fcntl.fcntl(fd, F_NOCACHE, 1)
            elif hasattr(os, "posix_fadvise"):
                os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
            t0 = time.perf_counter()
            total = 0
            while True:
                b = os.read(fd, 8 * 1024 * 1024)
                if not b:
                    break
                total += len(b)
            dt = max(time.perf_counter() - t0, 1e-6)
        finally:
            os.close(fd)
        return round(total / dt / 1e6, 1)
    except OSError:
        return None
    finally:
        try:
            test.unlink()
        except OSError:
            pass


# --- comprobaciones con semáforo ------------------------------------------------

def run_checks(required_gb: float | None = None, speed_test: bool = True) -> dict[str, Any]:
    paths = get_paths()
    root = paths.root
    root.mkdir(parents=True, exist_ok=True)
    checks: list[dict] = []

    # 1. Mac con Apple Silicon
    if IS_APPLE_SILICON:
        checks.append(check("chip", "Mac con Apple Silicon", "green", chip_name()))
    elif IS_MAC:
        checks.append(check("chip", "Mac con Apple Silicon", "red", f"Procesador {platform.machine()}",
                            "ASCV2 necesita un Mac con chip Apple (M1 o posterior). En un Mac Intel no funcionará."))
    else:
        checks.append(check("chip", "Mac con Apple Silicon", "red", f"{platform.system()} {platform.machine()}",
                            "Este equipo no es un Mac. ASCV2 está pensado para macOS con Apple Silicon."))

    # 2. Versión de macOS
    ver = macos_version()
    if ver:
        major = int(ver.split(".")[0])
        st = "green" if major >= 15 else ("amber" if major == 14 else "red")
        checks.append(check("macos", "Versión de macOS", st, f"macOS {ver}",
                            "" if st == "green" else "Se recomienda macOS 15 (Sequoia) o superior. Actualiza desde Ajustes del Sistema → General → Actualización de software."))
    else:
        checks.append(check("macos", "Versión de macOS", "red", "No es macOS"))

    # 3. Memoria
    mem = total_memory_bytes()
    mem_gb = mem / GB
    st = "green" if mem_gb >= 23.5 else ("amber" if mem_gb >= 15.5 else "red")
    checks.append(check("memory", "Memoria unificada", st, f"{mem_gb:.0f} GB",
                        {"green": "", "amber": "Con 16 GB funcionarán FastWan, Wan 5B q4 y LTX-2.3 int4 a baja resolución.",
                         "red": "Con menos de 16 GB los modelos de vídeo no caben."}[st], bytes=mem))

    # 4. Límite de memoria para la GPU
    wl = gpu_wired_limit_mb()
    if IS_MAC:
        if wl and wl > 0:
            checks.append(check("gpu_limit", "Memoria disponible para la GPU", "green", f"{wl/1024:.1f} GB (ajustado)",
                                "Se reinicia al apagar el Mac; ASCV2 te recordará volver a ajustarlo."))
        else:
            sugerido = max(int(mem / 1024**2) - 5 * 1024, 0)
            checks.append(check("gpu_limit", "Memoria disponible para la GPU", "amber", "Valor por defecto de macOS (~2/3 de la memoria)",
                                f"Opcional: ampliarlo a {sugerido/1024:.0f} GB deja más margen a los modelos. Pulsa «Ajustar» (pedirá tu contraseña de administrador).",
                                suggested_mb=sugerido))

    # 5. Disco: formato, conexión, espacio y velocidad
    di = disk_info(root)
    fs = (di.get("fs_type") or "").lower()
    fs_name = di.get("fs_name") or fs or "desconocido"
    if not IS_MAC:
        checks.append(check("fs", "Formato del disco", "amber", fs_name or "n/d", "Solo se comprueba en macOS."))
    elif fs == "apfs":
        checks.append(check("fs", "Formato del disco", "green", "APFS"))
    elif fs in ("exfat", "msdos", "ntfs"):
        checks.append(check("fs", "Formato del disco", "red", fs_name,
                            "exFAT/FAT/NTFS no sirven: no guardan bien enlaces ni permisos que necesita Python. Formatea el disco como APFS con Utilidad de Discos (¡borra su contenido!)."))
    else:
        checks.append(check("fs", "Formato del disco", "amber", fs_name, "Se recomienda APFS."))

    if IS_MAC:
        proto = (di.get("protocol") or "").lower()
        internal = di.get("internal")
        if internal:
            checks.append(check("bus", "Conexión del disco", "amber", "Disco interno del Mac",
                                "El plan prevé instalar ASCV2 en un SSD externo Thunderbolt para no ocupar el disco interno."))
        elif "usb" in proto:
            checks.append(check("bus", "Conexión del disco", "amber", f"USB ({di.get('protocol')})",
                                "Un disco USB es más lento. El modo --low-ram de LTX lee el modelo del disco en cada paso: usa un SSD NVMe en caja Thunderbolt 3/4."))
        else:
            checks.append(check("bus", "Conexión del disco", "green", di.get("protocol") or "Externo"))

    free = shutil.disk_usage(root).free
    free_gb = free / 1e9
    need = (required_gb or 0) + 20  # margen para vídeos, entornos y conversiones
    if required_gb is None:
        sizes = {k: manifest.package_size_gb(k) + 20 for k in manifest.packages()}  # + entornos y vídeos
        st = "green" if free_gb >= sizes.get("recomendado", 160) else ("amber" if free_gb >= sizes.get("basico", 60) else "red")
        adv = "" if st == "green" else ("Espacio recomendado (modelos + entornos + vídeos): " +
                                        ", ".join(f"{manifest.packages()[k]['label']} ≈ {v:.0f} GB" for k, v in sizes.items()) + ".")
    else:
        st = "green" if free_gb >= need else ("amber" if free_gb >= required_gb else "red")
        adv = "" if st == "green" else f"El paquete elegido necesita unos {need:.0f} GB (incluye margen). Libera espacio o elige un paquete más pequeño."
    checks.append(check("space", "Espacio libre", st, f"{free_gb:.0f} GB libres en {di.get('volume_name') or di.get('mount_point')}", adv,
                        free_bytes=free))

    if speed_test:
        sp = disk_read_speed(paths.runtime)
        if sp is None:
            checks.append(check("speed", "Velocidad de lectura del disco", "amber", "No se pudo medir"))
        else:
            st = "green" if sp >= 1500 else ("amber" if sp >= 500 else "red")
            checks.append(check("speed", "Velocidad de lectura del disco", st, f"{sp:,.0f} MB/s".replace(",", "."),
                                {"green": "", "amber": "Funcionará, pero LTX con --low-ram irá más lento. Un SSD Thunderbolt rinde 2.500–3.000 MB/s.",
                                 "red": "Disco demasiado lento para leer modelos de decenas de GB. Usa un SSD NVMe Thunderbolt."}[st],
                                mb_s=sp))

    # 6. Indexación y copias
    if IS_MAC:
        md = _run(["/usr/bin/mdutil", "-s", di.get("mount_point", "/")]) or ""
        # Solo cuenta lo que dice mdutil: .metadata_never_index fuera de la raíz del volumen se ignora.
        spot_off = "disabled" in md.lower()
        tm = _run(["/usr/bin/tmutil", "isexcluded", str(root)]) or ""
        tm_off = "[Excluded]" in tm
        st = "green" if (spot_off and tm_off) else "amber"
        checks.append(check("index", "Spotlight y Time Machine", st,
                            f"Spotlight {'desactivado' if spot_off else 'activo'} · Time Machine {'excluido' if tm_off else 'incluido'}",
                            "" if st == "green" else "Pulsa «Preparar disco» para que no indexen ni copien cientos de GB de modelos."))

    # 7. Presión de memoria actual
    pl = memory_pressure_level()
    if pl != "unknown":
        checks.append(check("pressure", "Presión de memoria ahora", pl,
                            {"green": "Normal", "amber": "Elevada", "red": "Crítica"}[pl],
                            "" if pl == "green" else "Cierra otras aplicaciones pesadas (navegador con muchas pestañas, Photoshop...) antes de generar."))

    worst = "green"
    for c in checks:
        if c["status"] == "red":
            worst = "red"
            break
        if c["status"] == "amber":
            worst = "amber"
    return {"overall": worst, "checks": checks, "disk": di, "timestamp": time.time()}


def system_summary() -> dict[str, Any]:
    """Resumen para el JSON de trazabilidad."""
    return {
        "chip": chip_name(),
        "macos": macos_version(),
        "platform": f"{platform.system()} {platform.machine()}",
        "memory_gb": round(total_memory_bytes() / GB, 1),
        "gpu_wired_limit_mb": gpu_wired_limit_mb(),
        "python": platform.python_version(),
    }
