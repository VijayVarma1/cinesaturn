"""
Design brief: what the poster says and how it should look, from a natural-language request.

The AI (the structured-output text model, Qwen3 14B by default) only organises what the person wrote. It must not
add facts: any date, time, price, number, phone number, e-mail address, web address or contact detail in the brief
must appear in the person's own request, otherwise it is removed and listed in `removed`. Headline and wording may
be phrased by the AI and are always editable; nothing is used until the person accepts the brief.
"""
from __future__ import annotations

import re
import unicodedata

FIELDS = ["purpose", "audience", "subject", "key_message", "headline", "subheading", "body", "cta", "date_time",
          "venue", "contact", "price", "disclaimer", "language", "style", "colours", "mood", "layout",
          "visual_description"]
FACT_FIELDS = {"date_time", "venue", "contact", "price"}
TEXT_FIELDS = {"headline", "subheading", "body", "cta", "date_time", "venue", "contact", "price", "disclaimer"}
ROLE_OF = {"headline": "headline", "subheading": "subheading", "body": "body", "cta": "cta", "date_time": "body",
           "venue": "body", "contact": "contact", "price": "body", "disclaimer": "disclaimer"}

SCHEMA = {
    "type": "object",
    "properties": {f: {"type": "string", "maxLength": 600} for f in FIELDS},
    "required": FIELDS,
}

SYSTEM = (
    "You turn a request for a poster or banner into a design brief. Reply with JSON only.\n"
    "Rules:\n"
    "- Use only facts the user wrote. Never invent a date, time, venue, address, price, discount, phone number, "
    "e-mail, website, name, statistic or any number. If the user did not give one, leave that field empty.\n"
    "- headline: short and strong (at most 8 words), in the language the user asked for (default: the language of "
    "the request). Keep exact wording the user put in quotes.\n"
    "- subheading, body, cta: short; empty if not needed.\n"
    "- visual_description: what the background picture should show, in English, WITHOUT any words, letters, signs, "
    "logos or text in the picture. Describe a calm area where text will go.\n"
    "- style, colours, mood, layout: brief design directions in English.\n"
    "- language: the language code of the poster text (en, hi, gu, mr, ta, te, bn, kn, ml, pa, or).\n"
)

MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_URL = re.compile(r"(?:https?://|www\.)\S+|\b[\w-]+\.(?:com|in|org|net|co|io|gov|edu)\b", re.I)
_DIGIT_MAP = {ord(c): str(i) for block in ("०१२३४५६७८९", "૦૧૨૩૪૫૬૭૮૯") for i, c in enumerate(block)}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s or "").translate(_DIGIT_MAP).lower()
    return re.sub(r"\s+", " ", s)


def _digits(s: str) -> list[str]:
    """Every run of digits ("15/12/2026" -> 15, 12, 2026)."""
    return re.findall(r"\d+", _norm(s))


def _number_forms(s: str) -> set[str]:
    """Digit runs and whole numbers written with separators ("98250 12345" -> 98250, 12345, 9825012345)."""
    forms = set(_digits(s))
    for m in re.findall(r"\d[\d ,.:/-]*\d", _norm(s)):
        forms.add(re.sub(r"\D", "", m))
    return forms


def guard(request: str, data: dict) -> tuple[dict, list[dict]]:
    """Keep only what the request supports. Returns (brief, removed)."""
    req = _norm(request)
    req_numbers = _number_forms(request)
    out, removed = {}, []
    for f in FIELDS:
        v = str((data or {}).get(f) or "").strip()[:600]
        if not v:
            out[f] = ""
            continue
        reason = None
        for n in _digits(v):
            if n not in req_numbers and n.lstrip("0") not in {x.lstrip("0") for x in req_numbers}:
                reason = f"the number {n} is not in your request"
                break
        if reason is None and _digits(v):          # a month only matters next to a number (a date)
            low = _norm(v)
            for i, month in enumerate(MONTHS, 1):
                if re.search(rf"\b{month[:3]}(?:{month[3:]})?\b", low) and not re.search(rf"\b{month[:3]}", req) \
                        and str(i) not in {x.lstrip("0") for x in req_numbers}:
                    reason = f"the month {month.title()} is not in your request"
                    break
        if reason is None:
            for m in _EMAIL.findall(v) + _URL.findall(v):
                if _norm(m) not in req:
                    reason = f"{m} is not in your request"
                    break
        if reason is None and f in FACT_FIELDS and not _digits(v):
            words = [w for w in re.findall(r"\w{4,}", _norm(v)) if not w.isdigit()]
            if words and not any(w in req for w in words):
                reason = "this detail is not in your request"
        if reason:
            removed.append({"field": f, "value": v, "reason": reason})
            out[f] = ""
        else:
            out[f] = v
    return out, removed


def quick(request: str) -> dict:
    """A brief without the AI: the request becomes the key message; quoted text becomes the headline. Facts are
    never guessed."""
    quoted = re.findall(r"[\"“”']([^\"“”']{2,120})[\"“”']", request)
    brief = {f: "" for f in FIELDS}
    brief["key_message"] = request.strip()[:600]
    brief["headline"] = quoted[0] if quoted else ""
    brief["visual_description"] = ""
    return brief


def prompt_for(request: str, category: str | None, language: str | None) -> str:
    extra = []
    if category:
        extra.append(f"Poster category: {category}.")
    if language:
        extra.append(f"Poster text language: {language}.")
    return f"{' '.join(extra)}\nRequest:\n{request.strip()}"


def text_layers(brief: dict) -> list[tuple[str, str, str]]:
    """(field, role, text) for every brief field that becomes poster text."""
    return [(f, ROLE_OF[f], brief[f]) for f in ("headline", "subheading", "body", "date_time", "venue", "price",
                                                 "cta", "contact", "disclaimer") if (brief.get(f) or "").strip()]


def required_roles(brief: dict) -> list[str]:
    return sorted({role for _, role, _ in text_layers(brief)})
