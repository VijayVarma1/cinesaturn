"""
AI Director concept editing: edit, Improve with AI (proposal accept/reject), regenerate one concept, duplicate,
restore, compare, approve one exact version, and the production plan made from - and checked against - that version.
The model is simulated (tests/test_director.py's DirectorOllama); tools/concept_editing_live.py runs the same
scenario against the real local Qwen3 14B.
"""

import json
from pathlib import Path

import httpx
import pytest
from alembic import command
from sqlalchemy import text

from app.ai.providers.ollama import OllamaProvider
from app.ai.registry import set_provider_instance
from app.core.database import build_engine
from app.core.migrations import _alembic_config, run_migrations
from tests.test_director import DirectorOllama, approved_project, concept, state


def refined(title="Refined", ending="A stronger ending.", summary="Made the ending more impactful.") -> dict:
    body = concept(9)
    body.update({"title": title, "synopsis": f"Revised narrative. {ending}", "revision_summary": summary,
                 "characters": [{"name": "Asha", "description": "Shift engineer."}]})
    return body


class ConceptOllama(DirectorOllama):
    """Also answers single-concept requests (refine / regenerate)."""

    def __init__(self):
        super().__init__()
        self.single_reply = refined()

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else {}
        schema = body.get("format") or {}
        if request.url.path == "/api/chat" and "revision_summary" in schema.get("properties", {}):
            self.requests.append(body)
            return httpx.Response(200, json={
                "model": body["model"], "message": {"content": json.dumps(self.single_reply)}, "done_reason": "stop",
                "prompt_eval_count": 400, "eval_count": 600, "total_duration": 1, "load_duration": 0, "eval_duration": 1,
            })
        return super().__call__(request)


@pytest.fixture
def ollama():
    fake = ConceptOllama()
    set_provider_instance("ollama", OllamaProvider("ollama", "http://127.0.0.1:11434", 30, transport=httpx.MockTransport(fake)))
    yield fake
    set_provider_instance("ollama", None)


def with_concepts(client, make_project, title):
    pid = approved_project(client, make_project, title)
    job = client.post(f"/api/projects/{pid}/director/concepts", json={"count": 3})
    assert client.get(f"/api/ai/jobs/{job.json()['id']}").json()["status"] == "succeeded"
    s = state(client, pid)
    return pid, s["concepts"]["id"], s


def item(s, cid):
    return next(c for c in s["concept_versions"] if c["concept_id"] == cid)


def edited(s, cid, **changes):
    content = dict(item(s, cid)["current"]["content"])
    content.update(changes)
    return content


def test_generation_records_version_1_and_keeps_the_original(client, make_project, ollama):
    pid, oid, s = with_concepts(client, make_project, "Versions Start")
    assert [c["concept_id"] for c in s["concept_versions"]] == ["C1", "C2", "C3"]
    for c in s["concept_versions"]:
        assert c["current"]["version"] == 1 and c["current"]["source"] == "ai_generated"
        assert c["proposal"] is None and c["approved_version_id"] is None
    assert s["concepts"]["content"]["concepts"][0]["title"] == "Concept 1"


def test_each_concept_is_edited_independently(client, make_project, ollama):
    pid, oid, s = with_concepts(client, make_project, "Independent Edits")
    base = item(s, "C1")["current"]["id"]
    r = client.put(f"/api/projects/{pid}/director/concepts/{oid}/C1", json={
        "content": edited(s, "C1", title="Dawn Shift", synopsis="A long narrative. " * 200, tone="Proud, warm",
                          visual_style="Golden hour, anamorphic", characters=[{"name": "Asha", "description": "Lead"}]),
        "base_version_id": base})
    assert r.status_code == 200, r.text
    s = r.json()
    c1 = item(s, "C1")
    assert c1["current"]["version"] == 2 and c1["current"]["source"] == "user_edited"
    assert c1["current"]["content"]["title"] == "Dawn Shift" and len(c1["current"]["content"]["synopsis"]) > 1500
    assert "Title" in c1["current"]["summary"] and "Narrative" in c1["current"]["summary"]
    assert [v["version"] for v in c1["versions"]] == [2, 1]
    assert c1["versions"][1]["content"]["title"] == "Concept 1"  # original kept
    for other in ("C2", "C3"):
        assert item(s, other)["current"]["version"] == 1

    s = client.put(f"/api/projects/{pid}/director/concepts/{oid}/C3",
                   json={"content": edited(s, "C3", key_scenes=["One", "Two"])}).json()
    assert item(s, "C3")["current"]["version"] == 2 and item(s, "C1")["current"]["version"] == 2


