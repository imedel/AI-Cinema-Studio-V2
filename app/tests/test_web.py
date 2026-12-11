import io
import time

import pytest
from fastapi.testclient import TestClient

from .conftest import make_image

H = {"X-ASCV2": "1"}


@pytest.fixture
def client():
    from ascv2.web.server import create_test_app

    return TestClient(create_test_app(), base_url="http://127.0.0.1:7861")


def test_rejects_foreign_host():
    from ascv2.web.server import create_test_app

    c = TestClient(create_test_app(), base_url="http://evil.example")
    assert c.get("/api/ping").status_code == 403


def test_post_requires_header(client):
    assert client.post("/api/config", json={}).status_code == 403


def test_status_and_models(client):
    assert client.get("/api/ping").status_code == 200
    st = client.get("/api/status").json()
    assert "wizard" in st or "config" in st
    assert client.get("/api/models").status_code == 200
    assert client.get("/api/packages").status_code == 200
    assert client.get("/").status_code == 200


def test_upload_and_generate(client, tmp_path):
    img = make_image(tmp_path / "f.png")
    r = client.post("/api/upload", headers=H, files={"file": ("f.png", img.read_bytes(), "image/png")})
    assert r.status_code == 200, r.text
    up = r.json()["upload"]
    r = client.post("/api/generate", headers=H, json={"upload": up, "prompt": "olas", "engine": "demo",
                                                    "preset": "draft", "seed": 7})
    assert r.status_code == 200, r.text
    tid = r.json()["id"]
    for _ in range(120):
        t = client.get(f"/api/tasks/{tid}").json()
        if t["state"] in ("done", "error", "cancelled"):
            break
        time.sleep(0.5)
    assert t["state"] == "done", t
    projects = client.get("/api/projects").json()
    assert len(projects) == 1


def test_upload_rejects_non_image(client):
    r = client.post("/api/upload", headers=H, files={"file": ("x.png", io.BytesIO(b"no soy una imagen"), "image/png")})
    assert r.status_code == 400


def test_path_traversal_blocked(client):
    r = client.post("/api/generate", headers=H, json={"upload": "../../config.json", "prompt": "x", "engine": "demo"})
    assert r.status_code in (400, 404)
