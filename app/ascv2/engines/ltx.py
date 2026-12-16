"""Adaptador LTX-2.5 / LTX-2.3 sobre ltx-2-mlx (dgrauet/ltx-2-mlx, MLX nativo).

Modo por defecto ``--distilled`` (8 + 3 pasos) con ``--low-ram``: transmite los
bloques del transformer desde el disco en cada paso, lo que permite el q8 en un
Mac de 24 GB (por eso importa que el disco sea Thunderbolt). Fotogramas 8k+1.

Admite fotograma final (``end_image``): se añade como guía en el último fotograma.
Es la base de «Fotograma a fotograma» (Fase 2): vídeo del fotograma 1 al 2.

2.2 · Personajes (``req.extra["pipeline"]``, ver ``ascv2/cast_pipeline.py``):

* ``generate`` + ``segments``: Prompt Relay, un ``--segment TEXTO LATENTES`` por tramo de la escena.
* ``ic-lora``: IC-LoRA «Ingredients» de LTX-2.5 con la hoja de referencia de los personajes como
  ``--video-conditioning`` (``--loop-still-references``, como el flujo de ComfyUI de Lightricks)
  y los dos fotogramas como anclas ``--image``. Con ``LTX2_LORA_MODE=unfused``: en paquetes
  cuantizados, fusionar la LoRA en los pesos int8 pierde casi toda su actualización (docs de
  ltx-2-mlx, «LoRA mode»).
  2.3: ``--single-stage`` o ``--stage-2-ic-lora`` según ``req.extra["ic_topology"]``.
  2.3.2: fuerza de la IC-LoRA en ``req.extra["ic_strength"]`` (1,3 en el flujo oficial) y, con
  ``req.extra["start_anchor"]`` = False, sin ancla en el fotograma 0 (la imagen va en la hoja como escenario).
  2.3.1: en una pasada, la receta del flujo oficial de Lightricks para Ingredients
  (``LTX-2.5_ICLoRA_Ingredients_Single_Stage_Distilled.json``: muestreador ``euler_ancestral_cfg_pp``
  a CFG 1 con texto negativo) y el negativo que sugiere la ficha de la IC-LoRA, más términos contra
  la hoja visible. ``req.extra["context_frames"]``: guías de un tramo anterior antes del fotograma 0
  (vídeos largos por tramos, ``ascv2/longvideo.py``).
* ``a2v``: ``a2v --distilled`` guiado por la pista de diálogo (sincronía labial) con los dos
  fotogramas como anclas; el vídeo final lleva esa misma pista.

En ``ic-lora`` y ``a2v`` el ancla final va con índice numérico (N − 1) en lugar de ``last``.
"""

from __future__ import annotations

from ascv2 import manifest

# Ficha de la IC-LoRA Ingredients («Suggested negative prompt») + lo que no debe aparecer: la hoja.
INGREDIENTS_NEGATIVE = ("worst quality, inconsistent motion, blurry, jittery, distorted, reference sheet, "
                        "character turnaround sheet, collage, split screen, multiple panels, grid of images, "
                        "picture-in-picture, black background panels")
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

    def env_overrides(self, req: GenRequest) -> dict[str, str]:
        return {"LTX2_LORA_MODE": "unfused"} if req.extra.get("pipeline") == "ic-lora" else {}

    def _end_strength(self, req: GenRequest) -> float:
        s = req.extra.get("end_strength")
        return 1.0 if s is None else max(0.1, min(float(s), 1.0))

    def _common_tail(self, req: GenRequest) -> list[str]:
        cmd = ["-H", str(req.height), "-W", str(req.width), "-f", str(req.frames), "--frame-rate", str(req.fps),
               "--seed", str(req.seed), "-o", str(req.output)]
        if req.extra.get("low_ram", True):
            cmd.append("--low-ram")
        if req.model_id == "ltx23-q4" and manifest.is_installed("gemma3-12b-4bit"):
            cmd += ["--gemma", str(manifest.model_path("gemma3-12b-4bit"))]
        return cmd

    def _anchors(self, req: GenRequest) -> list[str]:
        # 2.3.2: con «inicio desde la hoja» (``start_anchor`` False) nada fija el fotograma 0, como en el
        # entrenamiento de Ingredients (first_frame_conditioning_p 0.0) y en su flujo oficial
        cmd = ["--image", str(req.image), "0", "1.0"] if req.extra.get("start_anchor", True) else []
        for path, idx, strength in req.extra.get("context_frames") or []:
            # Guía fuera del clip (índice negativo = antes del fotograma 0): ltx-2-mlx ≥ 0.18 / upstream v1.6.2
            cmd += ["--image", str(path), str(int(idx)), f"{float(strength):g}", "guide"]
        if req.end_image:
            cmd += ["--image", str(req.end_image), str(req.frames - 1), f"{self._end_strength(req):g}", "guide"]
        return cmd

    def command(self, req: GenRequest) -> list[str]:
        if req.model_dir is None:
            raise ValueError("Falta la carpeta del modelo")
        pipeline = req.extra.get("pipeline") or "generate"
        if pipeline == "a2v":
            if not req.extra.get("audio"):
                raise ValueError("Falta la pista de diálogo")
            return [self.cli(), "a2v", "--distilled", "--prompt", req.prompt, "--model", str(req.model_dir),
                    "--audio", str(req.extra["audio"]), *self._anchors(req), *self._common_tail(req)]
        if pipeline == "ic-lora":
            if not (req.extra.get("ic_lora") and req.extra.get("sheet")):
                raise ValueError("Faltan la IC-LoRA o la hoja de referencia")
            # 2.3: cómo se refina con la hoja (cast_pipeline.TOPOLOGIES). Las dos opciones existen en
            # ltx-2-mlx ``ic-lora --help``: --single-stage (resolución completa, hoja en todos los pasos)
            # y --stage-2-ic-lora (el refinado conserva la IC-LoRA y la hoja, como upstream).
            topology = req.extra.get("ic_topology") or "standard"
            topo = {"single": ["--single-stage"], "stage2": ["--stage-2-ic-lora"]}.get(topology, [])
            if topology == "single" and (req.extra.get("ic_sampler") or "cfgpp") == "cfgpp":
                # ltx-2-mlx: euler_ancestral_cfg_pp exige --single-stage y admite --negative-prompt
                topo += ["--sampler", "euler_ancestral_cfg_pp", "--negative-prompt",
                         ", ".join(x for x in (INGREDIENTS_NEGATIVE, (req.negative_prompt or "").strip()) if x)]
            strength = f"{float(req.extra.get('ic_strength') or 1.0):g}"  # 2.3.2: 1,3 en el flujo oficial de ComfyUI
            strength += "" if "." in strength else ".0"
            return [self.cli(), "ic-lora", "--prompt", req.prompt, "--model", str(req.model_dir),
                    "--lora", str(req.extra["ic_lora"]), strength,
                    "--video-conditioning", str(req.extra["sheet"]), "1.0", "--loop-still-references",
                    *topo, *self._anchors(req), *self._common_tail(req)]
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
            cmd += ["--image", str(req.end_image), "last", f"{self._end_strength(req):g}", "guide"]
        for text, n in req.extra.get("segments") or []:  # 2.2: Prompt Relay (un tramo por momento)
            cmd += ["--segment", str(text), str(int(n))]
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
