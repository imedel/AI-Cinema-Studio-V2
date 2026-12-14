"""config.json: estado del asistente de primer arranque y preferencias.

Se escribe de forma atómica (fichero temporal + rename) para no corromperlo si se
desconecta el disco o se cierra la app a mitad de escritura.
"""

from __future__ import annotations

import copy
import json
import os
import threading
from pathlib import Path
from typing import Any

from ascv2.paths import get_paths

_LOCK = threading.RLock()

DEFAULT_CONFIG: dict[str, Any] = {
    "schema": 1,
    "wizard": {
        "completed": False,
        "step": 1,  # 1..7 (apartado 6.4)
        "checks": None,
    },
    "package": None,  # basico | recomendado | completo
    "selected_models": [],
    "licenses_accepted": {},  # licencia -> fecha ISO
    "engines": {},  # motor -> {"enabled": bool, "smoke_test": {...}}
    "defaults": {"draft": "fastwan", "final": "wan5b"},
    "defaults_source": "plan",  # plan | evaluacion (Etapa 5)
    "prompt_enhance": False,
    "enhance_backend": "auto",  # auto | vlm | llm | plantilla
    "enhance_lang": "en",  # 2.2: idioma del texto mejorado (en | es)
    "characters_dir": None,  # 2.2.1: carpeta fija de avatares (None = ASCV2/personajes)
    "default_aspect": "auto",  # proporción preferida (formats.json)
    "default_exports": [],  # formatos que se crean al terminar cada vídeo (p. ej. ["h264@1080"])
    "seed_policy": "random",  # random | fixed
    "fixed_seed": 42,
    "port": 7861,
}


def _merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def exists() -> bool:
    return get_paths().config_file.is_file()


def load() -> dict[str, Any]:
    p = get_paths().config_file
    with _LOCK:
        if not p.is_file():
            return copy.deepcopy(DEFAULT_CONFIG)
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            # Copia de seguridad del fichero dañado y se empieza de cero.
            try:
                p.replace(p.with_suffix(".json.corrupto"))
            except OSError:
                pass
            return copy.deepcopy(DEFAULT_CONFIG)
        return _merge(DEFAULT_CONFIG, data)


def save(cfg: dict[str, Any]) -> None:
    p = get_paths().config_file
    with _LOCK:
        write_json_atomic(p, cfg)


def update(patch: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        cfg = _merge(load(), patch)
        save(cfg)
        return cfg


def write_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def read_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default
