"""Límites y ajustes de cada motor explicados para la interfaz (ASCV2 2.0).

Reúne en un solo sitio lo que antes eran casillas numéricas con «auto»:

* **Duración**: de 3 s (5 s en «Fotograma a fotograma») hasta el máximo del modelo,
  ajustada a la regla de fotogramas del motor (4n+1 en Wan, 8k+1 en LTX).
  Máximos verificados en las fuentes (``max_frames`` y ``limits_source`` en models.json):
  Wan2.2 TI2V-5B y FastWan 121 fotogramas a 24 fps (≈5 s), Wan2.2 I2V-A14B 81 a 16 fps
  (≈5 s) y LTX 481 a 24 fps (20 s, límite de ``--auto-duration`` en ltx-2-mlx).
* **Proporción**: 16:9, 9:16, 1:1, 4:5, 2:3, 21:9 o «como la foto». Se genera
  directamente en esa proporción conservando el área (píxeles) del modo elegido, que es la
  que el modelo admite en este Mac.
* **Riesgo de memoria**: la carga del transformer crece con el número de «tokens» latentes
  (ancho/compresión × alto/compresión × fotogramas latentes). Se compara con la mayor de
  las configuraciones predefinidas del motor (las probadas en el plan); es una estimación
  orientativa, no una medida. Compresión: VAE de Wan2.2 5B 16×16×4 + parche 2×2 → 32×32×4;
  Wan A14B 8×8×4 + parche 2×2 → 16×16×4; LTX-2 32×32×8 (Wan Team 2025, arXiv:2503.20314 e informe de Wan2.2; HaCohen et al. 2024, arXiv:2501.00103).
"""

from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Any

from ascv2 import manifest
from ascv2.preprocess import snap_frames, target_size

MIN_SECONDS = 3.0
FLF_MIN_SECONDS = 5.0

# Compresión espacio-temporal hasta los tokens del transformer (ver docstring)
_TOKEN_DIV = {"wan5b": (32, 4), "fastwan": (32, 4), "wan14b": (16, 4), "ltx": (32, 8), "demo": (32, 4)}


@lru_cache(maxsize=1)
def formats() -> dict[str, Any]:
    from ascv2.paths import get_paths

    p = get_paths().app / "formats.json"
    if not p.exists():  # durante las pruebas, junto al paquete
        p = Path(__file__).resolve().parents[1] / "formats.json"
    return json.loads(p.read_text(encoding="utf-8"))


def aspects() -> dict[str, dict]:
    return formats()["aspects"]


def _step(rule: str) -> int:
    return {"4n+1": 4, "8k+1": 8}.get(rule, 1)


def frames_for_seconds(seconds: float, fps: int, rule: str) -> int:
    """Menor número de fotogramas válido cuya duración (fotogramas / fps) cubre ``seconds``."""
    step = _step(rule)
    need = max(int(math.ceil(seconds * fps - 1e-6)), 1)
    k = max(int(math.ceil((need - 1) / step)), 1)
    return k * step + 1


def frame_limits(engine_name: str, workflow: str = "i2v") -> dict:
    spec = manifest.engine(engine_name)
    fps = int(spec.get("fps", 24))
    rule = spec["frame_rule"]
    max_f = int(spec.get("max_frames") or 121)
    min_s = FLF_MIN_SECONDS if workflow == "flf" else MIN_SECONDS
    min_f = int(spec.get("flf_min_frames")) if workflow == "flf" and spec.get("flf_min_frames") else \
        frames_for_seconds(min_s, fps, rule)
    min_f = min(min_f, max_f)
    return {"fps": fps, "rule": rule, "step": _step(rule), "min_frames": min_f, "max_frames": max_f,
            "min_seconds": round(min_f / fps, 2), "max_seconds": round(max_f / fps, 2)}


def clamp_frames(engine_name: str, frames: int, workflow: str = "i2v") -> int:
    lim = frame_limits(engine_name, workflow)
    # min_frames y max_frames ya cumplen la regla del motor (4n+1 / 8k+1)
    return max(lim["min_frames"], min(snap_frames(int(frames), lim["rule"]), lim["max_frames"]))


