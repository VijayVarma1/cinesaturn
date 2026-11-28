"""
Discrepancy and consistency analysis. Deterministic checks over the evidence register; nothing is reconciled
automatically. Each discrepancy has a stable fingerprint so a reviewer's resolution survives re-analysis.
"""

import hashlib
import re
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Project
from app.models.lfi import Discrepancy, EvidenceItem, LfiOutput
from app.models.project import utc_now
from app.services.discrepancy_engine import detect_timing_discrepancies
from app.core.logging import get_logger

_log = get_logger("lfi.discrepancies")

STOP = set("""a an and are as at be been by for from has have in into is it its of on or that the their there this
to was were which with will not no all any after before during between per than then also other such these those
may can could would should must shall""".split())
DATE_FORMATS = ["%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%d", "%d %B %Y", "%d %b %Y", "%B %d, %Y", "%b %d, %Y",
                "%d/%m/%y", "%d-%b-%Y", "%d-%b-%y"]
DATE_RE = re.compile(r"\b(\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{4}-\d{2}-\d{2}|\d{1,2}[ -](?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|"
                     r"Sep|Oct|Nov|Dec)[a-z]*[ -]\d{2,4}|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* "
                     r"\d{1,2}, \d{4})\b", re.IGNORECASE)
TAG_RE = re.compile(r"\b([A-Z]{1,4})-?(\d{2,5})([A-Z]?)\b")
NUMBER_RE = re.compile(r"\b\d+(?:[.,]\d+)?\s?(?:bar|barg|psi|°C|degC|kPa|MPa|m3|m³|kg|t|tonnes|%|mm|m|hours?|hrs?|"
                       r"minutes?|mins?|seconds?|L|litres?|liters?)\b|\b\d{1,2}:\d{2}\b", re.IGNORECASE)


def parse_date(text: str):
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text.strip().replace(".", "/") if fmt == "%d/%m/%Y" else text.strip(), fmt).date()
        except ValueError:
            continue
    return None


def keywords(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z][a-z\-]{3,}", (text or "").lower()) if w not in STOP}


def _fp(kind: str, ids: list[str], extra: str = "") -> str:
    return hashlib.sha1(f"{kind}|{','.join(sorted(ids))}|{extra}".encode()).hexdigest()


