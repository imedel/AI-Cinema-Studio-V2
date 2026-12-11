"""Extremo a extremo con el motor «demo»: generar, trazabilidad, regenerar y comparar."""
import json

from ascv2 import runner
from ascv2.runner import GenParams


def test_generate_and_regenerate_identical(image, ascv2_root):
    trace = runner.generate(GenParams(image=str(image), prompt="la cámara se acerca", engine="demo",
                                      preset="draft", seed=42))
    job = ascv2_root / "projects" / trace["job"]
    assert (job / "video.mp4").stat().st_size > 1000
    saved = json.loads((job / "video.json").read_text())
    for key in ("engine", "model", "params", "timing", "memory", "output", "input_image", "environment"):
        assert key in saved
    assert saved["params"]["seed"] == 42
    assert saved["params"]["frames"] % 4 == 1
    assert str(ascv2_root) not in json.dumps(saved["command"])  # rutas relativas al disco

    again = runner.regenerate(job / "video.json")
    cmp_ = again["comparison_with_original"]
    assert cmp_["identical_pixels"]


def test_extract_last_frame(image, ascv2_root, tmp_path):
    trace = runner.generate(GenParams(image=str(image), prompt="x", engine="demo", preset="draft", seed=1))
    video = ascv2_root / "projects" / trace["job"] / "video.mp4"
    out = runner.extract_last_frame(video, tmp_path / "ultimo.png")
    assert out.exists() and out.stat().st_size > 0
