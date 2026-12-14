"""Rutas portátiles de ASCV2.

Todo vive dentro de la carpeta ``ASCV2/`` del disco Thunderbolt (apartado 6.2 del plan):

    ASCV2/
      Abrir ASCV2.command   lanzador (doble clic: abre Terminal)
      runtime/          uv, Python 3.12 autónomo, ffmpeg, caché de uv
      envs/             un entorno por motor (core, wan, ltx, enhance, eval)
      models/           pesos descargados (+ HF_HOME)
      app/              este código, models.json, lockfiles
      projects/         entradas, vídeos y JSON de trazabilidad
      voces/            voces clonadas o creadas (2.1)
      logs/             registros
      config.json       estado del asistente y preferencias

Las rutas se calculan siempre a partir de dónde está montado el disco, nunca se
guardan rutas absolutas en la configuración: así el disco funciona aunque macOS
lo monte con otro nombre o se conecte a otro Mac.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

ENV_NAMES = ("core", "wan", "ltx", "enhance", "eval", "tts", "image")


@dataclass(frozen=True)
class Paths:
    root: Path
    app: Path

    # --- carpetas principales -------------------------------------------------
    @property
    def runtime(self) -> Path:
        return self.root / "runtime"

    @property
    def runtime_bin(self) -> Path:
        return self.runtime / "bin"

    @property
    def envs(self) -> Path:
        return self.root / "envs"

    @property
    def models(self) -> Path:
        return self.root / "models"

    @property
    def blobs(self) -> Path:
        """Almacén por contenido (SHA-256): ficheros idénticos se guardan una vez."""
        return self.models / ".blobs"

    @property
    def hf_home(self) -> Path:
        return self.models / "hf"

    @property
    def projects(self) -> Path:
        return self.root / "projects"

    @property
    def voices(self) -> Path:
        """Biblioteca de voces (2.1): una carpeta por voz con ref.wav y meta.json."""
        return self.root / "voces"

    @property
    def characters(self) -> Path:
        """Biblioteca de personajes (2.2): una carpeta por personaje con meta.json y sus referencias."""
        return self.root / "personajes"

    @property
    def logs(self) -> Path:
        return self.root / "logs"

    @property
    def config_file(self) -> Path:
        return self.root / "config.json"

    # --- ficheros de la app ---------------------------------------------------
    @property
    def manifest(self) -> Path:
        return self.app / "models.json"

    @property
    def models_lock(self) -> Path:
        """Revisiones exactas y SHA-256 de lo realmente descargado."""
        return self.models / "models.lock.json"

    @property
    def engine_scripts(self) -> Path:
        return self.app / "engine_scripts"

    @property
    def env_projects(self) -> Path:
        return self.app / "envs"

    @property
    def benchmark_dir(self) -> Path:
        return self.projects / "benchmark"

    def env_dir(self, name: str) -> Path:
        return self.envs / name

    def env_python(self, name: str) -> Path:
        return self.env_dir(name) / "bin" / "python"

    def env_project(self, name: str) -> Path:
        """Proyecto uv (pyproject + uv.lock) de cada entorno."""
        return self.app if name == "core" else self.env_projects / name

    def model_dir(self, model_id: str) -> Path:
        return self.models / model_id

    @property
    def uv(self) -> Path:
        return self.runtime_bin / "uv"

    def ensure(self) -> None:
        for p in (self.runtime_bin, self.envs, self.models, self.blobs, self.hf_home,
                  self.projects, self.logs):
            p.mkdir(parents=True, exist_ok=True)

    def environ(self) -> dict[str, str]:
        """Variables de entorno que fijan TODO dentro del disco."""
        env = dict(os.environ)
        env.update(
            ASCV2_ROOT=str(self.root),
            ASCV2_APP=str(self.app),
            HF_HOME=str(self.hf_home),
            HF_HUB_CACHE=str(self.hf_home / "hub"),
            HF_XET_CACHE=str(self.hf_home / "xet"),
            UV_CACHE_DIR=str(self.runtime / "uv-cache"),
            UV_PYTHON_INSTALL_DIR=str(self.runtime / "python"),
            UV_PYTHON_PREFERENCE="only-managed",
            UV_TOOL_DIR=str(self.runtime / "uv-tools"),
            XDG_CACHE_HOME=str(self.runtime / "cache"),
            TORCH_HOME=str(self.models / "torch"),
            MPLCONFIGDIR=str(self.runtime / "cache" / "matplotlib"),
            ASCV2_UMT5_DIR=str(self.model_dir("umt5-tokenizer")),
            PYTHONNOUSERSITE="1",
        )
        env["PATH"] = os.pathsep.join([str(self.runtime_bin), env.get("PATH", "/usr/bin:/bin")])
        return env


def _detect() -> Paths:
    app_env = os.environ.get("ASCV2_APP")
    root_env = os.environ.get("ASCV2_ROOT")
    here_app = Path(__file__).resolve().parents[1]  # .../app
    app = Path(app_env).resolve() if app_env else here_app
    if root_env:
        root = Path(root_env).resolve()
    elif (app.parent / "runtime").is_dir() or app.parent.name == "ASCV2":
        root = app.parent  # instalación portátil: ASCV2/app
    else:
        root = app.parent / ".ascv2_dev"  # copia de desarrollo (repositorio)
    return Paths(root=root, app=app)


@lru_cache(maxsize=1)
def get_paths() -> Paths:
    return _detect()


def reset_paths_cache() -> None:
    get_paths.cache_clear()
