from tests.helpers import COMPLETE_BRIEFS, save_complete_brief


def _brief(client, pid):
    return client.get(f"/api/projects/{pid}/brief").json()


def _stage(client, pid, key, status):
    return client.patch(f"/api/projects/{pid}/stages/{key}", json={"status": status})


def test_empty_brief_reports_schema_and_missing_fields(make_project, client):
    pid = make_project("Brief Schema")["id"]
    brief = _brief(client, pid)
    assert brief["version"] == 0
    assert brief["complete"] is False
    assert set(brief["missing_required"]) == {"concept", "genre", "duration"}
    assert any(f["key"] == "visual_style" and f["type"] == "select" for f in brief["fields"])


def test_saving_creates_versions(make_project, client):
    pid = make_project("Versions")["id"]
    first = client.put(f"/api/projects/{pid}/brief", json={"data": {"concept": "  Draft idea  "}}).json()
    assert first["version"] == 1
    assert first["data"] == {"concept": "Draft idea"}
    assert first["complete"] is False

    second = save_complete_brief(client, pid, "ai_filmmaking")
    assert second["version"] == 2 and second["complete"] is True

    versions = client.get(f"/api/projects/{pid}/brief/versions").json()
    assert [v["version"] for v in versions] == [2, 1]
    assert versions[1]["data"]["concept"] == "Draft idea"  # history preserved


def test_validation_rejects_bad_values(make_project, client):
    pid = make_project("Validation")["id"]
    response = client.put(f"/api/projects/{pid}/brief", json={"data": {
        "genre": "Not A Genre",
        "unknown_field": "x",
        "concept": 42,
    }})
    assert response.status_code == 422
    errors = response.json()["detail"]["errors"]
    assert set(errors) == {"genre", "unknown_field", "concept"}
    assert _brief(client, pid)["version"] == 0  # nothing saved


def test_lfi_brief_uses_lfi_fields(make_project, client):
    pid = make_project("LFI Brief", workflow_id="industrial_safety_lfi")["id"]
    assert "concept" in client.put(f"/api/projects/{pid}/brief", json={"data": {"concept": "x"}}).json()["detail"]["errors"]
    saved = save_complete_brief(client, pid, "industrial_safety_lfi")
    assert saved["complete"] is True


def test_brief_stage_cannot_be_submitted_without_complete_brief(make_project, client):
    pid = make_project("Gate")["id"]
    _stage(client, pid, "creative_brief", "in_progress")

    blocked = _stage(client, pid, "creative_brief", "in_review")
    assert blocked.status_code == 409
    assert "no creative brief" in blocked.json()["detail"]

    client.put(f"/api/projects/{pid}/brief", json={"data": {"concept": "only a concept"}})
    blocked = _stage(client, pid, "creative_brief", "in_review")
    assert "missing required fields: genre, duration" in blocked.json()["detail"]

    save_complete_brief(client, pid, "ai_filmmaking")
    assert _stage(client, pid, "creative_brief", "in_review").status_code == 200


def test_brief_locked_in_review_and_after_approval(make_project, client):
    pid = make_project("Locked")["id"]
    _stage(client, pid, "creative_brief", "in_progress")
    save_complete_brief(client, pid, "ai_filmmaking")
    _stage(client, pid, "creative_brief", "in_review")

    locked = client.put(f"/api/projects/{pid}/brief", json={"data": COMPLETE_BRIEFS["ai_filmmaking"]})
    assert locked.status_code == 409

    _stage(client, pid, "creative_brief", "approved")
    brief = _brief(client, pid)
    assert brief["approved_at"] is not None  # approved version is recorded
    assert client.put(f"/api/projects/{pid}/brief", json={"data": {}}).status_code == 409

    # Reopening the stage unlocks a new version; the approved one stays in history.
    _stage(client, pid, "creative_brief", "in_progress")
    revised = client.put(f"/api/projects/{pid}/brief", json={"data": {**COMPLETE_BRIEFS["ai_filmmaking"], "genre": "Drama"}}).json()
    assert revised["version"] == 2 and revised["approved_at"] is None
    versions = client.get(f"/api/projects/{pid}/brief/versions").json()
    assert versions[1]["approved_at"] is not None


def test_stage_payload_reports_conditions(make_project, client):
    pid = make_project("Conditions")["id"]
    stages = client.get(f"/api/projects/{pid}/stages").json()["stages"]
    brief_stage = next(s for s in stages if s["key"] == "creative_brief")
    assert brief_stage["manual"] is False
    assert brief_stage["exit_conditions"][0]["name"] == "brief_complete"
    assert brief_stage["exit_conditions"][0]["satisfied"] is False

    storyboard = next(s for s in stages if s["key"] == "storyboard")  # engine not built yet (Sprint 4)
    assert storyboard["manual"] is True and storyboard["exit_conditions"] == []
    screenplay = next(s for s in stages if s["key"] == "screenplay")  # gated since Sprint 3
    assert screenplay["manual"] is False and screenplay["exit_conditions"][0]["name"] == "screenplay_approved"


def test_archived_project_brief_is_read_only(make_project, client):
    pid = make_project("Archived Brief")["id"]
    client.post(f"/api/projects/{pid}/archive")
    assert client.put(f"/api/projects/{pid}/brief", json={"data": {}}).status_code == 409


def test_brief_for_missing_project(client):
    assert client.get("/api/projects/999999/brief").status_code == 404
