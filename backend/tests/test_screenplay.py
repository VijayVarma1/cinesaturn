"""
Screenplay engine tests against a simulated Ollama. The fake answers
concepts, plans and scenes according to the JSON schema requested.
"""

import json

import httpx
import pytest

from app.ai.providers.ollama import OllamaProvider
from app.ai.registry import set_provider_instance
from app.core.database import SessionLocal
from app.models.screenplay import ScreenplayScene
from app.screenplay.schemas import SceneContent, check_scene, estimate_seconds, to_fountain
from app.screenplay.service import recover_interrupted
from tests.test_director import approved_project, concept, plan


def good_scene(n: int, speaker: str = "Mara") -> dict:
    return {
        "heading": f"EXT. LIGHTHOUSE GALLERY - NIGHT",
        "elements": [
            {"type": "action", "text": f"Scene {n}. Wind tears at the lamp-room glass. MARA braces against the rail."},
            {"type": "dialogue", "character": speaker, "parenthetical": "(to herself)",
             "text": "Three flashes. Then nothing. Then three again. " * 8},
            {"type": "narration", "text": "Every keeper learns the language of the light. " * 4},
            {"type": "transition", "text": "CUT TO:"},
        ],
    }


class WriterOllama:
    def __init__(self):
        self.scene_reply = None  # callable(n) -> dict, or None for good_scene
        self.fail_scenes: set[int] = set()
        self.requests: list[dict] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else {}
        if request.url.path != "/api/chat":
            return httpx.Response(200, json={"models": []})
        self.requests.append(body)
        props = (body.get("format") or {}).get("properties", {})
        if "concepts" in props:
            n = body["format"]["properties"]["concepts"]["minItems"]
            reply = {"concepts": [concept(i) for i in range(1, n + 1)]}
        elif "heading" in props:
            prompt = body["messages"][-1]["content"]
            number = int(prompt.split("Scene to write — Scene ")[1].split(":")[0])
            if number in self.fail_scenes:
                return httpx.Response(200, json={"model": body["model"], "message": {"content": "not json"}, "done_reason": "stop"})
            reply = self.scene_reply(number) if self.scene_reply else good_scene(number)
        else:
            reply = plan()
        return httpx.Response(200, json={
            "model": body["model"], "message": {"content": json.dumps(reply)}, "done_reason": "stop",
            "prompt_eval_count": 600, "eval_count": 300, "eval_duration": 10_000_000_000,
        })


@pytest.fixture
def writer():
    fake = WriterOllama()
    set_provider_instance("ollama", OllamaProvider("ollama", "http://127.0.0.1:11434", 30, transport=httpx.MockTransport(fake)))
    yield fake
    set_provider_instance("ollama", None)


def planned_project(client, make_project, title):
    pid = approved_project(client, make_project, title)
    client.post(f"/api/projects/{pid}/director/concepts", json={})
    cid = client.get(f"/api/projects/{pid}/director").json()["concepts"]["id"]
    client.post(f"/api/projects/{pid}/director/concepts/{cid}/select", json={"concept_id": "C1"})
    client.post(f"/api/projects/{pid}/director/plan", json={})
    plan_id = client.get(f"/api/projects/{pid}/director").json()["plan"]["id"]
    assert client.post(f"/api/projects/{pid}/director/plan/{plan_id}/approve").status_code == 200
    return pid


def sp(client, pid):
    return client.get(f"/api/projects/{pid}/screenplay").json()


def test_requires_approved_plan(client, make_project, writer):
    pid = approved_project(client, make_project, "No Plan")
    assert sp(client, pid)["plan"] is None
    response = client.post(f"/api/projects/{pid}/screenplay/generate")
    assert response.status_code == 409 and "approved production plan" in response.json()["detail"]


