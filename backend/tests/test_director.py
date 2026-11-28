"""
AI Director tests against a simulated Ollama that answers with
schema-shaped JSON. Covers the full flow, the approval gates, stale
detection, validation of model output and the LFI evidence guard.
"""

import json

import httpx
import pytest

from app.ai.providers.ollama import OllamaProvider
from app.ai.registry import set_provider_instance
from app.director.schemas import ProductionPlan, check_plan, parse_duration_seconds
from tests.helpers import COMPLETE_BRIEFS, save_complete_brief


def concept(n: int) -> dict:
    return {
        "title": f"Concept {n}",
        "logline": f"Logline {n}.",
        "synopsis": f"Synopsis {n}.",
        "tone": "Haunting",
        "visual_style": "Moody coastal light",
        "structure": ["Setup", "Discovery", "Resolution"],
        "key_scenes": ["Lighthouse at dusk", "The signal", "Descent"],
        "brief_alignment": [{"brief_field": "Genre", "how_addressed": "A slow-burn mystery."}],
        "risks": ["Underwater shots are hard to keep consistent."],
    }


def plan(total=600, scenes=3, extra_character=False) -> dict:
    each = total // scenes
    return {
        "title": "The Signal",
        "summary": "A keeper follows the light.",
        "total_duration_seconds": each * scenes,
        "scenes": [
            {
                "number": i, "title": f"Scene {i}", "purpose": "Advance", "duration_seconds": each,
                "setting": "Lighthouse", "characters": ["Mara"] + (["Ghost"] if extra_character and i == 1 else []),
                "visual_notes": "Low light", "audio_notes": "Wind",
            }
            for i in range(1, scenes + 1)
        ],
        "characters": [{"name": "Mara", "role": "Keeper", "description": "Weathered, stubborn."}],
        "locations": [{"name": "Lighthouse", "description": "On a cliff."}],
        "stage_plan": [{"stage_key": "screenplay", "objective": "Write it", "deliverables": ["Script"]}],
        "audio": {"narration_style": "None", "music_direction": "Sparse strings"},
        "risks": [],
    }


class DirectorOllama:
    """Replies with concepts or a plan depending on the schema requested."""

    def __init__(self):
        self.concept_reply = None
        self.plan_reply = plan()
        self.requests: list[dict] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else {}
        if request.url.path != "/api/chat":
            return httpx.Response(200, json={"models": []})
        self.requests.append(body)
        schema = body.get("format") or {}
        if "concepts" in schema.get("properties", {}):
            count = schema["properties"]["concepts"]["minItems"]
            reply = self.concept_reply or {"concepts": [concept(i) for i in range(1, count + 1)]}
        else:
            reply = self.plan_reply
        return httpx.Response(200, json={
            "model": body["model"], "message": {"content": json.dumps(reply)}, "done_reason": "stop",
            "prompt_eval_count": 500, "eval_count": 800,
            "total_duration": 40_000_000_000, "load_duration": 8_000_000_000, "eval_duration": 30_000_000_000,
        })


@pytest.fixture
def ollama():
    fake = DirectorOllama()
    set_provider_instance("ollama", OllamaProvider("ollama", "http://127.0.0.1:11434", 30, transport=httpx.MockTransport(fake)))
    yield fake
    set_provider_instance("ollama", None)


def _stage(client, pid, key, status):
    response = client.patch(f"/api/projects/{pid}/stages/{key}", json={"status": status})
    return response


def approved_project(client, make_project, title="Director Film"):
    pid = make_project(title)["id"]
    save_complete_brief(client, pid, "ai_filmmaking")
    for status in ("in_progress", "in_review", "approved"):
        assert _stage(client, pid, "creative_brief", status).status_code == 200
    return pid


def state(client, pid):
    return client.get(f"/api/projects/{pid}/director").json()


def test_requires_approved_brief(client, make_project, ollama):
    pid = make_project("No Brief")["id"]
    s = state(client, pid)
    assert s["enabled"] is True and s["brief"]["approved"] is False
    response = client.post(f"/api/projects/{pid}/director/concepts", json={})
    assert response.status_code == 409
    assert "Approve the creative brief" in response.json()["detail"]
    assert ollama.requests == []


