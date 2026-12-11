"""Adaptador LTX-2.5 / LTX-2.3 sobre ltx-2-mlx (dgrauet/ltx-2-mlx, MLX nativo).

Modo por defecto ``--distilled`` (8 + 3 pasos) con ``--low-ram``: transmite los
bloques del transformer desde el disco en cada paso, lo que permite el q8 en un
Mac de 24 GB (por eso importa que el disco sea Thunderbolt). Fotogramas 8k+1.

Admite fotograma final (``end_image``): se añade como guía en el último frame,
lo que deja preparada la interpolación entre clips de fases posteriores.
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
            cmd += ["--image", str(req.end_image), "last", "1.0", "guide"]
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