def aspect_size(aspect: str | None, img_w: int, img_h: int, base_w: int, base_h: int, multiple: int) -> tuple[int, int]:
    """Resolución para una proporción dada conservando (sin superar) el área base."""
    spec = aspects().get(aspect or "auto")
    if not spec or not spec.get("ratio"):
        return target_size(img_w, img_h, base_w, base_h, multiple)
    rw, rh = spec["ratio"]
    r = rw / rh
    area = base_w * base_h
    w = math.sqrt(area * r)
    h = math.sqrt(area / r)
    w = max(int(w // multiple) * multiple, 2 * multiple)
    h = max(int(h // multiple) * multiple, 2 * multiple)
    return w, h


def trained_size(aspect: str | None, img_w: int, img_h: int, pw: int, ph: int, multiple: int) -> tuple[int, int]:
    """2.3 · Tamaño de un preajuste «de entrenamiento» (p. ej. 768×448 de Ingredients).

    Si la proporción pedida está a menos de un 10 % de la del preajuste (o de su versión vertical),
    se usa exactamente ese tamaño: el modelo da lo mejor en el tamaño con el que se entrenó. Si no,
    el área del preajuste con la proporción pedida (como el resto de resoluciones).
    """
    w, h = aspect_size(aspect, img_w, img_h, pw, ph, multiple)
    spec = aspects().get(aspect or "auto") or {}
    r = spec["ratio"][0] / spec["ratio"][1] if spec.get("ratio") else img_w / img_h  # la pedida, no la redondeada
    for tw, th in ((pw, ph), (ph, pw)):
        if abs(r / (tw / th) - 1) <= 0.10:
            return tw, th
    return w, h


def memory_risk(engine_name: str, width: int, height: int, frames: int) -> dict:
    """Carga relativa frente a la mayor configuración predefinida del motor."""
    spec = manifest.engine(engine_name)
    sdiv, tdiv = _TOKEN_DIV.get(engine_name, (32, 4))

    def tokens(w: int, h: int, f: int) -> int:
        return math.ceil(w / sdiv) * math.ceil(h / sdiv) * ((int(f) - 1) // tdiv + 1)

    # 2.3: los preajustes marcados «untested» (p. ej. «personaje» de LTX) no cuentan como «probado»
    ref = max(tokens(p["width"], p["height"], p["frames"]) for p in spec["presets"].values() if not p.get("untested"))
    t = tokens(width, height, frames)
    ratio = t / ref if ref else 1.0
    if ratio <= 1.05:
        level, msg = "ok", "Dentro de lo probado en este Mac."
    elif ratio <= 1.6:
        level, msg = "warn", ("Más largo o más grande que lo probado: tardará más y puede llenar la memoria. "
                              "Cierra otras apps.")
    else:
        level, msg = "high", ("Muy por encima de lo probado en 24 GB: es probable que se quede sin memoria. "
                              "Baja la resolución (modo Borrador) o acorta la duración.")
    return {"level": level, "ratio": round(ratio, 2), "tokens": t, "reference_tokens": ref, "message": msg}


def control_specs(engine_name: str) -> dict:
    """Rangos y valores recomendados que la interfaz muestra como deslizadores."""
    spec = manifest.engine(engine_name)
    ctr = spec.get("controls") or {}
    return {
        "steps": ctr.get("steps"),
        "guide_scale": ctr.get("guide_scale"),
        "presets": {k: {"steps": v.get("steps"), "guide_scale": v.get("guide_scale"), "width": v["width"],
                        "height": v["height"], "frames": v["frames"], "mode": v.get("mode")}
                    for k, v in spec["presets"].items()},
        "frames": frame_limits(engine_name),
        "frames_flf": frame_limits(engine_name, "flf") if "flf" in spec.get("capabilities", []) else None,
        "prompt_style": spec.get("prompt_style", "wan"),
        "limits_source": spec.get("limits_source"),
    }


class ParamError(ValueError):
    pass


def validate_steps(engine_name: str, steps: int | None, mode: str | None = None) -> int | None:
    if steps is None:
        return None
    ctr = (manifest.engine(engine_name).get("controls") or {}).get("steps")
    if not ctr:
        return None  # el motor fija los pasos (FastWan, LTX destilado)
    if ctr.get("modes") and mode not in ctr["modes"]:
        return None
    try:
        s = int(steps)
    except (TypeError, ValueError, OverflowError) as e:
        raise ParamError(f"Pasos no válidos: {steps}") from e
    if not ctr["min"] <= s <= ctr["max"]:
        raise ParamError(f"Pasos fuera de rango: {s} (este motor admite de {ctr['min']} a {ctr['max']}).")
    return s


def validate_guide(engine_name: str, guide: Any) -> float | str | None:
    if guide in (None, ""):
        return None
    ctr = (manifest.engine(engine_name).get("controls") or {}).get("guide_scale")
    if not ctr:
        return None
    try:
        parts = [float(x) for x in str(guide).split(",")]
    except ValueError as e:
        raise ParamError(f"Guía no válida: {guide}") from e
    for g in parts:
        if not math.isfinite(g):
            raise ParamError(f"Guía no válida: {guide}")
        if not ctr["min"] <= g <= ctr["max"]:
            raise ParamError(f"Guía fuera de rango: {g} (de {ctr['min']} a {ctr['max']}).")
    if ctr.get("dual"):
        a, b = (parts + parts)[:2]
        return f"{a:g},{b:g}"
    return parts[0]
