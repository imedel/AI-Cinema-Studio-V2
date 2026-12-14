"""Capa de motores (backends): un adaptador por modelo, intercambiables.

El resto de ASCV2 solo conoce ``GenRequest`` → comando → MP4. Cuando salga un
modelo mejor basta con añadir un adaptador y una entrada en ``models.json``.
Cada motor se ejecuta en su propio entorno (``envs/<env>``) como subproceso, de
modo que sus dependencias no chocan y la memoria se libera al terminar.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ascv2.paths import get_paths

_PROGRESS_RE = re.compile(r"(\d+)\s*/\s*(\d+)\s*\[")
_PROGRESS_RE2 = re.compile(r"[Ss]tep\s+(\d+)\s*(?:/|of)\s*(\d+)")


@dataclass
class GenRequest:
    image: Path
    prompt: str
    output: Path
    width: int
    height: int
    frames: int
    seed: int
    steps: int | None = None
    guide_scale: float | str | None = None
    fps: int = 24
    negative_prompt: str | None = None
    model_id: str | None = None
    model_dir: Path | None = None
    end_image: Path | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class Engine:
    name: str = "base"
    env: str = "core"
    capabilities: tuple[str, ...] = ("i2v",)

    def python(self) -> str:
        return str(get_paths().env_python(self.env))

    def command(self, req: GenRequest) -> list[str]:  # pragma: no cover - abstracto
        raise NotImplementedError

    def effective_steps(self, req: GenRequest) -> str | int | None:
        return req.steps

    def env_overrides(self, req: GenRequest) -> dict[str, str]:
        """Variables de entorno extra para el proceso del motor (p. ej. modo de LoRA de LTX)."""
        return {}

    def parse_progress(self, line: str) -> tuple[int, int] | None:
        m = _PROGRESS_RE.search(line) or _PROGRESS_RE2.search(line)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if 0 <= a <= b and b > 0:
                return a, b
        return None

    def describe(self) -> dict:
        return {"name": self.name, "env": self.env, "capabilities": list(self.capabilities)}
