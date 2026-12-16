"""Imágenes de personajes con FLUX.2 [klein] 4B en MLX (mflux), ASCV2 2.2.

Tres usos, todos opcionales y en un proceso aparte (entorno ``envs/image``), que al terminar
devuelve toda la memoria al sistema, igual que los motores de vídeo:

1. **Crear un personaje desde una descripción** (texto → retrato frontal): ``mflux-generate-flux2``.
2. **Completar vistas de referencia** que faltan (tres cuartos, perfil, cuerpo entero…) a partir
   de las que ya hay: edición con varias imágenes, ``mflux-generate-flux2-edit --image-paths``.
3. **Colocar personajes en los fotogramas** inicial o final de «Fotograma a fotograma» cuando las
   fotos no los contienen, para que el vídeo empiece o termine con ellos (mismo comando de edición).

Modelo: ``black-forest-labs/FLUX.2-klein-4B`` (Apache-2.0, uso comercial permitido), 4 pasos
destilados. Se cuantiza a 8 bits al cargar (``-q 8``): según el README de mflux, en un M4 Pro los
pesos pasan de 16,0 GB (bf16) a 8,6 GB, cabe con holgura en 24 GB.
Fuentes: https://github.com/mflux-community/mflux (src/mflux/models/flux2/README.md, MIT) ·
https://huggingface.co/black-forest-labs/FLUX.2-klein-4B · https://docs.bfl.ai/flux_2
"""

from __future__ import annotations

import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Callable

from ascv2 import manifest
from ascv2.paths import get_paths

MODEL_ID = "flux2-klein-4b"
BASE_MODEL = "flux2-klein-4b"  # nombre interno de mflux para una carpeta local
STEPS = 4
QUANT = 8
MAX_REFS_EDIT = 4  # BFL documenta hasta 4 imágenes de entrada por edición en la API; local cabe alguna más

Log = Callable[[str], None]

VIEW_PROMPTS = {
    "frontal": "a clean front-facing head-and-shoulders close-up portrait, looking straight at the camera, "
               "neutral expression",
    "tres_cuartos": "a three-quarter view portrait, head and shoulders turned about 45 degrees to the side",
    "perfil": "a side profile view, head and shoulders, facing exactly to the side",
    "cuerpo": "a full-body shot from head to toe, standing naturally, facing the camera",
    "espalda": "a full-body view from behind, standing, seen from the back",
    "expresion": "a front-facing close-up portrait with a natural, warm smile",
}
SHEET_STYLE = ("Plain uncluttered light grey studio background, soft even lighting, sharp focus, photorealistic, "
               "no text, no watermark, only one person in the image.")


class ImageGenError(RuntimeError):
    pass


def available() -> bool:
    return manifest.is_installed(MODEL_ID)


def model_dir() -> Path:
    if not available():
        raise ImageGenError("Falta el modelo FLUX.2 [klein] 4B (Gestor de modelos, ≈16 GB, sin cuenta).")
    return manifest.model_path(MODEL_ID)


_ENV_LOCK = threading.Lock()


def _ensure_env(log: Log) -> None:
    from ascv2 import envs

    with _ENV_LOCK:
        if not envs.is_ready("image"):
            log("Preparando el entorno de imagen (solo la primera vez, unos minutos)…")
            envs.sync("image", log=log)


def _bin(name: str) -> str:
    return str(get_paths().env_dir("image") / "bin" / name)


def _run(cmd: list[str], log: Log, cancel: threading.Event | None, timeout: int = 1800) -> None:
    from ascv2 import runner

    paths = get_paths()
    log("$ " + " ".join(cmd[:3]) + " …")
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=paths.environ(),
                            start_new_session=True, encoding="utf-8", errors="replace")
    with runner._LIVE_LOCK:
        runner._LIVE.add(proc)
    tail: list[str] = []
    killer = threading.Thread(target=runner._watch_cancel, args=(proc, cancel or threading.Event()), daemon=True)
    killer.start()
    try:
        assert proc.stdout is not None
        for raw in runner._iter_output(proc.stdout):
            line = runner._ANSI.sub("", raw).strip()
            if line:
                tail.append(line)
                del tail[:-40]
                log(line[-200:])
        rc = proc.wait(timeout=timeout)
    finally:
        if proc.poll() is None:
            runner._kill(proc)
        with runner._LIVE_LOCK:
            runner._LIVE.discard(proc)
    if cancel is not None and cancel.is_set():
        raise ImageGenError("Cancelado")
    if rc != 0:
        raise ImageGenError("FLUX.2 terminó con error: " + " | ".join(tail[-4:])[-400:])


