"""Poster & Banner Studio presets: categories, styles, quality levels and formats.

Defaults ship in presets.json beside this file. A design_presets.json in the studio's config folder may override or
add entries (matched by id), so a platform size can be updated without a new release."""
from __future__ import annotations

import json
from pathlib import Path

from app.core.config import CONFIG_DIR

DEFAULT_FILE = Path(__file__).resolve().parent / "presets.json"
MM_PER_INCH = 25.4


def _merge(base: list[dict], extra: list[dict]) -> list[dict]:
    out = {e["id"]: dict(e) for e in base}
    for e in extra or []:
        if isinstance(e, dict) and e.get("id"):
            out[e["id"]] = {**out.get(e["id"], {}), **e}
    return list(out.values())


def load() -> dict:
    data = json.loads(DEFAULT_FILE.read_text(encoding="utf-8"))
    user = Path(CONFIG_DIR) / "design_presets.json"
    if user.is_file():
        try:
            extra = json.loads(user.read_text(encoding="utf-8-sig"))
            for key in ("categories", "styles", "formats", "quality_levels"):
                data[key] = _merge(data[key], extra.get(key) or [])
            data["user_overrides"] = str(user)
        except (OSError, ValueError) as exc:
            data["user_overrides_error"] = f"{user.name} could not be read: {exc}"
    for f in data["formats"]:
        f.update(resolve_format(f))
    return data


def resolve_format(f: dict) -> dict:
    """Pixel size, bleed and safe margin in pixels for a format (mm formats use their DPI)."""
    if f.get("px"):
        w, h = f["px"]
        return {"width": int(w), "height": int(h), "dpi": f.get("dpi"), "bleed_px": 0, "safe_px": round(min(w, h) * 0.04)}
    dpi = int(f.get("dpi") or 300)
    px = lambda mm: round(mm / MM_PER_INCH * dpi)  # noqa: E731
    bleed = px(f.get("bleed_mm") or 0)
    return {"width": px(f["mm"][0]) + 2 * bleed, "height": px(f["mm"][1]) + 2 * bleed, "dpi": dpi,
            "bleed_px": bleed, "safe_px": px(f.get("safe_mm") or 0)}


def find(kind: str, item_id: str) -> dict | None:
    return next((e for e in load()[kind] if e["id"] == item_id), None)


def native_size(width: float, height: float) -> tuple[int, int]:
    """The SDXL native size (about 1 MP) whose shape is closest to width x height."""
    ratio = width / height
    sizes = load()["native_sizes"]
    import math
    return tuple(min(sizes, key=lambda s: abs(math.log((s[0] / s[1]) / ratio))))


def quality(level: str) -> dict:
    q = find("quality_levels", level)
    if q is None:
        raise ValueError(f"Unknown quality level: {level}")
    return q


def artwork_plan(width: float, height: float, level: str) -> dict:
    """What artwork a canvas gets at a quality level: native size, final size and the honest description."""
    q = quality(level)
    nw, nh = native_size(width, height)
    return {"level": q["id"], "level_name": q["name"], "native": [nw, nh], "scale": q["scale"],
            "final": [nw * q["scale"], nh * q["scale"]], "method": q["method"],
            "label": "generated at native size" if q["scale"] == 1 else
                     f"upscaled {q['scale']}x with Real-ESRGAN x4plus (detail is enhanced, not newly generated)"}