def test_writes_every_scene_with_continuity(client, make_project, writer):
    pid = planned_project(client, make_project, "Full Script")
    state = client.post(f"/api/projects/{pid}/screenplay/generate").json()
    screenplay = sp(client, pid)["screenplay"]
    assert screenplay["generation_status"] == "complete"
    assert [s["status"] for s in screenplay["scenes"]] == ["ready", "ready", "ready"]
    assert screenplay["current"] is True and state["plan"]["scene_count"] == 3

    scene_requests = [r for r in writer.requests if "heading" in (r.get("format") or {}).get("properties", {})]
    assert len(scene_requests) == 3  # one request per scene
    second = scene_requests[1]["messages"][-1]["content"]
    assert "Previous scene: Scene 1" in second and "The previous scene ended with:" in second
    assert "Next scene: Scene 3" in second
    assert "screenwriter of CineForge" in scene_requests[0]["messages"][0]["content"]

    scene = screenplay["scenes"][0]
    assert scene["content"]["heading"] == "EXT. LIGHTHOUSE GALLERY - NIGHT"
    assert scene["content"]["elements"][2]["character"] == "NARRATOR"
    assert scene["content"]["elements"][1]["parenthetical"] == "to herself"


def test_failed_scene_and_regenerate(client, make_project, writer):
    pid = planned_project(client, make_project, "Partial")
    writer.fail_scenes = {2}
    client.post(f"/api/projects/{pid}/screenplay/generate")
    screenplay = sp(client, pid)["screenplay"]
    assert screenplay["generation_status"] == "incomplete"
    assert [s["status"] for s in screenplay["scenes"]] == ["ready", "failed", "ready"]

    blocked = client.post(f"/api/projects/{pid}/screenplay/{screenplay['id']}/approve", json={"acknowledge_warnings": True})
    assert blocked.status_code == 409 and "Scenes not written yet: 2" in blocked.json()["detail"]

    writer.fail_scenes = set()
    client.post(f"/api/projects/{pid}/screenplay/{screenplay['id']}/regenerate-failed")
    assert [s["status"] for s in sp(client, pid)["screenplay"]["scenes"]] == ["ready", "ready", "ready"]


def test_warnings_need_acknowledgement_and_gate_the_stage(client, make_project, writer):
    pid = planned_project(client, make_project, "Warnings Script")
    writer.scene_reply = lambda n: good_scene(n, speaker="Stranger" if n == 2 else "Mara")
    client.post(f"/api/projects/{pid}/screenplay/generate")
    screenplay = sp(client, pid)["screenplay"]
    scene2 = screenplay["scenes"][1]
    assert any("Stranger" in w for w in scene2["checks"]["warnings"])

    client.patch(f"/api/projects/{pid}/stages/story_development", json={"status": "in_progress"})
    client.patch(f"/api/projects/{pid}/stages/story_development", json={"status": "in_review"})
    client.patch(f"/api/projects/{pid}/stages/story_development", json={"status": "approved"})
    for key in ("characters_locations",):
        client.patch(f"/api/projects/{pid}/stages/{key}", json={"status": "in_progress"})
        client.patch(f"/api/projects/{pid}/stages/{key}", json={"status": "completed"})
    client.patch(f"/api/projects/{pid}/stages/screenplay", json={"status": "in_progress"})
    gated = client.patch(f"/api/projects/{pid}/stages/screenplay", json={"status": "in_review"})
    assert gated.status_code == 409 and "no approved screenplay" in gated.json()["detail"]

    refused = client.post(f"/api/projects/{pid}/screenplay/{screenplay['id']}/approve")
    assert refused.status_code == 428
    approved = client.post(f"/api/projects/{pid}/screenplay/{screenplay['id']}/approve", json={"acknowledge_warnings": True}).json()
    assert approved["approved_id"] == screenplay["id"]
    assert approved["screenplay"]["approval"]["warnings_acknowledged"]

    assert client.patch(f"/api/projects/{pid}/stages/screenplay", json={"status": "in_review"}).status_code == 200
    locked = client.post(f"/api/projects/{pid}/screenplay/generate")
    assert locked.status_code == 409 and "Reopen" in locked.json()["detail"]


