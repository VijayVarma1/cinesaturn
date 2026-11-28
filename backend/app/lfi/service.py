"""
Industrial Safety LFI domain service.

Review -> intelligence record -> learning narrative -> production plan for the SHARED engines.

Trust rules
- Nothing becomes VERIFIED without a person. AI output is a proposal (origin 'ai').
- The intelligence record is built from VERIFIED evidence only; what is missing is listed as unknown.
- Every approval stores a snapshot hash of the documents and evidence it rests on. Any later change to a
  document version or to evidence makes that approval stale, which propagates downstream (narrative -> plan ->
  screenplay -> storyboard ...) through the shared engines' existing "is current" checks.
- The learning narrative may only state facts that cite evidence in the approved record.
"""

import hashlib
import json
import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.lfi import discrepancies, documents
from app.models import DirectorOutput, Project
from app.models.lfi import Discrepancy, EvidenceItem, LfiOutput
from app.models.project import utc_now

LFI_DOMAIN = "industrial_safety_lfi"
NARRATIVE_TASK = "lfi_narrative"
SECTION_ORDER = [("identity", "Incident identity"), ("consequence", "Actual and potential consequences"),
                 ("summary", "Summary"), ("chronology", "Chronology"), ("observation", "Observations"),
                 ("interview", "Interview findings"), ("technical", "Technical findings"),
                 ("conclusion", "Narrative conclusions"), ("root_cause", "Formal root causes"),
                 ("contributing_factor", "Contributing factors"), ("oms_failure", "OMS failures"),
                 ("barrier", "Failed or missing barriers"), ("recommendation", "Recommendations"),
                 ("lesson", "Lessons stated in the report"), ("attachment", "Attachments")]
STATEMENT_KINDS = ["fact", "explanation", "barrier", "lesson", "recommendation", "illustrative"]
CITED_KINDS = {"fact", "explanation", "barrier", "recommendation"}
BLAME = re.compile(r"\b(blame[ds]?|careless(?:ly|ness)?|negligen(?:t|ce)|reckless(?:ly)?|lazy|incompeten(?:t|ce)|"
                   r"stupid|should have known|fault of|his fault|her fault|their fault)\b", re.IGNORECASE)
SENSATIONAL = re.compile(r"\b(horrific|horrifying|tragic|tragedy|shocking|gruesome|nightmare|devastating|"
                         r"catastrophic|terrifying|carnage|bloody|agoni[sz]ing|screaming)\b", re.IGNORECASE)
NUMBER_TOKEN = re.compile(  # times, any figure with a unit (even "9 bar"), and multi-digit figures
    r"\b\d{1,2}:\d{2}\b|\b\d+(?:[.,]\d+)?(?=\s?(?:bar|barg|psi|kpa|mpa|°c|degc|%|mm|cm|m|km|kg|t|tonnes|l|litres|liters|m3|hours?|hrs?|minutes?|mins?|seconds?|secs?|days?|metres?|meters?|feet|ft)\b)|\b\d{2,}(?:[.,]\d+)?\b",
    re.IGNORECASE)


class LfiError(Exception):
    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def is_lfi(project: Project) -> bool:
    from app.workflows.registry import get_workflow

    wf = get_workflow(project.workflow_id)
    return bool(wf and getattr(wf, "domain", None) == LFI_DOMAIN)


def require_lfi(project: Project) -> None:
    if not is_lfi(project):
        raise LfiError("This is not an Industrial Safety LFI project.", 409)


def _audit(e: EvidenceItem, action: str, note: str = "", **extra) -> None:
    e.history = [*(e.history or []), {"at": utc_now().isoformat(), "action": action, "by": "reviewer",
                                     **({"note": note} if note else {}), **extra}]


# ---------------------------------------------------------------- evidence review

def evidence(db: Session, project: Project) -> list[EvidenceItem]:
    return list(db.scalars(select(EvidenceItem).where(EvidenceItem.project_id == project.id)
                           .order_by(EvidenceItem.category, EvidenceItem.page, EvidenceItem.id)))


def _item(db: Session, project: Project, evidence_id: str) -> EvidenceItem:
    e = db.scalars(select(EvidenceItem).where(EvidenceItem.project_id == project.id,
                                              EvidenceItem.evidence_id == evidence_id)).first()
    if e is None:
        raise LfiError("Evidence not found.", 404)
    return e


