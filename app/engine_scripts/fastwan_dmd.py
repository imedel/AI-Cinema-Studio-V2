"""FastWan2.2-TI2V-5B (DMD, 3 pasos) sobre mlx-video.

Se ejecuta DENTRO del entorno ``envs/wan``. mlx-video (commit fijado en
``models.json``) implementa Wan2.2 TI2V-5B, pero no el muestreo de los modelos
destilados con DMD (Distribution Matching Distillation, Yin et al., CVPR 2024 /
DMD2, NeurIPS 2024) que usa FastVideo para FastWan. Este script añade ese
planificador y llama al ``generate`` de mlx-video sin modificar su código.

Muestreo DMD con re-ruido (el de FastVideo):
  para cada sigma_i de la lista (p. ej. 1.0, 0.757, 0.522):
     v  = modelo(x_t, t = sigma_i * 1000)            # predicción de velocidad
     x0 = x_t - sigma_i * v                            # estimación limpia
     x_{t+1} = (1 - sigma_{i+1}) * x0 + sigma_{i+1} * ruido_nuevo
  y en el último paso (sigma = 0) se devuelve x0.

Las sigmas se leen de ``config.json["fastwan_dmd"]`` del modelo
(lBroth/FastWan2.2-TI2V-5B-MLX publica [1.0, 0.757, 0.522, 0.0]). Con
``--dmd-warp`` se aplica el desplazamiento del flujo (shift) a esas sigmas, que es
la variante «warped» de FastVideo; queda como opción para la evaluación (Etapa 3).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def _arg(argv: list[str], name: str) -> str | None:
    if name in argv:
        i = argv.index(name)
        if i + 1 < len(argv):
            return argv[i + 1]
    return None


def make_dmd_scheduler(sigmas: list[float], renoise: bool, warp_shift: float | None):
    import mlx.core as mx

    sig = [float(s) for s in sigmas]
    if sig[-1] != 0.0:
        sig.append(0.0)
    if warp_shift:
        s = warp_shift
        sig = [(s * x) / (1.0 + (s - 1.0) * x) if x > 0 else 0.0 for x in sig]

    class FlowDMDScheduler:
        """Compatible con la interfaz de los planificadores de mlx-video."""

        def __init__(self, num_train_timesteps: int = 1000, **_: object):
            self.num_train_timesteps = num_train_timesteps
            self._sigmas_float = list(sig)
            self.sigmas = mx.array(sig)
            self.timesteps = mx.array([float(int(x * num_train_timesteps)) for x in sig[:-1]])
            self._step_index = 0

        def set_timesteps(self, num_steps: int, shift: float = 1.0) -> None:
            if num_steps != len(sig) - 1:
                print(f"[fastwan] Aviso: se piden {num_steps} pasos pero el modelo DMD usa {len(sig) - 1}; "
                      f"se usan {len(sig) - 1}.", flush=True)
            self._step_index = 0

        def step(self, model_output, timestep, sample):
            s = self._sigmas_float[self._step_index]
            s_next = self._sigmas_float[self._step_index + 1]
            x0 = sample - s * model_output
            if s_next <= 0.0:
                out = x0
            elif renoise:
                noise = mx.random.normal(sample.shape, dtype=sample.dtype)
                out = (1.0 - s_next) * x0 + s_next * noise
            else:
                out = sample + (s_next - s) * model_output
            self._step_index += 1
            return out

        def reset(self) -> None:
            self._step_index = 0

    return FlowDMDScheduler, len(sig) - 1


def main() -> int:
    argv = sys.argv[1:]
    warp = False
    if "--dmd-warp" in argv:
        argv.remove("--dmd-warp")
        warp = True
    model_dir = _arg(argv, "--model-dir")
    if not model_dir:
        print("Falta --model-dir", file=sys.stderr)
        return 2
    cfg = json.loads((Path(model_dir) / "config.json").read_text())
    dmd = cfg.get("fastwan_dmd") or {"sigmas": [1.0, 0.757, 0.522, 0.0], "renoise": True}
    shift = float(cfg.get("sample_shift", 5.0)) if warp else None

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from wan_local_tokenizer import install as use_local_tokenizer

    use_local_tokenizer()

    from mlx_video.models.wan_2 import scheduler as sched_mod
    from mlx_video.models.wan_2 import generate as gen_mod

    sched_cls, n_steps = make_dmd_scheduler(dmd["sigmas"], bool(dmd.get("renoise", True)), shift)
    # generate_video() importa los planificadores del módulo en cada llamada:
    # sustituirlos aquí es suficiente y no toca el código de mlx-video.
    sched_mod.FlowMatchEulerScheduler = sched_cls
    sched_mod.FlowDPMPP2MScheduler = sched_cls
    sched_mod.FlowUniPCScheduler = sched_cls

    # 3 pasos y sin CFG (guide 1.0 → mlx-video omite la pasada incondicional)
    def _set(name: str, value: str) -> None:
        if name in argv:
            argv[argv.index(name) + 1] = value
        else:
            argv.extend([name, value])

    _set("--steps", str(n_steps))
    _set("--guide-scale", "1.0")
    _set("--scheduler", "euler")
    print(f"[fastwan] DMD {n_steps} pasos, sigmas={dmd['sigmas']}, renoise={dmd.get('renoise', True)}, "
          f"warp={'shift=' + str(shift) if shift else 'no'}", flush=True)
    sys.argv = [gen_mod.__file__, *argv]
    gen_mod.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
