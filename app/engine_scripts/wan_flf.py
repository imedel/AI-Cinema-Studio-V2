"""2.3.1 · Wan2.2 I2V-A14B con fotograma inicial **y final** (experimental) sobre mlx-video.

mlx-video (commit fijado 87db56a5) solo condiciona el primer fotograma en Wan2.2 I2V-A14B: codifica con
la VAE de Wan2.1 un vídeo ``[imagen, ceros…]`` y lo concatena por canales con una máscara de 4 canales
(1 = fotograma dado). El fotograma final se añade igual que en la referencia oficial de Wan2.1 FLF2V
(``wan/first_last_frame2video.py``: vídeo ``[inicio, ceros…, final]`` y ``msk[:, 1:-1] = 0``) y que el nodo
``WanFirstLastFrameToVideo`` de ComfyUI, que la plantilla oficial «Wan 2.2 14B First-Last Frame to Video»
usa con los mismos pesos I2V-A14B (alto y bajo ruido):

1. al codificar, el último fotograma del vídeo pasa a ser la imagen final (mismo recorte y escala que la
   inicial en mlx-video: cubrir + centrar, LANCZOS, [-1, 1]);
2. en la máscara, el último fotograma de píxel es el canal 3 del último paso latente → se pone a 1.

Wan2.2 I2V-A14B no se entrenó específicamente para esto (Wan2.1 tuvo un modelo FLF2V aparte), por eso
es experimental. Los parches son funciones puras con el módulo de arrays como parámetro (``xp``: mlx o
numpy) para poder probarlas sin Mac. Uso: igual que ``wan_run.py`` más ``--end-image RUTA``.
"""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

MASK_CHANNELS = 4  # Wan I2V: 4 canales de máscara antes de los 16 latentes


def end_frame_array(path: str | Path, width: int, height: int) -> np.ndarray:
    """Imagen → ``[3, H, W]`` en [-1, 1], igual que mlx-video prepara la imagen inicial."""
    from PIL import Image

    img = Image.open(path).convert("RGB")
    scale = max(width / img.width, height / img.height)
    img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    x1, y1 = (img.width - width) // 2, (img.height - height) // 2
    img = img.crop((x1, y1, x1 + width, y1 + height))
    return (np.asarray(img, dtype=np.float32) / 255.0 * 2.0 - 1.0).transpose(2, 0, 1)


def put_last_frame(xp, video, end_chw):
    """``video`` ``[B, 3, F, H, W]`` → el mismo con el último fotograma = ``end_chw`` ``[3, H, W]``."""
    b = video.shape[0]
    end = xp.concatenate([end_chw[None, :, None]] * b, axis=0) if b > 1 else end_chw[None, :, None]
    return xp.concatenate([video[:, :, :-1], end], axis=2)


def mark_last(xp, y):
    """``y`` ``[4 + C, T, H, W]`` → máscara del último fotograma de píxel (canal 3, último paso) a 1."""
    last = y[:, -1:]
    one = xp.ones_like(last[MASK_CHANNELS - 1:MASK_CHANNELS])
    last = xp.concatenate([last[:MASK_CHANNELS - 1], one, last[MASK_CHANNELS:]], axis=0)
    return xp.concatenate([y[:, :-1], last], axis=1)


def is_concat_video(shape) -> bool:
    """¿Es el vídeo ``[B, 3, F, H, W]`` con varios fotogramas que codifica la vía I2V-A14B?"""
    return len(shape) == 5 and shape[1] == 3 and shape[2] > 1


def split_end_arg(argv: list[str]) -> tuple[str | None, list[str]]:
    """Quita ``--end-image RUTA`` de los argumentos (mlx-video no lo conoce)."""
    out, end, i = [], None, 0
    while i < len(argv):
        if argv[i] == "--end-image" and i + 1 < len(argv):
            end = argv[i + 1]
            i += 2
            continue
        out.append(argv[i])
        i += 1
    return end, out


def install_patches(end_path: str) -> None:
    import mlx.core as mx
    from mlx_video.models.wan_2 import utils, wan_2

    orig_load = utils.load_vae_encoder

    class _Encoder:
        def __init__(self, vae):
            self._vae = vae

        def encode(self, x, *a, **kw):
            if is_concat_video(x.shape):
                end = mx.array(end_frame_array(end_path, int(x.shape[4]), int(x.shape[3]))).astype(x.dtype)
                x = put_last_frame(mx, x, end)
                print("FLF: fotograma final añadido al vídeo de condición", flush=True)
            return self._vae.encode(x, *a, **kw)

        def __getattr__(self, name):
            return getattr(self._vae, name)

    def load_vae_encoder(model_path, config=None):
        vae = orig_load(model_path, config)
        return _Encoder(vae) if config is not None and getattr(config, "vae_z_dim", None) == 16 else vae

    utils.load_vae_encoder = load_vae_encoder  # generate.py lo importa por nombre al ejecutarse (runpy)

    orig_call = wan_2.WanModel.__call__

    def __call__(self, *args, **kw):
        y = kw.get("y")
        if y is not None:
            done: dict[int, object] = {}
            fixed = []
            for v in y:  # misma identidad para entradas repetidas (CFG): mlx-video lo aprovecha
                if id(v) not in done:
                    done[id(v)] = mark_last(mx, v) if v.shape[0] > MASK_CHANNELS else v
                fixed.append(done[id(v)])
            kw["y"] = fixed
        return orig_call(self, *args, **kw)

    wan_2.WanModel.__call__ = __call__


if __name__ == "__main__":
    from wan_local_tokenizer import install

    end, rest = split_end_arg(sys.argv[1:])
    if not end:
        sys.exit("wan_flf.py necesita --end-image")
    install()
    install_patches(end)
    sys.argv = ["mlx_video.models.wan_2.generate", *rest]
    runpy.run_module("mlx_video.models.wan_2.generate", run_name="__main__", alter_sys=True)