def review(db: Session, project: Project, evidence_id: str, action: str, comment: str = "",
           statement: str | None = None, evidence_type: str | None = None) -> EvidenceItem:
    from app.lfi.extraction import EVIDENCE_TYPES

    e = _item(db, project, evidence_id)
    if e.superseded and action == "verify":
        raise LfiError("This evidence comes from a superseded document version and cannot be verified.")
    comment = (comment or "").strip()
    if action == "verify":
        e.status = "VERIFIED"
    elif action == "reject":
        if len(comment) < 3:
            raise LfiError("Say why the evidence is rejected (reviewer comment).", 422)
        e.status = "REJECTED"
    elif action == "reset":
        e.status = "UNVERIFIED"
    elif action == "edit":
        if statement is not None and len(statement.strip()) < 3:
            raise LfiError("The statement cannot be empty.", 422)
        if evidence_type is not None and evidence_type not in EVIDENCE_TYPES:
            raise LfiError(f"Evidence type must be one of {', '.join(EVIDENCE_TYPES)}.", 422)
        before = {"statement": e.statement, "evidence_type": e.evidence_type}
        e.statement = (statement or e.statement).strip()[:2000]
        e.evidence_type = evidence_type or e.evidence_type
        e.attributes = {**(e.attributes or {}), "edited_by_reviewer": True}
        e.status = "UNVERIFIED"   # an edited statement must be checked against the source again
        _audit(e, "edited", comment, before=before)
    elif action == "comment":
        pass
    else:
        raise LfiError("Unknown action.", 422)
    if comment:
        e.reviewer_comment = comment[:4000]
    if action != "edit":
        _audit(e, {"verify": "verified", "reject": "rejected", "reset": "reset to unverified",
                   "comment": "commented"}[action], comment)
    db.commit()
    db.refresh(e)
    return e


def add_manual(db: Session, project: Project, data: dict) -> EvidenceItem:
    """A reviewer may add evidence, but only with an excerpt that is verbatim on a page of a current document."""
    from app.lfi.extraction import CATEGORIES, EVIDENCE_TYPES, _evidence_id, _norm

    if data.get("evidence_type") not in EVIDENCE_TYPES or data.get("category") not in CATEGORIES:
        raise LfiError("Unknown evidence type or category.", 422)
    doc = next((d for d in documents.lfi_documents(db, project, False) if d.document_id == data.get("document_id")), None)
    if doc is None:
        raise LfiError("Choose a current (not superseded) document.", 422)
    page = documents.page_text(db, project, doc.document_id, int(data.get("page") or 0))
    excerpt = _norm(data.get("excerpt", ""))
    if len(excerpt) < 12 or excerpt.casefold() not in _norm(page.get("text", "")).casefold():
        raise LfiError("The excerpt must be copied exactly from that page of the document.", 422)
    eid = _evidence_id(doc.sha256 or doc.document_id, data["category"], excerpt)
    if db.scalars(select(EvidenceItem).where(EvidenceItem.project_id == project.id, EvidenceItem.evidence_id == eid)).first():
        raise LfiError(f"This evidence already exists ({eid}).", 409)
    e = EvidenceItem(project_id=project.id, evidence_id=eid, document_id=doc.document_id, page=page["page"],
                     locator=f"page {page['page']}", excerpt=excerpt, statement=_norm(data.get("statement") or excerpt)[:2000],
                     evidence_type=data["evidence_type"], category=data["category"], origin="reviewer",
                     status="UNVERIFIED", confidence=None, attributes={}, extraction_version="manual", history=[])
    _audit(e, "added by reviewer", data.get("comment", ""))
    db.add(e)
    db.commit()
    db.refresh(e)
    return e


def serialize_evidence(e: EvidenceItem, filenames: dict[str, str]) -> dict:
    return {"evidence_id": e.evidence_id, "document_id": e.document_id, "filename": filenames.get(e.document_id, ""),
            "page": e.page, "locator": e.locator, "excerpt": e.excerpt, "statement": e.statement,
            "evidence_type": e.evidence_type, "category": e.category, "origin": e.origin, "status": e.status,
            "confidence": e.confidence, "reviewer_comment": e.reviewer_comment, "attributes": e.attributes,
            "superseded": e.superseded, "history": e.history, "created_at": e.created_at, "updated_at": e.updated_at}


# ---------------------------------------------------------------- snapshots / currency

def snapshot(db: Session, project: Project) -> str:
    docs = [(d.document_id, d.sha256, d.superseded_by) for d in documents.lfi_documents(db, project)]
    ev = [(e.evidence_id, e.status, e.statement, e.evidence_type, e.superseded) for e in evidence(db, project)]
    return hashlib.sha256(json.dumps([sorted(docs, key=str), sorted(ev)], default=str).encode()).hexdigest()


def _outputs(db: Session, project: Project, kind: str) -> list[LfiOutput]:
    return list(db.scalars(select(LfiOutput).where(LfiOutput.project_id == project.id, LfiOutput.kind == kind)
                           .order_by(LfiOutput.version.desc())))


def approved_record(db: Session, project: Project, current_only: bool = True) -> LfiOutput | None:
    rec = next((o for o in _outputs(db, project, "intelligence") if o.status == "approved"), None)
    if rec is None or (current_only and rec.snapshot != snapshot(db, project)):
        return None
    return rec


