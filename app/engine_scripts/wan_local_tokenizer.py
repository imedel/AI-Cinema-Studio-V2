"""Redirige el tokenizador umT5 de mlx-video a la copia local del disco.

mlx-video (``wan_2/generate.py``) hace ``AutoTokenizer.from_pretrained("google/umt5-xxl")``,
que consulta Hugging Face en cada ejecución (sin revisión fijada y sin funcionar sin red).
ASCV2 descarga esos ficheros una vez (modelo ``umt5-tokenizer``: commit fijado + SHA-256)
y la variable ``ASCV2_UMT5_DIR`` apunta a ellos. Si no existen, se mantiene el
comportamiento original.
"""

from __future__ import annotations

import os
from pathlib import Path

REPO = "google/umt5-xxl"


def install() -> str | None:
    local = os.environ.get("ASCV2_UMT5_DIR")
    if not local or not (Path(local) / "tokenizer_config.json").exists():
        return None
    from transformers import AutoTokenizer

    original = AutoTokenizer.from_pretrained.__func__

    def from_pretrained(cls, name, *args, **kwargs):
        if str(name) == REPO:
            name = local
        return original(cls, name, *args, **kwargs)

    AutoTokenizer.from_pretrained = classmethod(from_pretrained)
    return local