def test_edit_validation_conflicts_and_no_op(client, make_project, ollama):
    pid, oid, s = with_concepts(client, make_project, "Edit Guards")
    url = f"/api/projects/{pid}/director/concepts/{oid}/C1"
    assert client.put(url, json={"content": edited(s, "C1", title="")}).status_code == 422
    assert client.put(url, json={"content": edited(s, "C1")}).json()["detail"].startswith("Nothing has changed")
    stale_base = item(s, "C1")["current"]["id"]
    assert client.put(url, json={"content": edited(s, "C1", title="A")}).status_code == 200
    conflict = client.put(url, json={"content": edited(s, "C1", title="B"), "base_version_id": stale_base})
    assert conflict.status_code == 409 and "changed since you opened it" in conflict.json()["detail"]
    assert client.put(f"/api/projects/{pid}/director/concepts/{oid}/C9", json={"content": edited(s, "C1", title="X")}).status_code == 404


def test_ai_refinement_is_a_proposal_until_accepted(client, make_project, ollama):
    pid, oid, s = with_concepts(client, make_project, "Refine Accept")
    s = client.put(f"/api/projects/{pid}/director/concepts/{oid}/C1",
                   json={"content": edited(s, "C1", title="My Edit")}).json()
    job = client.post(f"/api/projects/{pid}/director/concepts/{oid}/C1/refine", json={"instruction": "Make the ending more impactful"})
    assert job.status_code == 202
    assert client.get(f"/api/ai/jobs/{job.json()['id']}").json()["status"] == "succeeded"
    sent = ollama.requests[-1]["messages"][1]["content"]
    assert "My Edit" in sent and "Make the ending more impactful" in sent

    s = state(client, pid)
    c1 = item(s, "C1")
    assert c1["current"]["version"] == 2 and c1["current"]["content"]["title"] == "My Edit"  # not overwritten
    proposal = c1["proposal"]
    assert proposal["version"] == 3 and proposal["status"] == "proposed" and proposal["source"] == "ai_refined"
    assert proposal["summary"] == "Made the ending more impactful."
    assert proposal["instruction"] == "Make the ending more impactful"
    assert proposal["based_on_version_id"] == c1["current"]["id"]

    again = client.post(f"/api/projects/{pid}/director/concepts/{oid}/C1/refine", json={"instruction": "Again"})
    assert again.status_code == 409 and "pending AI revision" in again.json()["detail"]
    approve_proposal = client.post(f"/api/projects/{pid}/director/concepts/{oid}/select",
                                   json={"concept_id": "C1", "version_id": proposal["id"]})
    assert approve_proposal.status_code == 409

    s = client.post(f"/api/projects/{pid}/director/concepts/{oid}/revisions/{proposal['id']}/accept").json()
    c1 = item(s, "C1")
    assert c1["proposal"] is None
    assert c1["current"]["version"] == 3 and c1["current"]["content"]["title"] == "Refined"
    assert [v["version"] for v in c1["versions"]] == [3, 2, 1]


def test_rejected_refinement_is_kept_but_never_current(client, make_project, ollama):
    pid, oid, s = with_concepts(client, make_project, "Refine Reject")
    job = client.post(f"/api/projects/{pid}/director/concepts/{oid}/C2/refine", json={"instruction": "More realistic"})
    assert client.get(f"/api/ai/jobs/{job.json()['id']}").json()["status"] == "succeeded"
    proposal = item(state(client, pid), "C2")["proposal"]
    s = client.post(f"/api/projects/{pid}/director/concepts/{oid}/revisions/{proposal['id']}/reject").json()
    c2 = item(s, "C2")
    assert c2["proposal"] is None and c2["current"]["version"] == 1
    assert c2["versions"][0]["status"] == "rejected" and c2["versions"][0]["version"] == 2
    assert client.post(f"/api/projects/{pid}/director/concepts/{oid}/revisions/{proposal['id']}/accept").status_code == 409
    rejected_approval = client.post(f"/api/projects/{pid}/director/concepts/{oid}/select",
                                    json={"concept_id": "C2", "version_id": proposal["id"]})
    assert rejected_approval.status_code == 409


