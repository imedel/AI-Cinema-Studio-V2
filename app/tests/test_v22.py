"""ASCV2 2.2: personajes en «Fotograma a fotograma», asesor de referencias, planificador por nombres,
pista de diálogo con voces guardadas (a2v) y idioma del texto mejorado."""
from __future__ import annotations

import json
import subprocess
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageFilter

from .conftest import make_image

H = {"X-ASCV2": "1"}


@pytest.fixture
def client():
    from ascv2.web.server import create_test_app

    return TestClient(create_test_app(), base_url="http://127.0.0.1:7861")


def _wait(client, tid, timeout=120):
    for _ in range(timeout * 2):
        t = client.get(f"/api/tasks/{tid}").json()
        if t["state"] in ("done", "error", "cancelled"):
            return t
        time.sleep(0.5)
    raise AssertionError("la tarea no terminó")


def _upload(client, path):
    r = client.post("/api/upload", headers=H, files={"file": (path.name, path.read_bytes(), "image/png")})
    assert r.status_code == 200, r.text
    return r.json()["upload"]


def textured(path, w=900, h=1100, seed=0):
    """Imagen con detalle (nítida) y distinta según la semilla."""
    rng = np.random.default_rng(seed)
    a = (rng.random((h // 8, w // 8, 3)) * 255).astype(np.uint8)
    Image.fromarray(a).resize((w, h), Image.Resampling.NEAREST).save(path)
    return path


def _new(name, **kw):
    from ascv2 import characters as chars

    return chars.create({"name": name, **kw})


# --- biblioteca y asesor -------------------------------------------------------------------------

def test_personaje_crear_nombre_unico_y_relaciones_por_nombre(tmp_path):
    from ascv2 import characters as chars

    ana = _new("Ana", aspecto="mujer de pelo rizado pelirrojo y abrigo verde", rol="profesional",
               relaciones={"Luis": "profesional_cliente"})
    luis = _new("Luis", aspecto_en="man in his forties with a grey beard and a navy suit")
    with pytest.raises(chars.CharacterError):
        _new("ana")  # nombres únicos sin distinguir mayúsculas
    with pytest.raises(chars.CharacterError):
        _new("Eva", relaciones={"Ana": "inventada"})
    # Renombrar a Luis actualiza la relación que Ana guardaba por nombre
    chars.update(luis["id"], {"name": "Luis M."})
    assert chars.get(ana["id"])["relaciones"] == {"Luis M.": "profesional_cliente"}
    assert {c["name"] for c in chars.list_characters()} == {"Ana", "Luis M."}
    chars.delete(luis["id"])
    assert [c["name"] for c in chars.list_characters()] == ["Ana"]


def test_asesor_cuantas_referencias_y_calidad(tmp_path):
    from ascv2 import characters as chars

    c = _new("Marta", usos=["habla", "camina", "gira"])
    adv = c["advice"]
    assert adv["level"] == "err" and adv["have"] == 0 and adv["minimum"] == 1
    # habla+camina+gira → frontal, tres cuartos, cuerpo, perfil (+1 por hablar) → 5 recomendadas
    assert adv["recommended"] == 5
    assert set(adv["missing_views"]) == {"frontal", "tres_cuartos", "cuerpo", "perfil"}
    # Sin «habla»: frontal + cuerpo → mínimo recomendado 3 (DreamBooth 3–5)
    assert chars.advise(chars.get(c["id"]), ["camina"])["recommended"] == 3

    sharp = textured(tmp_path / "f.png", seed=1)
    c = chars.add_reference(c["id"], sharp, "frontal")
    assert c["advice"]["level"] == "warn" and "frontal" not in c["advice"]["missing_views"]
    # Duplicado casi idéntico → aviso
    c = chars.add_reference(c["id"], sharp, "tres_cuartos")
    assert any("casi igual" in i["text"] for i in c["advice"]["issues"])
    # Pequeña y borrosa → avisos de resolución y nitidez
    small = tmp_path / "s.png"
    Image.open(textured(tmp_path / "s0.png", 300, 300, seed=2)).filter(ImageFilter.GaussianBlur(6)).save(small)
    c = chars.add_reference(c["id"], small, "perfil")
    txt = " ".join(i["text"] for i in c["advice"]["issues"])
    assert "muy pequeña" in txt and "desenfocada" in txt
    assert chars.sharpness(Image.open(sharp)) > chars.SHARP_MIN > chars.sharpness(Image.open(small))
    assert c["advice"]["sources"] and all(s["url"].startswith("https://") for s in c["advice"]["sources"])
    # Máximo 6
    for i in range(3):
        c = chars.add_reference(c["id"], textured(tmp_path / f"x{i}.png", seed=10 + i), "expresion")
    with pytest.raises(chars.CharacterError):
        chars.add_reference(c["id"], sharp, "cuerpo")


def test_hoja_de_referencia_fondo_negro(tmp_path):
    from ascv2 import characters as chars

    a = _new("A")
    chars.add_reference(a["id"], textured(tmp_path / "a1.png", seed=1), "frontal")
    chars.add_reference(a["id"], textured(tmp_path / "a2.png", 600, 1200, seed=2), "cuerpo")
    b = _new("B")
    chars.add_reference(b["id"], textured(tmp_path / "b1.png", seed=3), "frontal")
    info = chars.build_sheet([chars.get(a["id"]), chars.get(b["id"])], tmp_path / "hoja.png", 1024, 576)
    im = np.asarray(Image.open(tmp_path / "hoja.png"))
    assert im.shape == (576, 1024, 3)
    assert (im[:4, :4] == 0).all()  # margen negro (sin texto)
    assert [p["character"] for p in info["panels"]] == ["A", "A", "B"]
    assert info["panels"][0]["view"] == "frontal"


# --- planificador ----------------------------------------------------------------------------------

def test_plan_nombres_relaciones_y_tramos():
    from ascv2 import scene_plan

    ana = {"id": "ana", "name": "Ana", "aspecto_en": "woman with curly red hair and a green coat", "rol": "",
           "relaciones": {}}
    luis = {"id": "luis", "name": "Luis", "aspecto_en": "man with a grey beard", "rol": "",
            "relaciones": {"Ana": "profesional_cliente"}}
    opts = [{"id": "ana", "entrada": "inicio"}, {"id": "luis", "entrada": "entra", "accion": "saluda a Ana"}]
    dlg = [{"id": "luis", "texto": "Hello Ana, welcome back"}, {"id": "ana", "texto": "Thank you, nice to see you"}]
    pl = scene_plan.plan([ana, luis], opts, dlg, "Ana se ríe con Luis", "A bright clinic", 8.0, 193, 24,
                         "en", "ltx", relay=True)
    seg_text = " ".join(s["text"] for s in pl["segments"])
    import re

    outside = re.sub(r'"[^"]*"', "", seg_text)  # lo que se dice entre comillas sí puede llevar nombres
    assert "Ana" not in outside and "Luis" not in outside  # el modelo no sabe quién es «Ana»
    # Tramos con la forma corta (no ambigua); el texto global lleva la descripción completa
    assert "The woman looks at the man" in seg_text or "the woman" in seg_text
    assert "the woman with curly red hair and a green coat" in pl["global_prompt"]
    assert "the man with a grey beard" in pl["global_prompt"]
    assert seg_text.count("curly red hair") == 0
    assert '"Hello Ana, welcome back"' in seg_text  # el diálogo se respeta literal
    # Luis guardó la relación «profesional_cliente» con Ana por nombre: lleva él la conversación
    assert pl["styles"][0]["relation"] == "profesional_cliente" and pl["styles"][0]["leads"] == "Luis"
    assert sum(s["len_latent"] for s in pl["segments"]) == (193 - 1) // 8 + 1
    # Sentido contrario: si Luis dice que es «cliente» de Ana, la conversación la lleva Ana
    luis2 = {**luis, "relaciones": {"Ana": "cliente_profesional"}}
    pl_r = scene_plan.plan([ana, luis2], opts, dlg, "", "", 8.0, 193, 24, "en", "ltx")
    assert pl_r["styles"][0]["relation"] == "profesional_cliente" and pl_r["styles"][0]["leads"] == "Ana"
    assert "the woman attends to the man" in pl_r["segments"][0]["text"]
    assert [s["speaker"] for s in pl["segments"]] == [None, "Luis", "Ana", None]
    assert pl["global_prompt"].startswith("A bright clinic.")
    # Sin Prompt Relay (ic-lora / a2v): un solo párrafo cronológico
    pl2 = scene_plan.plan([ana, luis], opts, dlg, "", "", 8.0, 193, 24, "en", "guardada", relay=False)
    assert "First, " in pl2["global_prompt"] and "Finally, " in pl2["global_prompt"]
    assert "lips moving" in pl2["global_prompt"]


def test_plan_avisa_si_no_cabe_y_en_espanol():
    from ascv2 import scene_plan

    a = {"id": "a", "name": "Eva", "aspecto": "mujer joven con coleta", "relaciones": {}}
    largo = " ".join(["palabra"] * 40)
    pl = scene_plan.plan([a], [{"id": "a", "entrada": "ambos"}], [{"id": "a", "texto": largo}], "", "", 5.0, 121,
                         24, "es", "ltx")
    assert pl["suggested_duration_s"] and pl["suggested_duration_s"] > 5
    assert any("alarga la duración" in w for w in pl["warnings"])
    assert any("mejor en inglés" in w for w in pl["warnings"])
    assert "la mujer joven" in pl["segments"][1]["text"].lower() and "«" in pl["segments"][1]["text"]
    assert "la mujer joven con coleta" in pl["global_prompt"]


def test_formas_cortas_solo_si_no_se_confunden():
    from ascv2.scene_plan import short_names

    assert short_names({"a": "the woman with red hair", "b": "the man in a suit"}) == {"a": "the woman", "b": "the man"}
    two = short_names({"a": "the woman with red hair", "b": "the woman with a hat"})
    assert two == {"a": "the woman with red hair", "b": "the woman with a hat"}


def test_reparto_latentes():
    from ascv2.scene_plan import latent_lengths

    assert sum(latent_lengths([1, 1, 1], 121)) == 16
    assert latent_lengths([1, 10], 121)[1] > latent_lengths([1, 10], 121)[0]
    with pytest.raises(ValueError):
        latent_lengths([1] * 20, 121)


def test_pista_de_dialogo_sin_solapes():
    from ascv2.cast_pipeline import DIALOGUE_SR, assemble_dialogue

    one = np.ones(DIALOGUE_SR, dtype=np.float32) * 0.1  # 1 s
    track, timing = assemble_dialogue([(0.0, one), (0.5, one)])  # la 2.ª se pisaría: se empuja
    assert timing[0]["start_s"] == pytest.approx(0.3)
    assert timing[1]["start_s"] >= timing[0]["end_s"] + 0.39
    assert len(track) / DIALOGUE_SR >= timing[1]["end_s"]


# --- motor LTX: comandos de las tres vías -----------------------------------------------------------

def _req(tmp_path, **extra):
    from ascv2.engines import GenRequest

    return GenRequest(image=tmp_path / "a.png", prompt="p", output=tmp_path / "o.mp4", width=768, height=512,
                      frames=193, seed=1, model_dir=tmp_path, end_image=tmp_path / "b.png", model_id="ltx25-q8",
                      extra={"mode": "distilled", "end_strength": 0.7, **extra})


def test_ltx_comandos_personajes(tmp_path):
    from ascv2.engines import get_engine

    e = get_engine("ltx")
    cmd = e.command(_req(tmp_path, pipeline="generate", segments=[["Beat one", 3], ["Beat two", 22]]))
    assert cmd[1] == "generate" and cmd.count("--segment") == 2
    i = cmd.index("--segment")
    assert cmd[i + 1:i + 3] == ["Beat one", "3"]
    assert e.env_overrides(_req(tmp_path, pipeline="generate")) == {}

    r = _req(tmp_path, pipeline="ic-lora", ic_lora="/m/ing.safetensors", sheet=str(tmp_path / "hoja.png"))
    cmd = e.command(r)
    assert cmd[1] == "ic-lora" and "--loop-still-references" in cmd and "--segment" not in cmd
    assert cmd[cmd.index("--lora") + 1:cmd.index("--lora") + 3] == ["/m/ing.safetensors", "1.0"]
    assert cmd[cmd.index("--video-conditioning") + 1] == str(tmp_path / "hoja.png")
    # Ancla final con índice numérico N−1 y vinculación guide
    j = len(cmd) - 1 - cmd[::-1].index("--image")
    assert cmd[j + 1:j + 5] == [str(tmp_path / "b.png"), "192", "0.7", "guide"]
    assert e.env_overrides(r) == {"LTX2_LORA_MODE": "unfused"}

    cmd = e.command(_req(tmp_path, pipeline="a2v", audio="/j/dialogo.wav"))
    assert cmd[1:3] == ["a2v", "--distilled"] and cmd[cmd.index("--audio") + 1] == "/j/dialogo.wav"
    assert "--low-ram" in cmd and "--segment" not in cmd


# --- de punta a punta con el motor demo -------------------------------------------------------------

def _character_with_ref(client, tmp_path, name, **kw):
    r = client.post("/api/characters", headers=H, json={"name": name, **kw})
    assert r.status_code == 200, r.text
    cid = r.json()["id"]
    img = textured(tmp_path / f"{name}.png", seed=len(name))
    if not kw.get("consent"):  # sin permiso no se aceptan fotos
        r = client.post(f"/api/characters/{cid}/refs", headers=H, data={"view": "frontal"},
                        files={"file": (img.name, img.read_bytes(), "image/png")})
        assert r.status_code == 400 and "permiso" in r.json()["detail"]
        assert client.post(f"/api/characters/{cid}", headers=H, json={"consent": True}).status_code == 200
    r = client.post(f"/api/characters/{cid}/refs", headers=H, data={"view": "frontal"},
                    files={"file": (img.name, img.read_bytes(), "image/png")})
    assert r.status_code == 200, r.text
    assert r.json()["refs"][0]["url"].startswith(f"/personajes/{cid}/")
    assert client.get(r.json()["refs"][0]["url"]).status_code == 200
    return cid


def test_api_personajes_plan_y_video(client, tmp_path):
    ana = _character_with_ref(client, tmp_path, "Ana", aspecto_en="woman with curly red hair", rol="presentadora")
    luis = _character_with_ref(client, tmp_path, "Luis", aspecto_en="man with a grey beard",
                               relaciones={"Ana": "amigos"})
    lst = client.get("/api/characters").json()
    assert len(lst["characters"]) == 2 and "frontal" in lst["catalog"]["views"]
    a = _upload(client, make_image(tmp_path / "a.png"))
    b = _upload(client, make_image(tmp_path / "b.png"))
    block = {"cast": [{"id": ana, "entrada": "ambos"}, {"id": luis, "entrada": "entra", "accion": "camina hacia Ana"}],
             "dialogo": [{"id": ana, "texto": "Hi Luis!"}, {"id": luis, "texto": "Hey Ana, long time no see."}],
             "voz": "ltx", "lang": "en"}
    body = {"upload": a, "end_upload": b, "prompt": "", "engine": "demo", "workflow": "flf", "frames": 121,
            "characters": block}
    r = client.post("/api/characters/plan", headers=H, json=body)
    assert r.status_code == 200, r.text
    pl = r.json()["plan"]
    assert pl["pipeline"] == "generate" and pl["styles"][0]["relation"] == "amigos"
    assert "walks into the frame" in " ".join(s["text"] for s in pl["segments"])
    # Una frase de alguien que no está en la escena → 400
    bad = {**block, "dialogo": [{"id": "otro", "texto": "hola"}]}
    assert client.post("/api/generate", headers=H, json={**body, "characters": bad}).status_code == 400
    # Voces guardadas sin voz asignada → 400 claro
    r = client.post("/api/generate", headers=H, json={**body, "characters": {**block, "voz": "guardada"}})
    assert r.status_code == 400
    # Sin texto de escena pero con personajes: se genera
    r = client.post("/api/generate", headers=H, json=body)
    assert r.status_code == 200, r.text
    t = _wait(client, r.json()["id"])
    assert t["state"] == "done", t
    tr = t["result"]
    ch = tr["characters"]
    assert ch["pipeline"] == "generate" and len(ch["plan"]["dialogue"]) == 2
    assert tr["params"]["extra"]["pipeline"] == "generate" and tr["params"]["extra"]["segments"]
    assert "Hey Ana, long time no see." in json.dumps(tr["params"]["extra"]["segments"])


def _fake_voice(vid="voz-test"):
    from ascv2 import config, monitor
    from ascv2.paths import get_paths

    d = get_paths().voices / vid
    d.mkdir(parents=True)
    subprocess.run([monitor.ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    "sine=frequency=300:duration=2", "-ar", "24000", "-ac", "1", str(d / "ref.wav")], check=True)
    config.write_json_atomic(d / "meta.json", {"id": vid, "name": "Prueba", "lang": "es", "ref_text": "hola"})
    return vid


def test_voces_guardadas_a2v_pista_y_duracion(client, tmp_path, monkeypatch):
    from ascv2 import monitor, voices

    vid = _fake_voice()
    monkeypatch.setattr(voices, "models_status", lambda: {"tts-clone": True, "tts-design": False, "stt-whisper": False})

    def fake_speak(v, text, out_wav, log=None, cancel=None, on_progress=None):
        secs = max(1.0, len(text.split()) / 2.5)
        subprocess.run([monitor.ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                        f"sine=frequency=500:duration={secs}", "-ar", "24000", "-ac", "1", str(out_wav)], check=True)
        return {"file": str(out_wav), "duration_s": secs}

    monkeypatch.setattr(voices, "speak", fake_speak)
    ana = _character_with_ref(client, tmp_path, "Ana", voice_id=vid)
    a = _upload(client, make_image(tmp_path / "a.png"))
    b = _upload(client, make_image(tmp_path / "b.png"))
    largo = " ".join(["hola"] * 20)  # 8 s de voz: más que los 5 s pedidos
    block = {"cast": [{"id": ana, "entrada": "ambos"}], "dialogo": [{"id": ana, "texto": largo}], "voz": "guardada"}
    r = client.post("/api/generate", headers=H, json={"upload": a, "end_upload": b, "prompt": "una consulta",
                                                    "engine": "demo", "workflow": "flf", "frames": 121,
                                                    "characters": block})
    assert r.status_code == 200, r.text
    t = _wait(client, r.json()["id"])
    assert t["state"] == "done", t
    tr = t["result"]
    assert tr["characters"]["pipeline"] == "a2v"
    assert tr["characters"]["dialogue_audio"]["duration_s"] > 8
    assert tr["params"]["frames"] > 121 and tr["params"]["duration_s"] >= 8  # se alargó para que quepa
    assert tr["params"]["extra"]["audio"] == "dialogo.wav"
    from ascv2.paths import get_paths

    probe = subprocess.run([monitor.ffmpeg_exe(), "-i", str(get_paths().projects / tr["job"] / "video.mp4")],
                           capture_output=True, text=True).stderr
    assert "Audio:" in probe  # el vídeo lleva la pista de diálogo


def test_ingredients_exige_ltx25(client, tmp_path):
    ana = _character_with_ref(client, tmp_path, "Ana")
    a = _upload(client, make_image(tmp_path / "a.png"))
    r = client.post("/api/characters/plan", headers=H, json={
        "upload": a, "end_upload": a, "engine": "demo", "workflow": "flf", "frames": 121,
        "characters": {"cast": [{"id": ana}], "identidad": "ingredients"}})
    assert r.status_code == 400 and "LTX-2.5" in r.json()["detail"]


def test_personajes_solo_con_motor_que_los_admite(client, tmp_path):
    # 2.3: los personajes también van en el Estudio, pero solo con motores con capacidad «characters» (LTX)
    ana = _character_with_ref(client, tmp_path, "Ana")
    a = _upload(client, make_image(tmp_path / "a.png"))
    r = client.post("/api/generate", headers=H, json={"upload": a, "prompt": "x", "engine": "fastwan",
                                                    "characters": {"cast": [{"id": ana}]}})
    assert r.status_code == 400 and "LTX" in r.json()["detail"]


# --- idioma del texto mejorado ---------------------------------------------------------------------

def test_mejora_en_espanol_o_ingles():
    from ascv2 import enhance

    es = enhance.template_enhance("ella sonríe, la cámara se acerca", "ltx25", lang="es")
    en = enhance.template_enhance("ella sonríe, la cámara se acerca", "ltx25", lang="en")
    assert "sonríe con naturalidad" in es and "la cámara se acerca lentamente" in es.lower()
    assert "smiling naturally" in en and "dollies in" in en
    assert "entirely in Spanish" in enhance.system_prompt("ltx25", lang="es")
    assert "in English" in enhance.system_prompt("ltx25", lang="en")
    text, info = enhance.enhance("gira", "plantilla", engine="ltx", workflow="flf", lang="es")
    assert info["lang"] == "es" and text.startswith("Una transición suave")


def test_api_mejora_idioma_y_config(client, tmp_path):
    a = _upload(client, make_image(tmp_path / "a.png"))
    r = client.post("/api/enhance", headers=H, json={"prompt": "sonríe", "engine": "demo", "upload": a,
                                                   "backend": "plantilla", "lang": "es"})
    assert r.status_code == 200 and r.json()["info"]["lang"] == "es"
    assert client.post("/api/config", headers=H, json={"enhance_lang": "fr"}).status_code == 400
    assert client.post("/api/config", headers=H, json={"enhance_lang": "es"}).json()["enhance_lang"] == "es"
