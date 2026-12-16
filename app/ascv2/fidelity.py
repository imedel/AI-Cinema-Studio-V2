"""Asesor de fidelidad de personajes (ASCV2 2.3).

Cuando se usa un personaje (Estudio o Fotograma a fotograma), dice qué opciones dan el resultado más
fiel a sus fotos y por qué, con la fuente de cada recomendación. No decide nada: la interfaz marca
las opciones con «★ Recomendado» y ofrece «Aplicar recomendaciones», pero el usuario puede elegir
cualquier otra.

Por qué salen caras deformadas o una persona distinta (y qué ataca cada recomendación):

1. **Pocos píxeles por cara.** El VAE de LTX comprime 32×32 píxeles en una sola celda latente
   (HaCohen et al., 2024, «LTX-Video», arXiv:2501.00103), y el modo destilado genera primero a
   media resolución y luego sube ×2 (ltx-2-mlx, docs/PIPELINES.md). Con 512×320 la primera pasada
   trabaja a 256×160: una cara que ocupe un cuarto del alto cae en ~1,3 filas latentes y el modelo
   «inventa» los rasgos. → más resolución, plano más cerrado, una pasada a resolución completa.
2. **Deriva de identidad.** Los modos ``generate`` usan la foto como punto de partida pero después
   generan libremente hacia lo que dice el texto (ltx-2-mlx, CLAUDE.md, «Static-scene I2V recipe»).
   → hoja de referencia (IC-LoRA Ingredients), que el modelo consulta en todo el vídeo; clips cortos.
3. **El refinado no ve la hoja.** En la topología por defecto de ``ic-lora`` el refinado a
   resolución completa recarga el modelo limpio y no ve la referencia (ltx-2-mlx ``ic-lora --help``).
   → ``--single-stage`` (flujo oficial de Lightricks) o ``--stage-2-ic-lora`` (como upstream).
4. **Fuera de la distribución de entrenamiento.** Ingredients se entrenó a 768×448, 121 fotogramas,
   24 fps, con el texto en dos partes «Reference sheet / Generated video» (ficha del modelo).
6. **(2.3.2) Primer fotograma fijado.** Ingredients se entrenó sin condicionar el primer fotograma
   («first_frame_conditioning_p 0.0», ficha) y su flujo oficial no ancla ninguna imagen. Fijar la foto en
   el fotograma 0 mezcla dos referencias que pueden no coincidir (la cara de la foto y la de la hoja).
   → «Inicio desde la hoja»: la foto entra en la hoja como escenario. Fuerza de la IC-LoRA 1,3 (flujo
   oficial). Cara recortada en grande y giro completo en la hoja (ficha: «Bigger panels carry over
   better»; contra la deriva, «a clean, front-facing close-up and full turnaround»). Vigilancia de la cara
   con SFace (umbral 0,363 de OpenCV) y relevo entre tramos en el fotograma más parecido.
5. **Ropa o persona distinta entre fotogramas.** Cada fotograma compuesto por separado puede vestir
   distinto. → «Vestuario fijo» y referencias completas (frontal, cuerpo, tres cuartos).
"""

from __future__ import annotations

import math

from ascv2 import characters as chars
from ascv2 import manifest

