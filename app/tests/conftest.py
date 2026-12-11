"""Cada prueba trabaja en una carpeta ASCV2 temporal y en modo desarrollo (motor «demo»)."""
from __future__ import annotations

import numpy as np
import pytest
from PIL import Image


@pytest.fixture(autouse=True)
def ascv2_root(tmp_path, monkeypatch):
    root = tmp_path / "ASCV2"
    root.mkdir()
    monkeypatch.setenv("ASCV2_ROOT", str(root))
    monkeypatch.setenv("ASCV2_DEV", "1")
    from ascv2 import paths

    paths.reset_paths_cache()
    paths.get_paths().ensure()
    yield root
    paths.reset_paths_cache()


def make_image(path, w=900, h=600):
    y, x = np.mgrid[0:h, 0:w]
    a = np.stack([(x * 255 // w), (y * 255 // h), ((x + y) * 255 // (w + h))], -1).astype(np.uint8)
    Image.fromarray(a).save(path)
    return path


@pytest.fixture
def image(tmp_path):
    return make_image(tmp_path / "foto.png")
