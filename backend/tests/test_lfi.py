"""Phase 6 - Industrial Safety LFI: documents, evidence, discrepancies, review, intelligence, narrative, shared
engine bridge, visual disclosure, gates, permissions and invalidation. Synthetic documents only."""

import json

import httpx
import pytest

from app.ai.providers.ollama import OllamaProvider
from app.ai.registry import set_provider_instance
from tests.helpers import COMPLETE_BRIEFS
from tests.lfi_fixtures import REPORT_A, REPORT_B, REPORT_C, docx_report, pdf_bytes

PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def lfi_project(make_project, title="LFI"):
    return make_project(title, workflow_id="industrial_safety_lfi")["id"]


def upload(client, pid, name, data, mime, role="incident_investigation_report"):
    r = client.post(f"/api/projects/{pid}/documents", files={"file": (name, data, mime)}, data={"role": role})
    assert r.status_code == 201, r.text
    return r.json()


def ws(client, pid):
    r = client.get(f"/api/projects/{pid}/lfi")
    assert r.status_code == 200, r.text
    return r.json()


def stage(client, pid, key, status):
    r = client.patch(f"/api/projects/{pid}/stages/{key}", json={"status": status})
    return r


def by_cat(state, category):
    return [e for e in state["evidence"] if e["category"] == category]


# ---------------------------------------------------------------- documents

def test_pdf_pages_fingerprint_and_ocr_detection(client, make_project):
    pid = lfi_project(make_project)
    upload(client, pid, "report_a.pdf", pdf_bytes(REPORT_A), PDF)
    doc = ws(client, pid)["documents"][0]
    assert doc["sha256"] and len(doc["sha256"]) == 64 and doc["version"] == 1
    assert doc["page_count"] == 4 and doc["ocr_pages"] == [4] and doc["status"] == "partial_ocr_required"
    assert any("OCR" in e for e in doc["errors"])          # a scanned page is never reported as extracted
    page = client.get(f"/api/projects/{pid}/lfi/documents/{doc['document_id']}/pages/2").json()
    assert "Sequence of Events" in page["text"] and page["ocr_required"] is False
    assert client.get(f"/api/projects/{pid}/lfi/documents/{doc['document_id']}/pages/4").json()["ocr_required"] is True
    original = client.get(f"/api/projects/{pid}/lfi/documents/{doc['document_id']}/file")
    assert original.status_code == 200 and original.content.startswith(b"%PDF")


def test_docx_page_breaks_and_document_versions(client, make_project):
    pid = lfi_project(make_project)
    upload(client, pid, "witness.docx", docx_report(REPORT_B), DOCX, "source_document")
    first = ws(client, pid)["documents"][0]
    assert first["page_basis"] == "docx_page_breaks" and first["page_count"] == 2
    upload(client, pid, "witness.docx", docx_report(REPORT_B + [["Addendum", "Statement corrected."]]), DOCX, "source_document")
    docs = {d["version"]: d for d in ws(client, pid)["documents"]}
    assert docs[1]["superseded_by"] == docs[2]["document_id"] and docs[2]["superseded_by"] is None


# ---------------------------------------------------------------- extraction + traceability

def test_extraction_is_traceable_unverified_and_idempotent(client, make_project, monkeypatch):
    import app.lfi.extraction as extraction

    calls = []
    original = extraction.extract_structured_findings
    monkeypatch.setattr(extraction, "extract_structured_findings", lambda s: calls.append(1) or original(s))
    pid = lfi_project(make_project)
    upload(client, pid, "report_a.pdf", pdf_bytes(REPORT_A), PDF)
    report = client.post(f"/api/projects/{pid}/lfi/extract").json()
    assert calls, "the protected structured_findings v0.2.0 pipeline must be used"
    doc = report["extraction"]["documents"][0]
    assert doc["profile"] == "generic_investigation_v1" and doc["structured_findings_version"] == "0.2.0"
    state = ws(client, pid)
    assert len(by_cat(state, "chronology")) == 3 and len(by_cat(state, "recommendation")) == 3
    assert by_cat(state, "root_cause") and by_cat(state, "lesson") and by_cat(state, "contributing_factor")
    assert all(e["status"] == "UNVERIFIED" and e["origin"] == "report" for e in state["evidence"])
    for e in state["evidence"]:                           # every excerpt is on the page it points to
        assert e["page"] in (1, 2, 3), e
        text = client.get(f"/api/projects/{pid}/lfi/documents/{e['document_id']}/pages/{e['page']}").json()["text"]
        assert " ".join(e["excerpt"].split())[:40] in " ".join(text.split()), e
    rc = by_cat(state, "root_cause")[0]
    assert rc["evidence_type"] == "ROOT_CAUSE" and rc["page"] == 3
    again = client.post(f"/api/projects/{pid}/lfi/extract").json()["extraction"]
    assert again["created"] == 0 and again["kept"] == report["extraction"]["created"]