SOURCES = {
    "ncc": {"label": "Lewis, J. P. (1995). Fast Normalized Cross-Correlation. Vision Interface (correlación cruzada "
                     "normalizada: base del detector de hoja visible de ASCV2)",
            "url": "http://scribblethink.org/Work/nvisionInterface/nip.html"},
    "ltxvideo": {"label": "HaCohen et al. (2024), LTX-Video: Realtime Video Latent Diffusion, arXiv:2501.00103 "
                          "(VAE con compresión espacial 32×32 y temporal ×8)",
                 "url": "https://arxiv.org/abs/2501.00103"},
    "ingredients": {"label": "Lightricks, ficha de LTX-2.5-22b-IC-LoRA-Ingredients (entrenada a 768×448, 121 "
                             "fotogramas, 24 fps; texto «Reference sheet / Generated video»; referencia ≥ 121 "
                             "fotogramas; paneles grandes = más fidelidad)",
                    "url": "https://huggingface.co/Lightricks/LTX-2.5-22b-IC-LoRA-Ingredients"},
    "comfy": {"label": "Lightricks, flujo de ComfyUI «LTX-2.5_ICLoRA_Ingredients_Single_Stage_Distilled»",
              "url": "https://github.com/Lightricks/ComfyUI-LTXVideo"},
    "ltx2mlx": {"label": "dgrauet/ltx-2-mlx, docs/PIPELINES.md y CLAUDE.md (modos destilado/dos etapas, "
                         "anclas, «Static-scene I2V recipe (preserve identity)», ic-lora --single-stage y "
                         "--stage-2-ic-lora)",
                "url": "https://github.com/dgrauet/ltx-2-mlx"},
    "dreambooth": {"label": "Ruiz et al. (2023), DreamBooth, CVPR (3–5 imágenes del sujeto)",
                   "url": "https://arxiv.org/abs/2208.12242"},
    "photomaker": {"label": "Li et al. (2024), PhotoMaker: Customizing Realistic Human Photos via Stacked ID "
                            "Embedding, CVPR (varias fotos del mismo ID mejoran la fidelidad)",
                   "url": "https://arxiv.org/abs/2312.04461"},
    "dinov2": {"label": "Oquab et al. (2023), DINOv2, arXiv:2304.07193 (la red de la consistencia del sujeto de "
                        "VBench)", "url": "https://arxiv.org/abs/2304.07193"},
    "flux2": {"label": "Black Forest Labs, FLUX.2 [klein] (edición con varias imágenes de referencia)",
              "url": "https://huggingface.co/black-forest-labs/FLUX.2-klein-4B"},
    "ingredients_train": {"label": "Lightricks, ficha de Ingredients, «Training»: first_frame_conditioning_p 0.0 (se "
                                   "entrenó sin fijar el primer fotograma); «Control Signal Requirements»: un panel "
                                   "por elemento, cada personaje como primer plano de la cara + giro (turnaround), "
                                   "un panel limpio del escenario",
                          "url": "https://huggingface.co/Lightricks/LTX-2.5-22b-IC-LoRA-Ingredients"},
    "comfy_strength": {"label": "Lightricks, LTX-2.5_ICLoRA_Ingredients_Single_Stage_Distilled.json: "
                                "LTXICLoRALoaderModelOnly con strength_model 1.3; la hoja como guía en todos los "
                                "fotogramas y «bypass» activado (no es el primer fotograma)",
                       "url": "https://github.com/Lightricks/ComfyUI-LTXVideo/tree/master/example_workflows/2.5"},
    "sface": {"label": "Zhong et al. (2021), SFace: Sigmoid-Constrained Hypersphere Loss for Robust Face Recognition, "
                       "IEEE TIP 30:2587–2598; umbral de misma persona 0,363 (coseno) de OpenCV FaceRecognizerSF",
              "url": "https://huggingface.co/opencv/face_recognition_sface"},
    "yunet": {"label": "Wu, Peng y Yu (2023), YuNet: A tiny millisecond-level face detector, Machine Intelligence "
                       "Research 20(5):656–665", "url": "https://huggingface.co/opencv/face_detection_yunet"},
    "streamingt2v": {"label": "Henschel et al. (2024), StreamingT2V, arXiv:2403.14773 (al encadenar trozos, condicionar "
                              "solo en los últimos fotogramas acumula deriva de apariencia; un ancla fija la evita)",
                     "url": "https://arxiv.org/abs/2403.14773"},
}

LATENT_PX = 32  # píxeles por celda latente (VAE de LTX)
FACE_FRAC = 0.25  # cara de referencia para el cálculo: un cuarto del alto del vídeo (plano medio)
MIN_FACE_CELLS = 3.0  # orientativo: por debajo, apenas hay celdas para ojos, nariz y boca


def first_pass_height(height: int, mode: str | None, pipeline: str, topology: str | None) -> int:
    """Alto al que se decide la composición (la primera pasada)."""
    if pipeline == "ic-lora":
        return height if topology == "single" else height // 2
    if (mode or "distilled") == "one-stage":
        return height
    return height // 2  # destilado, dos etapas y HQ empiezan a media resolución