def _checks(items: list[EvidenceItem]) -> list[dict]:
    found: list[dict] = []
    live = [e for e in items if not e.superseded and e.status != "REJECTED"]
    by_cat: dict[str, list[EvidenceItem]] = {}
    for e in live:
        by_cat.setdefault(e.category, []).append(e)

    def add(kind, description, evidence, severity="review", details=None, extra=""):
        ids = [e.evidence_id for e in evidence]
        found.append({"fingerprint": _fp(kind, ids, extra), "kind": kind, "severity": severity,
                      "description": description, "evidence_ids": ids, "details": details or {}})

    # 1. missing chronology
    chronology = by_cat.get("chronology", [])
    if not chronology:
        add("missing_chronology", "No chronology / sequence of events was found. The incident sequence cannot be "
            "shown without it.", [], "blocking")
    elif len(chronology) < 3:
        add("thin_chronology", f"Only {len(chronology)} chronology event(s) were found; check for missing events.",
            chronology)

    # 2. conflicting incident dates (identity fields across documents and versus the chronology)
    stated = []
    for e in by_cat.get("identity", []):
        if "date" in str(e.attributes.get("field", "")).lower():
            for raw in DATE_RE.findall(e.statement):
                d = parse_date(raw)
                if d:
                    stated.append((d, e))
    distinct = {d for d, _ in stated}
    if len(distinct) > 1:
        add("date_conflict", "The documents state different incident dates: " +
            ", ".join(sorted(str(d) for d in distinct)) + ".", [e for _, e in stated], "blocking",
            {"dates": sorted(str(d) for d in distinct)})
    chrono_dates = set()
    for e in chronology:
        for raw in DATE_RE.findall(e.excerpt):
            d = parse_date(raw)
            if d:
                chrono_dates.add(d)
    if distinct and chrono_dates and not (distinct & chrono_dates):
        add("date_conflict", f"The stated incident date ({', '.join(sorted(map(str, distinct)))}) does not appear "
            f"in the chronology ({', '.join(sorted(map(str, chrono_dates)))}).", [e for _, e in stated] + chronology[:3],
            "blocking", extra="chronology")

    # 3. conflicting equipment tags (same base tag, different suffix) across sections
    tags: dict[str, dict[str, list[EvidenceItem]]] = {}
    for e in live:
        for prefix, number, suffix in TAG_RE.findall(e.excerpt):
            tags.setdefault(f"{prefix}-{number}", {}).setdefault(suffix, []).append(e)
    for base, variants in tags.items():
        if len(variants) > 1:
            evidence = [x for v in variants.values() for x in v][:8]
            add("equipment_conflict", f"Equipment {base} is referred to with different suffixes "
                f"({', '.join(base + s for s in sorted(variants))}). Confirm whether these are different items.",
                evidence, details={"variants": sorted(variants)}, extra=base)

    # 4. root causes without supporting evidence / 5. recommendations not linked to findings
    support = [e for c in ("chronology", "summary", "observation", "interview", "technical", "contributing_factor",
                           "conclusion", "barrier", "oms_failure", "consequence") for e in by_cat.get(c, [])]
    support_words = [keywords(e.statement) for e in support]
    for rc in by_cat.get("root_cause", []):
        words = keywords(rc.statement)
        if words and not any(len(words & w) >= 2 for w in support_words):
            add("unsupported_root_cause", f"Root cause {rc.evidence_id} is not supported by any observation, "
                "chronology or analysis statement in the evidence register.", [rc], "blocking")
    findings = [keywords(e.statement) for c in ("root_cause", "contributing_factor", "oms_failure", "barrier",
                                                "technical", "conclusion", "observation") for e in by_cat.get(c, [])]
    for rec in by_cat.get("recommendation", []):
        words = keywords(rec.statement)
        if words and not any(len(words & w) >= 2 for w in findings):
            add("unlinked_recommendation", f"Recommendation {rec.evidence_id} is not linked to any finding, cause or "
                "barrier in the evidence register.", [rec])

    # 6. statements whose source wording could not be located on a page
    unlocated = [e for e in live if e.page is None]
    if unlocated:
        add("unlocated_source", f"{len(unlocated)} statement(s) could not be traced to a page of the source document.",
            unlocated[:20], "blocking")

    # 7. summary figures absent from the detailed sections
    detail_text = " ".join(e.excerpt for c in ("chronology", "technical", "observation", "interview", "root_cause",
                                                 "consequence", "identity") for e in by_cat.get(c, [])).lower()
    for s in by_cat.get("summary", []):
        missing = [n for n in NUMBER_RE.findall(s.excerpt) if n.lower() not in detail_text]
        if missing and detail_text:
            add("summary_detail_mismatch", f"The summary states {', '.join(missing[:5])}, which does not appear in the "
                "detailed sections. Confirm which is correct.", [s], details={"values": missing[:10]}, extra=",".join(missing))

    # 8. documents that may describe different incidents (never merged)
    refs: dict[str, set[str]] = {}
    for e in by_cat.get("identity", []):
        field = str(e.attributes.get("field", "")).lower()
        if any(k in field for k in ("reference", "incident id", "number", "incident no")):
            refs.setdefault(e.document_id, set()).add(_norm_ref(str(e.attributes.get("value", ""))))
    flat = {r for v in refs.values() for r in v if r}
    if len(refs) > 1 and len(flat) > 1:
        add("different_incidents", "Documents carry different incident references (" + ", ".join(sorted(flat)) +
            "). They may describe different incidents and must not be combined.",
            [e for e in by_cat.get("identity", []) if e.document_id in refs], "blocking", {"references": sorted(flat)})
    return found