# ---------------------------------------------------------------- discrepancies

def test_discrepancies_across_documents_require_human_resolution(client, make_project):
    pid = lfi_project(make_project)
    upload(client, pid, "report_a.pdf", pdf_bytes(REPORT_A), PDF)
    upload(client, pid, "witness.docx", docx_report(REPORT_B), DOCX, "source_document")
    result = client.post(f"/api/projects/{pid}/lfi/extract").json()["discrepancies"]
    kinds = {d["kind"] for d in result["items"]}
    assert {"date_conflict", "equipment_conflict", "unlinked_recommendation", "summary_detail_mismatch"} <= kinds
    date = next(d for d in result["items"] if d["kind"] == "date_conflict")
    assert date["severity"] == "blocking" and "2025-03-14" in date["description"] and "2025-03-15" in date["description"]
    assert result["open"] >= 4
    r = client.post(f"/api/projects/{pid}/lfi/discrepancies/{date['id']}", json={"status": "resolved", "note": ""})
    assert r.status_code == 422                                     # a resolution needs an explanation
    client.post(f"/api/projects/{pid}/lfi/discrepancies/{date['id']}",
                json={"status": "resolved", "note": "Witness pack misdated; final report date 14/03/2025 confirmed."})
    again = client.post(f"/api/projects/{pid}/lfi/discrepancies/analyse").json()
    assert next(d for d in again["items"] if d["id"] == date["id"])["status"] == "resolved"   # survives re-analysis


def test_unrelated_reports_are_flagged_not_merged(client, make_project):
    pid = lfi_project(make_project)
    upload(client, pid, "report_a.pdf", pdf_bytes(REPORT_A), PDF)
    upload(client, pid, "other.docx", docx_report(REPORT_C), DOCX, "reference")
    result = client.post(f"/api/projects/{pid}/lfi/extract").json()["discrepancies"]
    diff = next(d for d in result["items"] if d["kind"] == "different_incidents")
    assert diff["severity"] == "blocking" and "INC2024999" in diff["description"]


# ---------------------------------------------------------------- review

def test_review_actions_audit_and_manual_evidence(client, make_project):
    pid = lfi_project(make_project)
    doc = upload(client, pid, "report_a.pdf", pdf_bytes(REPORT_A), PDF)
    client.post(f"/api/projects/{pid}/lfi/extract")
    e = by_cat(ws(client, pid), "root_cause")[0]
    base = f"/api/projects/{pid}/lfi/evidence/{e['evidence_id']}"
    assert client.post(base, json={"action": "verify"}).json()["status"] == "VERIFIED"
    assert client.post(base, json={"action": "reject"}).status_code == 422          # rejection needs a reason
    edited = client.post(base, json={"action": "edit", "statement": "Gasket verification was not required.",
                                     "comment": "Shortened"}).json()
    assert edited["status"] == "UNVERIFIED" and edited["excerpt"] == e["excerpt"]  # source wording never changes
    assert [h["action"] for h in edited["history"]][-2:] == ["verified", "edited"]
    doc_id = ws(client, pid)["documents"][0]["document_id"]
    bad = client.post(f"/api/projects/{pid}/lfi/evidence", json={
        "document_id": doc_id, "page": 2, "excerpt": "The pump exploded and caused major damage.",
        "evidence_type": "FACT", "category": "chronology"})
    assert bad.status_code == 422                                                   # not on the page
    ok = client.post(f"/api/projects/{pid}/lfi/evidence", json={
        "document_id": doc_id, "page": 2, "excerpt": "Line isolated and depressurised by the shift team.",
        "evidence_type": "FACT", "category": "observation"})
    assert ok.status_code == 201 and ok.json()["origin"] == "reviewer" and ok.json()["status"] == "UNVERIFIED"
    assert client.get(f"/api/projects/{pid}/lfi/audit").json()


