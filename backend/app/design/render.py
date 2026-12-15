"""
Rasterising a design with resvg (resvg-py, MIT; resvg Apache-2.0 OR MIT).

The SVG holds only shapes, images and text outlines, so no font is involved at this point and the result does not
depend on the computer. Images are read from the design's folder (resources_dir); nothing outside it is loaded.
"""
from __future__ import annotations

import io
import time
from pathlib import Path

from app.design import document

MAX_EXPORT_PIXELS = 200_000_000     # about A0 at 300 dpi with bleed; larger exports are refused with a reason


class RenderError(Exception):
    pass


def svg_for_export(doc: dict, layouts: dict | None = None, **kw) -> str:
    return document.to_svg(doc, href=lambda f: f, layouts=layouts, with_ids=False, **kw)


def rasterize(doc: dict, folder: Path, scale: float = 1.0, layouts: dict | None = None, **kw) -> tuple[bytes, dict]:
    """PNG bytes of the design at `scale` x its canvas size, and timing/size facts."""
    import resvg_py
    W, H = doc["canvas"]["width"], doc["canvas"]["height"]
    w, h = max(1, round(W * scale)), max(1, round(H * scale))
    if w * h > MAX_EXPORT_PIXELS:
        raise RenderError(f"{w} x {h} px is {w * h / 1e6:.0f} megapixels; the limit is {MAX_EXPORT_PIXELS / 1e6:.0f}. "
                          "Choose a lower DPI or a smaller size.")
    svg = svg_for_export(doc, layouts=layouts, **kw)
    t0 = time.perf_counter()
    try:
        png = bytes(resvg_py.svg_to_bytes(svg_string=svg, width=w, height=h, skip_system_fonts=True,
                                          resources_dir=str(folder)))
    except Exception as exc:  # resvg raises ValueError on a broken SVG or a missing image
        raise RenderError(f"The design could not be rendered: {exc}") from exc
    return png, {"width": w, "height": h, "render_ms": int((time.perf_counter() - t0) * 1000)}


def to_image(png: bytes):
    from PIL import Image
    return Image.open(io.BytesIO(png))
