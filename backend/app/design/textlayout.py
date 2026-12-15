"""
Deterministic text layout for Poster & Banner Studio.

Text is shaped with HarfBuzz (uharfbuzz), the shaping engine Chromium uses, so conjuncts, matras and reph in Indian
scripts are formed correctly. Each glyph is turned into a vector outline, so the design shows and exports exactly
these shapes at any size: the editor preview and every export use the same paths. Nothing depends on fonts
installed on the computer.

Layout: paragraphs split on line breaks; lines wrap at spaces to the layer width; alignment left / center / right;
letter spacing between clusters (never inside one, so Indian conjuncts stay joined); line height as a multiple of
the font size; vertical alignment top / middle / bottom inside the layer box.
"""
from __future__ import annotations

import functools
import unicodedata
from dataclasses import dataclass, field

from app.design import fonts

MAX_CHARS = 4000


@functools.lru_cache(maxsize=64)
def _font(path: str):
    import uharfbuzz as hb
    face = hb.Face(hb.Blob.from_file_path(path))
    font = hb.Font(face)
    ext = font.get_font_extents("ltr")
    return face, font, face.upem, ext.ascender, -ext.descender


class _Pen:
    __slots__ = ("d", "ox", "oy", "sc")

    def __init__(self, ox: float, oy: float, sc: float):
        self.d: list[str] = []
        self.ox, self.oy, self.sc = ox, oy, sc

    def _p(self, x, y):
        return f"{self.ox + x * self.sc:.2f} {self.oy - y * self.sc:.2f}"

    def moveTo(self, p):
        self.d.append("M" + self._p(*p))

    def lineTo(self, p):
        self.d.append("L" + self._p(*p))

    def qCurveTo(self, *pts):
        pts = list(pts)
        if len(pts) == 1:
            return self.lineTo(pts[0])
        for i in range(len(pts) - 2):
            c, n = pts[i], pts[i + 1]
            self.d.append("Q" + self._p(*c) + " " + self._p((c[0] + n[0]) / 2, (c[1] + n[1]) / 2))
        self.d.append("Q" + self._p(*pts[-2]) + " " + self._p(*pts[-1]))

    def curveTo(self, a, b, c):
        self.d.append("C" + self._p(*a) + " " + self._p(*b) + " " + self._p(*c))

    def closePath(self):
        self.d.append("Z")

    def endPath(self):
        pass


@dataclass
class _Glyph:
    font: str
    gid: int
    cluster: int        # index into the paragraph string
    adv: float          # px, letter spacing included
    dx: float
    dy: float
    scale: float


@dataclass
class Layout:
    paths: str = ""
    width: float = 0.0           # widest line, px
    height: float = 0.0          # all lines, px
    lines: list[dict] = field(default_factory=list)
    overflow: bool = False       # taller than the box, or a word wider than the box
    overflow_reason: str = ""
    missing: str = ""            # characters no bundled font has
    fallback: str = ""           # characters drawn by a fallback font
    fonts_used: list[str] = field(default_factory=list)
    ink: tuple[float, float, float, float] | None = None   # x0, y0, x1, y1 of the text block in layer coordinates

    def as_dict(self) -> dict:
        return {"paths": self.paths, "width": round(self.width, 2), "height": round(self.height, 2),
                "lines": self.lines, "overflow": self.overflow, "overflow_reason": self.overflow_reason,
                "missing": self.missing, "fallback": self.fallback, "fonts_used": self.fonts_used,
                "ink": [round(v, 2) for v in self.ink] if self.ink else None}


def _runs(text: str, chain: list[str]) -> list[tuple[int, int, int]]:
    """(font index or -1, start, end): each character goes to the first font that has it; marks and joiners stay
    with the character before them so a cluster is never split between fonts."""
    covers = [fonts.coverage(p) for p in chain]
    runs: list[list[int]] = []
    for i, ch in enumerate(text):
        cp = ord(ch)
        cat = unicodedata.category(ch)
        fi = next((k for k, cov in enumerate(covers) if cp in cov), -1)
        if runs and (cat in ("Mn", "Mc", "Me") or cp in (0x200C, 0x200D)) and runs[-1][0] != -1 \
                and cp in covers[runs[-1][0]]:
            fi = runs[-1][0]
        if ch == " " and runs and runs[-1][0] != -1 and cp in covers[runs[-1][0]]:
            fi = runs[-1][0]          # a space keeps the current font (better spacing for the script)
        if runs and runs[-1][0] == fi:
            runs[-1][2] = i + 1
        else:
            runs.append([fi, i, i + 1])
    return [tuple(r) for r in runs]