class EvidenceOllama:
    def __init__(self):
        self.items = []

    def __call__(self, request):
        body = json.loads(request.content) if request.content else {}
        if request.url.path != "/api/chat":
            return httpx.Response(200, json={"models": []})
        reply = {"items": self.items}
        return httpx.Response(200, json={"model": body["model"], "message": {"content": json.dumps(reply)},
                                         "done_reason": "stop", "eval_count": 10, "eval_duration": 1_000_000})


def test_ai_suggestions_are_verbatim_checked_and_never_verified(client, make_project):
    fake = EvidenceOllama()
    set_provider_instance("ollama", OllamaProvider("ollama", "http://127.0.0.1:11434", 30, transport=httpx.MockTransport(fake)))
    try:
        pid = lfi_project(make_project)
        upload(client, pid, "report_a.pdf", pdf_bytes(REPORT_A), PDF)
        doc_id = ws(client, pid)["documents"][0]["document_id"]
        fake.items = [
            {"excerpt": "Steam leak noticed at the pump discharge flange.", "statement": "A leak was noticed at 08:20.",
             "evidence_type": "OBSERVATION", "category": "observation", "confidence": 0.8},
            {"excerpt": "The operator ignored three alarms.", "statement": "Alarms were ignored.",   # hallucinated
             "evidence_type": "FACT", "category": "chronology", "confidence": 0.9}]
        r = client.post(f"/api/projects/{pid}/lfi/ai-suggestions", json={"document_id": doc_id, "pages": [2, 4]})
        assert r.status_code == 202 and r.json()["queued"] == 1       # page 4 needs OCR: never sent to a model
        ai = [e for e in ws(client, pid)["evidence"] if e["origin"] == "ai"]
        assert len(ai) == 1 and ai[0]["status"] == "UNVERIFIED" and ai[0]["page"] == 2
        assert "ignored" not in ai[0]["excerpt"]
    finally:
        set_provider_instance("ollama", None)


# ---------------------------------------------------------------- end to end through the gates

def review_everything(client, pid):
    state = ws(client, pid)
    keep = [e["evidence_id"] for e in state["evidence"] if not e["superseded"] and
            not (e["category"] == "recommendation" and "lighting" in e["statement"])]
    drop = [e["evidence_id"] for e in state["evidence"] if e["evidence_id"] not in keep and not e["superseded"]]
    client.post(f"/api/projects/{pid}/lfi/evidence/bulk", json={"evidence_ids": keep, "action": "verify"})
    if drop:
        client.post(f"/api/projects/{pid}/lfi/evidence/bulk", json={"evidence_ids": drop, "action": "reject",
                                                                   "comment": "Not related to this incident."})
    for d in client.post(f"/api/projects/{pid}/lfi/discrepancies/analyse").json()["items"]:
        if d["status"] == "open" and d["still_detected"]:
            client.post(f"/api/projects/{pid}/lfi/discrepancies/{d['id']}",
                        json={"status": "resolved", "note": "Checked against the source by the reviewer."})