def approved_narrative(db: Session, project: Project) -> LfiOutput | None:
    rec = approved_record(db, project)
    nar = next((o for o in _outputs(db, project, "narrative") if o.status == "approved"), None)
    if rec is None or nar is None or nar.based_on_id != rec.id:
        return None
    return nar


def _new(db: Session, project: Project, kind: str, content: dict, source: str, note: str = "",
         based_on: int | None = None, snap: str = "", job_id: str | None = None) -> LfiOutput:
    number = (db.scalar(select(func.max(LfiOutput.version)).where(LfiOutput.project_id == project.id,
                                                                  LfiOutput.kind == kind)) or 0) + 1
    o = LfiOutput(project_id=project.id, kind=kind, version=number, status="draft", based_on_id=based_on, source=source,
                  snapshot=snap, job_id=job_id, content=content, approval={}, note=note[:1000])
    db.add(o)
    db.commit()
    db.refresh(o)
    return o


# ---------------------------------------------------------------- incident intelligence

def build_record(db: Session, project: Project) -> LfiOutput:
    items = [e for e in evidence(db, project) if not e.superseded]
    docs = {d.document_id: d for d in documents.lfi_documents(db, project)}
    verified = [e for e in items if e.status == "VERIFIED"]
    if not verified:
        raise LfiError("Verify at least one piece of evidence before building the incident intelligence record.")

    def card(e: EvidenceItem) -> dict:
        return {"evidence_id": e.evidence_id, "statement": e.statement, "excerpt": e.excerpt, "page": e.page,
                "document_id": e.document_id, "filename": docs[e.document_id].original_filename if e.document_id in docs else "",
                "evidence_type": e.evidence_type, "origin": e.origin,
                "basis": {"report": "stated in the report", "ai": "AI-proposed, verified by reviewer",
                          "reviewer": "added by reviewer from the source"}[e.origin],
                "attributes": e.attributes, "reviewer_comment": e.reviewer_comment}

    sections = {}
    for key, _ in SECTION_ORDER:
        cards = [card(e) for e in verified if e.category == key]
        if key == "chronology":
            cards.sort(key=lambda c: (str(c["attributes"].get("date") or ""), str(c["attributes"].get("time") or ""),
                                      c["page"] or 0))
        sections[key] = cards
    unknowns = [f"No verified {label.lower()}." for key, label in SECTION_ORDER
                if key in ("chronology", "root_cause", "consequence", "barrier", "recommendation") and not sections[key]]
    pending = [e.evidence_id for e in items if e.status == "UNVERIFIED"]
    content = {"sections": sections, "unknowns": unknowns,
               "documents": [{"document_id": d.document_id, "filename": d.original_filename, "sha256": d.sha256,
                              "version": d.doc_version, "superseded": bool(d.superseded_by)} for d in docs.values()],
               "counts": {"verified": len(verified), "rejected": sum(1 for e in items if e.status == "REJECTED"),
                          "unverified": len(pending), "ai_proposed_verified": sum(1 for e in verified if e.origin == "ai")},
               "reviewer_summary": "", "reviewer_notes": ""}
    prev = next(iter(_outputs(db, project, "intelligence")), None)
    if prev is not None and prev.content.get("reviewer_summary"):
        content["reviewer_summary"], content["reviewer_notes"] = prev.content["reviewer_summary"], prev.content.get("reviewer_notes", "")
    return _new(db, project, "intelligence", content, "generated", "Built from verified evidence", snap=snapshot(db, project))


def edit_record(db: Session, project: Project, record_id: int, summary_text: str, notes: str) -> LfiOutput:
    base = db.get(LfiOutput, record_id)
    if base is None or base.project_id != project.id or base.kind != "intelligence":
        raise LfiError("Record not found.", 404)
    content = {**base.content, "reviewer_summary": summary_text.strip()[:6000], "reviewer_notes": notes.strip()[:6000]}
    return _new(db, project, "intelligence", content, "edit", "Reviewer summary edited", snap=base.snapshot)


def record_checks(db: Session, project: Project, rec: LfiOutput) -> dict:
    errors, warnings = [], []
    if rec.snapshot != snapshot(db, project):
        errors.append("Documents or evidence changed since this record was built. Rebuild it.")
    pending = [e.evidence_id for e in evidence(db, project) if not e.superseded and e.status == "UNVERIFIED"]
    if pending:
        errors.append(f"{len(pending)} evidence item(s) are still unverified. Verify or reject every item first.")
    open_d = [d for d in db.scalars(select(Discrepancy).where(Discrepancy.project_id == project.id,
                                                             Discrepancy.status == "open", Discrepancy.still_detected))]
    if open_d:
        errors.append(f"{len(open_d)} discrepancy(ies) are open. Resolve or dismiss each one with a note.")
    if not discrepancies.analysis_run(db, project):
        errors.append("Run the discrepancy analysis before approval.")
    warnings += [f"Unknown: {u}" for u in rec.content.get("unknowns", [])]
    if rec.content["counts"].get("ai_proposed_verified"):
        warnings.append(f"{rec.content['counts']['ai_proposed_verified']} verified item(s) were proposed by AI.")
    return {"errors": errors, "warnings": warnings}