def test_full_flow_concepts_select_plan_approve(client, make_project, ollama):
    pid = approved_project(client, make_project)

    job = client.post(f"/api/projects/{pid}/director/concepts", json={"count": 3, "direction": "Keep it eerie"})
    assert job.status_code == 202
    job = client.get(f"/api/ai/jobs/{job.json()['id']}").json()
    assert job["status"] == "succeeded"
    assert job["load_ms"] == 8000 and job["generation_ms"] == 30000
    assert job["tokens_per_second"] == round(800 / 30, 1)  # generation time only, not model load

    sent = ollama.requests[0]
    assert sent["think"] is False
    assert sent["format"]["properties"]["concepts"]["minItems"] == 3
    system, user = sent["messages"][0]["content"], sent["messages"][1]["content"]
    assert "AI Director of CineForge" in system and "small enough to stay visually consistent" in system
    assert COMPLETE_BRIEFS["ai_filmmaking"]["concept"] in user and "Keep it eerie" in user

    s = state(client, pid)
    concepts = s["concepts"]
    assert concepts["status"] == "draft" and concepts["version"] == 1
    assert [c["id"] for c in concepts["content"]["concepts"]] == ["C1", "C2", "C3"]
    assert s["selected"] is None

    s = client.post(f"/api/projects/{pid}/director/concepts/{concepts['id']}/select", json={"concept_id": "C2"}).json()
    assert s["selected"]["concept"]["title"] == "Concept 2"
    assert s["concepts"]["status"] == "approved"

    job = client.post(f"/api/projects/{pid}/director/plan", json={})
    assert client.get(f"/api/ai/jobs/{job.json()['id']}").json()["status"] == "succeeded"
    plan_prompt = ollama.requests[-1]["messages"][1]["content"]
    assert "Concept 2" in plan_prompt and "600 seconds" in plan_prompt and "story_development" in plan_prompt
    assert "screenplay" in ollama.requests[-1]["format"]["properties"]["stage_plan"]["items"]["properties"]["stage_key"]["enum"]

    s = state(client, pid)
    plan_output = s["plan"]
    assert plan_output["status"] == "draft"
    assert plan_output["content"]["concept"]["id"] == "C2"
    assert plan_output["content"]["validation"]["warnings"] == []
    assert s["approved_plan_id"] is None

    s = client.post(f"/api/projects/{pid}/director/plan/{plan_output['id']}/approve").json()
    assert s["approved_plan_id"] == plan_output["id"]


def test_story_stage_gated_on_concept_and_plan(client, make_project, ollama):
    pid = approved_project(client, make_project, "Gated Story")
    _stage(client, pid, "story_development", "in_progress")
    blocked = _stage(client, pid, "story_development", "in_review")
    assert blocked.status_code == 409 and "no AI Director concept" in blocked.json()["detail"]

    client.post(f"/api/projects/{pid}/director/concepts", json={})
    concepts = state(client, pid)["concepts"]
    client.post(f"/api/projects/{pid}/director/concepts/{concepts['id']}/select", json={"concept_id": "C1"})
    blocked = _stage(client, pid, "story_development", "in_review")
    assert "no production plan has been approved" in blocked.json()["detail"]

    client.post(f"/api/projects/{pid}/director/plan", json={})
    plan_id = state(client, pid)["plan"]["id"]
    client.post(f"/api/projects/{pid}/director/plan/{plan_id}/approve")
    assert _stage(client, pid, "story_development", "in_review").status_code == 200

    # While in review the direction is locked
    locked = client.post(f"/api/projects/{pid}/director/concepts", json={})
    assert locked.status_code == 409 and "Reopen" in locked.json()["detail"]
    assert state(client, pid)["locked"] is True


