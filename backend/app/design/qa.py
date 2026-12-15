"""
Design quality checks. Each finding has a level (error / warning / info), the layer it concerns, a plain message and
a suggested fix. The checks never change the design and never approve it: they inform the person who reviews it.

Checks: text overflow, characters no font has, fallback fonts, empty text, required text missing, text outside the
canvas, in the bleed or past the safe margin, overlapping text, contrast of text against what is behind it (WCAG
2.x ratio, measured from the rendered pixels), effective resolution of images in print formats, distorted images
(stretch fill), and a reminder that generated artwork must be checked by eye for stray lettering.
"""
from __future__ import annotations

from pathlib import Path

from app.design import document, render

LARGE_TEXT_PX = 32          # headline-sized text: WCAG large-text threshold (3:1) applies


def _lum(rgb) -> float:
    def ch(v):
        v = v / 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = rgb[:3]
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a, b) -> float:
    la, lb = _lum(a), _lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def hex_rgb(h: str) -> tuple[int, int, int]:
    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


def _box(layer: dict, lay=None) -> tuple[float, float, float, float]:
    """Axis-aligned box in canvas pixels (ink box for text when known; rotation ignored except for large angles)."""
    x, y = layer["x"], layer["y"]
    if lay is not None and lay.ink:
        x0, y0, x1, y1 = lay.ink
        return x + x0, y + y0, x + x1, y + y1
    return x, y, x + layer["w"], y + layer["h"]


def _f(level, code, message, fix=None, layer=None):
    return {"level": level, "code": code, "message": message, "fix": fix, "layer": layer}


def check(doc: dict, folder: Path, *, required_roles: list[str] | None = None, print_format: bool = False,
          measure_contrast: bool = True) -> dict:
    out: list[dict] = []
    c = doc["canvas"]
    W, H = c["width"], c["height"]
    bleed, safe = c.get("bleed") or 0, c.get("safe") or 0
    layouts: dict = {}
    texts = [l for l in doc["layers"] if l["type"] == "text" and not l["hidden"]]

    for layer in texts:
        tx = layer["text"]
        name = layer["name"]
        if not tx["content"].strip():
            out.append(_f("warning", "empty_text", f"“{name}” has no text.", "Type the text or delete the layer.", layer["id"]))
            continue
        lay = document.text_layout(layer)
        layouts[layer["id"]] = lay
        if lay.overflow:
            out.append(_f("error", "text_overflow", f"“{name}” does not fit its box. {lay.overflow_reason}",
                          "Make the box larger, the font smaller, or the text shorter.", layer["id"]))
        if lay.missing:
            out.append(_f("error", "missing_glyphs", f"“{name}”: no bundled font can draw {' '.join(lay.missing)}.",
                          "Remove these characters or replace them; they would not appear in the export.", layer["id"]))
        if lay.fallback:
            out.append(_f("info", "fallback_font", f"“{name}”: {tx['family']} has no glyphs for "
                          f"{''.join(lay.fallback)[:40]}; these use a Noto font.",
                          "Choose Noto Sans or Noto Serif for one consistent look.", layer["id"]))
        x0, y0, x1, y1 = _box(layer, lay)
        if x1 < 0 or y1 < 0 or x0 > W or y0 > H:
            out.append(_f("error", "off_canvas", f"“{name}” is outside the canvas.", "Move it onto the canvas.", layer["id"]))
        else:
            if bleed and (x0 < bleed or y0 < bleed or x1 > W - bleed or y1 > H - bleed):
                out.append(_f("error", "in_bleed", f"“{name}” reaches into the bleed, which is trimmed off.",
                              "Move it inside the trim line.", layer["id"]))
            elif x0 < 0 or y0 < 0 or x1 > W or y1 > H:
                out.append(_f("error", "clipped", f"“{name}” is cut off at the edge of the canvas.",
                              "Move it inside the canvas.", layer["id"]))
            elif safe and (x0 < bleed + safe or y0 < bleed + safe or x1 > W - bleed - safe or y1 > H - bleed - safe):
                out.append(_f("warning", "outside_safe", f"“{name}” is closer to the edge than the safe margin.",
                              "Keep important text inside the safe area.", layer["id"]))

    boxes = [(l, _box(l, layouts.get(l["id"]))) for l in texts if l["id"] in layouts]
    for i, (a, ba) in enumerate(boxes):
        for b, bb in boxes[i + 1:]:
            ix = min(ba[2], bb[2]) - max(ba[0], bb[0])
            iy = min(ba[3], bb[3]) - max(ba[1], bb[1])
            if ix > 2 and iy > 2:
                out.append(_f("warning", "text_overlap", f"“{a['name']}” and “{b['name']}” overlap.",
                              "Move one of them so both stay readable.", a["id"]))

    roles_present = {l["text"]["role"] for l in texts if l["text"]["content"].strip()}
    for role in required_roles or []:
        if role not in roles_present:
            out.append(_f("warning", "required_missing", f"The brief asks for a {role}, but no text layer has that role.",
                          f"Add a {role} or mark an existing text layer as {role}."))
    for l in texts:
        if l["text"]["required"] and not l["text"]["content"].strip():
            out.append(_f("error", "required_empty", f"“{l['name']}” is required but empty.", "Fill it in.", l["id"]))

    for l in doc["layers"]:
        if l["type"] != "image" or l["hidden"]:
            continue
        im = l["image"]
        if im["fit"] == "fill":
            ar_img, ar_box = im["iw"] / im["ih"], l["w"] / l["h"]
            if abs(ar_img / ar_box - 1) > 0.02:
                out.append(_f("warning", "distorted", f"“{l['name']}” is stretched ({abs(ar_img / ar_box - 1) * 100:.0f}% "
                              "out of proportion).", "Use Fit or Fill (crop) instead of Stretch.", l["id"]))
        scale_shown = max(l["w"] / im["iw"], l["h"] / im["ih"]) if im["fit"] == "cover" else \
            min(l["w"] / im["iw"], l["h"] / im["ih"]) if im["fit"] == "contain" else max(l["w"] / im["iw"], l["h"] / im["ih"])
        if print_format and c.get("dpi"):
            eff = c["dpi"] / scale_shown if scale_shown else c["dpi"]
            level = "error" if eff < 100 else "warning" if eff < 150 else None
            if level:
                out.append(_f(level, "low_dpi", f"“{l['name']}” prints at about {eff:.0f} dpi.",
                              "Use a higher quality level, a smaller format or a sharper image. 150 dpi or more is "
                              "recommended for posters viewed up close.", l["id"]))
            else:
                out.append(_f("info", "dpi", f"“{l['name']}” prints at about {eff:.0f} dpi.", None, l["id"]))
        elif scale_shown > 1.5:
            out.append(_f("warning", "upscaled_view", f"“{l['name']}” is shown {scale_shown:.1f}x larger than its pixels "
                          "and may look soft.", "Use a higher quality level for the artwork.", l["id"]))
        if im["source"] == "artwork":
            out.append(_f("info", "check_artwork", f"Check “{l['name']}” by eye for stray letters, logos or "
                          "watermarks the model may have painted.", "Regenerate the artwork if you find any.", l["id"]))

    if measure_contrast and texts:
        out.extend(_contrast(doc, folder, layouts))

    counts = {k: sum(1 for f in out if f["level"] == k) for k in ("error", "warning", "info")}
    return {"findings": out, "counts": counts, "passed": counts["error"] == 0}


