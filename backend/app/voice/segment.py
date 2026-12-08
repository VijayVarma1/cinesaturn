"""Text segmentation for long scripts (English, Hindi, Gujarati and mixed text). Pure functions, Unicode-safe.

Segments end at sentence ends ( . ! ? । ॥ and their full-width forms) or paragraph breaks; short sentences are
merged up to `max_chars`; an over-long sentence is split at , ; : and then at spaces. Each segment keeps the
character range of the original text it came from (text-to-segment mapping)."""
import re
import unicodedata

SENT_END = re.compile(r"[.!?।॥！？]+[\"'”’)]*(?=\s|$)")
SOFT = re.compile(r"[,;:،、]\s")
MAX_CHARS = {"en": 240, "default": 180}
MAX_TEXT = 20000
MAX_SEGMENTS = 400


class SegmentError(ValueError):
    pass


def normalise(text: str) -> str:
    t = unicodedata.normalize("NFC", text or "").replace("\r\n", "\n").replace("\r", "\n")
    t = re.sub(r"[ \t ]+", " ", t)
    return t.strip()


def apply_pronunciations(text: str, rules: list[dict]) -> str:
    """User corrections: whole-word replacements, e.g. {"from": "SOP", "to": "S O P"}. Applied to the spoken text
    only; the stored script is unchanged."""
    out = text
    for r in rules or []:
        src, dst = (r.get("from") or "").strip(), (r.get("to") or "").strip()
        if src and dst:
            out = re.sub(rf"(?<![\w]){re.escape(src)}(?![\w])", dst, out)
    return out


def _sentences(text: str):
    """Yields (start, end) ranges of sentences, paragraph breaks always end a sentence."""
    pos = 0
    for para in re.finditer(r"[^\n]+", text):
        ps, pe = para.span()
        s = ps
        for m in SENT_END.finditer(text, ps, pe):
            e = m.end()
            if text[s:e].strip():
                yield (s, e, False)
            s = e
        if text[s:pe].strip():
            yield (s, pe, False)
        yield (pe, pe, True)  # paragraph marker
        pos = pe
    return pos


def _split_long(text: str, s: int, e: int, limit: int):
    while e - s > limit:
        window = text[s:s + limit]
        cut = max((m.end() for m in SOFT.finditer(window)), default=0)
        if cut < limit // 3:
            cut = window.rfind(" ")
        if cut <= 0:
            cut = limit
        yield (s, s + cut)
        s += cut
        while s < e and text[s] == " ":
            s += 1
    if text[s:e].strip():
        yield (s, e)


def segment(text: str, language: str = "en", max_chars: int | None = None) -> list[dict]:
    t = normalise(text)
    if not t:
        raise SegmentError("The script is empty.")
    if len(t) > MAX_TEXT:
        raise SegmentError(f"The script is longer than {MAX_TEXT} characters; split it into parts.")
    limit = max_chars or MAX_CHARS.get(language, MAX_CHARS["default"])
    pieces: list[list] = []
    cur = None
    for s, e, para in _sentences(t):
        if para:
            if cur:
                cur[2] = True
                pieces.append(cur)
                cur = None
            continue
        for a, b in _split_long(t, s, e, limit):
            while a < b and t[a] == " ":
                a += 1
            if cur and (b - cur[0]) <= limit:
                cur[1] = b
            else:
                if cur:
                    pieces.append(cur)
                cur = [a, b, False]
    if cur:
        pieces.append(cur)
    if len(pieces) > MAX_SEGMENTS:
        raise SegmentError(f"The script makes more than {MAX_SEGMENTS} segments; split it into parts.")
    return [{"i": i, "text": t[a:b].strip(), "start": a, "end": b, "paragraph_end": para, "status": "pending",
             "takes": [], "seconds": 0.0} for i, (a, b, para) in enumerate(pieces)]


def counts(text: str) -> dict:
    t = normalise(text)
    return {"characters": len(t), "words": len(re.findall(r"\S+", t)),
            "sentences": sum(1 for s, e, p in _sentences(t) if not p) if t else 0}
