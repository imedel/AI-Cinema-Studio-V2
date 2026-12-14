"""ASCV2 2.2.1 · pestaña Avatares con carpeta fija y la interfaz siempre al día tras actualizar."""
from __future__ import annotations

import re
from pathlib import Path

from .conftest import make_image
from .test_v22 import H, _character_with_ref, client  # noqa: F401

STATIC = Path(__file__).resolve().parents[1] / "ascv2" / "web" / "static"


# --- caché del navegador (causa de «no veo la opción nueva tras actualizar») -----------------------

def test_index_versiona_app_js_y_estaticos_se_revalidan(client):
    r = client.get("/")
    assert r.headers["cache-control"] == "no-store"
    m = re.search(r'/static/app\.js\?v=([0-9a-f]{12})"', r.text)
    assert m, "app.js debe llevar la huella de la versión"
    assert re.search(r'/static/styles\.css\?v=[0-9a-f]{12}"', r.text)
    s = client.get(f"/static/app.js?v={m.group(1)}")
    assert s.status_code == 200
    assert s.headers["cache-control"] == "no-cache"  # el navegador lo comprueba siempre (ETag) antes de usarlo


def test_app_js_conoce_su_version():
    from ascv2 import __version__

    js = (STATIC / "app.js").read_text(encoding="utf-8")
    m = re.search(r'const APP_VERSION = "([^"]+)"', js)
    assert m and m.group(1) == __version__
    assert "avatares: renderAvatars" in js
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert 'href="#/avatares" data-tab="avatares"' in html


# --- carpeta fija de avatares -------------------------------------------------------------------

def test_carpeta_avatares_cambiar_copiar_y_volver(client, tmp_path):
    from ascv2 import characters as chars

    ana = _character_with_ref(client, tmp_path, "Ana")
    st = client.get("/api/characters/folder").json()
    assert st["location"] == "predeterminada" and st["count"] == 1 and st["available"]
    fixed = tmp_path / "DiscoExterno" / "Avatares"
    fixed.mkdir(parents=True)
    r = client.post("/api/characters/folder", headers=H, json={"custom": str(fixed), "copy": True})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["location"] == "propia" and j["copied"] == ["Ana"] and j["count"] == 1
    assert (fixed / ana / "meta.json").is_file()
    assert (Path(st["default"]) / ana / "meta.json").is_file()  # el original no se borra
    # las imágenes se sirven desde la carpeta nueva y los avatares nuevos se crean allí
    ch = client.get(f"/api/characters/{ana}").json()
    assert client.get(ch["refs"][0]["url"]).status_code == 200
    luis = client.post("/api/characters", headers=H, json={"name": "Luis"}).json()["id"]
    assert (fixed / luis / "meta.json").is_file() and not (Path(st["default"]) / luis).exists()
    # volver a la predeterminada copiando: Ana ya estaba (se conserva), Luis se copia
    j = client.post("/api/characters/folder", headers=H, json={"custom": "", "copy": True}).json()
    assert j["location"] == "predeterminada" and j["copied"] == ["Luis"] and j["skipped"] == ["Ana"]
    assert {c["name"] for c in chars.list_characters()} == {"Ana", "Luis"}


def test_carpeta_avatares_sin_copiar_y_rutas_no_validas(client, tmp_path):
    from ascv2.paths import get_paths

    _character_with_ref(client, tmp_path, "Ana")
    empty = tmp_path / "Vacia"
    empty.mkdir()
    j = client.post("/api/characters/folder", headers=H, json={"custom": str(empty), "copy": False}).json()
    assert j["copied"] == [] and j["count"] == 0
    assert client.get("/api/characters").json()["characters"] == []
    for bad in ("relativa/carpeta", "/Volumes/DiscoQueNoEsta/Avatares", str(get_paths().projects / "x"),
                str(get_paths().characters / "dentro")):
        if bad.endswith("/x") or bad.endswith("/dentro"):
            Path(bad).mkdir(parents=True, exist_ok=True)
        r = client.post("/api/characters/folder", headers=H, json={"custom": bad})
        assert r.status_code == 400, (bad, r.text)
    # una carpeta nueva dentro de una que existe se crea (como en Ajustes → carpeta de proyectos)
    nueva = tmp_path / "Datos" / "Avatares"
    assert client.post("/api/characters/folder", headers=H, json={"custom": str(nueva)}).status_code == 200
    assert nueva.is_dir()


def test_carpeta_avatares_desconectada_no_rompe_la_pestana(client, tmp_path):
    import shutil

    import pytest

    from ascv2 import characters as chars

    disk = tmp_path / "Disco"
    disk.mkdir()
    client.post("/api/characters/folder", headers=H, json={"custom": str(disk), "copy": False})
    shutil.rmtree(disk)  # el disco externo se desconecta
    r = client.get("/api/characters")
    assert r.status_code == 200
    j = r.json()
    assert j["characters"] == [] and "no está disponible" in j["folder_error"]
    assert j["folder"]["available"] is False and j["folder"]["location"] == "propia"
    with pytest.raises(chars.CharacterError):
        chars.library()
    # crear un avatar falla con un mensaje claro, sin guardarlo en otra carpeta en silencio
    r = client.post("/api/characters", headers=H, json={"name": "Eva"})
    assert r.status_code >= 400 and "no está disponible" in r.text
    assert not any((Path(j["folder"]["default"])).glob("*/meta.json"))
    # volver a la predeterminada lo arregla
    assert client.post("/api/characters/folder", headers=H, json={"custom": None}).status_code == 200
    assert client.get("/api/characters").json()["folder_error"] is None


def test_selector_de_carpeta_y_finder_solo_en_mac(client, monkeypatch):
    from ascv2 import sysinfo

    monkeypatch.setattr(sysinfo, "IS_MAC", False)
    assert client.post("/api/settings/choose-folder", headers=H, json={"para": "avatares"}).status_code == 400
    assert client.post("/api/settings/choose-folder", headers=H).status_code == 400  # sin cuerpo (Ajustes)
    assert client.post("/api/characters/folder/open", headers=H).status_code == 400


def test_carpeta_de_avatares_guardada_en_config(client, tmp_path):
    from ascv2 import config

    d = tmp_path / "Fija"
    d.mkdir()
    client.post("/api/characters/folder", headers=H, json={"custom": str(d)})
    assert config.load()["characters_dir"] == str(d.resolve())
    img = make_image(tmp_path / "x.png")
    assert img.is_file()
