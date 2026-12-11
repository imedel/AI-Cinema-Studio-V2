"""Registro de motores."""

from __future__ import annotations

from ascv2.engines.base import Engine, GenRequest
from ascv2.engines.demo import DemoEngine
from ascv2.engines.ltx import LTXEngine
from ascv2.engines.wan import FastWanEngine, Wan5BEngine, Wan14BEngine

REGISTRY: dict[str, type[Engine]] = {
    "wan5b": Wan5BEngine,
    "fastwan": FastWanEngine,
    "ltx": LTXEngine,
    "wan14b": Wan14BEngine,
    "demo": DemoEngine,
}


def get_engine(name: str) -> Engine:
    try:
        return REGISTRY[name]()
    except KeyError as e:
        raise ValueError(f"Motor desconocido: {name}. Opciones: {', '.join(REGISTRY)}") from e


__all__ = ["Engine", "GenRequest", "REGISTRY", "get_engine"]
