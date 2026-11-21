"""
Evidence extraction for investigation reports.

Deterministic first: section detection (existing parser, with the G7 profile AND a layout-independent generic
profile — the profile that finds more sections wins), the protected structured_findings v0.2.0 functions, the
existing chronology/identity extractors, plus a generic item splitter. Every statement keeps its exact source
wording and the page where that wording actually appears (searched in the page text, not assumed from the heading).

Optional AI assistance proposes extra evidence one page at a time (bounded context). A proposal is kept only if
its quoted excerpt occurs verbatim on that page; everything stays UNVERIFIED until a person reviews it.
"""

import hashlib
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.lfi import documents
from app.models import Project
from app.models.lfi import EvidenceItem
from app.models.project import utc_now
from app.services.incident_fields import extract_incident_fields
from app.services.incident_findings import extract_incident_findings
from app.services.incident_report_parser import (
    G7_INCIDENT_REPORT_PROFILE,
    REPORT_PROFILES,
    ReportProfile,
    parse_report_sections,
)
from app.services.structured_findings import extract_structured_findings

EXTRACTION_VERSION = "lfi-1.0"
EVIDENCE_TYPES = ["FACT", "OBSERVATION", "INTERVIEW", "ANALYSIS", "ROOT_CAUSE", "RECOMMENDATION", "ATTACHMENT"]
CATEGORIES = ["identity", "consequence", "summary", "chronology", "observation", "interview", "technical",
              "root_cause", "conclusion", "contributing_factor", "oms_failure", "barrier", "recommendation",
              "lesson", "attachment", "other"]

GENERIC_PROFILE = ReportProfile(
    profile_id="generic_investigation_v1",
    profile_name="Generic incident investigation report (layout-independent headings)",
    section_aliases={
        "incident_identity": ["Incident Details", "Incident Information", "Event Details", "General Information"],
        "incident_description": ["Incident Description", "Description of Incident", "Description of the Incident",
                                 "Description of Event", "Event Description", "What Happened"],
        "incident_summary": ["Executive Summary", "Incident Summary", "Summary", "Overview"],
        "severity": ["Consequences", "Actual Consequences", "Potential Consequences", "Severity",
                     "Impact", "Actual and Potential Consequences"],
        "chronology": ["Sequence of Events", "Chronology", "Chronology of Events", "Timeline", "Time Line",
                       "Event Timeline"],
        "field_observations": ["Field Observation", "Field Observations", "Site Observations", "Observations",
                               "Physical Evidence"],
        "interview_findings": ["Interview Findings", "Interviews", "Witness Statements", "Witness Accounts"],
        "technical_analysis": ["Analysis", "Technical Analysis", "Investigation Findings", "Findings",
                               "Key Findings", "Discussion"],
        "contributing_factors": ["Contributing Factors", "Contributing Causes", "Causal Factors"],
        "root_cause_analysis": ["Root Cause", "Root Causes", "Root Cause Analysis", "Underlying Causes",
                                "Investigation Conclusion", "Conclusions", "Conclusion"],
        "barriers": ["Barrier Analysis", "Failed Barriers", "Barrier Failures", "Missing Barriers"],
        "oms_failures": ["OMS Failures", "OMS Elements/Sub Elements Failure", "Management System Failures",
                         "Systemic Causes"],
        "recommendations": ["Recommendations", "Corrective Actions", "Corrective and Preventive Actions",
                            "Actions"],
        "lessons": ["Lessons Learned", "Key Learnings", "Learnings"],
        "attachments": ["Attachments", "Appendices", "Appendix"],
    },
)
REPORT_PROFILES.setdefault(GENERIC_PROFILE.profile_id, GENERIC_PROFILE)   # additive registration

SECTION_RULES = {  # section -> (evidence type, category)
    "incident_description": ("FACT", "summary"), "incident_summary": ("FACT", "summary"),
    "severity": ("FACT", "consequence"), "field_observations": ("OBSERVATION", "observation"),
    "interview_findings": ("INTERVIEW", "interview"), "technical_analysis": ("ANALYSIS", "technical"),
    "contributing_factors": ("ANALYSIS", "contributing_factor"), "root_cause_analysis": ("ROOT_CAUSE", "root_cause"),
    "barriers": ("ANALYSIS", "barrier"), "oms_failures": ("ANALYSIS", "oms_failure"),
    "recommendations": ("RECOMMENDATION", "recommendation"), "lessons": ("ANALYSIS", "lesson"),
    "attachments": ("ATTACHMENT", "attachment"), "equipment_details": ("FACT", "identity"),
}


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").replace(" ", " ")).strip()


