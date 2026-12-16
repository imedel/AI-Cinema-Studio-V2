"""Identidad facial de los avatares y de los vídeos (ASCV2 2.3.2).

Mide si una cara es la del personaje con dos redes pequeñas de OpenCV que se ejecutan en el entorno
``eval`` (``engine_scripts/face_id.py``): YuNet para encontrar la cara (MIT) y SFace para compararla
(Apache 2.0). Son 39 MB en total y van en la CPU: no compiten con el motor de vídeo por la memoria.

Para qué sirve:

* **Avatares.** Comprueba que todas las referencias son la misma persona (coseno de SFace ≥ 0,363, el
  umbral de OpenCV) y recorta la cara del primer plano a alta resolución para el panel grande de la
  hoja (la ficha de Ingredients: «Bigger panels carry over better»; «Identity drift: make sure the
  reference sheet has a clean, front-facing close-up and full turnaround»). Al completar el kit con
  FLUX.2 se generan dos candidatas por vista y se queda la más parecida.
* **Vídeos.** Curva de parecido de la cara a lo largo del vídeo y alto de la cara en píxeles. En los
  vídeos por tramos, si un tramo se aleja de la persona se repite con otra semilla y se queda el
  intento más parecido, y el fotograma de relevo entre tramos se elige entre los últimos por parecido.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Callable

from ascv2 import manifest
from ascv2.paths import get_paths

YUNET_ID = "face-yunet"
SFACE_ID = "face-sface"
YUNET_FILE = "face_detection_yunet_2023mar.onnx"
SFACE_FILE = "face_recognition_sface_2021dec.onnx"
SAME_ID_COS = 0.363  # OpenCV, FaceRecognizerSF: coseno ≥ 0,363 → misma persona
MIN_FACE_PX = 96  # 3 celdas latentes de 32 px (VAE de LTX): por debajo apenas caben ojos, nariz y boca
FACE_PANEL = "cara_hoja.png"
Emit = Callable[[dict], None]


class FaceIDError(RuntimeError):
    pass


def available() -> bool:
    return manifest.is_installed(YUNET_ID) and manifest.is_installed(SFACE_ID)


def _paths() -> tuple[Path, Path]:
    return manifest.model_path(YUNET_ID) / YUNET_FILE, manifest.model_path(SFACE_ID) / SFACE_FILE


def run(payload: dict, emit: Emit | None = None, cancel: threading.Event | None = None, timeout: int = 900) -> dict:
    """Ejecuta ``face_id.py`` en el entorno ``eval`` (se prepara la primera vez)."""
    from ascv2 import cast_pipeline, envs

    if not available():
        raise FaceIDError("Falta «Identidad facial (YuNet + SFace)»: descárgalo en el Gestor de modelos (39 MB).")
    emit = emit or (lambda _d: None)
    if not envs.is_ready("eval"):
        emit({"phase": "check", "message": "Preparando el entorno de evaluación (solo la primera vez)…"})
        envs.sync("eval", log=lambda m: emit({"phase": "check", "log": m}))
    paths = get_paths()
    yn, sf = _paths()
    cmd = [str(paths.env_python("eval")), str(paths.engine_scripts / "face_id.py"), "--yunet", str(yn),
           "--sface", str(sf)]
    rc, out, err = cast_pipeline._run_tracked(cmd, json.dumps(payload), cancel, timeout=timeout)
    if cancel is not None and cancel.is_set():
        raise FaceIDError("Cancelado")
    if rc != 0:
        raise FaceIDError("La medida de identidad facial falló: " + (err or "")[-300:])
    lines = [x for x in out.splitlines() if x.startswith("{")]
    if not lines:
        raise FaceIDError("La medida de identidad facial no devolvió resultado")
    return json.loads(lines[-1])


# --- avatares -------------------------------------------------------------------------------------

def anchor_ref(meta: dict) -> dict | None:
    """La referencia que define la cara: el primer plano frontal subido por el usuario (no generado)."""
    from ascv2 import characters as chars

    refs = meta.get("refs") or []
    own = [r for r in refs if not r.get("generated")]
    return chars.best_ref({**meta, "refs": own or refs}, prefer=("frontal", "expresion", "tres_cuartos", "cuerpo"))


def analyze_character(cid: str, emit: Emit | None = None, cancel: threading.Event | None = None) -> dict:
    """Detecta la cara en cada referencia, mide su parecido con el primer plano principal y recorta la
    cara de ese primer plano para el panel grande de la hoja. Guarda el resultado en la ficha."""
    from ascv2 import characters as chars

    meta = chars.get(cid)
    anchor = anchor_ref(meta)
    if anchor is None:
        raise FaceIDError(f"«{meta['name']}» no tiene imágenes de referencia")
    d = chars.char_dir(cid)
    emit = emit or (lambda _d: None)
    emit({"message": f"Analizando las caras de «{meta['name']}»…"})
    res = run({"op": "images", "images": [str(d / r["file"]) for r in meta["refs"]],
               "refs": [str(d / anchor["file"])]}, emit, cancel)
    crop = run({"op": "crop", "image": str(d / anchor["file"]), "out": str(d / FACE_PANEL), "aspect": 0.75,
                "expand": 2.3}, emit, cancel)
    by_path = {Path(x["path"]).name: x for x in res["images"]}
    faces = {}
    for r in meta["refs"]:
        x = by_path.get(r["file"]) or {}
        faces[r["file"]] = {"faces": x.get("faces", 0), "face_h": x.get("face_h"), "score": x.get("score"),
                            "sim": None if r["file"] == anchor["file"] else x.get("sim"),
                            "anchor": r["file"] == anchor["file"]}
    info = {"anchor": anchor["file"], "refs": faces, "threshold": SAME_ID_COS,
            "panel": FACE_PANEL if crop.get("ok") else None, "panel_face_h": crop.get("face_h"),
            "panel_source": anchor["file"]}
    if not crop.get("ok"):
        (d / FACE_PANEL).unlink(missing_ok=True)
    chars.set_face_info(cid, info)
    return {**summary(info, meta), "info": info}


def summary(info: dict | None, meta: dict) -> dict:
    """Veredicto legible de la identidad de las referencias (para el asesor y la pestaña Avatares)."""
    if not info:
        return {"level": "todo", "text": "Sin analizar: pulsa «Analizar caras» para comprobar que todas las fotos son "
                                         "la misma persona y preparar el primer plano de la hoja."}
    names = {r["file"]: (i + 1) for i, r in enumerate(meta.get("refs") or [])}
    current = set(names)
    if set(info.get("refs") or {}) != current:
        return {"level": "todo", "text": "Las referencias han cambiado desde el último análisis: vuelve a analizar."}
    bad, noface = [], []
    for f, x in (info.get("refs") or {}).items():
        v = next((r["view"] for r in meta["refs"] if r["file"] == f), "")
        if x.get("faces", 0) == 0:
            if v not in ("espalda", "perfil", "cuerpo"):
                noface.append(names[f])
        elif x.get("sim") is not None and x["sim"] < SAME_ID_COS:
            bad.append(f"{names[f]} ({x['sim']:.2f})")
    if not info.get("panel"):
        return {"level": "warn", "text": "No se encontró la cara en el primer plano principal: sube un primer plano "
                                         "frontal nítido, de frente y sin gafas de sol."}
    if bad:
        return {"level": "warn", "text": f"Las imágenes {', '.join(bad)} no parecen la misma persona que el primer "
                                         f"plano (umbral {SAME_ID_COS}). Quítalas o sustitúyelas: confunden al modelo."}
    if noface:
        return {"level": "warn", "text": f"No se ve la cara en las imágenes {', '.join(map(str, noface))}."}
    return {"level": "ok", "text": "Todas las fotos con cara son la misma persona y el primer plano de la hoja está "
                                   "listo."}


def candidate_scores(paths: list[Path], anchor: Path, emit: Emit | None = None,
                     cancel: threading.Event | None = None) -> list[dict]:
    """Parecido de cada candidata (imágenes generadas) con el primer plano principal."""
    res = run({"op": "images", "images": [str(p) for p in paths], "refs": [str(anchor)]}, emit, cancel)
    return res["images"]


def pick_candidate(scores: list[dict], view: str) -> tuple[int, str]:
    """Índice de la candidata elegida y el motivo.

    Con cara: la de mayor parecido. Sin cara (espalda o perfil, que YuNet no siempre ve): la primera."""
    with_face = [(i, s) for i, s in enumerate(scores) if s.get("sim") is not None]
    if with_face:
        i, s = max(with_face, key=lambda t: t[1]["sim"])
        ok = s["sim"] >= SAME_ID_COS
        return i, (f"parecido {s['sim']:.2f}" + ("" if ok else f" (por debajo de {SAME_ID_COS}: revísala)"))
    return 0, "sin cara visible" if view in ("espalda", "perfil") else "no se detectó la cara"


# --- vídeos ---------------------------------------------------------------------------------------

def refs_for_video(cast_ids: list[str]) -> dict[str, list[str]]:
    """Referencias con cara de cada personaje (todas: más vistas = mejor cobertura de ángulos)."""
    from ascv2 import characters as chars

    out = {}
    for cid in cast_ids:
        m = chars.get(cid)
        d = chars.char_dir(cid)
        info = m.get("face") or {}
        refs = [r for r in m.get("refs") or [] if (info.get("refs") or {}).get(r["file"], {}).get("faces", 1)]
        out[m["name"]] = [str(d / r["file"]) for r in refs if r["view"] != "espalda"]
    return out


def video_identity(video: Path, cast_ids: list[str], fps: int, emit: Emit | None = None,
                   cancel: threading.Event | None = None, tail: int = 0) -> dict:
    res = run({"op": "video", "video": str(video), "fps": fps, "refs": refs_for_video(cast_ids), "per_s": 2,
               "max": 60, "tail": tail}, emit, cancel)
    res["verdict"] = verdict(res)
    return res


def score(res: dict | None) -> float:
    """Un número por vídeo para comparar intentos: la peor mediana entre personajes (sin cara = 0)."""
    if not res or not res.get("characters"):
        return 0.0
    vals = [c["median"] if c.get("median") is not None else 0.0 for c in res["characters"].values()]
    return min(vals) if vals else 0.0


def verdict(res: dict) -> dict:
    """Resumen: ¿es la misma persona?, ¿la cara tiene píxeles suficientes?"""
    out = {"ok": True, "lines": []}
    for name, c in (res.get("characters") or {}).items():
        if not c.get("with_face"):
            out["lines"].append(f"«{name}»: no se ve su cara en el vídeo (de espaldas, muy pequeña o fuera de plano).")
            continue
        same = c["median"] >= SAME_ID_COS
        out["ok"] &= same
        msg = (f"«{name}»: parecido mediano {c['median']:.2f} ({'misma persona' if same else 'no parece la misma persona'}"
               f", umbral {SAME_ID_COS}); cara de ≈{c['face_h_median']:.0f} px de alto")
        if c.get("face_h_median") and c["face_h_median"] < MIN_FACE_PX:
            msg += (f" — por debajo de {MIN_FACE_PX} px el modelo apenas tiene celdas latentes para los rasgos: "
                    "acerca la cámara (plano medio o primer plano)")
        if c.get("low_times"):
            msg += f"; se aleja hacia {', '.join(f'{t:.1f} s' for t in c['low_times'][:4])}"
        out["lines"].append(msg + ".")
    return out


def handoff_index(res: dict, n_frames: int, window: int) -> int:
    """Fotograma de relevo entre tramos: entre los ``window`` últimos, el de cara más parecida.

    A igualdad (±0,02) gana el más tardío, para recortar lo menos posible. Sin caras, el último."""
    tail = res.get("tail") or []
    scored = []
    for t in tail:
        sims = [p["sim"] for p in t["per"].values() if p.get("sim") is not None]
        if sims:
            scored.append((t["i"], min(sims)))
    if not scored:
        return n_frames - 1
    top = max(s for _i, s in scored)
    best_i = max(i for i, s in scored if s >= top - 0.02 - 1e-9)
    return max(n_frames - window, best_i)