def approve_record(db: Session, project: Project, record_id: int, acknowledge: bool, note: str) -> LfiOutput:
    rec = db.get(LfiOutput, record_id)
    if rec is None or rec.project_id != project.id or rec.kind != "intelligence":
        raise LfiError("Record not found.", 404)
    if rec.status != "draft":
        raise LfiError("Only a draft record can be approved.")
    checks = record_checks(db, project, rec)
    if checks["errors"]:
        raise LfiError("Cannot approve: " + " ".join(checks["errors"]))
    if checks["warnings"] and not acknowledge:
        raise LfiError(f"The record has {len(checks['warnings'])} warning(s). Review and acknowledge them.", 428)
    for other in _outputs(db, project, "intelligence"):
        if other.status == "approved":
            other.status = "superseded"
    rec.status, rec.approved_at = "approved", utc_now()
    rec.approval = {"by": "reviewer", "note": note.strip()[:2000], "warnings_acknowledged": checks["warnings"],
                    "snapshot": rec.snapshot}
    db.commit()
    db.refresh(rec)
    return rec


# ---------------------------------------------------------------- learning narrative

def _record_ids(rec: LfiOutput) -> dict[str, dict]:
    return {c["evidence_id"]: c for cards in rec.content["sections"].values() for c in cards}


def validate_narrative(rec: LfiOutput, content: dict) -> dict:
    errors, warnings = [], []
    known = _record_ids(rec)
    chrono_order = {c["evidence_id"]: i for i, c in enumerate(rec.content["sections"].get("chronology", []))}
    last = -1
    for s in content.get("sections", []):
        for st in s.get("statements", []):
            kind, text, ids = st.get("kind"), st.get("text", ""), st.get("evidence_ids", [])
            label = f"'{text[:60]}…'" if len(text) > 60 else f"'{text}'"
            if kind not in STATEMENT_KINDS:
                errors.append(f"{label}: unknown statement kind '{kind}'.")
            unknown = [i for i in ids if i not in known]
            if unknown:
                errors.append(f"{label}: cites evidence not in the approved record ({', '.join(unknown[:3])}).")
            if kind in CITED_KINDS and not ids:
                errors.append(f"{label}: a {kind} statement must cite verified evidence.")
            if kind == "recommendation" and ids and not any(known.get(i, {}).get("evidence_type") == "RECOMMENDATION" for i in ids):
                errors.append(f"{label}: recommendations must cite a recommendation from the report.")
            if kind == "explanation" and ids and not any(known.get(i, {}).get("evidence_type") in ("ROOT_CAUSE", "ANALYSIS",
                                                                                                    "OBSERVATION", "INTERVIEW") for i in ids):
                warnings.append(f"{label}: explains 'why' but cites only factual sequence evidence.")
            if kind == "illustrative" and ids:
                warnings.append(f"{label}: illustrative context should not cite evidence (it is not a finding).")
            if BLAME.search(text):
                errors.append(f"{label}: assigns blame to people. Describe actions and conditions instead.")
            if SENSATIONAL.search(text):
                warnings.append(f"{label}: sensational wording. Keep the tone factual.")
            positions = [chrono_order[i] for i in ids if i in chrono_order]
            if kind == "fact" and positions:
                if min(positions) < last:
                    warnings.append(f"{label}: is out of chronological order.")
                last = max(last, max(positions))
            nums = set(NUMBER_TOKEN.findall(text))
            cited_text = " ".join(known[i]["excerpt"] + " " + known[i]["statement"] for i in ids if i in known)
            missing = [n for n in nums if n not in cited_text]
            if kind in CITED_KINDS and missing:
                errors.append(f"{label}: states {', '.join(missing[:3])}, which is not in the cited evidence.")
    if not any(st.get("kind") == "lesson" for s in content.get("sections", []) for st in s.get("statements", [])) \
            and not content.get("learning_points"):
        warnings.append("No lessons learned are stated.")
    return {"errors": errors, "warnings": warnings}


