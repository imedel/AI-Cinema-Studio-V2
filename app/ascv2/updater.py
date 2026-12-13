"""«Actualizar ASCV2» desde la propia app (ASCV2 2.1).

1. Eliges el ZIP de la nueva versión (el mismo que se descarga de Drive o GitHub).
2. ASCV2 lo **comprueba** antes de tocar nada:
   * tamaño (≤ 300 MB comprimido, ≤ 1 GB descomprimido) y ninguna ruta absoluta, con ``..`` o enlace
     simbólico (evita que un ZIP manipulado escriba fuera de su carpeta: *zip slip*);
   * que es ASCV2: una única carpeta raíz con ``Instalar ASCV2.command``, ``instalador/instalar.sh`` y
     ``app/ascv2/__init__.py``;
   * la versión: más nueva que la instalada (la misma se ofrece como «reparar»; una más antigua
     se rechaza).
3. Lo descomprime en ``ASCV2/runtime/update/<versión>/`` conservando los permisos de ejecución.
4. Al pulsar «Instalar», escribe ``runtime/update/aplicar.command`` y lo abre en Terminal. Ese
   script ejecuta el instalador de la versión nueva en modo automático
   (``ASCV2_DESTINO=<esta instalación> ASCV2_AUTO=1``): cierra ASCV2, copia la app nueva conservando
   modelos, entornos, proyectos, voces y ajustes, actualiza el icono y vuelve a abrir ASCV2.
"""

from __future__ import annotations

import re
import shutil
import zlib
import secrets
import stat
import subprocess
import time
import zipfile
from pathlib import Path, PurePosixPath

from ascv2 import __version__, sysinfo
from ascv2.paths import get_paths

MAX_ZIP = 300 * 1024 * 1024
MAX_UNZIPPED = 1024 * 1024 * 1024
REQUIRED = ("Instalar ASCV2.command", "instalador/instalar.sh", "app/ascv2/__init__.py")


class UpdateError(RuntimeError):
    pass


def vercmp(a: str, b: str) -> int:
    def parts(v: str) -> list[int]:
        return [int(x) for x in re.findall(r"\d+", v or "0")[:4]] or [0]

    pa, pb = parts(a), parts(b)
    n = max(len(pa), len(pb))
    pa += [0] * (n - len(pa))
    pb += [0] * (n - len(pb))
    return (pa > pb) - (pa < pb)


def update_dir() -> Path:
    d = get_paths().runtime / "update"
    d.mkdir(parents=True, exist_ok=True)
    return d


def inspect(zip_path: Path) -> dict:
    """Valida el ZIP y devuelve su versión y su carpeta raíz (sin extraer nada)."""
    zip_path = Path(zip_path)
    if zip_path.stat().st_size > MAX_ZIP:
        raise UpdateError("El fichero es demasiado grande para ser una actualización de ASCV2")
    try:
        zf = zipfile.ZipFile(zip_path)
    except (zipfile.BadZipFile, OSError) as e:
        raise UpdateError("No es un ZIP válido") from e
    with zf:
        infos = zf.infolist()
        total = 0
        tops = set()
        names = set()
        for i in infos:
            n = i.filename
            p = PurePosixPath(n)
            if n.startswith("/") or "\\" in n or ".." in p.parts or re.match(r"^[A-Za-z]:", n):
                raise UpdateError(f"El ZIP contiene una ruta no permitida: {n}")
            mode = (i.external_attr >> 16) & 0o170000
            if mode == stat.S_IFLNK:
                raise UpdateError(f"El ZIP contiene un enlace simbólico: {n}")
            if p.parts and p.parts[0] == "__MACOSX":
                continue
            total += i.file_size
            if p.parts:
                tops.add(p.parts[0])
            names.add(n.rstrip("/"))
        if total > MAX_UNZIPPED:
            raise UpdateError("El ZIP descomprimido ocupa demasiado")
        if len(tops) != 1:
            raise UpdateError("El ZIP no tiene la estructura de ASCV2 (una carpeta con el instalador)")
        top = next(iter(tops))
        missing = [r for r in REQUIRED if f"{top}/{r}" not in names]
        if missing:
            raise UpdateError("Este ZIP no es de ASCV2 (falta " + ", ".join(missing) + ")")
        try:
            init = zf.read(f"{top}/app/ascv2/__init__.py").decode("utf-8", "replace")
        except (zipfile.BadZipFile, OSError, zlib.error, EOFError) as e:
            raise UpdateError("El ZIP está dañado (descárgalo de nuevo)") from e
    m = re.search(r'^__version__\s*=\s*"([^"]+)"', init, flags=re.M)
    if not m:
        raise UpdateError("No se encontró la versión dentro del ZIP")
    new = m.group(1)
    cmp = vercmp(new, __version__)
    return {"version": new, "current": __version__, "top": top, "files": len(infos), "bytes": total,
            "newer": cmp > 0, "same": cmp == 0, "older": cmp < 0}