def test_selecting_another_concept_supersedes_plan(client, make_project, ollama):
    pid = approved_project(client, make_project, "Change Mind")
    client.post(f"/api/projects/{pid}/director/concepts", json={})
    cid = state(client, pid)["concepts"]["id"]
    client.post(f"/api/projects/{pid}/director/concepts/{cid}/select", json={"concept_id": "C1"})
    client.post(f"/api/projects/{pid}/director/plan", json={})
    plan_id = state(client, pid)["plan"]["id"]
    client.post(f"/api/projects/{pid}/director/plan/{plan_id}/approve")
    assert state(client, pid)["approved_plan_id"] == plan_id

    s = client.post(f"/api/projects/{pid}/director/concepts/{cid}/select", json={"concept_id": "C3"}).json()
    assert s["approved_plan_id"] is None
    assert s["plan"]["status"] == "superseded"
    stale = client.post(f"/api/projects/{pid}/director/plan/{plan_id}/approve")
    assert stale.status_code == 409


def test_brief_revision_makes_selection_stale(client, make_project, ollama):
    pid = approved_project(client, make_project, "Stale")
    client.post(f"/api/projects/{pid}/director/concepts", json={})
    cid = state(client, pid)["concepts"]["id"]
    client.post(f"/api/projects/{pid}/director/concepts/{cid}/select", json={"concept_id": "C1"})

    # Revise and re-approve the brief
    _stage(client, pid, "creative_brief", "in_progress")
    client.put(f"/api/projects/{pid}/brief", json={"data": {**COMPLETE_BRIEFS["ai_filmmaking"], "genre": "Drama"}})
    _stage(client, pid, "creative_brief", "in_review")
    _stage(client, pid, "creative_brief", "approved")

    s = state(client, pid)
    assert s["brief"]["version"] == 2
    assert s["selected"] is None
    assert s["concepts"]["stale"] is True
    response = client.post(f"/api/projects/{pid}/director/concepts/{cid}/select", json={"concept_id": "C2"})
    assert response.status_code == 409 and "older brief" in response.json()["detail"]


def test_invalid_model_output_is_rejected(client, make_project, ollama):
    pid = approved_project(client, make_project, "Bad Output")
    ollama.concept_reply = {"concepts": [{"title": "Only a title"}]}
    job_id = client.post(f"/api/projects/{pid}/director/concepts", json={}).json()["id"]
    job = client.get(f"/api/ai/jobs/{job_id}").json()
    assert job["status"] == "failed" and job["error_code"] == "invalid_output"
    assert "did not meet the director's requirements" in job["error_message"]
    s = state(client, pid)
    assert s["concepts"] is None and s["last_job"]["status"] == "failed"


def test_plan_warnings_are_computed_not_trusted(client, make_project, ollama):
    pid = approved_project(client, make_project, "Warnings")
    ollama.plan_reply = plan(total=240, extra_character=True) | {"total_duration_seconds": 999}
    client.post(f"/api/projects/{pid}/director/concepts", json={})
    cid = state(client, pid)["concepts"]["id"]
    client.post(f"/api/projects/{pid}/director/concepts/{cid}/select", json={"concept_id": "C1"})
    client.post(f"/api/projects/{pid}/director/plan", json={})
    warnings = state(client, pid)["plan"]["content"]["validation"]["warnings"]
    assert any("brief targets 10m" in w for w in warnings)
    assert any("states 999s" in w for w in warnings)
    assert any("Ghost" in w for w in warnings)


def test_truncated_output_reports_context_limit(client, make_project):
    def truncated(request):
        if request.url.path != "/api/chat":
            return httpx.Response(200, json={"models": []})
        body = json.loads(request.content)
        return httpx.Response(200, json={"model": body["model"], "message": {"content": '{"concepts": ['}, "done_reason": "length"})

    set_provider_instance("ollama", OllamaProvider("ollama", "http://127.0.0.1:11434", 30, transport=httpx.MockTransport(truncated)))
    try:
        pid = approved_project(client, make_project, "Truncated")
        job_id = client.post(f"/api/projects/{pid}/director/concepts", json={}).json()["id"]
        job = client.get(f"/api/ai/jobs/{job_id}").json()
        assert job["error_code"] == "invalid_output" and "ran out of room" in job["error_message"]
    finally:
        set_provider_instance("ollama", None)


def test_lfi_director_disabled_until_evidence_exists(client, make_project, ollama):
    pid = make_project("LFI Director", workflow_id="industrial_safety_lfi")["id"]
    s = state(client, pid)
    assert s["enabled"] is False and "verified incident evidence" in s["disabled_reason"]
    response = client.post(f"/api/projects/{pid}/director/concepts", json={})
    assert response.status_code == 409 and "learning narrative" in response.json()["detail"]  # plan comes from the LFI narrative
    assert ollama.requests == []