def locate(excerpt: str, pages: list[dict]) -> int | None:
    """Page on which the excerpt's wording actually appears (first 120 normalised chars, then 50)."""
    needle = _norm(excerpt).casefold()
    for size in (120, 50):
        probe = needle[:size]
        if len(probe) < 12:
            break
        for p in pages:
            if probe in _norm(p["text"]).casefold():
                return p["page_number"]
    return None


def split_items(text: str) -> list[str]:
    """Numbered / bulleted items, else paragraphs, else sentences. Wording is never changed."""
    lines = [ln.rstrip() for ln in (text or "").splitlines()]
    marker = re.compile(r"^\s*(?:\(?\d{1,2}(?:\.\d{1,2})*[.)]|\(?[a-z][.)]|[-•*▪●–])\s+")
    dated = re.compile(r"^\s*(?:\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{4}-\d{2}-\d{2}|\d{1,2}:\d{2})\b")  # timeline rows
    items, current = [], []
    if sum(1 for ln in lines if marker.match(ln) or dated.match(ln)) >= 2:
        for ln in lines:
            if marker.match(ln) or dated.match(ln):
                if current:
                    items.append(" ".join(current))
                current = [marker.sub("", ln, count=1).strip() if marker.match(ln) else ln.strip()]
            elif ln.strip():
                current.append(ln.strip())
        if current:
            items.append(" ".join(current))
    else:
        paragraphs = [_norm(p) for p in re.split(r"\n\s*\n", text or "") if _norm(p)]
        if len(paragraphs) > 1:
            items = paragraphs
        else:
            items = [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", _norm(text or "")) if s]
    return [_norm(i) for i in items if len(_norm(i)) >= 12]


def _evidence_id(document_sha: str, category: str, excerpt: str) -> str:
    return "EV-" + hashlib.sha1(f"{document_sha}|{category}|{_norm(excerpt)}".encode()).hexdigest()[:10].upper()


def _candidates(doc, pages: list[dict]) -> tuple[list[dict], dict]:
    """All deterministic candidates for one document."""
    results = {pid: parse_report_sections(pages, p) for pid, p in
               ((G7_INCIDENT_REPORT_PROFILE.profile_id, G7_INCIDENT_REPORT_PROFILE),
                (GENERIC_PROFILE.profile_id, GENERIC_PROFILE))}
    best = max(results.values(), key=lambda r: r["detected_section_count"])
    sections = best["sections"]
    out: list[dict] = []

    def add(excerpt, statement, etype, category, confidence, attributes=None, page=None):
        if not _norm(excerpt):
            return
        out.append({"excerpt": _norm(excerpt)[:4000], "statement": _norm(statement)[:2000], "evidence_type": etype,
                    "category": category, "confidence": confidence, "attributes": attributes or {},
                    "page": page or locate(excerpt, pages)})

    # identity + severity fields (existing extractor; values only when present)
    fields = extract_incident_fields(pages)
    for name, value in (fields.get("fields") or {}).items():
        if isinstance(value, dict) and value.get("value"):
            add(value.get("source_text") or value["value"], f"{name.replace('_', ' ').capitalize()}: {value['value']}",
                "FACT", "consequence" if "severity" in name or "consequence" in name else "identity", 0.9,
                {"field": name, "value": value["value"]}, value.get("source_page"))
    for line in re.findall(r"^(?:Incident (?:Title|Date|Reference|No\.?|Number|ID)|Date of Incident|Location|Site|"
                           r"Plant|Equipment|Actual Consequences?|Potential Consequences?)\s*[:\-–]\s*.+$",
                           "\n".join(p["text"] for p in pages), re.IGNORECASE | re.MULTILINE):
        key, _, value = line.partition(":") if ":" in line else line.partition("-")
        category = "consequence" if "consequence" in key.lower() else "identity"
        add(line, f"{_norm(key)}: {_norm(value)}", "FACT", category, 0.9, {"field": _norm(key).lower(), "value": _norm(value)})

    # chronology (existing extractor: dated/timed lines)
    findings = extract_incident_findings(best)
    for ev in findings["chronology"]["events"]:
        add(ev["original_text"], ev["original_text"], "FACT", "chronology", 0.9,
            {"date": ev.get("event_date"), "time": ev.get("event_time")})
    if not findings["chronology"]["events"] and "chronology" in sections:
        for item in split_items(sections["chronology"]["content"]):
            t = re.search(r"\b\d{1,2}:\d{2}\b", item)
            add(item, item, "FACT", "chronology", 0.7, {"time": t.group(0) if t else None})

    # protected structured findings v0.2.0 (records keep original wording)
    structured = extract_structured_findings(sections)
    mapping = {"narrative_conclusions": ("ANALYSIS", "conclusion"), "formal_root_causes": ("ROOT_CAUSE", "root_cause"),
               "contributing_factors": ("ANALYSIS", "contributing_factor"), "oms_failures": ("ANALYSIS", "oms_failure"),
               "recommendations": ("RECOMMENDATION", "recommendation")}
    covered = set()
    for key, (etype, category) in mapping.items():
        records = (structured.get(key) or {}).get("records", [])
        for r in records:
            attrs = {k: v for k, v in r.items() if k not in ("original_text", "source_pages", "verification_status",
                                                              "review_required", "record_category", "source_section")}
            add(r["original_text"], r.get("conclusion_text") or r["original_text"], etype, category, 0.9,
                {"structured_findings": attrs, "structured_findings_version": structured["structured_findings_version"]})
        if records:
            covered.add(category)

    # generic items for everything else (and for categories structured_findings did not recognise)
    for name, section in sections.items():
        rule = SECTION_RULES.get(name)
        if rule is None or rule[1] in covered:
            continue
        for item in split_items(section.get("content", "")):
            add(item, item, rule[0], rule[1], 0.75)
    meta = {"profile": best["profile_id"], "sections": best["detected_sections"],
            "missing_sections": best["missing_sections"],
            "structured_findings_version": structured["structured_findings_version"]}
    return out, meta


def extract_project(db: Session, project: Project) -> dict:
    """(Re)extract every current LFI document. Idempotent: an existing evidence item (same document fingerprint,
    category and wording) keeps its review status and comments; evidence of superseded documents is flagged."""
    docs = documents.lfi_documents(db, project)
    existing = {e.evidence_id: e for e in db.scalars(select(EvidenceItem).where(EvidenceItem.project_id == project.id))}
    report = {"documents": [], "created": 0, "kept": 0}
    current_ids = set()
    for doc in docs:
        if doc.superseded_by:
            continue
        info = documents.read_pages(doc)
        usable = [p for p in info["pages"] if p["page_number"] not in info["ocr_pages"]]
        if not usable:
            report["documents"].append({"document_id": doc.document_id, "filename": doc.original_filename,
                                        "status": info["status"], "evidence": 0, "errors": info["errors"]})
            continue
        candidates, meta = _candidates(doc, usable)
        seen = set()
        for c in candidates:
            eid = _evidence_id(doc.sha256 or doc.document_id, c["category"], c["excerpt"])
            if eid in seen:
                continue
            seen.add(eid)
            current_ids.add(eid)
            if eid in existing:
                report["kept"] += 1
                continue
            db.add(EvidenceItem(project_id=project.id, evidence_id=eid, document_id=doc.document_id, page=c["page"],
                                locator=f"page {c['page']}" if c["page"] else "page not located", excerpt=c["excerpt"],
                                statement=c["statement"], evidence_type=c["evidence_type"], category=c["category"],
                                origin="report", status="UNVERIFIED", confidence=c["confidence"],
                                attributes=c["attributes"], extraction_version=EXTRACTION_VERSION,
                                history=[{"at": utc_now().isoformat(), "action": "extracted",
                                          "by": f"extractor {EXTRACTION_VERSION} ({meta['profile']})"}]))
            report["created"] += 1
        report["documents"].append({"document_id": doc.document_id, "filename": doc.original_filename,
                                    "status": info["status"], "evidence": len(seen), "errors": info["errors"], **meta})
    superseded = {d.document_id for d in docs if d.superseded_by}
    for e in existing.values():
        flag = e.document_id in superseded
        if e.superseded != flag:
            e.superseded = flag
            e.history = [*e.history, {"at": utc_now().isoformat(), "action": "source superseded" if flag else "source current"}]
    db.commit()
    return report


# ---------------------------------------------------------------- AI-assisted proposals (bounded, verbatim-checked)

AI_TASK = "lfi_evidence"
AI_SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "maxItems": 12, "items": {
    "type": "object", "properties": {
        "excerpt": {"type": "string"}, "statement": {"type": "string"},
        "evidence_type": {"type": "string", "enum": EVIDENCE_TYPES}, "category": {"type": "string", "enum": CATEGORIES},
        "confidence": {"type": "number"}},
    "required": ["excerpt", "statement", "evidence_type", "category", "confidence"]}}}, "required": ["items"]}