def draft_narrative(db: Session, project: Project) -> LfiOutput:
    """Deterministic draft: verified statements, verbatim, in a learning structure. A writer can then edit it."""
    rec = approved_record(db, project)
    if rec is None:
        raise LfiError("Approve a current incident intelligence record first.")
    secs = rec.content["sections"]

    def st(cards, kind):
        return [{"text": c["statement"], "kind": kind, "evidence_ids": [c["evidence_id"]]} for c in cards]

    sections = [
        {"heading": "Context", "purpose": "context", "statements": st(secs["identity"][:4], "fact") + st(secs["consequence"], "fact")},
        {"heading": "What happened", "purpose": "what_happened",
         "statements": st(secs["chronology"], "fact") or st(secs["summary"], "fact")},
        {"heading": "Why it happened", "purpose": "why",
         "statements": st(secs["root_cause"] + secs["conclusion"] + secs["contributing_factor"], "explanation")},
        {"heading": "Barriers", "purpose": "barriers", "statements": st(secs["barrier"] + secs["oms_failure"], "barrier")},
        {"heading": "What we must do", "purpose": "recommendations", "statements": st(secs["recommendation"], "recommendation")},
        {"heading": "Lessons", "purpose": "lessons", "statements": st(secs["lesson"], "lesson")},
    ]
    sections = [s for s in sections if s["statements"]]
    content = {"title": project.title, "sections": sections,
               "learning_points": [{"text": c["statement"], "evidence_ids": [c["evidence_id"]]} for c in secs["lesson"]],
               "disclosure": "Scenes are illustrative reconstructions based on verified investigation findings. "
                             "They are not incident footage."}
    for i, s in enumerate(content["sections"], 1):
        s["id"] = f"N{i}"
    return _new(db, project, "narrative", content, "generated", f"Drafted from record v{rec.version}", based_on=rec.id)


NARRATIVE_SCHEMA = {"type": "object", "properties": {
    "title": {"type": "string"},
    "sections": {"type": "array", "minItems": 3, "maxItems": 8, "items": {"type": "object", "properties": {
        "heading": {"type": "string"},
        "purpose": {"type": "string", "enum": ["context", "what_happened", "why", "barriers", "recommendations", "lessons"]},
        "statements": {"type": "array", "minItems": 1, "maxItems": 12, "items": {"type": "object", "properties": {
            "text": {"type": "string"}, "kind": {"type": "string", "enum": STATEMENT_KINDS},
            "evidence_ids": {"type": "array", "items": {"type": "string"}}},
            "required": ["text", "kind", "evidence_ids"]}}},
        "required": ["heading", "purpose", "statements"]}},
    "learning_points": {"type": "array", "maxItems": 6, "items": {"type": "object", "properties": {
        "text": {"type": "string"}, "evidence_ids": {"type": "array", "items": {"type": "string"}}},
        "required": ["text", "evidence_ids"]}}},
    "required": ["title", "sections", "learning_points"]}
NARRATIVE_SYSTEM = (
    "You write a learning narrative for a safety film from an APPROVED incident record. Use ONLY the numbered "
    "evidence given. Every fact, explanation, barrier and recommendation statement MUST cite the evidence IDs it "
    "rests on, and must not add numbers, times, names, equipment or causes that the cited evidence does not contain. "
    "Keep the actual sequence of events. Explain why it happened only where root-cause or analysis evidence says so. "
    "Never blame individuals; describe actions, conditions and barriers. No sensational or graphic language; never "
    "dramatise injuries or deaths. Use kind 'illustrative' (no citations) only for neutral scene-setting.")


def start_ai_narrative(db: Session, project: Project) -> str:
    from app.ai.jobs import create_text_job

    rec = approved_record(db, project)
    if rec is None:
        raise LfiError("Approve a current incident intelligence record first.")
    lines, budget = [], 14000
    for key, label in SECTION_ORDER:
        cards = rec.content["sections"].get(key, [])
        if not cards:
            continue
        lines.append(f"## {label}")
        for c in cards[:30]:
            lines.append(f"[{c['evidence_id']}] ({c['evidence_type']}) {c['statement'][:300]}")
    text = "\n".join(lines)[:budget]
    unknowns = "\n".join(rec.content.get("unknowns", []))
    job = create_text_job(db, task=NARRATIVE_TASK, system=NARRATIVE_SYSTEM, json_schema=NARRATIVE_SCHEMA,
                          project_id=project.id,
                          prompt=f"Incident record v{rec.version} (verified evidence only):\n{text}\n\nKnown unknowns "
                                 f"(do not fill these in):\n{unknowns or 'none'}\n\nWrite the learning narrative.",
                          metadata={"lfi": {"record_id": rec.id}})
    return job.id


def store_ai_narrative(db: Session, project: Project, job) -> LfiOutput | None:
    rec_id = (job.request or {}).get("metadata", {}).get("lfi", {}).get("record_id")
    if job.status != "succeeded" or not isinstance(job.result_json, dict) or rec_id is None:
        return None
    content = {**job.result_json, "disclosure": "Scenes are illustrative reconstructions based on verified "
                                                "investigation findings. They are not incident footage."}
    for i, s in enumerate(content.get("sections", []), 1):
        s["id"] = f"N{i}"
    return _new(db, project, "narrative", content, "ai", f"AI draft by {job.model_id}", based_on=rec_id, job_id=job.id)


