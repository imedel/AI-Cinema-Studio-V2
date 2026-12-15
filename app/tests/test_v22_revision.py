"""ASCV2 2.2 · regresiones de la revisión de código (subagente independiente)."""
from __future__ import annotations

import json
import subprocess
import threading
import wave

import pytest

from .conftest import make_image
from .test_v22 import H, _character_with_ref, _fake_voice, _new, _upload, _wait, client, textured  # noqa: F401


def _fake_speak_factory(monitor):
    def fake_speak(v, text, out_wav, log=None, cancel=None, on_progress=None):
        secs = max(0.8, len(text.split()) / 2.5)
        subprocess.run([monitor.ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                        f"sine=frequency=500:duration={secs}", "-ar", "24000", "-ac", "1", str(out_wav)], check=True)
        return {"file": str(out_wav), "duration_s": secs}
    return fake_speak


def _wav_seconds(path):
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / w.getframerate()


def test_a2v_dialogo_corto_se_rellena_y_regenerar_dos_veces(client, tmp_path, monkeypatch):
    """Hallazgos 1 y 2: audio más corto que el clip (a2v exige audio ≥ vídeo) y regenerar una regeneración."""
    from ascv2 import monitor, runner, voices
    from ascv2.paths import get_paths

    vid = _fake_voice()
    monkeypatch.setattr(voices, "models_status", lambda: {"tts-clone": True, "tts-design": False, "stt-whisper": False})
    monkeypatch.setattr(voices, "speak", _fake_speak_factory(monitor))
    ana = _character_with_ref(client, tmp_path, "Ana", voice_id=vid)
    a = _upload(client, make_image(tmp_path / "a.png"))
    b = _upload(client, make_image(tmp_path / "b.png"))
    block = {"cast": [{"id": ana, "entrada": "ambos"}], "dialogo": [{"id": ana, "texto": "Hola, ¿qué tal?"}],
             "voz": "guardada"}
    r = client.post("/api/generate", headers=H, json={"upload": a, "end_upload": b, "prompt": "una consulta",
                                                    "engine": "demo", "workflow": "flf", "frames": 121,
                                                    "characters": block})
    assert r.status_code == 200, r.text
    t = _wait(client, r.json()["id"])
    assert t["state"] == "done", t
    tr = t["result"]
    assert tr["params"]["frames"] == 121  # no se alarga: el diálogo cabe
    job = get_paths().projects / tr["job"]
    assert _wav_seconds(job / "dialogo.wav") >= 121 / 24  # relleno con silencio hasta cubrir el clip
    assert tr["characters"]["dialogue_audio"]["speech_s"] < 121 / 24  # pista hablada más corta que el clip
    # Regenerar y regenerar la regeneración: los ficheros viajan al trabajo nuevo
    t1 = runner.regenerate(job / "video.json")
    j1 = get_paths().projects / t1["job"]
    assert (j1 / "dialogo.wav").is_file()
    t2 = runner.regenerate(j1 / "video.json")
    assert (get_paths().projects / t2["job"] / "dialogo.wav").is_file()


def test_regenerar_sin_ingredients_error_claro(tmp_path):
    """Hallazgo 3: sin la IC-LoRA instalada no se pasa «@ltx25-ingredients» al motor."""
    from ascv2 import runner

    img = make_image(tmp_path / "a.png")
    p = runner.GenParams(image=str(img), end_image=str(img), workflow="flf", prompt="x", prompt_is_final=True,
                         engine="demo", frames=121, extra={"pipeline": "ic-lora", "ic_lora": "@ltx25-ingredients"})
    with pytest.raises(runner.GenerationError, match="Ingredients"):
        runner.generate(p)


def test_nombres_sin_cascada_sin_tildes_y_en_la_escena():
    """Hallazgos 4 y 5."""
    from ascv2.scene_plan import plan, replace_names

    luis = {"id": "l", "name": "Luis", "aspecto": "hombre con camisa rosa"}
    rosa = {"id": "r", "name": "Rosa", "aspecto": "mujer con vestido rojo"}
    angela = {"id": "a", "name": "Ángela", "aspecto_en": "woman with a red scarf"}
    out = replace_names("Luis abraza a Rosa", [luis, rosa], "es")
    assert out == "el hombre con camisa rosa abraza a la mujer con vestido rojo"
    assert replace_names("ANGELA saluda", [angela], "en") == "the woman with a red scarf saluda"
    assert replace_names("Angelanne no es ella", [angela], "en") == "Angelanne no es ella"
    pl = plan([angela], [{"id": "a", "entrada": "ambos", "accion": ""}], [], "", "Ángela smiles in the clinic",
              5.0, 121, 24, "en", "ninguna", True)
    assert "Ángela" not in pl["global_prompt"] and "the woman with a red scarf smiles" in pl["global_prompt"]