def test_revise_scene_with_notes_keeps_history(client, make_project, writer):
    pid = planned_project(client, make_project, "Revise")
    client.post(f"/api/projects/{pid}/screenplay/generate")
    sid = sp(client, pid)["screenplay"]["id"]

    writer.scene_reply = lambda n: {**good_scene(n), "heading": "INT. LAMP ROOM - NIGHT"}
    client.post(f"/api/projects/{pid}/screenplay/{sid}/scenes/2/revise", json={"notes": "Move it inside the lamp room."})
    scene = sp(client, pid)["screenplay"]["scenes"][1]
    assert scene["content"]["heading"] == "INT. LAMP ROOM - NIGHT"
    assert scene["revision"] == 2 and scene["history_count"] == 1

    revise_prompt = writer.requests[-1]["messages"][-1]["content"]
    assert "REVISION" in revise_prompt and "Move it inside the lamp room." in revise_prompt
    assert "EXT. LIGHTHOUSE GALLERY - NIGHT" in revise_prompt  # current version supplied

    # A failed revision keeps the previous good version
    writer.fail_scenes = {2}
    client.post(f"/api/projects/{pid}/screenplay/{sid}/scenes/2/revise", json={"notes": "Try again"})
    scene = sp(client, pid)["screenplay"]["scenes"][1]
    assert scene["status"] == "ready" and scene["content"]["heading"] == "INT. LAMP ROOM - NIGHT"
    assert scene["error"].startswith("Revision failed, previous version kept")


def test_manual_edit_validated(client, make_project, writer):
    pid = planned_project(client, make_project, "Edit")
    client.post(f"/api/projects/{pid}/screenplay/generate")
    sid = sp(client, pid)["screenplay"]["id"]

    bad = client.put(f"/api/projects/{pid}/screenplay/{sid}/scenes/1", json={
        "heading": "INT. HOUSE - DAY", "elements": [{"type": "dialogue", "text": "Who said this?"}]})
    assert bad.status_code == 422 and "character" in bad.json()["detail"]

    ok = client.put(f"/api/projects/{pid}/screenplay/{sid}/scenes/1", json={
        "heading": "int. house - day",
        "elements": [{"type": "action", "text": "Mara opens the door."},
                     {"type": "dialogue", "character": "Mara", "text": "Hello?"}]}).json()
    scene = ok["screenplay"]["scenes"][0]
    assert scene["content"]["heading"] == "INT. HOUSE - DAY"
    assert scene["edited_by"] == "user" and scene["history_count"] == 1


def test_export_fountain(client, make_project, writer):
    pid = planned_project(client, make_project, "Export")
    client.post(f"/api/projects/{pid}/screenplay/generate")
    sid = sp(client, pid)["screenplay"]["id"]
    response = client.get(f"/api/projects/{pid}/screenplay/{sid}/export.fountain")
    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"] and ".fountain" in response.headers["content-disposition"]
    text = response.text
    assert text.startswith("Title: The Signal")
    assert "EXT. LIGHTHOUSE GALLERY - NIGHT" in text
    assert "\nMARA\n(to herself)\n" in text
    assert "NARRATOR (V.O.)" in text and "CUT TO:" in text


def test_new_plan_makes_screenplay_stale(client, make_project, writer):
    pid = planned_project(client, make_project, "Stale Script")
    client.post(f"/api/projects/{pid}/screenplay/generate")
    sid = sp(client, pid)["screenplay"]["id"]
    # choose a different concept -> approved plan superseded -> screenplay no longer current
    cid = client.get(f"/api/projects/{pid}/director").json()["concepts"]["id"]
    client.post(f"/api/projects/{pid}/director/concepts/{cid}/select", json={"concept_id": "C2"})
    state = sp(client, pid)
    assert state["plan"] is None and state["screenplay"]["current"] is False
    refused = client.post(f"/api/projects/{pid}/screenplay/{sid}/approve", json={"acknowledge_warnings": True})
    assert refused.status_code == 409 and "older plan" in refused.json()["detail"]


def test_restart_recovery(client, make_project, writer):
    pid = planned_project(client, make_project, "Recovery")
    client.post(f"/api/projects/{pid}/screenplay/generate")
    sid = sp(client, pid)["screenplay"]["id"]
    with SessionLocal() as db:
        scene = db.query(ScreenplayScene).filter_by(screenplay_id=sid, number=1).one()
        scene.status = "generating"
        db.commit()
        assert recover_interrupted(db) >= 1
    scene = sp(client, pid)["screenplay"]["scenes"][0]
    assert scene["status"] == "failed" and "restarted" in scene["error"]


