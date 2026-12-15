"""Motor de demostración (sin IA).

Hace un movimiento de cámara tipo «Ken Burns» sobre la imagen. Sirve para probar la
interfaz, el registro de trazabilidad y las pruebas automáticas en cualquier
equipo (incluido Linux/CI). Solo aparece con ``ASCV2_DEV=1``.
"""

from __future__ import annotations

import os
import sys

from ascv2.engines.base import Engine, GenRequest


class DemoEngine(Engine):
    name = "demo"
    env = "core"

    def python(self) -> str:
        return sys.executable

    def command(self, req: GenRequest) -> list[str]:
        return [
            self.python(), "-m", "ascv2.engines.demo_render",
            "--image", str(req.image),
            "--prompt", req.prompt,
            "--width", str(req.width),
            "--height", str(req.height),
            "--frames", str(req.frames),
            "--fps", str(req.fps),
            "--seed", str(req.seed),
            "--steps", str(req.steps or 4),
            "--output", str(req.output),
        ] + (["--end-image", str(req.end_image)] if req.end_image else []) + (
            # 2.2: la pista de diálogo (vía a2v) se incrusta tal cual, para probar el flujo de personajes
            ["--audio", str(req.extra["audio"])] if req.extra.get("audio") else []) + (
            ["--sheet", str(req.extra["sheet"])] if req.extra.get("sheet") else []) + (
            # Solo desarrollo: ralentiza los pasos para ver la cola en marcha (capturas de la ayuda).
            ["--step-delay", os.environ["ASCV2_DEMO_STEP_DELAY"]] if os.environ.get("ASCV2_DEMO_STEP_DELAY") else [])