def _norm_ref(value: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", value.upper())


def analyse(db: Session, project: Project) -> dict:
    items = list(db.scalars(select(EvidenceItem).where(EvidenceItem.project_id == project.id)))
    found = _checks(items)
    # existing timing engine (expects its own chronology format); kept and reported as-is
    chronology = {"events": [{"event_id": e.evidence_id, "event_date": e.attributes.get("date"),
                              "event_time": e.attributes.get("time"), "event_description": e.excerpt,
                              "original_text": e.excerpt}
                             for e in items if e.category == "chronology" and not e.superseded]}
    try:
        timing = detect_timing_discrepancies(chronology, {"sections": {}})
        for d in timing.get("discrepancies", []):
            ids = [x for x in (d.get("source_event_ids") or d.get("event_ids") or []) if isinstance(x, str)]
            found.append({"fingerprint": _fp("timing", ids, str(d.get("description", ""))), "kind": "timing_conflict",
                          "severity": "review", "description": str(d.get("description") or d), "evidence_ids": ids,
                          "details": d})
    except Exception as exc:  # the legacy engine is report-specific; never let it block analysis
        _log.warning("Timing comparison skipped (%s)", type(exc).__name__)
        found.append({"fingerprint": _fp("timing_engine", [], type(exc).__name__), "kind": "analysis_note",
                      "severity": "review", "description": f"Timing comparison could not run on this layout ({type(exc).__name__}).",
                      "evidence_ids": [], "details": {}})
    existing = {d.fingerprint: d for d in db.scalars(select(Discrepancy).where(Discrepancy.project_id == project.id))}
    fingerprints = set()
    for f in found:
        fingerprints.add(f["fingerprint"])
        d = existing.get(f["fingerprint"])
        if d is None:
            db.add(Discrepancy(project_id=project.id, **f))
        else:
            d.still_detected = True
            d.description, d.evidence_ids, d.details, d.severity = f["description"], f["evidence_ids"], f["details"], f["severity"]
    for fp, d in existing.items():
        if fp not in fingerprints:
            d.still_detected = False
    # remember that the analysis ran: a consistent report finds nothing, and "no rows" must not read as "never run"
    marker = db.scalars(select(LfiOutput).where(LfiOutput.project_id == project.id, LfiOutput.kind == "analysis")).first()
    run = {"last_run": utc_now().isoformat(), "found": len(found), "evidence_items": len(items)}
    if marker is None:
        db.add(LfiOutput(project_id=project.id, kind="analysis", version=1, status="draft", source="generated",
                         content=run, approval={}, note="Discrepancy analysis run"))
    else:
        marker.content = {**run, "runs": int((marker.content or {}).get("runs", 1)) + 1}
    db.commit()
    return summary(db, project)


def analysis_run(db: Session, project: Project) -> bool:
    """True once the discrepancy analysis has run for this project (projects analysed before the marker existed
    are recognised by their discrepancy rows)."""
    return (db.scalars(select(LfiOutput.id).where(LfiOutput.project_id == project.id,
                                                   LfiOutput.kind == "analysis")).first() is not None
            or db.scalars(select(Discrepancy.id).where(Discrepancy.project_id == project.id)).first() is not None)


def summary(db: Session, project: Project) -> dict:
    rows = list(db.scalars(select(Discrepancy).where(Discrepancy.project_id == project.id).order_by(Discrepancy.id)))
    open_ = [d for d in rows if d.status == "open" and d.still_detected]
    return {"open": len(open_), "blocking_open": sum(1 for d in open_ if d.severity == "blocking"),
            "items": [{"id": d.id, "kind": d.kind, "severity": d.severity, "description": d.description,
                       "evidence_ids": d.evidence_ids, "details": d.details, "status": d.status,
                       "resolution": d.resolution, "still_detected": d.still_detected,
                       "resolved_at": d.resolved_at} for d in rows]}


def resolve(db: Session, project: Project, discrepancy_id: int, status: str, note: str) -> Discrepancy:
    d = db.get(Discrepancy, discrepancy_id)
    if d is None or d.project_id != project.id:
        raise LookupError("Discrepancy not found.")
    if status not in ("resolved", "dismissed", "open"):
        raise ValueError("status must be resolved, dismissed or open")
    if status != "open" and len(note.strip()) < 5:
        raise ValueError("Explain the resolution (at least a short sentence).")
    d.status, d.resolution = status, note.strip()[:4000]
    d.resolved_at = utc_now() if status != "open" else None
    db.commit()
    db.refresh(d)
    return d
