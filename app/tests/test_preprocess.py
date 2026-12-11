from PIL import Image

from ascv2.preprocess import fit_image, snap, snap_frames, target_size

from .conftest import make_image


def test_snap_multiples():
    assert snap(704, 32) == 704
    assert snap(480, 64) == 448 or snap(480, 64) == 512
    assert snap(5, 32) == 32  # nunca por debajo del múltiplo


def test_snap_frames_rules():
    assert snap_frames(81, "4n+1") == 81
    assert snap_frames(80, "4n+1") == 81
    assert snap_frames(97, "8k+1") == 97
    assert snap_frames(100, "8k+1") == 97
    assert snap_frames(1, "8k+1") == 9  # al menos un bloque


def test_target_size_orientation():
    assert target_size(1920, 1080, 1280, 704, 32) == (1280, 704)
    assert target_size(1080, 1920, 1280, 704, 32) == (704, 1280)  # vertical 9:16
    w, h = target_size(1000, 1000, 1280, 704, 32)
    assert w == h and w % 32 == 0


def test_fit_image_modes(tmp_path):
    src = make_image(tmp_path / "a.png", 900, 600)
    info = fit_image(src, tmp_path / "crop.png", 640, 352, "auto")
    assert info["mode"] == "crop"  # 1.5 vs 1.82: diferencia < 20 %
    assert Image.open(tmp_path / "crop.png").size == (640, 352)
    src2 = make_image(tmp_path / "b.png", 600, 900)
    info2 = fit_image(src2, tmp_path / "pad.png", 640, 352, "auto")
    assert info2["mode"] == "pad"
    assert len(info2["original_sha256"]) == 64