def _shape_paragraph(text: str, chain: list[str], size: float, letter_spacing: float,
                     missing: list[str], fallback: list[str], used: set[str]) -> list[_Glyph]:
    import uharfbuzz as hb
    glyphs: list[_Glyph] = []
    for fi, a, b in _runs(text, chain):
        seg = text[a:b]
        if fi == -1:
            missing.extend(c for c in seg if not c.isspace())
            continue
        path = chain[fi]
        if fi > 0:
            fallback.extend(c for c in seg if not c.isspace())
        used.add(path)
        _, font, upem, _, _ = _font(path)
        sc = size / upem
        buf = hb.Buffer()
        buf.add_str(seg)
        buf.guess_segment_properties()
        hb.shape(font, buf, {"kern": True, "liga": True})
        infos, poss = buf.glyph_infos, buf.glyph_positions
        for k, (info, pos) in enumerate(zip(infos, poss)):
            last_of_cluster = k + 1 == len(infos) or infos[k + 1].cluster != info.cluster
            glyphs.append(_Glyph(path, info.codepoint, a + info.cluster,
                                 pos.x_advance * sc + (letter_spacing if last_of_cluster else 0.0),
                                 pos.x_offset * sc, pos.y_offset * sc, sc))
    return glyphs


def _wrap(text: str, glyphs: list[_Glyph], width: float | None) -> list[list[_Glyph]]:
    if not glyphs:
        return [[]]
    if not width or width <= 0:
        return [glyphs]
    lines, line, line_w = [], [], 0.0
    word, word_w = [], 0.0

    def flush_word():
        nonlocal line, line_w, word, word_w
        if line and line_w + word_w > width + 0.01:
            while line and text[line[-1].cluster] == " ":
                line_w -= line[-1].adv
                line.pop()
            lines.append(line)
            line, line_w = [], 0.0
            while word and text[word[0].cluster] == " ":
                word_w -= word[0].adv
                word.pop(0)
        line.extend(word)
        line_w += word_w
        word, word_w = [], 0.0

    for g in glyphs:
        is_space = text[g.cluster] == " "
        if is_space and word and text[word[-1].cluster] != " ":
            flush_word()
        elif not is_space and word and text[word[-1].cluster] == " ":
            flush_word()
        word.append(g)
        word_w += g.adv
    flush_word()
    lines.append(line)
    return lines


def layout(text: str, *, family: str = "Noto Sans", weight: int = 400, size: float = 48.0,
           line_height: float = 1.2, letter_spacing: float = 0.0, align: str = "left", valign: str = "top",
           box_width: float | None = None, box_height: float | None = None) -> Layout:
    """Lay out `text` inside a box whose top-left corner is (0, 0)."""
    if len(text) > MAX_CHARS:
        raise ValueError(f"Text is longer than {MAX_CHARS} characters.")
    if size <= 0 or size > 5000:
        raise ValueError("Font size must be between 1 and 5000 px.")
    out = Layout()
    chain = [str(p) for p in fonts.chain_for(family, weight, text)]
    _, _, upem, asc, desc = _font(chain[0])
    ascent, descent = asc * size / upem, desc * size / upem
    step = size * max(0.5, line_height)
    missing: list[str] = []
    fallback: list[str] = []
    used: set[str] = set()

    all_lines: list[tuple[str, list[_Glyph]]] = []
    for para in text.replace("\r\n", "\n").split("\n"):
        glyphs = _shape_paragraph(para, chain, size, letter_spacing, missing, fallback, used)
        for ln in _wrap(para, glyphs, box_width):
            all_lines.append((para, ln))

    n = len(all_lines)
    block_h = ascent + descent + step * (n - 1) if n else 0.0
    top = 0.0
    if box_height:
        if valign == "middle":
            top = (box_height - block_h) / 2
        elif valign == "bottom":
            top = box_height - block_h
    pieces: list[str] = []
    widest = 0.0
    x0s, x1s = [], []
    for i, (para, ln) in enumerate(all_lines):
        w = sum(g.adv for g in ln)
        if ln and letter_spacing:
            w -= letter_spacing          # no spacing after the last letter
        widest = max(widest, w)
        if align == "center" and box_width:
            x = (box_width - w) / 2
        elif align == "right" and box_width:
            x = box_width - w
        else:
            x = 0.0
        x0s.append(x)
        x1s.append(x + w)
        y = top + ascent + i * step
        for g in ln:
            _, font, _, _, _ = _font(g.font)
            pen = _Pen(x + g.dx, y - g.dy, g.scale)
            font.draw_glyph_with_pen(g.gid, pen)
            if pen.d:
                pieces.append("".join(pen.d))
            x += g.adv
        nxt = all_lines[i + 1] if i + 1 < n else None
        end = min(g.cluster for g in nxt[1]) if nxt and nxt[0] is para and nxt[1] else len(para)
        start = min(g.cluster for g in ln) if ln else end
        out.lines.append({"text": para[start:end].strip(), "width": round(w, 2), "baseline": round(y, 2)})
    out.paths = "".join(pieces)
    out.width, out.height = widest, block_h
    out.missing = "".join(dict.fromkeys(missing))
    out.fallback = "".join(dict.fromkeys(fallback))
    out.fonts_used = sorted(p.rsplit("/", 1)[-1].rsplit("\\", 1)[-1] for p in used)
    if n:
        out.ink = (min(x0s), top, max(x1s), top + block_h)
    if box_height and block_h > box_height + 0.5:
        out.overflow, out.overflow_reason = True, f"The text needs {block_h:.0f} px of height; the box is {box_height:.0f} px."
    elif box_width and widest > box_width + 0.5:
        out.overflow, out.overflow_reason = True, f"A word is {widest:.0f} px wide; the box is {box_width:.0f} px."
    return out
