"""Ejecuta ``mlx_video.models.wan_2.generate`` con el tokenizador umT5 local.

Se usa para ``wan5b`` y ``wan14b`` (``fastwan_dmd.py`` hace lo mismo antes de su
planificador). Los argumentos se pasan tal cual a mlx-video.
"""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from wan_local_tokenizer import install  # noqa: E402

if __name__ == "__main__":
    install()
    sys.argv = ["mlx_video.models.wan_2.generate", *sys.argv[1:]]
    runpy.run_module("mlx_video.models.wan_2.generate", run_name="__main__", alter_sys=True)