def test_lfi_end_to_end_gates_record_narrative_plan_and_invalidation(client, make_project):
    pid = lfi_project(make_project, "LFI end to end")
    upload(client, pid, "report_a.pdf", pdf_bytes(REPORT_A), PDF)
    # downstream stages cannot start before the LFI stages are done
    assert stage(client, pid, "screenplay", "in_progress").status_code == 409
    for s in ("in_progress", "completed"):
        assert stage(client, pid, "report_ingestion", s).status_code == 200
    assert stage(client, pid, "incident_extraction", "in_progress").status_code == 200
    assert "no evidence extracted" in stage(client, pid, "incident_extraction", "completed").json()["detail"]
    client.post(f"/api/projects/{pid}/lfi/extract")
    assert stage(client, pid, "incident_extraction", "completed").status_code == 200

    # record cannot be built from unverified evidence; approval needs everything reviewed and resolved
    assert client.post(f"/api/projects/{pid}/lfi/record/build").status_code == 409
    review_everything(client, pid)
    for s in ("in_progress", "in_review", "approved"):
        assert stage(client, pid, "discrepancy_review", s).status_code == 200, s
    record = client.post(f"/api/projects/{pid}/lfi/record/build").json()
    assert record["checks"]["errors"] == [] and record["content"]["counts"]["unverified"] == 0
    assert [c["statement"][:16] for c in record["content"]["sections"]["chronology"]][0].startswith("14/03/2025 08:00")
    assert all("evidence_id" in c and c["page"] for cards in record["content"]["sections"].values() for c in cards)
    r = client.post(f"/api/projects/{pid}/lfi/record/{record['id']}/approve", json={})
    if record["checks"]["warnings"]:
        assert r.status_code == 428
        r = client.post(f"/api/projects/{pid}/lfi/record/{record['id']}/approve",
                        json={"acknowledge_warnings": True, "note": "Reviewed against the report."})
    assert r.json()["status"] == "approved"
    for s in ("in_progress", "in_review", "approved"):
        assert stage(client, pid, "evidence_verification", s).status_code == 200, s

    # brief (LFI fields) then narrative
    client.put(f"/api/projects/{pid}/brief", json={"data": COMPLETE_BRIEFS["industrial_safety_lfi"]})
    for s in ("in_progress", "in_review", "approved"):
        assert stage(client, pid, "creative_brief", s).status_code == 200, s
    nar = client.post(f"/api/projects/{pid}/lfi/narrative/draft").json()
    assert nar["checks"]["errors"] == [], nar["checks"]
    facts = [st for s in nar["content"]["sections"] for st in s["statements"] if st["kind"] == "fact"]
    assert facts and all(st["evidence_ids"] for st in facts)

    # narrative guard rails: uncited fact, unknown evidence, invented figure, blame
    bad = json.loads(json.dumps(nar["content"]))
    bad["sections"][0]["statements"].append({"text": "The pressure reached 12 bar.", "kind": "fact", "evidence_ids": []})
    bad["sections"][0]["statements"].append({"text": "The operator was careless.", "kind": "explanation",
                                             "evidence_ids": [facts[0]["evidence_ids"][0]]})
    bad["sections"][0]["statements"].append({"text": "It happened at 09:45.", "kind": "fact",
                                             "evidence_ids": [facts[0]["evidence_ids"][0]]})
    bad["sections"][0]["statements"].append({"text": "Something.", "kind": "fact", "evidence_ids": ["EV-NOPE"]})
    edited = client.put(f"/api/projects/{pid}/lfi/narrative/{nar['id']}", json={"content": bad}).json()
    errors = " ".join(edited["checks"]["errors"])
    assert "must cite verified evidence" in errors and "assigns blame" in errors
    assert "09:45" in errors and "EV-NOPE" in errors
    assert client.post(f"/api/projects/{pid}/lfi/narrative/{edited['id']}/approve", json={"acknowledge_warnings": True}).status_code == 409
    good = client.put(f"/api/projects/{pid}/lfi/narrative/{edited['id']}", json={"content": nar["content"]}).json()
    r = client.post(f"/api/projects/{pid}/lfi/narrative/{good['id']}/approve", json={"acknowledge_warnings": True})
    assert r.status_code == 200, r.text
    state = r.json()
    assert state["plan"] and state["plan"]["scenes"] == len(good["content"]["sections"])
    for s in ("in_progress", "in_review", "approved"):
        assert stage(client, pid, "learning_narrative", s).status_code == 200, s

    # the SHARED screenplay engine now accepts the derived plan (no LFI-specific screenplay code)
    from app.core.database import SessionLocal
    from app.director.service import approved_plan
    from app.models import Project

    with SessionLocal() as db:
        plan = approved_plan(db, db.get(Project, pid))
        assert plan is not None and plan.content["lfi"]["narrative_id"] == good["id"]
        assert all(sc.get("lfi_evidence_ids") for sc in plan.content["scenes"])
        # the "What happened" section cites chronology evidence, so the plan casts the anonymous role holder
        assert [c["name"] for c in plan.content["characters"]] == ["Operator"]
        assert any(sc["characters"] == ["Operator"] for sc in plan.content["scenes"])

    # invalidation: a new version of the report makes the approved record, narrative and plan stale
    upload(client, pid, "report_a.pdf", pdf_bytes(REPORT_A[:3] + ["Addendum page with corrected text for review."]), PDF)
    state = ws(client, pid)
    assert state["record"]["current"] is False and state["plan"] is None
    with SessionLocal() as db:
        assert approved_plan(db, db.get(Project, pid)) is None
        from app.workflows.conditions import CONDITIONS
        assert CONDITIONS["lfi_intelligence_approved"][1](db, db.get(Project, pid)) is not None


