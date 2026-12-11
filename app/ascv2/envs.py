"""Entornos de Python por motor, gestionados con uv y lockfiles fijados.

Los entornos virtuales de Python no se pueden mover de ruta (guardan rutas
absolutas). Cada entorno guarda un sello ``.ascv2_stamp.json`` con la ruta donde
se creó y el hash de su ``uv.lock``. Si el disco se monta en otra ruta o el lock
cambia, el entorno se recrea desde el lockfile (``uv sync --frozen``) usando la
caché de uv del propio disco: uno o dos minutos y sin volver a descargar modelos.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import time
from pathlib import Path
from typing import Callable

from ascv2.paths import ENV_NAMES, get_paths

STAMP = ".ascv2_stamp.json"


class EnvError(RuntimeError):
    pass


def uv_bin() -> str:
    p = get_paths().uv
    if p.exists():
        return str(p)
    found = shutil.which("uv")
    if found:
        return found
    raise EnvError("No se encuentra uv. Ejecuta de nuevo el instalador de ASCV2.")


def lock_hash(name: str) -> str | None:
    lock = get_paths().env_project(name) / "uv.lock"
    if not lock.exists():
        return None
    return hashlib.sha256(lock.read_bytes()).hexdigest()


def stamp(name: str) -> dict | None:
    p = get_paths().env_dir(name) / STAMP
    try:
        return json.loads(p.read_text())
    except (OSError, json.JSONDecodeError):
        return None


def status(name: str) -> dict:
    paths = get_paths()
    d = paths.env_dir(name)
    py = paths.env_python(name)
    st = stamp(name)
    if not py.exists():
        return {"name": name, "state": "missing", "message": "No instalado"}
    if not st:
        return {"name": name, "state": "unknown", "message": "Sin sello: se reparará"}
    if st.get("location") != str(d):
        return {"name": name, "state": "moved", "message": f"El disco cambió de ruta ({st.get('location')}): se reparará"}
    lh = lock_hash(name)
    if lh and st.get("lock_sha256") != lh:
        return {"name": name, "state": "outdated", "message": "El lockfile cambió: se actualizará"}
    return {"name": name, "state": "ok", "message": "Listo", "synced_at": st.get("synced_at")}


def is_ready(name: str) -> bool:
    return status(name)["state"] == "ok"


def _run_logged(cmd: list[str], env: dict, log: Callable[[str], None], cwd: Path | None = None) -> int:
    log("$ " + " ".join(cmd))
    proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, bufsize=1)
    assert proc.stdout is not None
    for line in proc.stdout:
        log(line.rstrip())
    return proc.wait()


def sync(name: str, log: Callable[[str], None] = print, force: bool = False) -> None:
    """Crea o repara el entorno ``name`` a partir de su proyecto uv."""
    if name not in ENV_NAMES:
        raise EnvError(f"Entorno desconocido: {name}")
    paths = get_paths()
    st = status(name)
    if st["state"] == "ok" and not force:
        log(f"Entorno {name}: listo")
        return
    d = paths.env_dir(name)
    if st["state"] in ("moved", "unknown") and d.exists():
        log(f"Entorno {name}: {st['message']}")
        shutil.rmtree(d)
    project = paths.env_project(name)
    if not (project / "pyproject.toml").exists():
        raise EnvError(f"Falta {project / 'pyproject.toml'}")
    env = paths.environ()
    env["UV_PROJECT_ENVIRONMENT"] = str(d)
    has_lock = (project / "uv.lock").exists()
    base = [uv_bin(), "sync", "--project", str(project), "--python", "3.12", "--no-dev"]
    if has_lock:
        # 1º sin red (caché del disco); si falta algo, con red.
        rc = _run_logged(base + ["--frozen", "--offline"], env, log)
        if rc != 0:
            log("Sin todo en caché: se completa con conexión a internet…")
            rc = _run_logged(base + ["--frozen"], env, log)
    else:
        rc = _run_logged(base, env, log)
    if rc != 0:
        raise EnvError(f"No se pudo preparar el entorno {name} (código {rc}). Revisa la conexión y el registro.")
    (d / STAMP).write_text(json.dumps({
        "location": str(d),
        "lock_sha256": lock_hash(name),
        "synced_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }, indent=2))
    log(f"Entorno {name}: listo")


def run_in_env(name: str, args: list[str], **kw) -> subprocess.CompletedProcess:
    py = get_paths().env_python(name)
    if not py.exists():
        raise EnvError(f"El entorno {name} no está instalado")
    env = kw.pop("env", None) or get_paths().environ()
    return subprocess.run([str(py), *args], env=env, **kw)


def all_status() -> list[dict]:
    return [status(n) for n in ENV_NAMES]
