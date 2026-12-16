"""Generate frontend/src/theme/themes.json: Cinesaturn's built-in themes.

Each theme is designed from a curated seed (background, primary and secondary accent, chosen by hand per category in
themes_seeds.txt) and expanded into the full semantic token set with fixed rules in OKLCH, so every theme has the same
structure: a surface ladder, a text ladder, accent tints, status colours with fixed hues (green success, amber warning,
red error, blue information - a theme never changes what a status means) and eight chart colours. Text and status
tokens are adjusted at design time until they meet WCAG 2.2 AA (4.5:1) against the surfaces they are used on; the
contrast results are stored with each theme. The default theme (Cinesaturn Violet) is the original palette, unchanged.

Usage: python scripts/release/make_themes.py scripts/release/theme_seeds.txt frontend/src/theme/themes.json
"""
import json, math, re, sys

# ---------------------------------------------------------------- colour maths (sRGB <-> OKLab/OKLCH, WCAG)
def hex2rgb(h):
    h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
def rgb2hex(c):
    return "#" + "".join(f"{max(0, min(255, round(v * 255))):02x}" for v in c)
def _lin(u): return u / 12.92 if u <= 0.04045 else ((u + 0.055) / 1.055) ** 2.4
def _gam(u): return 12.92 * u if u <= 0.0031308 else 1.055 * u ** (1 / 2.4) - 0.055
def to_oklch(h):
    r, g, b = (_lin(v) for v in hex2rgb(h))
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    L = 0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s
    A = 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s
    B = 0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s
    return L, math.hypot(A, B), math.degrees(math.atan2(B, A)) % 360
def _oklch2rgb(L, C, H):
    A, B = C * math.cos(math.radians(H)), C * math.sin(math.radians(H))
    l = (L + 0.3963377774 * A + 0.2158037573 * B) ** 3
    m = (L - 0.1055613458 * A - 0.0638541728 * B) ** 3
    s = (L - 0.0894841775 * A - 1.2914855480 * B) ** 3
    r = 4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
    g = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
    b = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
    return r, g, b
def from_oklch(L, C, H):
    L = max(0.0, min(1.0, L))
    for _ in range(40):  # reduce chroma until in gamut
        rgb = _oklch2rgb(L, C, H)
        if all(-1e-4 <= v <= 1.0001 for v in rgb): break
        C *= 0.92
    return rgb2hex(tuple(_gam(max(0, min(1, v))) for v in rgb))
def lum(h):
    r, g, b = (_lin(v) for v in hex2rgb(h)); return 0.2126 * r + 0.7152 * g + 0.0722 * b
def contrast(a, b):
    x, y = sorted((lum(a), lum(b)), reverse=True); return (x + 0.05) / (y + 0.05)
def mix(a, b, t):
    ra, rb = hex2rgb(a), hex2rgb(b); return rgb2hex(tuple(x + (y - x) * t for x, y in zip(ra, rb)))

def ensure(fg_lch, against, target=4.5, dark=True):
    """Move a colour's lightness away from the background until it reaches the contrast target."""
    L, C, H = fg_lch
    for _ in range(120):
        c = from_oklch(L, C, H)
        if all(contrast(c, bg) >= target for bg in against): return c
        L += 0.005 if dark else -0.005
        if L > 1 or L < 0: break
    return from_oklch(L, C, H)

# ---------------------------------------------------------------- token derivation
STATUS_HUES = {"success": 152, "warning": 75, "error": 22, "info": 245}
TOKENS = ["bg-app", "bg-sidebar", "bg-header", "surface", "surface-2", "surface-3", "surface-modal", "surface-input",
          "border", "border-strong", "divider", "text", "text-secondary", "text-muted", "text-faint", "text-disabled",
          "heading", "link", "on-accent", "on-accent-dark", "media-bg", "shadow", "accent", "accent-hover",
          "accent-active", "accent-deep", "accent-bg", "accent-border", "accent-soft", "accent-text", "accent-2",
          "accent-3", "selected", "focus-ring", "scrollbar", "scrollbar-hover", "selection",
          "success", "success-bg", "success-border", "warning", "warning-bg", "warning-border",
          "error", "error-bg", "error-border", "info", "info-bg", "info-border",
          "status-pending", "status-progress", "status-completed", "status-rejected",
          "chart-1", "chart-2", "chart-3", "chart-4", "chart-5", "chart-6", "chart-7", "chart-8"]