def test_regenerating_one_concept_leaves_the_others_unchanged(client, make_project, ollama):
    pid, oid, s = with_concepts(client, make_project, "Regenerate One")
    before = {c["concept_id"]: c["current"] for c in s["concept_versions"]}
    ollama.single_reply = refined(title="A New Second Concept", summary="Told from the night shift instead.")
    job = client.post(f"/api/projects/{pid}/director/concepts/{oid}/C2/regenerate", json={"direction": "night shift"})
    assert client.get(f"/api/ai/jobs/{job.json()['id']}").json()["status"] == "succeeded"
    prompt = ollama.requests[-1]["messages"][1]["content"]
    assert "Concept 1" in prompt and "Concept 3" in prompt and "night shift" in prompt

    s = state(client, pid)
    c2 = item(s, "C2")
    assert c2["current"]["version"] == 2 and c2["current"]["source"] == "ai_regenerated"
    assert c2["current"]["content"]["title"] == "A New Second Concept"
    assert c2["versions"][1]["content"]["title"] == "Concept 2"  # previous kept
    for cid in ("C1", "C3"):
        assert item(s, cid)["current"] == before[cid]


def test_compare_restore_and_duplicate(client, make_project, ollama):
    pid, oid, s = with_concepts(client, make_project, "Compare Restore")
    v1 = item(s, "C1")["current"]["id"]
    s = client.put(f"/api/projects/{pid}/director/concepts/{oid}/C1",
                   json={"content": edited(s, "C1", title="Edited", tone="Bright")}).json()
    v2 = item(s, "C1")["current"]["id"]
    diff = client.get(f"/api/projects/{pid}/director/concepts/{oid}/compare", params={"a": v1, "b": v2}).json()
    assert diff["changed_fields"] == ["title", "tone"]
    title = next(f for f in diff["fields"] if f["field"] == "title")
    assert title["a"] == "Concept 1" and title["b"] == "Edited"
    other = client.get(f"/api/projects/{pid}/director/concepts/{oid}/compare",
                       params={"a": v1, "b": item(s, "C2")["current"]["id"]})
    assert other.status_code == 422

    s = client.post(f"/api/projects/{pid}/director/concepts/{oid}/restore", json={"version_id": v1}).json()
    c1 = item(s, "C1")
    assert c1["current"]["version"] == 3 and c1["current"]["source"] == "restored"
    assert c1["current"]["content"]["title"] == "Concept 1" and c1["current"]["summary"] == "Restored from version 1"

    s = client.post(f"/api/projects/{pid}/director/concepts/{oid}/duplicate", json={"version_id": v2}).json()
    c4 = item(s, "C4")
    assert c4["current"]["source"] == "duplicated" and c4["current"]["content"]["title"] == "Edited (copy)"
    assert [c["concept_id"] for c in s["concept_versions"]] == ["C1", "C2", "C3", "C4"]