def stage(zip_path: Path, allow_same: bool = True) -> dict:
    info = inspect(zip_path)
    if info["older"]:
        raise UpdateError(f"El ZIP es de la versión {info['version']}, más antigua que la instalada "
                          f"({info['current']}). No se instala para no perder funciones.")
    if info["same"] and not allow_same:
        raise UpdateError("Ya tienes esta versión instalada")
    dest = update_dir() / f"{info['version']}-{int(time.time())}-{secrets.token_hex(3)}"
    tmp = dest.with_name(dest.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        _extract(zip_path, tmp)
    except UpdateError:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    except (zipfile.BadZipFile, OSError, zlib.error, EOFError) as e:
        shutil.rmtree(tmp, ignore_errors=True)
        raise UpdateError("No se pudo descomprimir el ZIP: está dañado o el disco no tiene espacio") from e
    tmp.rename(dest)
    root = dest / info["top"]
    return {**info, "staged": str(root)}


def _extract(zip_path: Path, tmp: Path) -> None:
    with zipfile.ZipFile(zip_path) as zf:
        for i in zf.infolist():
            p = PurePosixPath(i.filename)
            if not p.parts or p.parts[0] == "__MACOSX":
                continue
            target = (tmp / Path(*p.parts)).resolve()
            if tmp.resolve() not in target.parents:
                raise UpdateError("Ruta no permitida en el ZIP")
            if i.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(i) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)
            mode = (i.external_attr >> 16) & 0o777
            if mode & 0o111 or target.suffix in (".sh", ".command"):
                target.chmod(0o755)


def write_apply_script(staged: Path) -> Path:
    staged = Path(staged)
    upd = update_dir().resolve()
    if upd not in staged.resolve().parents or not (staged / "instalador" / "instalar.sh").exists():
        raise UpdateError("Actualización no preparada: vuelve a elegir el ZIP")
    root = get_paths().root
    script = update_dir() / "aplicar.command"
    q = lambda s: "'" + str(s).replace("'", "'\\''") + "'"  # noqa: E731
    script.write_text(
        "#!/bin/bash\n"
        "# Generado por ASCV2 («Actualizar ASCV2»): instala la versión preparada y vuelve a abrir ASCV2.\n"
        "clear\n"
        "echo 'Actualizando ASCV2… No cierres esta ventana hasta que termine.'\n"
        "sleep 2\n"
        f"ASCV2_DESTINO={q(root)} ASCV2_AUTO=1 /bin/bash {q(staged / 'instalador' / 'instalar.sh')}\n"
        "rc=$?\n"
        "if [ $rc -ne 0 ]; then echo; echo \"La actualización falló (código $rc). Tu versión anterior sigue instalada.\";"
        " echo 'Puedes cerrar esta ventana.'; fi\n",
        encoding="utf-8")
    script.chmod(0o755)
    return script


def launch(staged: Path) -> dict:
    script = write_apply_script(staged)
    if not sysinfo.IS_MAC:
        return {"script": str(script), "opened": False}
    r = subprocess.run(["open", "-a", "Terminal", str(script)], capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise UpdateError("No se pudo abrir Terminal: " + r.stderr.strip()[-200:])
    return {"script": str(script), "opened": True}


def cleanup(keep: int = 1) -> None:
    """Borra actualizaciones preparadas antiguas (se llama al arrancar)."""
    d = get_paths().runtime / "update"
    if not d.exists():
        return
    dirs = sorted([p for p in d.iterdir() if p.is_dir()], key=lambda p: p.stat().st_mtime, reverse=True)
    for p in dirs[keep:]:
        shutil.rmtree(p, ignore_errors=True)