def derive(bg, accent, accent2, mode):
    bL, bC, bH = to_oklch(bg)
    aL, aC, aH = to_oklch(accent)
    nC = min(bC, 0.03)            # neutral tint follows the background
    dark = mode != "light"
    t = {}
    if mode == "amoled":
        t["bg-app"] = t["bg-sidebar"] = t["bg-header"] = "#000000"
        ladder = [0.15, 0.18, 0.215, 0.27, 0.34]
        t["surface"], t["surface-2"], t["surface-3"] = (from_oklch(L, min(0.012, nC + 0.01), aH) for L in ladder[:3])
        t["border"], t["border-strong"] = (from_oklch(L, 0.014, aH) for L in ladder[3:])
    elif dark:
        t["bg-app"] = bg
        t["bg-sidebar"] = from_oklch(bL + 0.012, nC, bH)
        t["bg-header"] = t["bg-sidebar"]
        t["surface"] = from_oklch(bL + 0.028, nC, bH)
        t["surface-2"] = from_oklch(bL + 0.05, nC, bH)
        t["surface-3"] = from_oklch(bL + 0.075, nC, bH)
        t["border"] = from_oklch(bL + 0.11, nC + 0.005, bH)
        t["border-strong"] = from_oklch(bL + 0.17, nC + 0.008, bH)
    else:
        t["bg-app"] = bg
        t["bg-sidebar"] = from_oklch(bL - 0.025, nC + 0.004, bH)
        t["bg-header"] = from_oklch(min(1, bL + 0.02), nC, bH)
        t["surface"] = from_oklch(min(1, bL + 0.025), nC * 0.5, bH)
        t["surface-2"] = from_oklch(bL - 0.02, nC + 0.004, bH)
        t["surface-3"] = from_oklch(bL - 0.045, nC + 0.006, bH)
        t["border"] = from_oklch(bL - 0.1, nC + 0.008, bH)
        t["border-strong"] = from_oklch(bL - 0.17, nC + 0.01, bH)
    t["surface-modal"] = t["surface"] if dark else from_oklch(1, 0, 0)
    t["surface-input"] = t["surface-2"] if dark else t["surface"]
    t["divider"] = t["border"]
    t["media-bg"] = "#000000"
    t["shadow"] = "#000000"
    surfaces = [t["bg-app"], t["surface"], t["surface-2"], t["surface-3"], t["bg-sidebar"]]
    tH, tC = bH, min(nC, 0.02)
    if dark:
        t["text"] = ensure((0.965, tC, tH), surfaces, 7.0, True)
        t["text-secondary"] = ensure((0.84, tC, tH), surfaces, 4.5, True)
        t["text-muted"] = ensure((0.73, tC, tH), surfaces, 4.5, True)
        t["text-faint"] = ensure((0.64, tC, tH), surfaces, 4.5, True)
        t["text-disabled"] = from_oklch(0.5, tC, tH)
    else:
        t["text"] = ensure((0.22, tC, tH), surfaces, 7.0, False)
        t["text-secondary"] = ensure((0.36, tC, tH), surfaces, 4.5, False)
        t["text-muted"] = ensure((0.45, tC, tH), surfaces, 4.5, False)
        t["text-faint"] = ensure((0.5, tC, tH), surfaces, 4.5, False)
        t["text-disabled"] = from_oklch(0.68, tC, tH)
    t["heading"] = t["text"]
    # accents: the seed accent is the button colour; on-accent text is chosen for contrast with it
    acc = accent
    white, black = "#ffffff", from_oklch(0.16, 0.01, aH)
    if contrast(acc, white) >= 4.5: on = white
    elif contrast(acc, black) >= 4.5: on = black
    else:  # design-time fix: darken (or lighten) the button colour until one of them reaches 4.5:1
        acc = ensure((aL, aC, aH), [white], 4.5, False) if aL < 0.7 else ensure((aL, aC, aH), [black], 4.5, True)
        on = white if contrast(acc, white) >= 4.5 else black
    t["accent"] = acc
    t["on-accent"] = on
    t["on-accent-dark"] = black
    AL, AC, _ = to_oklch(acc)
    t["accent-hover"] = from_oklch(AL + (0.05 if AL < 0.6 else -0.05), AC, aH)
    t["accent-active"] = from_oklch(AL + (-0.05 if AL >= 0.3 else 0.05), AC, aH)
    t["accent-deep"] = from_oklch(0.42 if dark else 0.45, min(AC, 0.2), aH)
    if contrast(t["accent-deep"], on) < 4.5:
        t["accent-deep"] = ensure(to_oklch(t["accent-deep"]), [on], 4.5, on != white)
    if dark:
        t["accent-bg"] = from_oklch(bL + 0.09, min(0.07, aC * 0.45), aH)
        t["accent-border"] = from_oklch(min(0.62, max(0.45, aL - 0.1)), min(AC, 0.16), aH)
        t["accent-text"] = ensure((0.82, min(aC, 0.13), aH), surfaces + [t["accent-bg"]], 4.5, True)
        t["accent-soft"] = from_oklch(0.74, min(aC, 0.15), aH)
    else:
        t["accent-bg"] = from_oklch(min(0.97, bL - 0.03), min(0.05, aC * 0.35), aH)
        t["accent-border"] = from_oklch(0.72, min(AC, 0.12), aH)
        t["accent-text"] = ensure((0.48, min(aC, 0.17), aH), surfaces + [t["accent-bg"]], 4.5, False)
        t["accent-soft"] = from_oklch(0.78, min(aC, 0.12), aH)
    t["link"] = t["accent-text"]
    t["selected"] = t["accent-bg"]
    t["focus-ring"] = t["accent-text"]
    t["selection"] = mix(t["accent"], t["bg-app"], 0.55)
    t["scrollbar"] = t["border-strong"]
    t["scrollbar-hover"] = t["text-faint"]
    b2L, b2C, b2H = to_oklch(accent2)
    t["accent-2"] = ensure((b2L, b2C, b2H), [t["surface"]], 3.0, dark)
    t["accent-3"] = ensure((0.72 if dark else 0.5, min(0.12, max(aC, b2C)), (aH + b2H) / 2 + (180 if abs(aH - b2H) < 40 else 0)), [t["surface"]], 3.0, dark)
    # status colours: fixed hues, contrast-checked
    for name, hue in STATUS_HUES.items():
        if dark:
            bgc = from_oklch(bL + 0.08, 0.045, hue)
            fg = ensure((0.8, 0.13, hue), surfaces + [bgc], 4.5, True)
            bd = from_oklch(0.42, 0.08, hue)
        else:
            bgc = from_oklch(0.955, 0.035, hue)
            fg = ensure((0.48, 0.14, hue), surfaces + [bgc], 4.5, False)
            bd = from_oklch(0.78, 0.07, hue)
        t[name], t[name + "-bg"], t[name + "-border"] = fg, bgc, bd
    t["status-pending"] = t["text-muted"]
    t["status-progress"] = t["info"]
    t["status-completed"] = t["success"]
    t["status-rejected"] = t["error"]
    # charts: eight distinct hues starting at the accent, spaced around the wheel, equal lightness
    cL = 0.74 if dark else 0.56
    hues = [aH, b2H] + [(aH + d) % 360 for d in (60, 150, 210, 270, 110, 320)]
    out, used = [], []
    for h in hues:
        while any(min(abs(h - u), 360 - abs(h - u)) < 28 for u in used): h = (h + 17) % 360
        used.append(h)
        out.append(ensure((cL, 0.14, h), [t["surface"]], 3.0, dark))
    for i, c in enumerate(out): t[f"chart-{i + 1}"] = c
    return t

