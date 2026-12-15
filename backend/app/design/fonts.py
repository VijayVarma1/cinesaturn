"""
Bundled fonts for Poster & Banner Studio.

Every font here is under the SIL Open Font License 1.1 (licence files sit beside the fonts), which allows bundling
and embedding in designs. Nothing is downloaded at run time and no system font is used, so a design renders the same
on every computer.

A text layer names one family and weight. Characters that family cannot draw are taken, in order, from the Noto
family for that character's script (matching serif / sans where one exists) and then from Noto Sans. A character
that no bundled font covers is reported, never silently replaced.
"""
from __future__ import annotations

import functools
import unicodedata
from pathlib import Path

FONT_DIR = Path(__file__).resolve().parent / "fonts"

LICENCE = {"id": "OFL-1.1", "name": "SIL Open Font License 1.1", "embedding": True}

# family -> {weight: file}; "style" is used to pick the matching fallback (sans / serif / display)
FAMILIES: dict[str, dict] = {
    "Noto Sans": {"style": "sans", "weights": {400: "NotoSans-Regular.ttf", 700: "NotoSans-Bold.ttf"},
                  "licence_file": "OFL-Noto.txt", "author": "The Noto Project Authors"},
    "Noto Serif": {"style": "serif", "weights": {400: "NotoSerif-Regular.ttf", 700: "NotoSerif-Bold.ttf"},
                   "licence_file": "OFL-Noto.txt", "author": "The Noto Project Authors"},
    "Poppins": {"style": "sans", "weights": {400: "Poppins-Regular.ttf", 600: "Poppins-SemiBold.ttf",
                                             700: "Poppins-Bold.ttf", 800: "Poppins-ExtraBold.ttf"},
                "licence_file": "OFL-poppins.txt", "author": "The Poppins Project Authors (Indian Type Foundry)"},
    "Bebas Neue": {"style": "display", "weights": {400: "BebasNeue-Regular.ttf"},
                   "licence_file": "OFL-bebasneue.txt", "author": "Dharma Type"},
    "Anton": {"style": "display", "weights": {400: "Anton-Regular.ttf"},
              "licence_file": "OFL-anton.txt", "author": "The Anton Project Authors"},
}

# Unicode script (first word of the character name) -> Noto family file stem, sans and serif
SCRIPT_FONTS: dict[str, dict[str, str]] = {
    "DEVANAGARI": {"sans": "NotoSansDevanagari", "serif": "NotoSerifDevanagari"},
    "GUJARATI": {"sans": "NotoSansGujarati", "serif": "NotoSerifGujarati"},
    "BENGALI": {"sans": "NotoSansBengali"},
    "TAMIL": {"sans": "NotoSansTamil"},
    "TELUGU": {"sans": "NotoSansTelugu"},
    "KANNADA": {"sans": "NotoSansKannada"},
    "MALAYALAM": {"sans": "NotoSansMalayalam"},
    "GURMUKHI": {"sans": "NotoSansGurmukhi"},
    "ORIYA": {"sans": "NotoSansOriya"},
}
LANGUAGES = {  # shown in the UI; the script decides the font
    "en": ("English", "LATIN"), "hi": ("Hindi", "DEVANAGARI"), "mr": ("Marathi", "DEVANAGARI"),
    "gu": ("Gujarati", "GUJARATI"), "bn": ("Bengali", "BENGALI"), "ta": ("Tamil", "TAMIL"),
    "te": ("Telugu", "TELUGU"), "kn": ("Kannada", "KANNADA"), "ml": ("Malayalam", "MALAYALAM"),
    "pa": ("Punjabi (Gurmukhi)", "GURMUKHI"), "or": ("Odia", "ORIYA"),
}


def script_of(ch: str) -> str | None:
    try:
        name = unicodedata.name(ch)
    except ValueError:
        return None
    first = name.split(" ")[0]
    return first if first in SCRIPT_FONTS else None


def nearest_weight(family: str, weight: int) -> int:
    weights = FAMILIES[family]["weights"]
    return min(weights, key=lambda w: (abs(w - weight), -w))


def primary_file(family: str, weight: int) -> Path:
    if family not in FAMILIES:
        raise ValueError(f"Unknown font family: {family}")
    return FONT_DIR / FAMILIES[family]["weights"][nearest_weight(family, weight)]


def _noto(stem: str, bold: bool) -> Path:
    return FONT_DIR / f"{stem}-{'Bold' if bold else 'Regular'}.ttf"


def chain_for(family: str, weight: int, text: str) -> list[Path]:
    """Font files in fallback order for this family, weight and text."""
    bold = weight >= 600
    style = FAMILIES[family]["style"]
    chain = [primary_file(family, weight)]
    for script in dict.fromkeys(s for s in (script_of(c) for c in text) if s):
        files = SCRIPT_FONTS[script]
        stem = files.get("serif") if style == "serif" and "serif" in files else files["sans"]
        chain.append(_noto(stem, bold))
    chain.append(_noto("NotoSerif" if style == "serif" else "NotoSans", bold))
    chain.append(_noto("NotoSans", bold))
    return list(dict.fromkeys(chain))


@functools.lru_cache(maxsize=None)
def coverage(path: str) -> frozenset[int]:
    import uharfbuzz as hb
    return frozenset(hb.Face(hb.Blob.from_file_path(path)).unicodes)


def catalogue() -> list[dict]:
    return [{"family": name, "style": f["style"], "weights": sorted(f["weights"]), "licence": LICENCE["id"],
             "author": f["author"], "licence_file": f["licence_file"]} for name, f in FAMILIES.items()]


def check_text(family: str, weight: int, text: str) -> dict:
    """Which characters the chosen family draws itself, which come from a fallback, and which no font covers."""
    chain = chain_for(family, weight, text)
    own = coverage(str(chain[0]))
    fallback, missing = [], []
    for ch in dict.fromkeys(text):
        cp = ord(ch)
        if ch.isspace() or unicodedata.category(ch) in ("Cc", "Cf"):
            continue
        if cp in own:
            continue
        hit = next((p for p in chain[1:] if cp in coverage(str(p))), None)
        (fallback if hit else missing).append(ch)
    suggestion = None
    if fallback and not missing:
        scripts = sorted({script_of(c) for c in fallback if script_of(c)})
        if scripts:
            names = ", ".join(s.title() for s in scripts)
            suggestion = (f"{family} has no {names} letters, so they are drawn with Noto {names} and will look "
                          "different from the rest of the text. Noto Sans or Noto Serif keep one consistent look.")
    return {"family": family, "fallback_characters": "".join(fallback), "missing_characters": "".join(missing),
            "suggestion": suggestion}