def test_lfi_endpoints_refuse_other_workflows_and_archived_projects(client, make_project):
    film = make_project("A film")["id"]
    assert client.get(f"/api/projects/{film}/lfi").status_code == 409
    assert client.post(f"/api/projects/{film}/lfi/extract").status_code == 409
    pid = lfi_project(make_project, "Archived LFI")
    client.post(f"/api/projects/{pid}/archive")
    assert client.get(f"/api/projects/{pid}/lfi").status_code == 200          # read-only access stays
    assert client.post(f"/api/projects/{pid}/lfi/extract").status_code == 409
    # the general filmmaking workflow keeps using the AI Director plan (no hook)
    from app.workflows.registry import get_workflow
    assert get_workflow("ai_filmmaking").director.plan_source == ""
    assert get_workflow("industrial_safety_lfi").director.plan_source == "learning_narrative"


# ---------------------------------------------------------------- visual safety + disclosure

def test_lfi_visual_disclosure_and_forbidden_content():
    from app.storyboard.schemas import Shot, build_image_spec, check_shots
    from app.workflows.registry import get_workflow

    cfg = get_workflow("industrial_safety_lfi").storyboard
    base = dict(shot_type="wide", camera_angle="eye_level", description="Operator walks to the pump flange.",
                duration_seconds=4, transition="cut", characters=[], location="Work area")
    checks = check_shots(
        [Shot(**{**base, "provenance": "illustrative"}),
         Shot(**{**base, "provenance": "illustrative", "description": "An injured person lies on the floor with blood."}),
         Shot(**{**base, "provenance": "verified_reconstruction"})],
        target_seconds=None, speaking_characters=set(), identities={"location": {"Work area"}},
        allowed_shot_types=cfg.shot_types, allowed_provenance=cfg.provenance, evidence_available=False,
        forbidden_terms=cfg.forbidden_terms, reconstruction_allowed=False)
    errors = " ".join(checks["errors"])
    assert "Shot 2: must not depict" in errors and "blood" in errors
    assert "Shot 3: 'verified reconstruction' needs an approved" in errors and "Shot 1" not in errors
    spec = build_image_spec(shot=Shot(**{**base, "provenance": "evidence_reference"}), shot_id="X", identities={},
                            style="", aspect_ratio="16:9", negative_prompt=cfg.negative_prompt,
                            disclosure_labels=cfg.disclosure_labels, generated_image_label=cfg.generated_image_label)
    assert spec["disclosure_label"] == "ILLUSTRATIVE ONLY — NOT INCIDENT FOOTAGE"   # an AI image is never evidence
    assert "blood" in cfg.negative_prompt
    film = get_workflow("ai_filmmaking").storyboard
    assert film.generated_image_label == "" and film.forbidden_terms == []       # general filmmaking unaffected


def test_screenplay_consistency_flags_unsupported_figures(client, make_project, monkeypatch):
    from types import SimpleNamespace

    import app.lfi.service as svc

    record = SimpleNamespace(content={"sections": {"chronology": [{"excerpt": "08:00 pump started at 3.5 bar",
                                                                   "statement": "Pump started"}]}})
    scene = SimpleNamespace(number=1, content={"elements": [{"text": "At 08:00 the pump started at 3.5 bar."},
                                                            {"text": "Pressure rose to 9 bar by 08:40."}]})
    monkeypatch.setattr(svc, "approved_record", lambda db, p: record)
    import app.screenplay.service as sp
    monkeypatch.setattr(sp, "approved_screenplay", lambda db, p: SimpleNamespace(scenes=[scene]))
    result = svc.screenplay_consistency(None, None)
    values = {u["value"] for u in result["unsupported"]}
    assert result["checked"] and values == {"08:40", "9"}