def face_cells(height: int, mode: str | None, pipeline: str = "generate", topology: str | None = None,
               frac: float = FACE_FRAC) -> dict:
    h1 = first_pass_height(height, mode, pipeline, topology)
    cells = frac * h1 / LATENT_PX
    need = math.ceil(MIN_FACE_CELLS * LATENT_PX / h1 * 100) if h1 else 100
    return {"first_pass_height": h1, "face_frac": frac, "cells": round(cells, 2), "min_cells": MIN_FACE_CELLS,
            "min_face_pct": min(need, 100), "ok": cells >= MIN_FACE_CELLS}


def _item(id_: str, title: str, why: str, state: str, *, sources=(), patch: dict | None = None,
          action: str | None = None, group: str = "video") -> dict:
    return {"id": id_, "title": title, "why": why, "state": state, "sources": list(sources),
            "patch": patch or {}, "action": action, "group": group}


def recommend(*, workflow: str, engine: str, model_id: str | None, st: dict, block: dict | None,
              composed: bool = False, installed: dict | None = None) -> dict:
    """Recomendaciones para usar personajes. ``st``: ajustes resueltos (width, height, frames, fps, mode).

    ``block``: personajes de la petición (``cast``, ``voz``, ``identidad``, ``integrar``, ``comprobar``,
    ``topologia``, ``vestuario``). ``installed``: lo que hay instalado (para pruebas).
    """
    inst = installed if installed is not None else {
        "ltx": bool(manifest.engine_model("ltx", None)) if _has_engine("ltx") else False,
        "ltx25": manifest.is_installed("ltx25-q8"),
        "ingredients": manifest.is_installed("ltx25-ingredients"),
        "flux": manifest.is_installed("flux2-klein-4b"),
        "dino": manifest.is_installed("eval-dinov2"),
        "faceid": manifest.is_installed("face-yunet") and manifest.is_installed("face-sface"),
    }
    inst.setdefault("faceid", False)
    block = block or {}
    cast_ids = [c["id"] for c in block.get("cast") or []]
    voz = block.get("voz") or "ninguna"
    ident = block.get("identidad") or "auto"
    topo = block.get("topologia") or "single"
    flf = workflow == "flf"
    is_ltx = engine in ("ltx", "demo")
    model25 = bool(model_id and model_id.startswith("ltx25")) or (engine == "demo")
    sheet_possible = inst["ingredients"] and inst["ltx25"]
    uses_sheet = voz != "guardada" and ident in ("auto", "ingredients") and sheet_possible and is_ltx and model25
    items: list[dict] = []

    # 1) Motor y modelo
    if True:  # 2.3.1: también en Fotograma a fotograma, donde ahora se puede elegir motor
        if is_ltx:
            items.append(_item("motor", "Motor LTX", "Es el motor que admite personajes: hoja de referencia, anclas y "
                               "descripción por tramos.", "ok", sources=["ltx2mlx"]))
        elif inst["ltx"]:
            items.append(_item("motor", "Motor LTX", "Los personajes necesitan el motor LTX (Wan no tiene hoja de "
                               "referencia ni anclas).", "todo", sources=["ltx2mlx"], patch={"engine": "ltx"}))
        else:
            items.append(_item("motor", "Motor LTX", "Instala LTX en el Gestor de modelos: es el motor de los "
                               "personajes.", "unavailable", sources=["ltx2mlx"], action="modelos"))
    items.append(_item("modelo", "LTX-2.5 q8",
                       "Trae el transformer completo (dev) además del destilado: permite la hoja de referencia "
                       "y los modos de dos etapas. LTX-2.3 int4 solo tiene el modo destilado.",
                       "ok" if model25 else ("unavailable" if not inst["ltx25"] else "todo"),
                       sources=["ltx2mlx"], action=None if inst["ltx25"] else "modelos"))

    # 2) Identidad: hoja de referencia
    if voz == "guardada":
        items.append(_item("voz", "Voz de LTX o sin diálogo (si prima la identidad)",
                           "Con «Voces guardadas» el vídeo se genera guiado por el audio (a2v) y esa vía no admite "
                           "la hoja de referencia: la identidad depende solo de los fotogramas.", "warn",
                           sources=["ltx2mlx"], group="personaje"))
    if sheet_possible:
        items.append(_item("hoja", "Hoja de referencia (IC-LoRA Ingredients)",
                           "El modelo consulta las fotos de cada personaje en todos los fotogramas, no solo en el "
                           "primero: es lo que mejor mantiene cara, peinado y ropa.",
                           "ok" if uses_sheet else ("warn" if voz == "guardada" else "todo"),
                           sources=["ingredients", "ltx2mlx"],
                           patch={} if uses_sheet or voz == "guardada" else {"identidad": "ingredients"}))
    else:
        items.append(_item("hoja", "Hoja de referencia (IC-LoRA Ingredients)",
                           "Instala LTX-2.5 q8 y la IC-LoRA «Ingredients» (1,3 GB) en el Gestor de modelos: sin ella "
                           "la identidad depende solo de la imagen inicial y el modelo deriva a los pocos segundos.",
                           "unavailable", sources=["ingredients", "ltx2mlx"], action="modelos"))

    # 3) Tamaño, duración y modo
    w, h, frames, fps = int(st["width"]), int(st["height"]), int(st["frames"]), int(st.get("fps") or 24)
    if uses_sheet:
        items.append(_item("topologia", "Una pasada a resolución completa con la hoja",
                           "Es la topología del flujo oficial de Lightricks para Ingredients. En la de dos etapas por "
                           "defecto, el refinado (donde se forman ojos, boca y pelo) no ve la hoja. Tarda en torno al "
                           "doble que la estándar; si se queda sin memoria, usa «Dos etapas con la hoja también en el "
                           "refinado» o la estándar.",
                           "ok" if topo == "single" else "todo", sources=["comfy", "ltx2mlx"],
                           patch={} if topo == "single" else {"topologia": "single"}))
        trained = (w, h) in ((768, 448), (448, 768))
        items.append(_item("tamano", "768×448 (el tamaño con el que se entrenó Ingredients)",
                           "Fuera del tamaño de entrenamiento el modelo rinde peor. Es algo más que «Final» "
                           "(704×448): ASCV2 no lo ha medido en 24 GB, por eso aparece el aviso de carga.",
                           "ok" if trained else "todo", sources=["ingredients"],
                           patch={} if trained else {"resolution": "personaje"}))
        chained = frames > 121
        items.append(_item("duracion", "5 s recomendado; hasta 20 s por tramos de 5 s, cada uno con la hoja",
                           "Ingredients se entrenó con clips de 121 fotogramas (5 s) y su ficha avisa de que los clips "
                           "mucho más largos quedan fuera de lo entrenado. Por eso, de 5 a 20 s ASCV2 genera tramos de "
                           "5 s encadenados: cada uno con la hoja completa, empezando en el último fotograma del "
                           "anterior y con un fotograma de contexto para que el movimiento siga. Con «Vigilar la cara», el "
                           "relevo se hace en el fotograma con la cara más parecida de los últimos 9. Tarda unas n "
                           "veces lo de un tramo y en las uniones puede notarse un leve cambio de luz o color.",
                           "ok" if frames == 121 else "warn" if chained else "todo", sources=["ingredients", "ltx2mlx"],
                           patch={} if frames >= 121 else {"sec": 121 / fps}))
        samp = block.get("muestreador") or "cfgpp"
        items.append(_item("muestreador", "Muestreador del flujo oficial (euler_ancestral_cfg_pp + texto negativo)",
                           "Es el del flujo oficial de Lightricks para Ingredients: aplica el texto negativo («reference "
                           "sheet, collage, split screen…») en cada paso, lo que ayuda a que la hoja no aparezca dentro "
                           "del vídeo. Hace dos pasadas por paso (≈2× tiempo) y solo existe en una pasada.",
                           "ok" if samp == "cfgpp" and topo == "single" else "todo", sources=["comfy", "ltx2mlx"],
                           patch={} if samp == "cfgpp" and topo == "single" else {"muestreador": "cfgpp",
                                                                                   "topologia": "single"}))
        retry = block.get("reintentar", True)
        items.append(_item("reintentar", "Repetir si la hoja aparece en el vídeo",
                           "Al terminar, ASCV2 compara cada fotograma con la hoja; si la hoja se ve durante 3 o más "
                           "fotogramas seguidos, repite una vez con otra semilla y se queda el intento con menos hoja.",
                           "ok" if retry else "todo", sources=["ncc", "ingredients"],
                           patch={} if retry else {"reintentar": True}, group="personaje"))
        if not flf:
            ref_start = (block.get("inicio") or "imagen") == "referencia"
            items.append(_item("inicio", "Empezar desde la hoja: tu imagen como escenario",
                               "Ingredients se entrenó sin fijar el primer fotograma (first_frame_conditioning_p 0.0) "
                               "y el flujo oficial de Lightricks tampoco lo fija: la hoja es la única referencia. Si se "
                               "fija tu foto en el fotograma 0, el modelo mezcla la cara de la foto con la de la hoja y "
                               "la persona cambia. Con esta opción tu imagen entra en la hoja como panel del escenario: "
                               "el vídeo ocurre en ese lugar, pero el primer fotograma no es idéntico a tu foto.",
                               "ok" if ref_start else "todo", sources=["ingredients_train", "comfy_strength"],
                               patch={} if ref_start else {"inicio": "referencia"}, group="personaje"))
        try:
            fz = float(block.get("fuerza") if block.get("fuerza") is not None else 1.3)
        except (TypeError, ValueError):
            fz = 1.3
        items.append(_item("fuerza", "Fuerza de la IC-LoRA 1,3 (la del flujo oficial)",
                           "El flujo oficial de ComfyUI de Lightricks carga Ingredients a 1,3; la ficha sugiere empezar "
                           "en 1,0 y ajustar. Más fuerza pega más la cara, el pelo y la ropa a la hoja; si aparece la "
                           "hoja dentro del vídeo o la imagen se satura, baja a 1,1–1,2.",
                           "ok" if abs(fz - 1.3) < 0.051 else "todo", sources=["comfy_strength", "ingredients"],
                           patch={} if abs(fz - 1.3) < 0.051 else {"fuerza": 1.3}, group="personaje"))
        if inst["faceid"]:
            vg = bool(block.get("vigilar"))
            items.append(_item("vigilar", "Vigilar la cara en cada tramo",
                               "Mide con SFace el parecido de la cara con las fotos del avatar (misma persona si el "
                               "coseno ≥ 0,363, umbral de OpenCV). Si un tramo se aleja, se repite con otra semilla y "
                               "se queda el más parecido; entre tramos, el relevo se hace en el fotograma con la cara "
                               "más parecida de los últimos 9, para que la deriva no pase al tramo siguiente.",
                               "ok" if vg else "todo", sources=["sface", "yunet", "streamingt2v"],
                               patch={} if vg else {"vigilar": True}, group="personaje"))
        else:
            items.append(_item("vigilar", "Vigilar la cara en cada tramo", "Descarga «Identidad facial (YuNet + SFace)» "
                               "(39 MB) para medir la cara, repetir los tramos que se alejan del personaje y preparar "
                               "la cara en grande para la hoja.", "unavailable", sources=["sface", "yunet"],
                               action="faceid", group="personaje"))
    else:
        items.append(_item("tamano", "Resolución Alta (Final, 704×448)",
                           "Más píxeles por cara: el VAE de LTX convierte cada 32×32 píxeles en una celda y el modo "
                           "destilado empieza a media resolución.",
                           "ok" if min(w, h) >= 448 else "todo", sources=["ltxvideo", "ltx2mlx"],
                           patch={} if min(w, h) >= 448 else {"resolution": "final"}))
        if is_ltx and (inst["ltx25"] or engine == "demo"):
            two = (st.get("mode") or "distilled") in ("two-stage", "two-stages-hq")
            items.append(_item("modo", "Modo LTX «Dos etapas»",
                               "Modelo completo con guía (CFG, 30 pasos): es el modo que respeta con más fidelidad "
                               "las imágenes ancla. Tarda unas 2,5 veces lo que el destilado.",
                               "ok" if two else "todo", sources=["ltx2mlx"],
                               patch={} if two else {"mode": "two-stage"}))
        max_f = 121 if flf else 97
        items.append(_item("duracion", "≤ 5 s" if flf else "≤ 4 s",
                           "Sin hoja de referencia la identidad se va perdiendo con la duración (ltx-2-mlx lo documenta "
                           "a partir de unos 4 s). Para escenas largas, encadena planos cortos con «Usar como "
                           "fotograma 1».",
                           "ok" if frames <= max_f else "todo", sources=["ltx2mlx"],
                           patch={} if frames <= max_f else {"sec": max_f / fps}))

    # 4) Encuadre (cálculo, no opción)
    pipeline = "ic-lora" if uses_sheet else "generate"
    fc = face_cells(h, st.get("mode"), pipeline, topo)
    items.append(_item("encuadre", f"Plano medio o primer plano (cara ≥ {fc['min_face_pct']} % del alto)",
                       f"Con {w}×{h} la composición se decide a {fc['first_pass_height']} px de alto: una cara que "
                       f"ocupe un cuarto del alto cae en ≈{fc['cells']:.1f} celdas latentes de {LATENT_PX} px "
                       f"(orientativo: por debajo de {MIN_FACE_CELLS:g} apenas caben ojos, nariz y boca). En planos "
                       "generales la cara se deforma; acerca la cámara o sube la resolución.",
                       "ok" if fc["ok"] else "warn", sources=["ltxvideo", "ltx2mlx"], group="imagen"))

    # 5) Composición con FLUX.2
    if flf:
        if inst["flux"]:
            on = bool(block.get("integrar"))
            items.append(_item("componer", "Colocar a los personajes en los fotogramas (FLUX.2, ≈1 MP)",
                               "Si tus fotos no los incluyen, el vídeo empezaría o acabaría sin ellos. Se compone a ≈1 "
                               "megapíxel con 3 vistas de cada personaje y luego se reduce, sin perder detalle.",
                               "ok" if on else "todo", sources=["flux2", "dreambooth", "photomaker"],
                               patch={} if on else {"integrar": True}, group="imagen"))
            if on:
                vf = block.get("vestuario", True)
                items.append(_item("vestuario", "Vestuario fijo entre los dos fotogramas",
                                   "El fotograma final se compone usando también el inicial ya compuesto, para que ropa "
                                   "y peinado no cambien.", "ok" if vf else "todo", sources=["flux2"],
                                   patch={} if vf else {"vestuario": True}, group="imagen"))
        else:
            items.append(_item("componer", "Colocar a los personajes con FLUX.2", "Descarga FLUX.2 [klein] 4B "
                               "(Gestor de modelos, 16 GB) para componerlos en los fotogramas.", "unavailable",
                               sources=["flux2"], action="flux", group="imagen"))
    elif uses_sheet and (block.get("inicio") or "imagen") == "referencia":
        items.append(_item("componer", "No hace falta añadir el personaje a la imagen",
                           "Con «Empezar desde la hoja» el personaje sale de la hoja y tu imagen es el escenario. "
                           "Mejor una imagen del lugar sin personas.", "ok", sources=["ingredients_train"],
                           group="imagen"))
    else:
        if inst["flux"]:
            items.append(_item("componer", "Añadir el personaje a la imagen y revisar la vista previa",
                               "FLUX.2 lo coloca a ≈1 megapíxel con 3 vistas de referencia; si no te convence la cara, "
                               "pide otra versión antes de gastar minutos en el vídeo.",
                               "ok" if composed else "todo", sources=["flux2", "dreambooth", "photomaker"],
                               action=None if composed else "componer", group="imagen"))
        else:
            items.append(_item("componer", "Añadir el personaje a la imagen", "Descarga FLUX.2 [klein] 4B (Gestor de "
                               "modelos, 16 GB) para colocarlo en tu imagen.", "unavailable", sources=["flux2"],
                               action="flux", group="imagen"))

    # 6) Referencias y descripción de cada personaje
    for cid in cast_ids:
        try:
            meta = chars.get(cid)
        except chars.CharacterError:
            continue
        adv = chars.advise(meta)
        views = {r["view"] for r in meta.get("refs") or []}
        if uses_sheet:  # 2.3.2: kit de identidad para la hoja (cara + giro)
            kit = chars.kit_status(meta)
            missing = [chars.VIEWS[v] for v in kit["missing"]]
            items.append(_item(f"refs:{cid}", f"{meta['name']}: kit de identidad (cara + giro completo)",
                               "La ficha de Ingredients pide para cada personaje un primer plano de la cara y su giro "
                               "(frente, tres cuartos, perfil, espalda) y, si la cara deriva, «a clean, front-facing "
                               "close-up and full turnaround». «Completar kit» crea con FLUX.2 las vistas que faltan."
                               + (f" Faltan: {', '.join(missing)}." if missing else ""),
                               "ok" if kit["complete"] else "todo",
                               sources=["ingredients_train", "dreambooth", "photomaker"],
                               action=None if kit["complete"] else f"kit:{cid}", group="personaje"))
            from ascv2 import faceid

            fs = faceid.summary(meta.get("face"), meta)
            items.append(_item(f"caras:{cid}", f"{meta['name']}: fotos verificadas y cara en grande en la hoja",
                               fs["text"] + " (La ficha: «Bigger panels carry over better».)",
                               "ok" if fs["level"] == "ok" else ("unavailable" if not inst["faceid"] else "todo"),
                               sources=["sface", "yunet", "ingredients"],
                               action=("faceid" if not inst["faceid"] else None if fs["level"] == "ok" else
                                       f"caras:{cid}"), group="personaje"))
        else:
            full = {"frontal", "cuerpo"} <= views and len(meta.get("refs") or []) >= 3
            missing = [chars.VIEWS[v] for v in ("frontal", "cuerpo", "tres_cuartos") if v not in views]
            items.append(_item(f"refs:{cid}", f"{meta['name']}: frontal, cuerpo entero y tres cuartos",
                               "Varias vistas del mismo personaje dan más información de identidad que una sola; la "
                               "hoja y la composición usan las tres." + (f" Faltan: {', '.join(missing)}." if missing
                                                                        else "") + f" ({adv['summary']})",
                               "ok" if full else "todo", sources=["dreambooth", "photomaker", "ingredients"],
                               action=None if full else f"editar:{cid}", group="personaje"))
        look = (meta.get("aspecto_en") or "").strip()
        items.append(_item(f"aspecto:{cid}", f"{meta['name']}: aspecto en inglés con la ropa",
                           "El texto del modelo nombra al personaje por su aspecto. Con la ropa y sus colores escritos "
                           "(p. ej. «a woman in her 30s with long curly red hair, wearing a navy blazer and white "
                           "shirt») el modelo no la cambia entre planos.",
                           "ok" if len(look) >= 25 else "todo", sources=["ingredients"],
                           action=None if len(look) >= 25 else f"editar:{cid}", group="personaje"))

    # 7) Comprobación al terminar
    if inst["dino"]:
        on = bool(block.get("comprobar"))
        items.append(_item("comprobar", "Comprobar la coherencia al terminar",
                           "Mide con DINOv2 el parecido con las referencias a lo largo del vídeo y marca los instantes "
                           "en que deriva.", "ok" if on else "todo", sources=["dinov2"],
                           patch={} if on else {"comprobar": True}, group="personaje"))
    else:
        items.append(_item("comprobar", "Comprobar la coherencia al terminar", "Descarga DINOv2-small (0,1 GB) para "
                           "medir el parecido a lo largo del vídeo.", "unavailable", sources=["dinov2"],
                           action="dino", group="personaje"))

    patch: dict = {}
    for it in items:
        if it["state"] == "todo":
            patch.update(it["patch"])
    best = {"engine": "ltx", "identidad": "ingredients" if sheet_possible else None,
            "topologia": "single" if sheet_possible else None,
            "muestreador": "cfgpp" if sheet_possible else None, "reintentar": True if sheet_possible else None,
            "inicio": "referencia" if sheet_possible and not flf else None,
            "fuerza": 1.3 if sheet_possible else None,
            "vigilar": True if sheet_possible and inst["faceid"] else None,
            "resolution": "personaje" if sheet_possible else "final",
            "sec": round((121 if sheet_possible or flf else 97) / fps, 3),
            "mode": None if sheet_possible else ("two-stage" if inst["ltx25"] else None),
            "integrar": True if flf and inst["flux"] else None, "vestuario": True if flf else None,
            "comprobar": True if inst["dino"] else None}
    pending = sum(1 for it in items if it["state"] == "todo")
    return {"items": items, "patch": patch, "best": {k: v for k, v in best.items() if v is not None},
            "pending": pending, "uses_sheet": uses_sheet, "face": fc, "sources": SOURCES,
            "summary": ("Todo listo para la máxima fidelidad." if not pending else
                        f"{pending} {'opción' if pending == 1 else 'opciones'} por aplicar para un personaje más fiel.")}


def _has_engine(name: str) -> bool:
    try:
        manifest.engine(name)
        return True
    except Exception:  # noqa: BLE001
        return False
