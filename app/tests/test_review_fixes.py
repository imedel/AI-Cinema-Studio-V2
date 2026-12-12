"""Pruebas de regresión de los fallos encontrados en la revisión de código."""
import hashlib
import threading

from fastapi.testclient import TestClient

from ascv2 import downloader, manifest
from ascv2.enhance import template_enhance
from ascv2.preprocess import target_size
from ascv2.tasks import Task

from .conftest import make_image

H = {"X-ASCV2": "1"}


def _client():
    from ascv2.web.server import create_test_app

    return TestClient(create_test_app(), base_url="http://127.0.0.1:7861")


def test_square_never_exceeds_preset_area():
    w, h = target_size(1000, 1000, 1280, 704, 32)
    assert w * h <= 1280 * 704


def test_template_uses_whole_words():
    out = template_enhance("la experiencia de quien trabaja")
    assert "laughs" not in out and "crane down" not in out


def test_task_dict_is_a_copy():
    t = Task(id="x", kind="k", title="t", lane="gpu", fn=lambda _t: None)
    t.update(step=1, line="Diffusion 1/3")
    d = t.as_dict()
    assert d["progress"]["line"] == "Diffusion 1/3"
    d["progress"]["step"] = 99
    assert t.progress["step"] == 1


def test_wan_models_require_local_tokenizer():
    for mid in ("fastwan-5b", "wan5b-q4", "wan5b-q8", "wan14b-q4"):
        assert "umt5-tokenizer" in manifest.expand_requirements([mid])
    assert "umt5-tokenizer" in manifest.package_models("basico")


def test_corrupt_model_is_really_redownloaded(monkeypatch, ascv2_root):
    good = b"pesos correctos" * 100
    sha = hashlib.sha256(good).hexdigest()
    rf = downloader.RemoteFile(path="model.safetensors", size=len(good), sha256=sha, git_oid="x")
    calls = []
    monkeypatch.setattr(downloader, "resolve_revision", lambda repo, rev, tok: "c" * 40)
    monkeypatch.setattr(downloader, "list_remote_files", lambda repo, commit, tok: [rf])

    def fake_download(client, url, part, size, on_bytes, cancel, repo):
        calls.append(url)
        part.parent.mkdir(parents=True, exist_ok=True)
        part.write_bytes(good)
        on_bytes(size)

    monkeypatch.setattr(downloader, "_download_to", fake_download)
    monkeypatch.setattr(downloader, "manifest_model",
                        lambda mid: {"repo": "org/m", "revision": "main", "license": "apache-2.0"})
    downloader.download_model("eval-dinov2", token="hf_x")
    assert len(calls) == 1
    p = ascv2_root / "models" / "eval-dinov2" / "model.safetensors"
    p.write_bytes(b"X" + good[1:])  # mismo tamaño, contenido dañado (y su blob, mismo inodo)
    bad = downloader.verify_model("eval-dinov2")
    assert bad == ["model.safetensors"]
    downloader.mark_corrupt("eval-dinov2", bad)
    downloader.download_model("eval-dinov2", token="hf_x")
    assert len(calls) == 2, "debe volver a descargar el fichero dañado"
    assert p.read_bytes() == good
    assert downloader.verify_model("eval-dinov2") == []
    assert downloader.read_lock()["models"]["eval-dinov2"]["status"] == "ok"


def test_bench_image_is_normalised_to_png(tmp_path):
    c = _client()
    img = make_image(tmp_path / "x.tiff")
    r = c.post("/api/bench/image", headers=H, data={"item": "01_retrato"},
               files={"file": ("x.tiff", img.read_bytes(), "image/tiff")})
    assert r.status_code == 200, r.text
    assert r.json()["image"] == "01_retrato.png"
    st = {i["id"]: i for i in c.get("/api/bench").json()["testset"]}
    assert st["01_retrato"]["present"] and st["01_retrato"]["image"] == "01_retrato.png"


def test_bench_run_rejects_bad_names(tmp_path):
    c = _client()
    make_image(tmp_path / "x.png")
    from ascv2.bench import protocol

    d = protocol.init_testset()
    make_image(d / "01_retrato.png", 600, 900)
    body = {"matrix": [{"engine": "demo", "preset": "draft"}], "seeds": [1], "kinds": ["simple"],
            "items": ["01_retrato"], "name": "../../fuera"}
    assert c.post("/api/bench/run", headers=H, json=body).status_code == 400


def test_speed_test_not_triggered_by_get(monkeypatch):
    from ascv2 import sysinfo

    seen = {}

    def fake(required_gb=None, speed_test=True):
        seen["speed"] = speed_test
        return {"checks": []}

    monkeypatch.setattr(sysinfo, "run_checks", fake)
    c = _client()
    c.get("/api/system/checks?speed=true")
    assert seen["speed"] is False


def test_hidden_end_frame_is_rejected_server_side(tmp_path, image, monkeypatch):
    import copy

    from ascv2 import manifest, runner
    from ascv2.runner import GenParams

    # Un motor sin la capacidad «end_frame» (desde 2.0 el demo la tiene, para probar la Fase 2)
    m = copy.deepcopy(manifest.load_manifest())
    m["engines"]["demo"]["capabilities"] = ["i2v"]
    monkeypatch.setattr(manifest, "load_manifest", lambda: m)
    end = make_image(tmp_path / "fin.png")
    try:
        runner.generate(GenParams(image=str(image), prompt="x", engine="demo", preset="draft", end_image=str(end)))
    except runner.GenerationError as e:
        assert "fotograma final" in str(e)
    else:  # pragma: no cover
        raise AssertionError("el motor demo no admite fotograma final")


def test_download_of_overlapping_package_queues_missing(monkeypatch):
    from ascv2.web import server

    started = threading.Event()
    release = threading.Event()

    def slow_download(mid, prog, cancel, refresh=False):
        started.set()
        release.wait(5)

    monkeypatch.setattr(downloader, "download_model", slow_download)
    t1 = server._start_download(["eval-dinov2"])
    started.wait(5)
    t2 = server._start_download(["eval-dinov2", "eval-clip"])
    assert t2.id != t1.id
    release.set()
    for _ in range(100):
        if t2.state in ("done", "error"):
            break
        threading.Event().wait(0.05)
    assert t2.state == "done", t2.error
    assert t2.progress["ids"] == ["eval-clip"]  # solo lo que faltaba
