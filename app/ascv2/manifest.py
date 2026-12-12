"""Manifiesto de modelos (models.json) y estado de instalación (models.lock.json)."""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Any

from ascv2.config import read_json
from ascv2.paths import get_paths


class ManifestError(RuntimeError):
    pass


@lru_cache(maxsize=1)
def load_manifest() -> dict[str, Any]:
    data = read_json(get_paths().manifest)
    if not data or "models" not in data:
        raise ManifestError(f"No se pudo leer el manifiesto {get_paths().manifest}")
    return data


def reload_manifest() -> dict[str, Any]:
    load_manifest.cache_clear()
    return load_manifest()


def dev_mode() -> bool:
    return os.environ.get("ASCV2_DEV", "") not in ("", "0", "false")


def models() -> dict[str, dict]:
    return load_manifest()["models"]


def model(model_id: str) -> dict:
    try:
        return models()[model_id]
    except KeyError as e:
        raise ManifestError(f"Modelo desconocido: {model_id}") from e


def engines(include_dev: bool | None = None) -> dict[str, dict]:
    inc = dev_mode() if include_dev is None else include_dev
    return {k: v for k, v in load_manifest()["engines"].items() if inc or not v.get("dev_only")}


def engine(name: str) -> dict:
    try:
        return load_manifest()["engines"][name]
    except KeyError as e:
        raise ManifestError(f"Motor desconocido: {name}") from e


def packages() -> dict[str, dict]:
    return load_manifest()["packages"]


def licenses() -> dict[str, dict]:
    return load_manifest()["licenses"]


def engine_packages() -> dict[str, dict]:
    return load_manifest()["engine_packages"]


def expand_requirements(model_ids: list[str]) -> list[str]:
    """Añade dependencias (``requires``) conservando el orden y sin duplicados."""
    out: list[str] = []

    def add(mid: str) -> None:
        if mid in out:
            return
        for dep in model(mid).get("requires", []):
            add(dep)
        out.append(mid)

    for m in model_ids:
        add(m)
    return out


def package_models(pkg: str, with_prompt_llm: bool = False) -> list[str]:
    try:
        ids = list(packages()[pkg]["models"])
    except KeyError as e:
        raise ManifestError(f"Paquete desconocido: {pkg}") from e
    if with_prompt_llm:
        # 2.0: el modelo de visión mira la foto y sigue las instrucciones del motor elegido
        ids.append("prompt-vlm")
    return expand_requirements(ids)


def package_size_gb(pkg: str, with_prompt_llm: bool = False) -> float:
    return round(sum(model(m)["size_gb"] for m in package_models(pkg, with_prompt_llm)), 1)


# --- estado instalado ---------------------------------------------------------

def lock() -> dict[str, Any]:
    return read_json(get_paths().models_lock, default={"schema": 1, "models": {}}) or {"schema": 1, "models": {}}


def installed_entry(model_id: str) -> dict | None:
    entry = lock().get("models", {}).get(model_id)
    if entry and entry.get("status") == "ok":
        return entry
    return None


def is_installed(model_id: str) -> bool:
    return installed_entry(model_id) is not None


def model_path(model_id: str):
    """Carpeta que se pasa al motor (tiene en cuenta subcarpetas y conversiones)."""
    entry = installed_entry(model_id)
    base = get_paths().model_dir(model_id)
    if entry and entry.get("ready_subdir"):
        return base / entry["ready_subdir"]
    return base


def engine_model(engine_name: str, preferred: str | None = None) -> str | None:
    """Primer modelo instalado para un motor (o el preferido si está instalado)."""
    spec = engine(engine_name)
    if engine_name == "demo":
        return None
    candidates = list(spec.get("models", []))
    if preferred and preferred in candidates:
        candidates.remove(preferred)
        candidates.insert(0, preferred)
    for mid in candidates:
        if is_installed(mid):
            return mid
    return None


def engine_available(engine_name: str) -> bool:
    if engine_name == "demo":
        return True
    return engine_model(engine_name) is not None