AI_SYSTEM = ("You extract evidence from ONE page of an incident investigation report. Copy each excerpt EXACTLY as "
             "written on the page (verbatim, no paraphrase). The statement restates only what the excerpt says. Never "
             "add facts, causes or names that are not on the page. Classify: FACT (stated facts), OBSERVATION, "
             "INTERVIEW (witness accounts), ANALYSIS (the report's reasoning), ROOT_CAUSE (only when the report calls "
             "it a root cause), RECOMMENDATION, ATTACHMENT. If unsure, use ANALYSIS with low confidence.")
MAX_PAGE_CHARS = 6000


def start_ai_suggestions(db: Session, project: Project, document_id: str, pages: list[int]) -> list[str]:
    from app.ai.jobs import create_text_job

    doc = next((d for d in documents.lfi_documents(db, project, False) if d.document_id == document_id), None)
    if doc is None:
        raise ValueError("Unknown or superseded document.")
    info = documents.read_pages(doc)
    ids = []
    for p in info["pages"]:
        if p["page_number"] not in pages or p["page_number"] in info["ocr_pages"]:
            continue
        job = create_text_job(db, task=AI_TASK, system=AI_SYSTEM, json_schema=AI_SCHEMA, project_id=project.id,
                              prompt=f"Page {p['page_number']} of '{doc.original_filename}':\n\n{p['text'][:MAX_PAGE_CHARS]}",
                              metadata={"lfi": {"document_id": document_id, "page": p["page_number"]}})
        ids.append(job.id)
    return ids