def edit_narrative(db: Session, project: Project, narrative_id: int, content: dict, note: str) -> LfiOutput:
    base = db.get(LfiOutput, narrative_id)
    if base is None or base.project_id != project.id or base.kind != "narrative":
        raise LfiError("Narrative not found.", 404)
    if not isinstance(content.get("sections"), list) or not content["sections"]:
        raise LfiError("A narrative needs at least one section.", 422)
    for i, s in enumerate(content["sections"], 1):
        s["id"] = s.get("id") or f"N{i}"
        if not isinstance(s.get("statements"), list):
            raise LfiError("Each section needs a list of statements.", 422)
    return _new(db, project, "narrative", content, "edit", note or "Edited", based_on=base.based_on_id)


def approve_narrative(db: Session, project: Project, narrative_id: int, acknowledge: bool, note: str) -> LfiOutput:
    nar = db.get(LfiOutput, narrative_id)
    if nar is None or nar.project_id != project.id or nar.kind != "narrative":
        raise LfiError("Narrative not found.", 404)
    rec = approved_record(db, project)
    if rec is None or nar.based_on_id != rec.id:
        raise LfiError("This narrative is not based on the current approved incident record.")
    if nar.status != "draft":
        raise LfiError("Only a draft narrative can be approved.")
    checks = validate_narrative(rec, nar.content)
    if checks["errors"]:
        raise LfiError("Cannot approve: " + " ".join(checks["errors"][:5]))
    if checks["warnings"] and not acknowledge:
        raise LfiError(f"The narrative has {len(checks['warnings'])} warning(s). Review and acknowledge them.", 428)
    for other in _outputs(db, project, "narrative"):
        if other.status == "approved":
            other.status = "superseded"
    nar.status, nar.approved_at = "approved", utc_now()
    nar.approval = {"by": "reviewer", "note": note.strip()[:2000], "warnings_acknowledged": checks["warnings"],
                    "record_id": rec.id, "record_version": rec.version}
    db.commit()
    derive_plan(db, project)
    db.refresh(nar)
    return nar


# ---------------------------------------------------------------- bridge to the shared engines

def _duration_seconds(brief) -> int:
    raw = str((brief.data if brief else {}).get("duration", "")).lower()
    m = re.search(r"(\d+(?:\.\d+)?)\s*(min|minute|sec|second|s\b)", raw)
    if not m:
        return 180
    value = float(m.group(1))
    return int(value * 60) if m.group(2).startswith("min") else int(value)


def derive_plan(db: Session, project: Project) -> DirectorOutput | None:
    """Turn the approved narrative into a production plan for the shared screenplay/storyboard engines.
    Mechanical (no AI): scenes = narrative sections, narration from the narrative, generic role holders only."""
    from app.director.schemas import ProductionPlan
    from app.director.service import approved_brief

    nar = approved_narrative(db, project)
    brief = approved_brief(db, project)
    if nar is None or brief is None:
        return None
    rec = db.get(LfiOutput, nar.based_on_id)
    known = _record_ids(rec)
    # a card's category is the record section it sits in (cards carry no "category" field)
    section_of = {c["evidence_id"]: name for name, cards in rec.content["sections"].items() for c in cards}
    site = next((c["attributes"].get("value") for c in rec.content["sections"]["identity"]
                 if any(k in str(c["attributes"].get("field", "")).lower() for k in ("site", "location", "plant"))), None)
    total = _duration_seconds(brief)
    sections = nar.content["sections"]
    weights = [max(1, len(s["statements"])) for s in sections]
    scenes = []
    for n, (s, w) in enumerate(zip(sections, weights), 1):
        facts = [st for st in s["statements"] if st["kind"] != "illustrative"]
        ids = sorted({i for st in s["statements"] for i in st.get("evidence_ids", [])})
        people = any(section_of.get(i) in ("chronology", "observation", "interview") for i in ids)
        scenes.append({
            "number": n, "title": s["heading"][:120],
            "purpose": (f"{s.get('purpose', '')}: " + " ".join(st["text"] for st in facts))[:400],
            "duration_seconds": max(5, round(total * w / sum(weights))),
            "setting": (f"Illustrative reconstruction of the work area at {site}" if site else
                        "Illustrative reconstruction of the work area")[:300],
            "characters": ["Operator"] if people and s.get("purpose") in ("what_happened", "barriers") else [],
            "visual_notes": ("ILLUSTRATIVE ONLY. Show only what the cited evidence states; use diagrams/text cards for "
                             "barriers and lessons. Evidence: " + ", ".join(ids))[:600],
            "audio_notes": "Narration: the approved learning narrative for this section, without additions."[:400],
            "lfi_evidence_ids": ids,
            "narration": [st["text"] for st in s["statements"]],
        })
    plan = {"title": nar.content.get("title") or project.title,
            "summary": " ".join(st["text"] for s in sections[:2] for st in s["statements"][:2])[:1500] or project.title,
            "total_duration_seconds": total,
            "scenes": [{k: v for k, v in sc.items() if k not in ("lfi_evidence_ids", "narration")} for sc in scenes],
            "characters": [{"name": "Operator", "role": "Generic role holder (not a real person)",
                            "description": "Anonymous worker in standard site PPE; never an identifiable individual."}]
            if any(sc["characters"] for sc in scenes) else [],
            "locations": [{"name": "Work area", "description": (f"Illustrative representation of the work area at {site}"
                                                               if site else "Illustrative representation of the work area")}],
            "stage_plan": [], "audio": {"narration_style": "Calm, factual narration; no dramatisation.",
                                        "music_direction": "Minimal, neutral underscore or none."},
            "risks": ["Every factual statement must stay consistent with the approved incident record."]}
    ProductionPlan.model_validate(plan)   # same contract as an AI Director plan
    for sc_plan, sc in zip(plan["scenes"], scenes):
        sc_plan["lfi_evidence_ids"], sc_plan["narration"] = sc["lfi_evidence_ids"], sc["narration"]
    plan["concept"] = {"id": "lfi", "title": plan["title"], "logline": plan["summary"][:300],
                       "tone": (brief.data.get("tone") or "Factual, respectful"), "visual_style": "Documentary reconstruction"}
    plan["lfi"] = {"narrative_id": nar.id, "narrative_version": nar.version, "record_id": rec.id,
                   "record_version": rec.version}
    existing = db.scalars(select(DirectorOutput).where(DirectorOutput.project_id == project.id,
                                                       DirectorOutput.kind == "production_plan")).all()
    for o in existing:
        if o.status == "approved" and (o.content.get("lfi") or {}).get("narrative_id") == nar.id \
                and o.brief_version == brief.version:
            return o
        if o.status == "approved":
            o.status = "superseded"
    version = max([o.version for o in existing], default=0) + 1
    out = DirectorOutput(project_id=project.id, kind="production_plan", version=version, status="approved",
                         brief_version=brief.version, based_on_output_id=None, selected_concept_id=None, job_id=None,
                         model_id="lfi-narrative", direction=f"Derived from approved learning narrative v{nar.version}",
                         content=plan, approved_at=utc_now())
    db.add(out)
    db.commit()
    db.refresh(out)
    return out


