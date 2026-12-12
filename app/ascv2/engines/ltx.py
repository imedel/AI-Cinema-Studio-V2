"""Adaptador LTX-2.5 / LTX-2.3 sobre ltx-2-mlx (dgrauet/ltx-2-mlx, MLX nativo).

Modo por defecto ``--distilled`` (8 + 3 pasos) con ``--low-ram``: transmite los
bloques del transformer desde el disco en cada paso, lo que permite el q8 en un
Mac de 24 GB (por eso importa que el disco sea Thunderbolt). Fotogramas 8k+1.

Admite fotograma final (``end_image``): se añade como guía en el último fotograma.
Es la base de «Fotograma a fotograma» (Fase 2): vídeo del fotograma 1 al 2.
"""

from __future__ import annotations

from ascv2 import manifest
from ascv2.engines.base import Engine, GenRequest
from ascv2.paths import get_paths


class LTXEngine(Engine):
    name = "ltx"
    env = "ltx"
    capabilities = ("i2v", "audio", "end_frame")

    def cli(self) -> str:
        return str(get_paths().env_dir(self.env) / "bin" / "ltx-2-mlx")

    def effective_steps(self, req: GenRequest):
        mode = req.extra.get("mode", "distilled")
        return "8+3 (destilado)" if mode == "distilled" else req.steps

    def command(self, req: GenRequest) -> list[str]:
        if req.model_dir is None:
            raise ValueError("Falta la carpeta del modelo")
        mode = req.extra.get("mode", "distilled")
        cmd = [
            self.cli(), "generate",
            "--prompt", req.prompt,
            "--model", str(req.model_dir),
            "--image", str(req.image),
            "-H", str(req.height),
            "-W", str(req.width),
            "-f", str(req.frames),
            "--frame-rate", str(req.fps),
            "--seed", str(req.seed),
            "-o", str(req.output),
        ]
        if req.end_image:
            # Fotograma final como guía en el último fotograma (docs/PIPELINES.md de ltx-2-mlx:
            # «--image start.png 0 1.0 --image end.png last 1.0»). La vinculación «guide» es la
            # válida para «last»; 0.7 es el valor de Lightricks para inicio/final más libre.
            s = req.extra.get("end_strength")
            s = 1.0 if s is None else max(0.1, min(float(s), 1.0))
            cmd += ["--image", str(req.end_image), "last", f"{s:g}", "guide"]
        flag = {"distilled": "--distilled", "two-stage": "--two-stage", "one-stage": "--one-stage",
                "two-stages-hq": "--two-stages-hq"}.get(mode, "--distilled")
        cmd.append(flag)
        if mode != "distilled":
            if req.steps and mode == "one-stage":
                cmd += ["--steps", str(req.steps)]
            if req.negative_prompt:
                cmd += ["--negative-prompt", req.negative_prompt]
        if req.extra.get("low_ram", True):
            cmd.append("--low-ram")
        # LTX-2.3 necesita el codificador Gemma 3 aparte (2.5 lo trae en el paquete)
        if req.model_id == "ltx23-q4" and manifest.is_installed("gemma3-12b-4bit"):
            cmd += ["--gemma", str(manifest.model_path("gemma3-12b-4bit"))]
        return cmd
