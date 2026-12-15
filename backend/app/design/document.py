"""
The design document: one JSON description of a poster or banner, and the SVG built from it.

The same SVG is shown in the editor and rasterised for every export, so what is edited is what is exported. Text
layers are drawn as vector outlines from app.design.textlayout (never as SVG <text>), images are referenced by
their path inside the design's folder, and shapes are plain SVG.

Coordinates are pixels of the design at 1x (the canvas size of the chosen preset). An export at another size
scales the whole SVG, so text and shapes stay sharp.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import uuid
from html import escape
from typing import Callable

from app.design import fonts, textlayout

SCHEMA_VERSION = 1
LAYER_TYPES = ("image", "text", "shape")
TEXT_ROLES = ("headline", "subheading", "body", "cta", "disclaimer", "contact", "other")
SHAPE_KINDS = ("rect", "ellipse", "line", "gradient")
MAX_LAYERS = 80
MAX_CANVAS = 20000           # px per side at 1x
COLOR = re.compile(r"^#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$")


class DocumentError(ValueError):
    pass


def _num(v, lo: float, hi: float, name: str) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise DocumentError(f"{name} must be a number.") from None
    if not lo <= f <= hi:
        raise DocumentError(f"{name} must be between {lo:g} and {hi:g}.")
    return f


def _color(v, name: str, default: str | None = None) -> str | None:
    if v in (None, "") and default is not None:
        return default
    if v in (None, ""):
        return None
    if not isinstance(v, str) or not COLOR.match(v):
        raise DocumentError(f"{name} must be a colour like #1a2b3c.")
    return v.lower()


def new_id() -> str:
    return uuid.uuid4().hex[:10]


def blank(width: int, height: int, *, dpi: int | None = None, bleed: float = 0, safe: float = 0,
          background: str = "#ffffff") -> dict:
    return normalize({"version": SCHEMA_VERSION,
                      "canvas": {"width": width, "height": height, "dpi": dpi, "bleed": bleed, "safe": safe,
                                 "background": background},
                      "layers": []})


def normalize(doc: dict) -> dict:
    """Validate a document from the editor and fill defaults. Raises DocumentError with a readable message."""
    if not isinstance(doc, dict):
        raise DocumentError("The design is not a valid document.")
    c = doc.get("canvas") or {}
    canvas = {
        "width": int(_num(c.get("width"), 16, MAX_CANVAS, "Canvas width")),
        "height": int(_num(c.get("height"), 16, MAX_CANVAS, "Canvas height")),
        "dpi": int(_num(c["dpi"], 36, 1200, "DPI")) if c.get("dpi") else None,
        "bleed": _num(c.get("bleed") or 0, 0, 2000, "Bleed"),
        "safe": _num(c.get("safe") or 0, 0, 4000, "Safe margin"),
        "background": _color(c.get("background"), "Background", "#ffffff"),
    }
    layers_in = doc.get("layers") or []
    if not isinstance(layers_in, list) or len(layers_in) > MAX_LAYERS:
        raise DocumentError(f"A design can have at most {MAX_LAYERS} layers.")
    layers, seen = [], set()
    for raw in layers_in:
        layer = _layer(raw, canvas)
        if layer["id"] in seen:
            layer["id"] = new_id()
        seen.add(layer["id"])
        layers.append(layer)
    return {"version": SCHEMA_VERSION, "canvas": canvas, "layers": layers}


def _layer(raw: dict, canvas: dict) -> dict:
    if not isinstance(raw, dict) or raw.get("type") not in LAYER_TYPES:
        raise DocumentError("Each layer must be an image, text or shape layer.")
    big = MAX_CANVAS * 2
    t = raw["type"]
    out = {
        "id": str(raw.get("id") or new_id())[:40],
        "type": t,
        "name": str(raw.get("name") or t.title())[:80],
        "x": _num(raw.get("x", 0), -big, big, "x"),
        "y": _num(raw.get("y", 0), -big, big, "y"),
        "w": _num(raw.get("w", canvas["width"]), 1, big, "Width"),
        "h": _num(raw.get("h", canvas["height"]), 1, big, "Height"),
        "rotation": _num(raw.get("rotation", 0), -360, 360, "Rotation"),
        "opacity": _num(raw.get("opacity", 1), 0, 1, "Opacity"),
        "hidden": bool(raw.get("hidden", False)),
        "locked": bool(raw.get("locked", False)),
    }
    if t == "image":
        im = raw.get("image") or {}
        file = str(im.get("file") or "")
        if not file or ".." in file.replace("\\", "/").split("/") or file.startswith(("/", "\\")) or ":" in file:
            raise DocumentError("An image layer needs a file inside the design's folder.")
        out["image"] = {
            "file": file.replace("\\", "/"),
            "source": im.get("source") if im.get("source") in ("artwork", "upload", "logo") else "upload",
            "fit": im.get("fit") if im.get("fit") in ("cover", "contain", "fill") else "cover",
            "iw": int(_num(im.get("iw", 1), 1, 100000, "Image width")),
            "ih": int(_num(im.get("ih", 1), 1, 100000, "Image height")),
            "artwork_id": int(im["artwork_id"]) if im.get("artwork_id") else None,
        }
    elif t == "text":
        tx = raw.get("text") or {}
        family = tx.get("family") if tx.get("family") in fonts.FAMILIES else "Noto Sans"
        shadow = tx.get("shadow") or None
        outline = tx.get("outline") or None
        out["text"] = {
            "content": str(tx.get("content") or "")[:textlayout.MAX_CHARS],
            "role": tx.get("role") if tx.get("role") in TEXT_ROLES else "other",
            "family": family,
            "weight": int(_num(tx.get("weight", 400), 100, 900, "Font weight")),
            "size": _num(tx.get("size", 48), 4, 5000, "Font size"),
            "color": _color(tx.get("color"), "Text colour", "#111111"),
            "align": tx.get("align") if tx.get("align") in ("left", "center", "right") else "left",
            "valign": tx.get("valign") if tx.get("valign") in ("top", "middle", "bottom") else "top",
            "line_height": _num(tx.get("line_height", 1.2), 0.6, 4, "Line height"),
            "letter_spacing": _num(tx.get("letter_spacing", 0), -50, 500, "Letter spacing"),
            "shadow": {"color": _color(shadow.get("color"), "Shadow colour", "#000000"),
                       "blur": _num(shadow.get("blur", 6), 0, 200, "Shadow blur"),
                       "dx": _num(shadow.get("dx", 0), -500, 500, "Shadow x"),
                       "dy": _num(shadow.get("dy", 4), -500, 500, "Shadow y"),
                       "opacity": _num(shadow.get("opacity", 0.6), 0, 1, "Shadow opacity")} if shadow else None,
            "outline": {"color": _color(outline.get("color"), "Outline colour", "#000000"),
                        "width": _num(outline.get("width", 2), 0.1, 200, "Outline width")} if outline else None,
            "required": bool(tx.get("required", False)),
        }
    else:
        sh = raw.get("shape") or {}
        kind = sh.get("kind") if sh.get("kind") in SHAPE_KINDS else "rect"
        out["shape"] = {
            "kind": kind,
            "fill": _color(sh.get("fill"), "Fill", None) if kind != "line" else None,
            "stroke": _color(sh.get("stroke"), "Stroke", None),
            "stroke_width": _num(sh.get("stroke_width", 0), 0, 500, "Stroke width"),
            "radius": _num(sh.get("radius", 0), 0, 5000, "Corner radius"),
            # gradient: a colour fading to transparent, e.g. a scrim behind text
            "color": _color(sh.get("color"), "Gradient colour", "#000000"),
            "from_opacity": _num(sh.get("from_opacity", 0.75), 0, 1, "Gradient start"),
            "to_opacity": _num(sh.get("to_opacity", 0), 0, 1, "Gradient end"),
            "direction": sh.get("direction") if sh.get("direction") in ("down", "up", "left", "right") else "down",
        }
    return out


def digest(doc: dict) -> str:
    return hashlib.sha256(json.dumps(doc, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def text_layout(layer: dict) -> textlayout.Layout:
    tx = layer["text"]
    return textlayout.layout(tx["content"], family=tx["family"], weight=tx["weight"], size=tx["size"],
                             line_height=tx["line_height"], letter_spacing=tx["letter_spacing"], align=tx["align"],
                             valign=tx["valign"], box_width=layer["w"], box_height=layer["h"])


def _f(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def to_svg(doc: dict, href: Callable[[str], str], *, layouts: dict | None = None, include_text: bool = True,
           only: set[str] | None = None, guides: bool = False, with_ids: bool = True) -> str:
    """The design as SVG. `href(file)` turns an image file into a link (an API URL for the editor, a relative path
    for export). `layouts` caches text layouts by layer id; `only` limits drawing to some layers (QA)."""
    c = doc["canvas"]
    W, H = c["width"], c["height"]
    defs: list[str] = []
    body: list[str] = [f'<rect width="{W}" height="{H}" fill="{c["background"]}"/>']
    layouts = layouts if layouts is not None else {}
    for layer in doc["layers"]:
        if layer["hidden"] or (only is not None and layer["id"] not in only):
            continue
        if layer["type"] == "text" and not include_text:
            continue
        x, y, w, h = layer["x"], layer["y"], layer["w"], layer["h"]
        attrs = []
        if with_ids:
            attrs.append(f'id="L-{escape(layer["id"])}"')
        tf = f"translate({_f(x)} {_f(y)})"
        if layer["rotation"]:
            tf += f" rotate({_f(layer['rotation'])} {_f(w / 2)} {_f(h / 2)})"
        attrs.append(f'transform="{tf}"')
        if layer["opacity"] < 1:
            attrs.append(f'opacity="{_f(layer["opacity"])}"')
        inner = ""
        if layer["type"] == "image":
            im = layer["image"]
            par = {"cover": "xMidYMid slice", "contain": "xMidYMid meet", "fill": "none"}[im["fit"]]
            inner = (f'<svg width="{_f(w)}" height="{_f(h)}" viewBox="0 0 {im["iw"]} {im["ih"]}" '
                     f'preserveAspectRatio="{par}"><image width="{im["iw"]}" height="{im["ih"]}" '
                     f'href="{escape(href(im["file"]))}"/></svg>')
        elif layer["type"] == "shape":
            inner = _shape(layer, defs)
        else:
            lay = layouts.get(layer["id"]) or text_layout(layer)
            layouts[layer["id"]] = lay
            tx = layer["text"]
            if not lay.paths:
                continue
            fx = ""
            if tx["shadow"]:
                fid = f"sh-{layer['id']}"
                s = tx["shadow"]
                defs.append(f'<filter id="{fid}" x="-20%" y="-20%" width="140%" height="140%">'
                            f'<feDropShadow dx="{_f(s["dx"])}" dy="{_f(s["dy"])}" stdDeviation="{_f(s["blur"] / 2)}" '
                            f'flood-color="{s["color"]}" flood-opacity="{_f(s["opacity"])}"/></filter>')
                fx = f' filter="url(#{fid})"'
            stroke = ""
            if tx["outline"]:
                o = tx["outline"]
                stroke = (f' stroke="{o["color"]}" stroke-width="{_f(o["width"] * 2)}" stroke-linejoin="round" '
                          f'paint-order="stroke"')
            inner = f'<path d="{lay.paths}" fill="{tx["color"]}"{stroke}{fx}/>'
        body.append(f'<g {" ".join(attrs)}>{inner}</g>')
    if guides:
        body.append(_guides(c))
    d = f"<defs>{''.join(defs)}</defs>" if defs else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'width="{W}" height="{H}" viewBox="0 0 {W} {H}">{d}{"".join(body)}</svg>')


def _shape(layer: dict, defs: list[str]) -> str:
    sh, w, h = layer["shape"], layer["w"], layer["h"]
    stroke = f' stroke="{sh["stroke"]}" stroke-width="{_f(sh["stroke_width"])}"' if sh["stroke"] and sh["stroke_width"] else ""
    if sh["kind"] == "rect":
        r = f' rx="{_f(sh["radius"])}"' if sh["radius"] else ""
        return f'<rect width="{_f(w)}" height="{_f(h)}"{r} fill="{sh["fill"] or "none"}"{stroke}/>'
    if sh["kind"] == "ellipse":
        return (f'<ellipse cx="{_f(w / 2)}" cy="{_f(h / 2)}" rx="{_f(w / 2)}" ry="{_f(h / 2)}" '
                f'fill="{sh["fill"] or "none"}"{stroke}/>')
    if sh["kind"] == "line":
        return f'<line x1="0" y1="{_f(h / 2)}" x2="{_f(w)}" y2="{_f(h / 2)}"{stroke or " stroke=\"#000000\" stroke-width=\"2\""}/>'
    gid = f"gr-{layer['id']}"
    x1, y1, x2, y2 = {"down": (0, 0, 0, 1), "up": (0, 1, 0, 0), "right": (0, 0, 1, 0), "left": (1, 0, 0, 0)}[sh["direction"]]
    defs.append(f'<linearGradient id="{gid}" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}">'
                f'<stop offset="0" stop-color="{sh["color"]}" stop-opacity="{_f(sh["from_opacity"])}"/>'
                f'<stop offset="1" stop-color="{sh["color"]}" stop-opacity="{_f(sh["to_opacity"])}"/></linearGradient>')
    return f'<rect width="{_f(w)}" height="{_f(h)}" fill="url(#{gid})"/>'


def _guides(c: dict) -> str:
    W, H, out = c["width"], c["height"], []
    if c["bleed"]:
        b = c["bleed"]
        out.append(f'<rect x="{_f(b)}" y="{_f(b)}" width="{_f(W - 2 * b)}" height="{_f(H - 2 * b)}" fill="none" '
                   f'stroke="#e5484d" stroke-width="{_f(max(1, W / 800))}" stroke-dasharray="8 6"/>')
    if c["safe"]:
        s = c["safe"] + (c["bleed"] or 0)
        out.append(f'<rect x="{_f(s)}" y="{_f(s)}" width="{_f(W - 2 * s)}" height="{_f(H - 2 * s)}" fill="none" '
                   f'stroke="#30a46c" stroke-width="{_f(max(1, W / 800))}" stroke-dasharray="4 6"/>')
    return f'<g id="guides">{"".join(out)}</g>'


def duplicate_layer(doc: dict, layer_id: str) -> dict:
    out = copy.deepcopy(doc)
    for i, layer in enumerate(out["layers"]):
        if layer["id"] == layer_id:
            twin = copy.deepcopy(layer)
            twin["id"], twin["name"] = new_id(), (layer["name"] + " copy")[:80]
            twin["x"] += 20
            twin["y"] += 20
            out["layers"].insert(i + 1, twin)
            return out
    raise DocumentError("Layer not found.")
