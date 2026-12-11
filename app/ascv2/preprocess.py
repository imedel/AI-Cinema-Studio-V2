"""Preprocesado de la imagen de entrada (apartado 5 del plan).

* Orientación automática: si la imagen es vertical se usa la resolución traspuesta
  (p. ej. 1280×704 → 704×1280); si es casi cuadrada, un cuadrado de área equivalente.
* Resoluciones válidas: múltiplos de 32 en Wan 5B, 16 en Wan A14B y 64 en LTX
  (las etapas a media resolución de LTX exigen múltiplos de 32 en la mitad).
* Número de fotogramas válido: 4n+1 en Wan y 8k+1 en LTX.
* Ajuste: ``crop`` (recorte centrado), ``pad`` (relleno con la propia imagen
  desenfocada, sin bandas negras) o ``auto`` (recorta si la diferencia de
  proporción es pequeña, rellena si es grande, para no cortar sujetos).
"""

from __future__ import annotations

import hashlib
import math
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps

try:  # fotos HEIC/HEIF (iPhone)
    from pillow_heif import register_heif_opener

    register_heif_opener()
except ImportError:  # pragma: no cover
    pass

AUTO_CROP_TOLERANCE = 0.20  # diferencia relativa de proporción hasta la que se recorta


def snap(value: float, multiple: int, minimum: int | None = None) -> int:
    v = int(round(value / multiple)) * multiple
    return max(v, minimum or multiple)


def snap_frames(n: int, rule: str) -> int:
    step = {"4n+1": 4, "8k+1": 8}.get(rule, 1)
    if step == 1:
        return max(int(n), 1)
    k = max(int(round((int(n) - 1) / step)), 1)
    return k * step + 1


def target_size(img_w: int, img_h: int, base_w: int, base_h: int, multiple: int) -> tuple[int, int]:
    """Resolución destino respetando la orientación de la imagen y el área base."""
    if base_h > base_w:
        base_w, base_h = base_h, base_w
    ar = img_w / img_h
    if 0.95 <= ar <= 1.05:
        # Hacia abajo: el área no debe superar la del preset (máx. del modelo, p. ej. 1280×704 en Wan 5B)
        side = math.sqrt(base_w * base_h)
        s = max(int(side // multiple) * multiple, multiple)
        return s, s
    if ar < 1:
        return snap(base_h, multiple), snap(base_w, multiple)
    return snap(base_w, multiple), snap(base_h, multiple)


def _load_rgb(path: Path) -> Image.Image:
    img = Image.open(path)
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (0, 0, 0))
        bg.paste(rgba, mask=rgba.split()[-1])
        return bg
    return img.convert("RGB")


def fit_image(src: Path, dst: Path, width: int, height: int, mode: str = "auto") -> dict:
    img = _load_rgb(Path(src))
    ow, oh = img.size
    src_ar, dst_ar = ow / oh, width / height
    diff = abs(src_ar - dst_ar) / dst_ar
    used = mode
    if mode == "auto":
        used = "crop" if diff <= AUTO_CROP_TOLERANCE else "pad"
    if used == "crop":
        out = ImageOps.fit(img, (width, height), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    elif used == "pad":
        bg = ImageOps.fit(img, (width, height), method=Image.Resampling.BILINEAR)
        bg = bg.filter(ImageFilter.GaussianBlur(radius=max(width, height) / 30))
        fg = ImageOps.contain(img, (width, height), method=Image.Resampling.LANCZOS)
        out = bg.copy()
        out.paste(fg, ((width - fg.width) // 2, (height - fg.height) // 2))
    else:
        raise ValueError(f"Modo de ajuste desconocido: {mode}")
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    out.save(dst, format="PNG")
    return {
        "original_size": [ow, oh],
        "final_size": [width, height],
        "mode": used,
        "aspect_difference": round(diff, 4),
        "original_sha256": sha256_of(Path(src)),
        "prepared_sha256": sha256_of(dst),
    }


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def image_size(path: Path) -> tuple[int, int]:
    return _load_rgb(Path(path)).size