def _common(out: Path, seed: int, width: int, height: int, prompt: str) -> list[str]:
    return ["--model", str(model_dir()), "--base-model", BASE_MODEL, "-q", str(QUANT), "--steps", str(STEPS),
            "--seed", str(int(seed)), "--width", str(int(width)), "--height", str(int(height)),
            "--prompt", prompt, "--output", str(out), "--low-ram"]


def text_to_image(prompt: str, out: Path, *, seed: int = 42, width: int = 1024, height: int = 1024,
                  log: Log = lambda _m: None, cancel: threading.Event | None = None) -> Path:
    _ensure_env(log)
    out.parent.mkdir(parents=True, exist_ok=True)
    _run([_bin("mflux-generate-flux2"), *_common(out, seed, width, height, prompt)], log, cancel)
    if not out.exists():
        raise ImageGenError("FLUX.2 no generó la imagen")
    return out


def edit(images: list[Path], prompt: str, out: Path, *, seed: int = 42, width: int = 1024, height: int = 1024,
         log: Log = lambda _m: None, cancel: threading.Event | None = None) -> Path:
    if not images:
        raise ImageGenError("Faltan imágenes de entrada")
    if len(images) > MAX_REFS_EDIT:
        raise ImageGenError(f"Como máximo {MAX_REFS_EDIT} imágenes por edición")
    _ensure_env(log)
    out.parent.mkdir(parents=True, exist_ok=True)
    _run([_bin("mflux-generate-flux2-edit"), *_common(out, seed, width, height, prompt),
          "--image-paths", *[str(p) for p in images]], log, cancel)
    if not out.exists():
        raise ImageGenError("FLUX.2 no generó la imagen")
    return out


# --- usos de alto nivel ----------------------------------------------------------------------------

def portrait_prompt(meta: dict) -> str:
    look = meta.get("aspecto_en") or meta.get("aspecto") or "a person"
    return f"Photorealistic portrait of {look.rstrip('.')}. {VIEW_PROMPTS['frontal']}. {SHEET_STYLE}"


def view_prompt(meta: dict, view: str) -> str:
    look = meta.get("aspecto_en") or meta.get("aspecto") or ""
    return (f"The exact same person as in the reference image(s), same face, same hairstyle, same clothing"
            f"{' (' + look.rstrip('.') + ')' if look else ''}: {VIEW_PROMPTS[view]}. {SHEET_STYLE}")


def compose_prompt(descs: list[str], where: str) -> str:
    who = "; ".join(f"the person from image {i + 2} ({d})" for i, d in enumerate(descs))
    return (f"Place {who} naturally into the scene of image 1, {where}. Keep the scene of image 1 exactly as it is: "
            "same background, lighting, camera angle, framing and colours. Realistic scale, perspective, contact "
            "shadows and lighting on the added people; keep each person's face, hair and clothing identical to "
            "their reference image. No text.")


# 2.3 · composición de alta fidelidad -------------------------------------------------------------
HQ_AREA = 1024 * 1024  # ≈1 MP: la escala nativa de FLUX (BFL entrena y documenta FLUX en torno a 1 MP)
HQ_MULT = 16  # el VAE de FLUX.2 reduce ×8 y el transformer agrupa 2×2: lados múltiplos de 16
REFS_PER_PERSON = 3  # base + 3 referencias = las 4 imágenes por edición


def hq_size(width: int, height: int, area: int = HQ_AREA, mult: int = HQ_MULT) -> tuple[int, int]:
    """Tamaño de ≈1 MP con la proporción del vídeo (para componer sin perder detalle)."""
    r = width / height
    w = int(round((area * r) ** 0.5 / mult)) * mult
    h = int(round((area / r) ** 0.5 / mult)) * mult
    return max(w, 256), max(h, 256)


def compose_one_prompt(desc: str, n_refs: int, where: str, *, keep_others: bool = False,
                       outfit_image: int | None = None) -> str:
    """Texto para colocar UNA persona con varias vistas de referencia (2.3).

    Varias vistas de la misma persona dan más información de identidad que una sola (DreamBooth usa
    3–5 imágenes; PhotoMaker apila varias fotos del mismo ID): por eso se coloca un personaje por
    pasada con hasta 3 referencias suyas.
    """
    refs = "image 2" if n_refs == 1 else f"images 2 to {n_refs + 1} (the same person seen from different angles)"
    txt = (f"Place the person shown in {refs} ({desc}) naturally into the scene of image 1, {where}. "
           "Keep the scene of image 1 exactly as it is: same background, objects, lighting, camera angle, framing "
           "and colours. Realistic scale, perspective, contact shadows and lighting on the added person. The added "
           "person must have exactly the same face, facial features, skin tone, hairstyle, hair colour and body "
           "shape as in the reference images, sharp and detailed, not stylised.")
    if outfit_image:
        txt += (f" Their clothing, accessories and hairstyle must match image {outfit_image} exactly "
                "(same garments, colours and patterns).")
    else:
        txt += " Same clothing as in the reference images."
    if keep_others:
        txt += " Keep any person already in image 1 unchanged."
    return txt + " No text."