def test_approving_an_edited_version_drives_the_plan(client, make_project, ollama):
    pid, oid, s = with_concepts(client, make_project, "Approve Edited")
    s = client.put(f"/api/projects/{pid}/director/concepts/{oid}/C1", json={"content": edited(
        s, "C1", title="Dawn Shift", synopsis="Asha restarts the unit at dawn.", tone="Proud",
        key_scenes=["Control room alarm", "Sunrise over the flare stack"],
        characters=[{"name": "Asha", "description": "Shift engineer, calm under pressure."}])}).json()
    v2 = item(s, "C1")["current"]
    s = client.post(f"/api/projects/{pid}/director/concepts/{oid}/select",
                    json={"concept_id": "C1", "version_id": v2["id"]}).json()
    assert s["selected"]["concept"]["version"] == 2 and s["selected"]["concept"]["title"] == "Dawn Shift"
    assert item(s, "C1")["approved_version_id"] == v2["id"]
    assert item(s, "C1")["versions"][0]["approved"] is True

    job = client.post(f"/api/projects/{pid}/director/plan", json={})
    assert client.get(f"/api/ai/jobs/{job.json()['id']}").json()["status"] == "succeeded"
    prompt = ollama.requests[-1]["messages"][1]["content"]
    for text_ in ("Dawn Shift", "Asha restarts the unit at dawn.", "Proud", "Sunrise over the flare stack",
                  "Asha: Shift engineer, calm under pressure.", "version 2"):
        assert text_ in prompt, text_
    assert "Concept 1" not in prompt
    plan = state(client, pid)["plan"]
    assert plan["content"]["concept"] == {"id": "C1", "title": "Dawn Shift", "logline": v2["content"]["logline"],
                                          "version": 2, "version_id": v2["id"]}
    s = client.post(f"/api/projects/{pid}/director/plan/{plan['id']}/approve").json()
    assert s["approved_plan_id"] == plan["id"]


def test_editing_after_approval_needs_a_new_approval(client, make_project, ollama):
    pid, oid, s = with_concepts(client, make_project, "Reapproval")
    client.post(f"/api/projects/{pid}/director/concepts/{oid}/select", json={"concept_id": "C1"})
    job = client.post(f"/api/projects/{pid}/director/plan", json={})
    client.get(f"/api/ai/jobs/{job.json()['id']}")
    plan = state(client, pid)["plan"]
    assert client.post(f"/api/projects/{pid}/director/plan/{plan['id']}/approve").json()["approved_plan_id"] == plan["id"]

    s = client.put(f"/api/projects/{pid}/director/concepts/{oid}/C1",
                   json={"content": edited(state(client, pid), "C1", title="Changed After Approval")}).json()
    c1 = item(s, "C1")
    assert c1["current"]["version"] == 2 and c1["approved_version_id"] == c1["versions"][1]["id"]
    # the approved version (1) still drives production until version 2 is approved
    assert s["selected"]["concept"]["version"] == 1 and s["approved_plan_id"] == plan["id"]

    s = client.post(f"/api/projects/{pid}/director/concepts/{oid}/select",
                    json={"concept_id": "C1", "version_id": c1["current"]["id"]}).json()
    assert s["selected"]["concept"]["version"] == 2
    assert s["approved_plan_id"] is None  # the plan for version 1 no longer counts
    stale = client.post(f"/api/projects/{pid}/director/plan/{plan['id']}/approve")
    assert stale.status_code == 409
    assert "earlier version" in stale.json()["detail"] or "superseded" in stale.json()["detail"]


def test_plan_for_an_unapproved_version_cannot_be_approved(client, make_project, ollama):
    pid, oid, s = with_concepts(client, make_project, "Version Guard")
    client.post(f"/api/projects/{pid}/director/concepts/{oid}/select", json={"concept_id": "C2"})
    job = client.post(f"/api/projects/{pid}/director/plan", json={})
    client.get(f"/api/ai/jobs/{job.json()['id']}")
    draft = state(client, pid)["plan"]
    s = client.put(f"/api/projects/{pid}/director/concepts/{oid}/C2",
                   json={"content": edited(state(client, pid), "C2", tone="Different")}).json()
    client.post(f"/api/projects/{pid}/director/concepts/{oid}/select",
                json={"concept_id": "C2", "version_id": item(s, "C2")["current"]["id"]})
    r = client.post(f"/api/projects/{pid}/director/plan/{draft['id']}/approve")
    assert r.status_code == 409 and "earlier version of C2" in r.json()["detail"]