def test_mejora_con_voz_ltx_no_pide_silencio():
    """Hallazgo 6: con diálogo del planificador (voz LTX) no se pide «solo sonido ambiente leve»."""
    from ascv2 import enhance
    from ascv2.runner import GenParams, _external_audio

    p = GenParams(image="x", prompt="", characters={"voz": "ltx", "dialogo": [{"id": "a", "texto": "hola"}]})
    assert _external_audio(p) == "dialogue"
    assert _external_audio(GenParams(image="x", prompt="", characters={"voz": "guardada", "dialogo": []})) is True
    sp = enhance.system_prompt("flf", True, 6.0, "dialogue")
    assert "added separately" in sp and "quiet ambient" not in sp
    t = enhance.template_enhance("a clinic", "ltx25", "dialogue")
    assert "only quiet ambient" not in t


def test_comprobacion_registrada_y_cancelable(tmp_path):
    """Hallazgo 7: el proceso de la comprobación queda en runner._LIVE y se corta al cancelar."""
    import sys

    from ascv2 import cast_pipeline, runner

    cancel = threading.Event()
    seen = []

    def watch():
        for _ in range(100):
            with runner._LIVE_LOCK:
                if runner._LIVE:
                    seen.append(True)
                    cancel.set()
                    return
            threading.Event().wait(0.05)

    th = threading.Thread(target=watch)
    th.start()
    rc, _out, _err = cast_pipeline._run_tracked([sys.executable, "-c", "import time; time.sleep(30)"], "", cancel, 60)
    th.join()
    assert seen and rc != 0
    with runner._LIVE_LOCK:
        assert not runner._LIVE


def test_componer_cuatro_personajes_y_sin_referencias(tmp_path, monkeypatch):
    """Hallazgos 8 y 9 (2.3: una pasada por personaje, con sus vistas); sin referencias, error legible."""
    import shutil

    from ascv2 import cast_pipeline, imagegen
    from ascv2 import characters as chars

    calls = []

    def fake_edit(imgs, prompt, out, **kw):
        calls.append(len(imgs))
        shutil.copy(imgs[0], out)
        return out

    monkeypatch.setattr(imagegen, "edit", fake_edit)
    ids = []
    for n in ("Ana", "Luis", "Sofía", "Marta"):
        c = _new(n, consent=True)
        chars.add_reference(c["id"], textured(tmp_path / f"{n}.png", seed=len(ids)), "frontal")
        ids.append(c["id"])
    block = {"cast": [{"id": i, "entrada": "inicio"} for i in ids]}
    src = make_image(tmp_path / "s.png")
    res, hq = cast_pipeline.compose_frames(tmp_path, block, "en", {"inicio": src}, 512, 512, "auto", 1,
                                           lambda d: None, None)
    assert calls == [2, 2, 2, 2] and "inicio" in res and "inicio" in hq
    m = chars.get(ids[0])
    chars.remove_reference(ids[0], m["refs"][0]["file"])
    with pytest.raises(cast_pipeline.CastError, match="referencia"):
        cast_pipeline.compose_frames(tmp_path, {"cast": [{"id": ids[0], "entrada": "inicio"}]}, "en",
                                     {"inicio": src}, 512, 512, "auto", 1, lambda d: None, None)


def test_ingredients_en_ltx23_se_rechaza_antes_de_la_cola(client, tmp_path):
    """Hallazgo 10: /api/generate comprueba la vía antes de encolar."""
    ana = _character_with_ref(client, tmp_path, "Ana")
    a = _upload(client, make_image(tmp_path / "a.png"))
    r = client.post("/api/generate", headers=H, json={
        "upload": a, "end_upload": a, "engine": "demo", "workflow": "flf", "frames": 121, "prompt": "x",
        "characters": {"cast": [{"id": ana}], "identidad": "ingredients"}})
    assert r.status_code == 400 and "LTX-2.5" in r.json()["detail"]


def test_renombrar_solo_mayusculas_conserva_relaciones():
    """Hallazgo 12."""
    from ascv2 import characters as chars

    ana = _new("ana")
    luis = _new("Luis", relaciones={"ana": "amigos"})
    chars.update(ana["id"], {"name": "Ana"})
    assert chars.get(luis["id"])["relaciones"] == {"Ana": "amigos"}


def test_listar_personajes_tolera_carpeta_borrada(monkeypatch):
    """Hallazgo 13 (parte): una carpeta que desaparece mientras se lista no rompe la lista."""
    from pathlib import Path

    from ascv2 import characters as chars

    _new("Ana")
    lib = chars.library()
    real_stat = Path.stat

    def flaky(self, *a, **kw):
        if self.parent == lib and self.name.startswith("ana"):
            raise FileNotFoundError(self)
        return real_stat(self, *a, **kw)

    monkeypatch.setattr(Path, "stat", flaky)
    assert isinstance(chars.list_characters(), list)
    assert json.dumps(chars.catalog())