def create_portrait(cid: str, seed: int = 42, log: Log = lambda _m: None,
                    cancel: threading.Event | None = None) -> dict:
    from ascv2 import characters as chars

    meta = chars.get(cid)
    if not (meta.get("aspecto") or meta.get("aspecto_en")):
        raise ImageGenError("Escribe primero el aspecto del personaje (cómo es, qué ropa lleva)")
    with tempfile.TemporaryDirectory() as td:
        out = text_to_image(portrait_prompt(meta), Path(td) / "frontal.png", seed=seed, log=log, cancel=cancel)
        return chars.add_reference(cid, out, "frontal", generated=True)


def complete_views(cid: str, views: list[str], seed: int = 42, log: Log = lambda _m: None,
                   cancel: threading.Event | None = None, candidates: int | None = None) -> dict:
    """Crea con FLUX.2 las vistas que faltan a partir de las fotos del personaje.

    2.3.2: con «Identidad facial» instalada se generan ``candidates`` (2) versiones por vista y se guarda la que
    más se parece al primer plano principal (coseno de SFace; ver ``ascv2/faceid.py``). Es una selección por
    verificación: FLUX no garantiza la identidad, la medida sí la comprueba.
    """
    from ascv2 import characters as chars
    from ascv2 import faceid

    meta = chars.get(cid)
    if not meta.get("refs"):
        raise ImageGenError("Sube o crea primero una imagen del personaje (primer plano frontal)")
    bad = [v for v in views if v not in VIEW_PROMPTS]
    if bad or not views:
        raise ImageGenError("Vistas no válidas")
    verify = faceid.available()
    k = max(1, candidates if candidates is not None else (2 if verify else 1))
    res = chars.public(meta)
    picks = []
    for i, v in enumerate(views):
        meta = chars.get(cid)
        if len(meta["refs"]) >= chars.MAX_REFS:
            log("Se alcanzó el máximo de imágenes de referencia.")
            break
        refs = sorted(meta["refs"], key=lambda r: (r.get("generated", False), r["view"] != "frontal"))
        srcs = [chars.char_dir(cid) / r["file"] for r in refs[:2]]
        w, h = (768, 1344) if v in ("cuerpo", "espalda") else (1024, 1024)
        with tempfile.TemporaryDirectory() as td:
            outs = []
            for j in range(k):
                log(f"Creando la vista «{chars.VIEWS[v]}» ({i + 1}/{len(views)})"
                    + (f", versión {j + 1} de {k}" if k > 1 else "") + "…")
                outs.append(edit(srcs, view_prompt(meta, v), Path(td) / f"{v}_{j}.png", seed=seed + i + 1000 * j,
                                 width=w, height=h, log=log, cancel=cancel))
            choice, why = 0, "sin verificar"
            if verify and v != "espalda":
                anchor = faceid.anchor_ref(meta)
                try:
                    sc = faceid.candidate_scores(outs, chars.char_dir(cid) / anchor["file"], cancel=cancel)
                    choice, why = faceid.pick_candidate(sc, v)
                except faceid.FaceIDError as e:
                    log(f"No se pudo comprobar el parecido: {e}")
            log(f"Vista «{chars.VIEWS[v]}»: se guarda la versión {choice + 1} ({why}).")
            picks.append({"view": v, "version": choice + 1, "of": k, "why": why})
            res = chars.add_reference(cid, outs[choice], v, generated=True)
    return {**res, "picks": picks}


def complete_kit(cid: str, seed: int = 42, log: Log = lambda _m: None,
                 cancel: threading.Event | None = None) -> dict:
    """2.3.2 · Kit de identidad para vídeo: crea las vistas del giro que faltan y analiza las caras."""
    from ascv2 import characters as chars
    from ascv2 import faceid

    meta = chars.get(cid)
    missing = chars.kit_status(meta)["missing"]
    room = chars.MAX_REFS - len(meta.get("refs") or [])
    if "frontal" in missing:
        raise ImageGenError("Falta el primer plano frontal: súbelo (o créalo desde la descripción) antes del kit")
    if len(missing) > room:
        raise ImageGenError(f"Faltan {len(missing)} vistas y solo caben {room} imágenes más (máximo "
                            f"{chars.MAX_REFS}): borra las que sobren (expresiones repetidas, fotos casi iguales)")
    res = chars.public(meta)
    if missing:
        res = complete_views(cid, missing, seed, log, cancel)
    if faceid.available():
        log("Analizando las caras del kit…")
        faceid.analyze_character(cid, lambda d: log(d.get("message") or d.get("log") or ""), cancel)
        res = {**chars.public(chars.get(cid)), "picks": res.get("picks", [])}
    return res