def store_ai_suggestions(db: Session, project: Project, job) -> dict:
    """Keep a proposal only if its excerpt is verbatim on the page; origin 'ai', always UNVERIFIED."""
    meta = (job.request or {}).get("metadata", {}).get("lfi", {})
    doc = next((d for d in documents.lfi_documents(db, project, False) if d.document_id == meta.get("document_id")), None)
    if doc is None or not isinstance(job.result_json, dict):
        return {"kept": 0, "discarded": 0}
    page = next((p for p in documents.read_pages(doc)["pages"] if p["page_number"] == meta.get("page")), None)
    kept = discarded = 0
    existing = {e.evidence_id for e in db.scalars(select(EvidenceItem).where(EvidenceItem.project_id == project.id))}
    for item in job.result_json.get("items", []):
        excerpt = _norm(item.get("excerpt", ""))
        if not page or len(excerpt) < 12 or excerpt.casefold() not in _norm(page["text"]).casefold():
            discarded += 1
            continue
        eid = _evidence_id(doc.sha256 or doc.document_id, item["category"], excerpt)
        if eid in existing:
            continue
        existing.add(eid)
        db.add(EvidenceItem(project_id=project.id, evidence_id=eid, document_id=doc.document_id, page=page["page_number"],
                            locator=f"page {page['page_number']}", excerpt=excerpt, statement=_norm(item["statement"])[:2000],
                            evidence_type=item["evidence_type"], category=item["category"], origin="ai", status="UNVERIFIED",
                            confidence=max(0.0, min(1.0, float(item.get("confidence") or 0))), attributes={"job_id": job.id,
                            "model": job.model_id}, extraction_version=f"ai:{job.model_id}",
                            history=[{"at": utc_now().isoformat(), "action": "proposed by AI", "by": job.model_id}]))
        kept += 1
    db.commit()
    return {"kept": kept, "discarded": discarded}