def test_request_validation(client, make_project, ollama):
    pid = approved_project(client, make_project, "Validation")
    assert client.post(f"/api/projects/{pid}/director/concepts", json={"count": 9}).status_code == 422
    assert client.post(f"/api/projects/{pid}/director/plan", json={}).status_code == 409  # no concept selected
    assert client.post(f"/api/projects/{pid}/director/concepts/999/select", json={"concept_id": "C1"}).status_code == 404
    assert client.get("/api/projects/999999/director").status_code == 404


def test_duration_parsing_and_plan_checks():
    assert parse_duration_seconds("10 minutes") == 600
    assert parse_duration_seconds("90 seconds") == 90
    assert parse_duration_seconds("2 hours") == 7200
    assert parse_duration_seconds("soon") is None
    good = ProductionPlan.model_validate(plan())
    assert check_plan(good, 600, {"screenplay"}) == []
    assert any("not in this workflow" in w for w in check_plan(good, 600, {"editing"}))


def test_character_annotations_match_profiles():
    annotated = plan()
    annotated["scenes"][0]["characters"] = ["Mara (in vision)", "Mara (voice)"]
    assert check_plan(ProductionPlan.model_validate(annotated), 600, {"screenplay"}) == []


def test_concept_prompt_demands_real_differences():
    from app.director.prompts import concepts_prompt
    from app.workflows.registry import get_workflow

    text = concepts_prompt(get_workflow("ai_filmmaking"), "T", COMPLETE_BRIEFS["ai_filmmaking"], 3)
    assert "differ from the others in at least two" in text


def _to_plan(client, pid):
    client.post(f"/api/projects/{pid}/director/concepts", json={})
    cid = state(client, pid)["concepts"]["id"]
    client.post(f"/api/projects/{pid}/director/concepts/{cid}/select", json={"concept_id": "C1"})
    client.post(f"/api/projects/{pid}/director/plan", json={})
    return state(client, pid)["plan"]


def test_plan_warnings_must_be_acknowledged(client, make_project, ollama):
    pid = approved_project(client, make_project, "Acknowledge")
    ollama.plan_reply = plan() | {"total_duration_seconds": 999}  # one warning, no blocking error
    plan_output = _to_plan(client, pid)
    assert plan_output["content"]["validation"]["errors"] == []
    assert len(plan_output["content"]["validation"]["warnings"]) == 1

    refused = client.post(f"/api/projects/{pid}/director/plan/{plan_output['id']}/approve")
    assert refused.status_code == 428 and "confirm you accept" in refused.json()["detail"]

    ok = client.post(f"/api/projects/{pid}/director/plan/{plan_output['id']}/approve", json={"acknowledge_warnings": True})
    assert ok.status_code == 200
    approval = state(client, pid)["plan"]["content"]["approval"]
    assert approval["warnings_acknowledged"] and approval["acknowledged_at"]


def test_blocking_plan_errors_cannot_be_approved(client, make_project, ollama):
    pid = approved_project(client, make_project, "Blocking")
    ollama.plan_reply = plan(total=90)  # 90s against a 600s target: > 50% off
    plan_output = _to_plan(client, pid)
    assert plan_output["content"]["validation"]["errors"]
    refused = client.post(f"/api/projects/{pid}/director/plan/{plan_output['id']}/approve", json={"acknowledge_warnings": True})
    assert refused.status_code == 409 and "blocking problems" in refused.json()["detail"]


def test_plan_schema_carries_the_validator_bounds():
    """Phase 11 rework live run: a 121-character role failed a plan; the model must be told the limits."""
    from app.director.schemas import ProductionPlan, plan_json_schema
    props = plan_json_schema(["screenplay"])["properties"]
    assert props["characters"]["items"]["properties"]["role"]["maxLength"] == \
        ProductionPlan.model_fields["characters"].annotation.__args__[0].model_fields["role"].metadata[0].max_length
    assert props["title"]["maxLength"] == 120 and props["scenes"]["items"]["properties"]["purpose"]["maxLength"] == 400