def test_scene_checks_and_estimates():
    content = SceneContent.model_validate(good_scene(1))
    assert content.elements[2].character == "NARRATOR"
    checks = check_scene(content, estimate_seconds(content), {"Mara"})
    assert checks["errors"] == [] and checks["warnings"] == []

    bad_heading = SceneContent.model_validate({**good_scene(1), "heading": "The lighthouse"})
    assert any("Heading" in w for w in check_scene(bad_heading, 30, {"Mara"})["warnings"])

    long_for_slot = check_scene(content, 5, {"Mara"})
    assert any("Estimated running time" in w for w in long_for_slot["warnings"])

    only_transition = SceneContent.model_validate({"heading": "INT. A - DAY", "elements": [{"type": "transition", "text": "CUT TO:"}]})
    assert check_scene(only_transition, 10, set())["errors"]

    fountain = to_fountain("T", [(1, SceneContent.model_validate({"heading": "Somewhere", "elements": [{"type": "action", "text": "x"}]}))])
    assert "\n.SOMEWHERE\n" in fountain  # forced heading for non-standard sluglines


def test_narrator_aliases_and_required_fields():
    from app.screenplay.schemas import scene_json_schema

    content = SceneContent.model_validate({"heading": "INT. A - DAY", "elements": [
        {"type": "narration", "character": "Narration", "parenthetical": "", "text": "Long ago."},
        {"type": "action", "character": "", "parenthetical": "", "text": "Rain."},
    ]})
    assert content.elements[0].character == "NARRATOR"
    assert content.elements[1].character is None and content.elements[1].parenthetical is None
    assert check_scene(content, estimate_seconds(content), set())["warnings"] == []
    required = scene_json_schema()["properties"]["elements"]["items"]["required"]
    assert set(required) == {"type", "character", "parenthetical", "text"}


def test_normalises_common_model_formatting_mistakes():
    content = SceneContent.model_validate({"heading": "INT. A - NIGHT", "elements": [
        {"type": "dialogue", "character": "Lighthouse Keeper", "parenthetical": "",
         "text": "Lighthouse Keeper: (to himself) Another storm."},
        {"type": "narration", "character": "NARRATOR", "parenthetical": "", "text": "Narrator: Long ago."},
        {"type": "transition", "character": "", "parenthetical": "", "text": "cut to: scene 2: strange signal"},
        {"type": "dialogue", "character": "Mara", "parenthetical": "softly", "text": "(whispering) Stay."},
    ]})
    keeper, narrator, transition, mara = content.elements
    assert (keeper.text, keeper.parenthetical) == ("Another storm.", "to himself")
    assert narrator.text == "Long ago."
    assert transition.text == "CUT TO:"
    assert (mara.parenthetical, mara.text) == ("softly", "Stay.")  # an existing parenthetical is kept
    fountain = to_fountain("T", [(1, content)])
    assert "\nLIGHTHOUSE KEEPER\n(to himself)\nAnother storm.\n" in fountain
    assert "\nCUT TO:\n" in fountain


def test_line_copied_from_previous_scene_is_flagged():
    first = SceneContent.model_validate({"heading": "INT. A - NIGHT", "elements": [
        {"type": "narration", "character": "", "parenthetical": "", "text": "In the dark, the past remains."}]})
    second = SceneContent.model_validate({"heading": "INT. A - NIGHT", "elements": [
        {"type": "narration", "character": "", "parenthetical": "", "text": "In the dark - the past remains!"},
        {"type": "dialogue", "character": "Mara", "parenthetical": "", "text": "Yes."}]})
    warnings = check_scene(second, estimate_seconds(second), {"Mara"}, previous=first)["warnings"]
    assert any("Repeats a line from the previous scene" in w for w in warnings)
    assert check_scene(second, estimate_seconds(second), {"Mara"})["warnings"] == []  # no previous scene