def approved_narrative_plan(db: Session, project: Project) -> DirectorOutput | None:
    """Plan-source hook for the shared engines (workflow director.plan_source = 'learning_narrative')."""
    from app.director.service import approved_brief

    nar = approved_narrative(db, project)
    brief = approved_brief(db, project)
    if nar is None or brief is None:
        return None
    for o in db.scalars(select(DirectorOutput).where(DirectorOutput.project_id == project.id,
                                                     DirectorOutput.kind == "production_plan",
                                                     DirectorOutput.status == "approved")
                        .order_by(DirectorOutput.version.desc())):
        if (o.content.get("lfi") or {}).get("narrative_id") == nar.id and o.brief_version == brief.version:
            return o
    return None


def verified_findings_available(db: Session, project: Project) -> bool:
    return approved_record(db, project) is not None


def screenplay_consistency(db: Session, project: Project) -> dict:
    """Numbers and times in the approved screenplay that the approved record does not contain."""
    from app.screenplay.service import approved_screenplay

    rec = approved_record(db, project)
    sp = approved_screenplay(db, project)
    if rec is None or sp is None:
        return {"checked": False, "unsupported": []}
    corpus = " ".join(c["excerpt"] + " " + c["statement"] for cards in rec.content["sections"].values() for c in cards)
    unsupported = []
    for scene in sp.scenes:
        for el in (scene.content or {}).get("elements", []):
            for n in set(NUMBER_TOKEN.findall(el.get("text", ""))):
                if n not in corpus:
                    unsupported.append({"scene": scene.number, "value": n, "text": el["text"][:160]})
    return {"checked": True, "unsupported": unsupported}


# ---------------------------------------------------------------- stage conditions

def condition(name: str):
    def run(db: Session, project: Project) -> str | None:
        if not is_lfi(project):
            return None
        if name == "lfi_documents_ingested":
            docs = documents.lfi_documents(db, project, False)
            if not docs:
                return "no investigation document uploaded"
            if not any((d.extraction or {}).get("status") in ("extracted", "partial_ocr_required") for d in docs):
                return "no document has extractable text (OCR required)"
            return None
        if name == "lfi_evidence_extracted":
            return None if any(not e.superseded for e in evidence(db, project)) else "no evidence extracted"
        if name == "lfi_discrepancies_resolved":
            if not discrepancies.analysis_run(db, project):
                return "discrepancy analysis has not been run"
            n = db.scalar(select(func.count()).select_from(Discrepancy).where(
                Discrepancy.project_id == project.id, Discrepancy.status == "open", Discrepancy.still_detected))
            return f"{n} discrepancy(ies) open" if n else None
        if name == "lfi_evidence_reviewed":
            n = sum(1 for e in evidence(db, project) if not e.superseded and e.status == "UNVERIFIED")
            return f"{n} evidence item(s) unverified" if n else None
        if name == "lfi_intelligence_approved":
            return None if approved_record(db, project) else "no current approved incident intelligence record"
        if name == "lfi_narrative_approved":
            if approved_narrative(db, project) is None:
                return "no learning narrative approved on the current incident record"
            return None if approved_narrative_plan(db, project) else "the production plan has not been derived (approve the brief, then rebuild the plan)"
        if name == "lfi_screenplay_consistent":
            r = screenplay_consistency(db, project)
            if not r["checked"]:
                return "needs an approved screenplay and a current approved incident record"
            return (f"{len(r['unsupported'])} number(s)/time(s) in the screenplay are not in the approved record"
                    if r["unsupported"] else None)
        return f"unknown condition {name}"
    return run


