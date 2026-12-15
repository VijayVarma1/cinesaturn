"""
Engine registry and language routing.

config/voice_engines.json (shipped with the program) lists each engine and Cinesaturn's
MEASURED status per language (from docs/voice-studio/MODEL_EVALUATION.md):
    supported     passed the benchmark (intelligible, right language, identity kept) and human listening where noted
    experimental  works but with measured weaknesses; shown with a warning
    unsupported   failed or refused; never offered
    untested      not measured; never offered
Only supported/experimental languages are offered. Routing picks the engine named in "routing" for a language;
another engine is used only if the user allowed fallback AND it is supported/experimental for that language.
There is no cloud engine.
"""
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from app.core.config import BACKEND_DIR, CONFIG_DIR

OFFERED = ("supported", "experimental")
NAMES = {"en": "English", "hi": "Hindi", "gu": "Gujarati", "mr": "Marathi", "bn": "Bengali", "ta": "Tamil",
         "te": "Telugu", "kn": "Kannada", "ml": "Malayalam", "pa": "Punjabi", "or": "Odia", "as": "Assamese",
         "zh": "Chinese", "ja": "Japanese", "ko": "Korean", "de": "German", "fr": "French", "ru": "Russian",
         "pt": "Portuguese", "es": "Spanish", "it": "Italian"}


class RoutingError(Exception):
    def __init__(self, message: str, status: int = 422, code: str = "language_unavailable"):
        super().__init__(message)
        self.message, self.status, self.code = message, status, code


def _file() -> Path:
    """The measured matrix ships with Cinesaturn (config/voice_engines.json in the program folder) so an upgrade always
    brings the latest measurements. A deliberate local override can be placed in the settings folder as
    voice_engines.override.json (e.g. after re-running the benchmark on another machine)."""
    override = CONFIG_DIR / "voice_engines.override.json"
    return override if override.exists() else BACKEND_DIR / "config" / "voice_engines.json"


@lru_cache(maxsize=1)
def config() -> dict:
    try:
        return json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"engines": [], "routing": {}}


def engines() -> list[dict]:
    return [e for e in config().get("engines", []) if not e.get("test_only")] + _test_engines()


def _test_engines() -> list[dict]:
    import os
    if os.environ.get("CINEFORGE_VOICE_TEST_ENGINE") == "1":
        return [{"id": "fake-test-engine", "label": "Test engine (not speech)", "env": "__backend__", "cpu": True,
                 "gpu": False, "test_only": True, "languages": {"en": "supported", "hi": "supported", "gu": "experimental"},
                 "licence": "n/a"}]
    return []


def engine(engine_id: str) -> dict:
    e = next((x for x in engines() if x["id"] == engine_id), None)
    if e is None:
        raise RoutingError(f"Unknown voice engine '{engine_id}'.", 404, "unknown_engine")
    return e


def language_matrix() -> dict:
    """{lang: {"name", "status" (best over engines), "engines": {engine: status}, "default_engine"}}"""
    out: dict[str, dict] = {}
    rank = {"supported": 3, "experimental": 2, "unsupported": 1, "untested": 0}
    routing = config().get("routing", {})
    for e in engines():
        for lang, st in (e.get("languages") or {}).items():
            row = out.setdefault(lang, {"name": NAMES.get(lang, lang), "status": "untested", "engines": {},
                                        "default_engine": routing.get(lang), "notes": (config().get("notes") or {}).get(lang, "")})
            row["engines"][e["id"]] = st
            if rank.get(st, 0) > rank.get(row["status"], 0):
                row["status"] = st
    for lang, row in out.items():
        if not row["default_engine"]:
            best = sorted(row["engines"].items(), key=lambda kv: -rank.get(kv[1], 0))
            row["default_engine"] = best[0][0] if best and best[0][1] in OFFERED else None
    return out


def offered_languages() -> dict:
    return {k: v for k, v in language_matrix().items() if v["status"] in OFFERED}


def route(language: str, engine_id: str | None = None, allow_fallback: bool = False) -> tuple[dict, str]:
    """-> (engine, status). Never returns an engine whose measured status for the language is not offered."""
    row = language_matrix().get(language)
    if row is None or row["status"] not in OFFERED:
        raise RoutingError(f"{NAMES.get(language, language)} is not available: no installed engine passed Cinesaturn's "
                           "tests for it.")
    if engine_id:
        st = row["engines"].get(engine_id)
        if st in OFFERED:
            return engine(engine_id), st
        if not allow_fallback:
            raise RoutingError(f"{engine(engine_id).get('label', engine_id)} is not validated for {row['name']}.")
    eid = row["default_engine"]
    if not eid:
        raise RoutingError(f"No engine is validated for {row['name']}.")
    return engine(eid), row["engines"][eid]


def compatibility(reference_languages: list[str]) -> dict:
    """For each engine: which target languages a profile with these references can be generated in."""
    out = {}
    for e in engines():
        langs = [lang for lang, st in (e.get("languages") or {}).items() if st in OFFERED]
        out[e["id"]] = {"label": e.get("label", e["id"]), "has_reference": bool(reference_languages),
                        "languages": langs}
    return out


_SCRIPTS = (("gu", re.compile(r"[઀-૿]")), ("hi", re.compile(r"[ऀ-ॿ]")),
            ("bn", re.compile(r"[ঀ-৿]")), ("pa", re.compile(r"[਀-੿]")),
            ("ta", re.compile(r"[஀-௿]")), ("te", re.compile(r"[ఀ-౿]")),
            ("kn", re.compile(r"[ಀ-೿]")), ("ml", re.compile(r"[ഀ-ൿ]")),
            ("or", re.compile(r"[଀-୿]")))


def detect_language(text: str) -> dict:
    """Script-based guess (optional helper; the user's choice always wins). Devanagari is reported as Hindi, but
    may be Marathi or another language - the UI says so. Mixed scripts are reported as code-switched."""
    t = unicodedata.normalize("NFC", text or "")
    counts = {code: len(rx.findall(t)) for code, rx in _SCRIPTS}
    latin = len(re.findall(r"[A-Za-z]", t))
    indic = {k: v for k, v in counts.items() if v}
    if not indic and not latin:
        return {"language": None, "mixed": False, "confidence": "none"}
    if not indic:
        return {"language": "en", "mixed": False, "confidence": "script", "note": "Latin script; assumed English"}
    main = max(indic, key=indic.get)
    total = sum(indic.values()) + latin
    return {"language": main, "mixed": latin > 0 or len(indic) > 1, "latin_share": round(latin / total, 2),
            "confidence": "script", "note": "Devanagari may also be Marathi or Nepali" if main == "hi" else ""}


def reload() -> None:
    config.cache_clear()