def checks(t):
    """WCAG 2.2 contrast results for the token pairs the interface actually uses."""
    pairs = [("text", "bg-app", 4.5), ("text", "surface", 4.5), ("text-secondary", "surface", 4.5),
             ("text-muted", "surface", 4.5), ("text-faint", "surface", 4.5), ("text-muted", "bg-sidebar", 4.5),
             ("accent-text", "surface", 4.5), ("link", "bg-app", 4.5), ("on-accent", "accent", 4.5),
             ("success", "surface", 4.5), ("warning", "surface", 4.5), ("error", "surface", 4.5), ("info", "surface", 4.5),
             ("success", "success-bg", 4.5), ("warning", "warning-bg", 4.5), ("error", "error-bg", 4.5),
             ("info", "info-bg", 4.5), ("focus-ring", "bg-app", 3.0),
             ("chart-1", "surface", 3.0), ("chart-2", "surface", 3.0)]
    return [{"fg": f, "bg": b, "ratio": round(contrast(t[f], t[b]), 2), "min": m} for f, b, m in pairs]

# The default theme: the original Cinesaturn palette, token by token (the most used original value of each token).
DEFAULT = {
    "bg-app": "#0b0a10", "bg-sidebar": "#0f0d15", "bg-header": "#0f0d15", "surface": "#121019", "surface-2": "#17141f",
    "surface-3": "#1b1824", "surface-modal": "#121019", "surface-input": "#17141f", "border": "#262230",
    "border-strong": "#292532", "divider": "#262230", "text": "#f4f2fa", "text-secondary": "#c5bfd1",
    "text-muted": "#a6a0b2", "text-faint": "#817b8c", "text-disabled": "#5f586c", "heading": "#f4f2fa",
    "link": "#c3aaff", "on-accent": "#ffffff", "on-accent-dark": "#1c1b1f", "media-bg": "#000000", "shadow": "#000000",
    "accent": "#8052eb", "accent-hover": "#9262ff", "accent-active": "#5724c9", "accent-deep": "#5724c9",
    "accent-bg": "#251b3d", "accent-border": "#8052eb", "accent-soft": "#b48cff", "accent-text": "#c3aaff",
    "accent-2": "#78b7ff", "accent-3": "#77d6ac", "selected": "#251b3d", "focus-ring": "#c3aaff",
    "scrollbar": "#3a3347", "scrollbar-hover": "#817b8c", "selection": "#46316b",
    "success": "#77d6ac", "success-bg": "#1f3c32", "success-border": "#2a5a3e",
    "warning": "#f3d28b", "warning-bg": "#453021", "warning-border": "#6b5521",
    "error": "#f08a9c", "error-bg": "#3a1820", "error-border": "#6b3131",
    "info": "#78b7ff", "info-bg": "#1d3047", "info-border": "#2c4a63",
    "status-pending": "#a6a0b2", "status-progress": "#78b7ff", "status-completed": "#77d6ac", "status-rejected": "#f08a9c",
    "chart-1": "#8f6cf2", "chart-2": "#3fb6a8", "chart-3": "#e0a84b", "chart-4": "#e06c8f",
    "chart-5": "#78b7ff", "chart-6": "#b9d36b", "chart-7": "#d58bea", "chart-8": "#f08a5d",
}