CONDITIONS = {
    "lfi_documents_ingested": "Investigation document(s) uploaded with extractable text",
    "lfi_evidence_extracted": "Evidence has been extracted into the evidence register",
    "lfi_discrepancies_resolved": "Discrepancy analysis run and every discrepancy resolved or dismissed",
    "lfi_evidence_reviewed": "Every evidence item is verified or rejected by a reviewer",
    "lfi_intelligence_approved": "A current incident intelligence record is approved",
    "lfi_narrative_approved": "A learning narrative on the current record is approved",
    "lfi_screenplay_consistent": "The approved screenplay states no figures absent from the approved record",
}


# ---------------------------------------------------------------- workspace state + audit trail

def state(db: Session, project: Project) -> dict:
    docs = documents.lfi_documents(db, project)
    names = {d.document_id: d.original_filename for d in docs}
    items = evidence(db, project)
    recs, nars = _outputs(db, project, "intelligence"), _outputs(db, project, "narrative")
    current_snap = snapshot(db, project)
    latest_rec, latest_nar = (recs[0] if recs else None), (nars[0] if nars else None)
    rec_for_nar = db.get(LfiOutput, latest_nar.based_on_id) if latest_nar else None
    plan = approved_narrative_plan(db, project)
    return {
        "project_id": project.id,
        "documents": [documents.serialize(d) for d in docs],
        "evidence": [serialize_evidence(e, names) for e in items],
        "counts": {s: sum(1 for e in items if e.status == s and not e.superseded) for s in ("UNVERIFIED", "VERIFIED", "REJECTED")},
        "discrepancies": discrepancies.summary(db, project),
        "record": ({"id": latest_rec.id, "version": latest_rec.version, "status": latest_rec.status,
                    "content": latest_rec.content, "approval": latest_rec.approval, "created_at": latest_rec.created_at,
                    "approved_at": latest_rec.approved_at, "current": latest_rec.snapshot == current_snap,
                    "checks": record_checks(db, project, latest_rec)} if latest_rec else None),
        "narrative": ({"id": latest_nar.id, "version": latest_nar.version, "status": latest_nar.status,
                       "source": latest_nar.source, "content": latest_nar.content, "approval": latest_nar.approval,
                       "based_on_version": rec_for_nar.version if rec_for_nar else None,
                       "checks": validate_narrative(rec_for_nar, latest_nar.content) if rec_for_nar else
                       {"errors": ["record missing"], "warnings": []},
                       "created_at": latest_nar.created_at} if latest_nar else None),
        "plan": ({"id": plan.id, "version": plan.version, "scenes": len(plan.content["scenes"]),
                  "narrative_version": plan.content["lfi"]["narrative_version"]} if plan else None),
        "consistency": screenplay_consistency(db, project),
        "evidence_types": __import__("app.lfi.extraction", fromlist=["EVIDENCE_TYPES"]).EVIDENCE_TYPES,
        "categories": __import__("app.lfi.extraction", fromlist=["CATEGORIES"]).CATEGORIES,
    }


def audit_trail(db: Session, project: Project) -> list[dict]:
    log = []
    for e in evidence(db, project):
        for h in e.history or []:
            log.append({"at": h.get("at"), "what": f"evidence {e.evidence_id}: {h.get('action')}",
                        "detail": h.get("note", ""), "by": h.get("by", "")})
    for d in db.scalars(select(Discrepancy).where(Discrepancy.project_id == project.id)):
        if d.resolved_at:
            log.append({"at": d.resolved_at.isoformat(), "what": f"discrepancy {d.kind} {d.status}",
                        "detail": d.resolution, "by": "reviewer"})
    for o in db.scalars(select(LfiOutput).where(LfiOutput.project_id == project.id)):
        log.append({"at": o.created_at.isoformat(), "what": f"{o.kind} v{o.version} created ({o.source})",
                    "detail": o.note, "by": "system" if o.source != "edit" else "reviewer"})
        if o.approved_at:
            log.append({"at": o.approved_at.isoformat(), "what": f"{o.kind} v{o.version} approved",
                        "detail": (o.approval or {}).get("note", ""), "by": "reviewer"})
    return sorted(log, key=lambda x: str(x["at"]), reverse=True)
