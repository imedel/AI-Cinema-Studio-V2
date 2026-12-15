"""Adaptadores Wan sobre mlx-video (Blaizzy/mlx-video, MLX nativo).

* ``wan5b``  — Wan2.2-TI2V-5B (q8/q4). Resolución múltiplo de 32, frames 4n+1.
* ``fastwan`` — FastWan2.2-TI2V-5B destilado DMD: 3 pasos sin CFG. mlx-video no trae
  el muestreo DMD, así que se ejecuta ``engine_scripts/fastwan_dmd.py``, que añade
  ese planificador y llama al mismo ``generate`` de mlx-video.
* ``wan14b`` — Wan2.2-I2V-A14B (MoE de dos expertos, q4). Experimental en 24 GB. 2.3.1: con fotograma
  final usa ``engine_scripts/wan_flf.py`` (condición de primer y último fotograma, como Wan2.1 FLF2V y el
  nodo ``WanFirstLastFrameToVideo`` de ComfyUI; experimental).
"""

from __future__ import annotations

from ascv2.engines.base import Engine, GenRequest
from ascv2.paths import get_paths

WAN_MODULE = "mlx_video.models.wan_2.generate"


def _wan_runner() -> str:
    # Envoltorio que ejecuta WAN_MODULE con el tokenizador umT5 local (sin red, commit fijado)
    return str(get_paths().engine_scripts / "wan_run.py")


def _wan_args(req: GenRequest) -> list[str]:
    if req.model_dir is None:
        raise ValueError("Falta la carpeta del modelo")
    args = [
        "--model-dir", str(req.model_dir),
        "--image", str(req.image),
        "--prompt", req.prompt,
        "--width", str(req.width),
        "--height", str(req.height),
        "--num-frames", str(req.frames),
        "--seed", str(req.seed),
        "--output-path", str(req.output),
        "--tiling", str(req.extra.get("tiling", "auto")),
    ]
    if req.steps:
        args += ["--steps", str(req.steps)]
    if req.guide_scale is not None:
        args += ["--guide-scale", str(req.guide_scale)]
    if req.negative_prompt:
        args += ["--negative-prompt", req.negative_prompt]
    if req.extra.get("trim_first_frames"):
        args += ["--trim-first-frames", str(int(req.extra["trim_first_frames"]))]
    return args


class Wan5BEngine(Engine):
    name = "wan5b"
    env = "wan"

    def command(self, req: GenRequest) -> list[str]:
        return [self.python(), _wan_runner(), *_wan_args(req)]


class FastWanEngine(Engine):
    name = "fastwan"
    env = "wan"

    def command(self, req: GenRequest) -> list[str]:
        script = get_paths().engine_scripts / "fastwan_dmd.py"
        req.guide_scale = 1.0  # destilado: sin CFG
        req.steps = 3
        args = _wan_args(req)
        if req.extra.get("dmd_warp"):
            args.append("--dmd-warp")
        return [self.python(), str(script), *args]


class Wan14BEngine(Engine):
    name = "wan14b"
    env = "wan"

    def command(self, req: GenRequest) -> list[str]:
        req.extra.setdefault("trim_first_frames", 1)  # recomendado por mlx-video para 14B
        if req.end_image:  # 2.3.1: fotograma inicial y final (experimental)
            script = str(get_paths().engine_scripts / "wan_flf.py")
            return [self.python(), script, *_wan_args(req), "--end-image", str(req.end_image)]
        return [self.python(), _wan_runner(), *_wan_args(req)]