def slug(s): return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")

def main(seeds, out):
    themes = [{"id": "cineforge-violet", "name": "Cinesaturn Violet", "category": "Premium Dark", "mode": "dark",
               "default": True, "seed": {"background": "#0b0a10", "accent": "#8052eb", "accent2": "#78b7ff"},
               "tokens": DEFAULT}]
    for line in open(seeds, encoding="utf-8"):
        if not line.strip() or line.startswith("#"): continue
        cat, name, bg, acc, acc2 = (x.strip() for x in line.split("|"))
        mode = "amoled" if bg.lower() == "#000000" else ("light" if to_oklch(bg)[0] > 0.6 else "dark")
        themes.append({"id": slug(name), "name": name, "category": cat, "mode": mode,
                       "seed": {"background": bg, "accent": acc, "accent2": acc2}, "tokens": derive(bg, acc, acc2, mode)})
    for th in themes:
        assert set(th["tokens"]) == set(TOKENS), (th["id"], set(TOKENS) ^ set(th["tokens"]))
        th["contrast"] = checks(th["tokens"])
    ids = [t["id"] for t in themes]
    assert len(ids) == len(set(ids)), "duplicate ids"
    json.dump({"schema": 1, "tokens": TOKENS, "themes": themes}, open(out, "w", encoding="utf-8"), separators=(",", ":"))
    fails = [(t["id"], c["fg"], c["bg"], c["ratio"]) for t in themes for c in t["contrast"] if c["ratio"] < c["min"]]
    print(len(themes), "themes;", len({t["category"] for t in themes}), "categories;", len(fails), "contrast failures")
    for f in fails[:40]: print("  ", *f)

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
