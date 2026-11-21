from tests.helpers import save_complete_brief, upload_source_document


def _patch(client, project_id, key, status, notes=None):
    body = {"status": status}
    if notes is not None:
        body["notes"] = notes
    return client.patch(f"/api/projects/{project_id}/stages/{key}", json=body)


def _stages(client, project_id):
    return client.get(f"/api/projects/{project_id}/stages").json()


def test_stages_created_in_workflow_order(client, make_project):
    project = make_project("Stage Order")
    data = _stages(client, project["id"])
    assert data["workflow_id"] == "ai_filmmaking"
    assert [s["sequence"] for s in data["stages"]] == list(range(1, 12))
    assert data["stages"][0]["key"] == "creative_brief"
    assert data["stages"][0]["requires_approval"] is True


def test_approval_flow_and_progress(client, make_project):
    pid = make_project("Approval Flow")["id"]
    save_complete_brief(client, pid, "ai_filmmaking")  # exit condition (Sprint 2)

    assert _patch(client, pid, "creative_brief", "in_progress").json()["started_at"]
    assert _patch(client, pid, "creative_brief", "completed").status_code == 409  # needs approval
    assert _patch(client, pid, "creative_brief", "in_review", "Ready").json()["notes"] == "Ready"

    approved = _patch(client, pid, "creative_brief", "approved").json()
    assert approved["status"] == "approved" and approved["approved_at"]

    data = _stages(client, pid)
    assert data["progress"] == round(100 / 11)
    assert data["current_stage"] == "story_development"
    assert client.get(f"/api/projects/{pid}").json()["progress"] == round(100 / 11)


def test_cannot_skip_ahead(client, make_project):
    pid = make_project("No Skipping")["id"]
    response = _patch(client, pid, "screenplay", "in_progress")
    assert response.status_code == 409
    assert "creative_brief" in response.json()["detail"]


def test_cannot_approve_without_review(client, make_project):
    pid = make_project("No Shortcut")["id"]
    assert _patch(client, pid, "creative_brief", "approved").status_code == 409
    _patch(client, pid, "creative_brief", "in_progress")
    assert _patch(client, pid, "creative_brief", "approved").status_code == 409


def test_request_changes_returns_to_in_progress(client, make_project):
    pid = make_project("Changes")["id"]
    save_complete_brief(client, pid, "ai_filmmaking")
    _patch(client, pid, "creative_brief", "in_progress")
    _patch(client, pid, "creative_brief", "in_review")
    assert _patch(client, pid, "creative_brief", "in_progress").json()["status"] == "in_progress"


def test_non_approval_stage_completes_directly(client, make_project):
    pid = make_project("Direct Complete", workflow_id="industrial_safety_lfi")["id"]
    upload_source_document(client, pid)
    _patch(client, pid, "report_ingestion", "in_progress")
    assert _patch(client, pid, "report_ingestion", "in_review").status_code == 409
    assert _patch(client, pid, "report_ingestion", "completed").json()["status"] == "completed"


def test_reopening_marks_later_work_for_revision(client, make_project):
    pid = make_project("Reopen", workflow_id="industrial_safety_lfi")["id"]
    upload_source_document(client, pid)
    _patch(client, pid, "report_ingestion", "in_progress")
    _patch(client, pid, "report_ingestion", "completed")
    _patch(client, pid, "incident_extraction", "in_progress")
    assert client.post(f"/api/projects/{pid}/lfi/extract").status_code == 200   # Phase 6 gate: evidence extracted
    assert _patch(client, pid, "incident_extraction", "completed").status_code == 200
    _patch(client, pid, "discrepancy_review", "in_progress")

    reopened = _patch(client, pid, "report_ingestion", "in_progress").json()
    assert reopened["completed_at"] is None

    statuses = {s["key"]: s["status"] for s in _stages(client, pid)["stages"]}
    assert statuses["incident_extraction"] == "needs_revision"
    assert statuses["discrepancy_review"] == "needs_revision"
    assert statuses["evidence_verification"] == "not_started"


def test_invalid_status_and_unknown_stage(client, make_project):
    pid = make_project("Invalid")["id"]
    assert _patch(client, pid, "creative_brief", "teleported").status_code == 409
    assert _patch(client, pid, "report_ingestion", "in_progress").status_code == 404  # LFI stage, not in this workflow
    assert client.patch("/api/projects/999999/stages/creative_brief", json={"status": "in_progress"}).status_code == 404