def _contrast(doc: dict, folder: Path, layouts: dict) -> list[dict]:
    """Render everything except text at a small size and compare each text colour with the pixels behind it."""
    W = doc["canvas"]["width"]
    scale = min(1.0, 600 / W)
    try:
        png, _ = render.rasterize(doc, folder, scale=scale, include_text=False)
    except render.RenderError as exc:
        return [_f("warning", "contrast_unmeasured", f"Contrast could not be measured: {exc}")]
    img = render.to_image(png).convert("RGB")
    out = []
    for layer_id, lay in layouts.items():
        layer = next(l for l in doc["layers"] if l["id"] == layer_id)
        if lay.ink is None:
            continue
        x0, y0, x1, y1 = (v * scale for v in _box(layer, lay))
        x0, y0 = max(0, int(x0)), max(0, int(y0))
        x1, y1 = min(img.width, int(x1) + 1), min(img.height, int(y1) + 1)
        if x1 - x0 < 1 or y1 - y0 < 1:
            continue
        region = img.crop((x0, y0, x1, y1))
        px = list(region.getdata())
        step = max(1, len(px) // 4000)
        fg = hex_rgb(layer["text"]["color"])
        ratios = sorted(contrast(fg, p) for p in px[::step])
        worst = ratios[max(0, int(len(ratios) * 0.1) - 1)]     # 10th percentile: the darkest/lightest patches
        tx = layer["text"]
        large = tx["size"] >= LARGE_TEXT_PX or (tx["size"] >= 24 and tx["weight"] >= 700)
        need = 3.0 if large else 4.5
        helped = bool(tx["outline"]) or bool(tx["shadow"])
        if worst < need:
            level = "warning" if helped else "error"
            out.append(_f(level, "low_contrast", f"“{layer['name']}”: contrast with the background is {worst:.1f}:1 in "
                          f"places; {need:g}:1 is needed for {'large' if large else 'normal'} text.",
                          "Change the text colour, add an outline or shadow, or put a darker/lighter panel or "
                          "gradient behind the text." + (" (An outline or shadow is set, so check by eye.)" if helped else ""),
                          layer_id))
        else:
            out.append(_f("info", "contrast_ok", f"“{layer['name']}”: contrast {worst:.1f}:1 (needs {need:g}:1).",
                          None, layer_id))
    return out