def test_concept_editing_is_locked_with_the_story_stage(client, make_project, ollama):
    pid, oid, s = with_concepts(client, make_project, "Locked Edits")
    client.post(f"/api/projects/{pid}/director/concepts/{oid}/select", json={"concept_id": "C1"})
    job = client.post(f"/api/projects/{pid}/director/plan", json={})
    client.get(f"/api/ai/jobs/{job.json()['id']}")
    client.post(f"/api/projects/{pid}/director/plan/{state(client, pid)['plan']['id']}/approve")
    for status in ("in_progress", "in_review"):
        assert client.patch(f"/api/projects/{pid}/stages/story_development", json={"status": status}).status_code == 200
    r = client.put(f"/api/projects/{pid}/director/concepts/{oid}/C1", json={"content": edited(s, "C1", title="Late")})
    assert r.status_code == 409 and "Reopen it" in r.json()["detail"]
    assert client.post(f"/api/projects/{pid}/director/concepts/{oid}/C1/refine", json={"instruction": "x"}).status_code == 409


def test_brief_change_makes_concepts_read_only(client, make_project, ollama):
    from tests.helpers import COMPLETE_BRIEFS
    pid, oid, s = with_concepts(client, make_project, "Stale Edits")
    client.patch(f"/api/projects/{pid}/stages/creative_brief", json={"status": "in_progress"})
    client.put(f"/api/projects/{pid}/brief", json={"data": {**COMPLETE_BRIEFS["ai_filmmaking"], "genre": "Drama"}})
    for status in ("in_review", "approved"):
        client.patch(f"/api/projects/{pid}/stages/creative_brief", json={"status": status})
    r = client.put(f"/api/projects/{pid}/director/concepts/{oid}/C1", json={"content": edited(s, "C1", title="Old brief")})
    assert r.status_code == 409 and "older brief" in r.json()["detail"]


def test_revisions_survive_a_restart(client, make_project, ollama):
    pid, oid, s = with_concepts(client, make_project, "Restart Survives")
    client.put(f"/api/projects/{pid}/director/concepts/{oid}/C1", json={"content": edited(s, "C1", title="Persisted")})
    import main
    from fastapi.testclient import TestClient
    with TestClient(main.app) as fresh:  # a new app lifespan: migrations run again, state is read from disk
        c1 = item(fresh.get(f"/api/projects/{pid}/director").json(), "C1")
    assert c1["current"]["content"]["title"] == "Persisted" and [v["version"] for v in c1["versions"]] == [2, 1]


def test_migration_backfills_existing_concepts_and_keeps_approved_plans_valid(tmp_path):
    db_path = tmp_path / "old.db"
    engine = build_engine(f"sqlite:///{db_path.as_posix()}")
    command.upgrade(_alembic_config(engine), "0014_voice_studio")
    concepts = {"concepts": [{"id": f"C{i}", **concept(i)} for i in (1, 2, 3)]}
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO projects (id, title, genre, description, status, created_at, workflow_id) "
                          "VALUES (1, 'Old', '', '', 'active', '2026-11-01 10:00:00.000000', 'ai_filmmaking')"))
        conn.execute(text(
            "INSERT INTO director_outputs (id, project_id, kind, version, status, brief_version, selected_concept_id, "
            "direction, content, created_at, approved_at) VALUES (1, 1, 'concepts', 1, 'approved', 1, 'C2', '', "
            ":c, '2026-11-01 10:05:00.000000', '2026-11-01 10:06:00.000000')"), {"c": json.dumps(concepts)})
    engine.dispose()

    engine = build_engine(f"sqlite:///{db_path.as_posix()}")
    result = run_migrations(engine, backup_dir=tmp_path / "backups")
    assert result["revision_after"] == "0016_shot_image_settings" and result["backup"]
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT concept_id, version, source, status, approved_at, created_at, content "
                                 "FROM director_concept_versions ORDER BY concept_id")).all()
        selected = conn.execute(text("SELECT selected_concept_version_id, content FROM director_outputs")).one()
    assert [(r[0], r[1], r[2], r[3]) for r in rows] == [("C1", 1, "ai_generated", "saved"), ("C2", 1, "ai_generated", "saved"),
                                                         ("C3", 1, "ai_generated", "saved")]
    assert rows[1][4] is not None and rows[0][4] is None and rows[0][5] == "2026-11-01 10:05:00.000000"
    assert json.loads(rows[1][6])["title"] == "Concept 2"
    assert selected[0] is not None and json.loads(selected[1]) == concepts  # original output untouched
    engine.dispose()
    assert Path(result["backup"]).exists()
