"""Dónde se guardan los proyectos (ASCV2 2.1).

Dos ubicaciones:

* **predeterminada**: ``ASCV2/projects/`` en el disco de ASCV2 (como hasta ahora).
* **propia**: una carpeta que elige el usuario (``config.json`` → ``projects_dir``), por ejemplo
  otra carpeta del mismo disco, un disco de proyectos o una carpeta sincronizada.

Cada vídeo se identifica por su *job*: la ruta relativa a su ubicación. Los de la carpeta propia
llevan el prefijo ``@propia/`` para que no se confundan aunque tengan el mismo nombre. Así las
URL (``/files/<job>/video.mp4``) y las acciones (regenerar, exportar, borrar) funcionan igual en
las dos ubicaciones y la carpeta propia se puede cambiar sin tocar los vídeos ya creados en la
predeterminada.

La carpeta propia es la única ruta absoluta que guarda ASCV2 en su configuración (la elige el
usuario fuera del disco de ASCV2). Si no está disponible (disco desconectado), ASCV2 avisa y no
guarda en otro sitio sin que el usuario lo sepa.
"""

from __future__ import annotations

import os
from pathlib import Path

from ascv2 import config
from ascv2.paths import get_paths

CUSTOM_PREFIX = "@propia/"
LOCATIONS = ("predeterminada", "propia")


class ProjectsDirError(ValueError):
    pass


def default_root() -> Path:
    return get_paths().projects


def configured_custom() -> str | None:
    v = config.load().get("projects_dir")
    return str(v) if v else None


def custom_root() -> Path | None:
    """Carpeta propia si está configurada **y** disponible ahora mismo."""
    v = configured_custom()
    if not v:
        return None
    p = Path(v).expanduser()
    return p if p.is_dir() else None


def validate_custom(path: str) -> Path:
    """Comprueba que una carpeta elegida por el usuario sirve para guardar proyectos."""
    return validate_user_folder(path, [(default_root(), "Esa carpeta está dentro de la carpeta predeterminada: elige otra")])


def validate_user_folder(path: str, forbid: list[tuple[Path, str]] = ()) -> Path:
    """Carpeta elegida por el usuario (proyectos 2.1, avatares 2.2.1): absoluta, suya, escribible y fuera de ASCV2.

    ``forbid``: carpetas (y su contenido) que tampoco valen, con el mensaje para cada una.
    """
    if not path or not isinstance(path, str):
        raise ProjectsDirError("Elige una carpeta")
    p = Path(path).expanduser()
    if not p.is_absolute():
        raise ProjectsDirError("La ruta debe ser absoluta (por ejemplo /Volumes/Proyectos/Videos)")
    p = p.resolve()
    if p == Path(p.anchor) or p == Path.home().resolve():
        raise ProjectsDirError("Elige una carpeta concreta, no la raíz del disco ni tu carpeta de usuario")
    home = Path.home().resolve()
    system = [Path(x) for x in ("/Applications", "/System", "/Library", "/usr", "/bin", "/sbin", "/etc",
                                "/private", "/opt", "/var", "/cores")] + [home / "Library", home / "Applications"]
    for sd in system:
        if p == sd or sd in p.parents:
            raise ProjectsDirError("Esa es una carpeta del sistema: elige una carpeta tuya (por ejemplo en Documentos o en un disco de datos)")
    if p.parent == Path("/Volumes"):
        raise ProjectsDirError("Elige o crea una carpeta dentro del disco (por ejemplo /Volumes/Datos/Videos), no el disco entero")
    if len(p.parts) > 2 and p.parts[1] == "Volumes" and not Path("/Volumes", p.parts[2]).is_dir():
        # 2.2.1: no crear «/Volumes/Disco/...» en el disco interno cuando el externo no está conectado
        raise ProjectsDirError(f"El disco «{p.parts[2]}» no está conectado: conéctalo y vuelve a intentarlo")
    paths = get_paths()
    for inside in (paths.app, paths.root / "app", paths.runtime, paths.envs, paths.models, paths.voices, paths.logs):
        r = inside.resolve()
        if p == r or r in p.parents:
            raise ProjectsDirError("Esa carpeta es interna de ASCV2: elige otra")
    for f, msg in forbid:
        d = Path(f).resolve()
        if p == d or d in p.parents:
            raise ProjectsDirError(msg)
    root = paths.root.resolve()
    if p == root or p in root.parents:
        raise ProjectsDirError("Esa carpeta contiene ASCV2: elige una carpeta distinta")
    try:
        p.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise ProjectsDirError(f"No se pudo crear la carpeta: {e}") from e
    if not os.access(p, os.W_OK):
        raise ProjectsDirError("No tienes permiso de escritura en esa carpeta")
    return p


def location_default() -> str:
    loc = config.load().get("projects_location") or "predeterminada"
    return loc if loc in LOCATIONS else "predeterminada"


def output_root(save_to: str | None = None) -> tuple[Path, str]:
    """Carpeta donde se creará un vídeo nuevo y su nombre de ubicación."""
    loc = save_to if save_to in LOCATIONS else location_default()
    if loc == "propia":
        c = custom_root()
        if c is None:
            raise ProjectsDirError(
                "La carpeta propia de proyectos no está disponible"
                + (f" ({configured_custom()})" if configured_custom() else "")
                + ": conecta el disco o elige «Carpeta predeterminada» en Ajustes.")
        return c, "propia"
    return default_root(), "predeterminada"


def roots() -> list[tuple[str, Path]]:
    out = [("predeterminada", default_root())]
    c = custom_root()
    if c is not None:
        out.append(("propia", c))
    return out


def _inside(base: Path, rel: str) -> Path:
    b = base.resolve()
    p = (b / rel).resolve()
    if b not in p.parents:  # ni fuera ni la propia carpeta raíz (nunca se borra entera)
        raise ProjectsDirError("Ruta no válida")
    return p


def job_dir(job: str) -> Path:
    """Carpeta de un vídeo a partir de su *job* (con o sin ``@propia/``)."""
    job = (job or "").strip()
    if job.startswith(CUSTOM_PREFIX):
        c = custom_root()
        if c is None:
            raise ProjectsDirError("La carpeta propia de proyectos no está disponible")
        return _inside(c, job[len(CUSTOM_PREFIX):])
    return _inside(default_root(), job)


def job_id(path: Path) -> str:
    """*job* de una carpeta de vídeo (inversa de :func:`job_dir`)."""
    p = Path(path).resolve()
    c = custom_root()
    if c is not None:
        cr = c.resolve()
        if p == cr or cr in p.parents:
            return CUSTOM_PREFIX + str(p.relative_to(cr))
    return str(p.relative_to(default_root().resolve()))


def status() -> dict:
    conf = configured_custom()
    return {"default": str(default_root()), "custom": conf, "custom_available": custom_root() is not None,
            "location": location_default()}
