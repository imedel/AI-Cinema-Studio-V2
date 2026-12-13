"""Genera app/lanzador/ASCV2.icns a partir de app/lanzador/icono.svg (herramienta de desarrollo).

Dibuja el SVG con Chromium (Playwright) a 1024 px y empaqueta el formato ICNS de Apple con
entradas PNG (ic07 128, ic08 256, ic09 512, ic10 1024, ic11 32@2x, ic12 64@2x, ic13 256@2x,
ic14 512@2x). Uso:  python app/scripts/crear_icono.py [icono_1024.png]
"""

from __future__ import annotations

import io
import struct
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parents[1] / "lanzador"
SIZES = {b"ic07": 128, b"ic08": 256, b"ic09": 512, b"ic10": 1024, b"ic11": 32, b"ic12": 64,
         b"ic13": 256, b"ic14": 512}


def render_png(svg: Path) -> Image.Image:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1024, "height": 1024})
        pg.set_content(f"<html><body style='margin:0;background:transparent'>{svg.read_text()}</body></html>")
        data = pg.locator("svg").screenshot(omit_background=True)
        b.close()
    return Image.open(io.BytesIO(data)).convert("RGBA")


def icns(img: Image.Image) -> bytes:
    chunks = []
    for code, size in SIZES.items():
        buf = io.BytesIO()
        img.resize((size, size), Image.LANCZOS).save(buf, "PNG", optimize=True)
        data = buf.getvalue()
        chunks.append(code + struct.pack(">I", len(data) + 8) + data)
    body = b"".join(chunks)
    return b"icns" + struct.pack(">I", len(body) + 8) + body


def main() -> int:
    # Sin Playwright para Python: pasa un PNG de 1024 px ya dibujado (p. ej. con Playwright de Node).
    img = Image.open(sys.argv[1]).convert("RGBA") if len(sys.argv) > 1 else render_png(HERE / "icono.svg")
    (HERE / "ASCV2.icns").write_bytes(icns(img))
    img.resize((256, 256), Image.LANCZOS).save(HERE / "icono_256.png")
    print("Creado", HERE / "ASCV2.icns")
    return 0


if __name__ == "__main__":
    sys.exit(main())
