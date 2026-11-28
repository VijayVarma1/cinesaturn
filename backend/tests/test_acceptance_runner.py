"""Phase 7.2: the workflow acceptance runner, run against the real API with fake engines."""

import json
from pathlib import Path

import pytest

from app.editing import ffmpeg, final
from tests.test_audio import speech  # noqa: F401  (fixture)
from tests.test_director import plan
from tests.test_images_gpu import engines  # noqa: F401  (fixture)
from tests.test_storyboard import shots_reply
from tools.acceptance.runner import AcceptanceError, Runner, to_markdown

SCENARIOS = Path(__file__).resolve().parents[1] / "tools" / "acceptance" / "scenarios"
pytestmark = pytest.mark.skipif(not ffmpeg.discover()["available"], reason="FFmpeg not installed")


@pytest.fixture(autouse=True)
def small_profiles(monkeypatch):
    for name, (aspect, w, h) in {"1080p": ("16:9", 320, 180), "vertical_1080": ("9:16", 180, 320),
                                 "square_1080": ("1:1", 240, 240)}.items():
        monkeypatch.setitem(final.PROFILES, name, (aspect, w, h))


def scenario(name):
    return json.loads((SCENARIOS / f"{name}.json").read_text(encoding="utf-8"))


def no_sleep(_):
    return None


class Person:
    """The test acts as the person who reviews: first portrait candidate, every frame and clip, the film."""

    def __init__(self):
        self.gates = []

    def __call__(self, gate, payload):
        self.gates.append(gate)
        if gate == "portraits":
            return {"use": {str(c["identity_id"]): c["candidates"][0]["asset_id"] for c in payload["characters"]},
                    "reviewer": "test"}
        if gate == "frames":
            return {"approve": [max(s["candidates"], key=lambda a: a["variant"])["asset_id"] for s in payload["shots"]],
                    "reviewer": "test"}
        if gate == "clips":
            return {"approve": [c["clip_id"] for s in payload["shots"] for c in s["clips"][-1:]], "reviewer": "test"}
        return {"approve": True, "note": "watched", "reviewer": "test"}


@pytest.mark.parametrize("name", sorted(p.stem for p in SCENARIOS.glob("*.json")))
def test_every_scenario_brief_is_complete_for_its_workflow(name):
    from app.workflows.registry import get_workflow
    s = scenario(name)
    wf = get_workflow(s["workflow_id"])
    assert s["title"].startswith("[ACCEPTANCE]") and wf and wf.status == "active"
    required = {f.key for f in wf.brief_fields if f.required}
    assert required <= set(s["brief"]), required - set(s["brief"])
    for f in wf.brief_fields:
        if f.options and f.key in s["brief"]:
            assert s["brief"][f.key] in f.options, (f.key, s["brief"][f.key])


def test_runner_refuses_non_acceptance_titles(client):
    with pytest.raises(AcceptanceError):
        Runner(client, {"title": "My real film", "workflow_id": "ai_filmmaking"})


def test_runner_stops_at_first_gate_without_operator_flag(client, engines):  # noqa: F811
    report = Runner(client, scenario("marketing_promotional"), sleep=no_sleep, log=lambda *_: None).run()
    assert report["result"] == "waiting_for_human"
    assert report["steps"][-1]["step"] == "brief" and report["steps"][-1]["status"] == "waiting_for_human"
    stages = client.get(f"/api/projects/{report['project_id']}/stages").json()["stages"]
    assert next(s for s in stages if s["key"] == "creative_brief")["status"] == "not_started"


def short_scene(n, speaker="Mara"):
    return {"heading": "INT. KITCHEN - DAY", "elements": [
        {"type": "action", "text": f"Scene {n}. Steam rises from a cup."},
        {"type": "narration", "text": "Fresh tea, every month."}]}


def test_marketing_vertical_end_to_end(client, engines, speech, monkeypatch):  # noqa: F811
    import tests.test_storyboard as sb
    monkeypatch.setattr(sb, "good_scene", short_scene)
    comfy, ollama = engines
    comfy.native_size = True
    ollama.plan_reply = plan(total=15)
    ollama.shots = lambda prompt: shots_reply(total=5)
    report = Runner(client, scenario("marketing_promotional"), operator_approves=True, sleep=no_sleep, reviewer=Person(),
                    log=lambda *_: None).run()
    failed = [c for c in report["checks"] if not c["passed"]]
    assert report["result"] == "passed", (report["steps"][-1], failed)
    final_step = next(s for s in report["steps"] if s["step"] == "final")["details"]
    assert final_step["profile"] == "vertical_1080" and final_step["subtitles"] == "burned"
    assert {c["check"] for c in report["checks"]} >= {"images at native frame size", "native framing (no crop)",
                                                      "final render QA passed", "project complete"}
    assert all(g["state"] for g in report["gpu"])
    assert "| final | passed |" in to_markdown(report)


def test_creative_with_character_and_location_references(client, engines, speech, monkeypatch):  # noqa: F811
    import tests.test_storyboard as sb
    monkeypatch.setattr(sb, "good_scene", short_scene)
    comfy, ollama = engines
    comfy.native_size, comfy.ipadapter = True, True
    ollama.plan_reply = plan(total=60)
    ollama.shots = lambda prompt: shots_reply(total=20)
    s = scenario("creative_storytelling")
    report = Runner(client, s, operator_approves=True, sleep=no_sleep, reviewer=Person(), log=lambda *_: None).run()
    refs = next(st for st in report["steps"] if st["step"] == "references")["details"]["references"]
    assert {r["kind"] for r in refs} == {"character", "location"}
    assert any(n["class_type"] == "IPAdapterAdvanced" for g in comfy.prompts for n in g.values())
    assert report["result"] in ("passed", "checks_failed"), report["steps"][-1]


def test_marketing_disclaimer_becomes_the_outro(client, engines, speech, monkeypatch):  # noqa: F811
    import tests.test_storyboard as sb
    monkeypatch.setattr(sb, "good_scene", short_scene)
    comfy, ollama = engines
    comfy.native_size = True
    ollama.plan_reply = plan(total=15)
    ollama.shots = lambda prompt: shots_reply(total=5)
    report = Runner(client, scenario("marketing_promotional"), operator_approves=True, sleep=no_sleep, reviewer=Person(),
                    log=lambda *_: None).run()
    pid = report["project_id"]
    final_job = next(r for r in client.get(f"/api/projects/{pid}/timeline").json()["renders"] if r["kind"] == "final")
    assert final_job["settings"]["outro_text"] == "Fictional product used for acceptance testing."
    tid = report["timeline_id"]
    r = client.post(f"/api/projects/{pid}/timeline/{tid}/final", json={"outro_text": "Thanks for watching"})
    assert r.status_code == 422 and "mandatory disclaimer" in r.json()["detail"]


def test_reads_are_retried_once_when_the_connection_drops():
    import httpx

    from tools.acceptance.runner import Runner

    calls = []

    class Flaky:
        def request(self, method, path, json=None):
            calls.append(method)
            if len(calls) == 1:
                raise httpx.RemoteProtocolError("Server disconnected without sending a response.")
            return httpx.Response(200, json={"ok": True})

    r = Runner(Flaky(), {"title": "[ACCEPTANCE] x", "workflow_id": "w"}, sleep=lambda s: None)
    assert r.get("/api/health") == {"ok": True} and calls == ["GET", "GET"]


def test_industrial_safety_lfi_end_to_end_from_a_report(client, engines, speech, monkeypatch):  # noqa: F811
    import tests.test_storyboard as sb
    monkeypatch.setattr(sb, "good_scene", short_scene)
    real_identities = sb.identity_reply

    def lfi_identities():   # the real model proposes from the derived plan, which places the story in a "Work area"
        reply = real_identities()
        reply["identities"].append({"kind": "location", "name": "Work area", "appearance": "Packing hall",
                                    "details": "", "palette": "grey", "distinguishing_features": "",
                                    "prompt_fragment": "WORK AREA: bright factory packing hall, conveyor line"})
        reply["identities"].append({"kind": "character", "name": "Operator", "appearance": "Adult worker in PPE",
                                    "details": "", "palette": "hi-vis yellow", "distinguishing_features": "",
                                    "prompt_fragment": "OPERATOR: anonymous adult man in hard hat and hi-vis vest"})
        return reply
    monkeypatch.setattr(sb, "identity_reply", lfi_identities)
    comfy, ollama = engines
    comfy.native_size = True
    ollama.shots = lambda prompt: shots_reply(total=20, provenance="illustrative", location="Work area", characters=["Operator"])
    s = scenario("industrial_safety_lfi")
    s["_dir"] = str(SCENARIOS)
    report = Runner(client, s, operator_approves=True, sleep=no_sleep, reviewer=Person(), log=lambda *_: None).run()
    steps = {st["step"]: st for st in report["steps"]}
    failed = [c for c in report["checks"] if not c["passed"]]
    assert report["result"] == "passed", (report["steps"][-1], failed)
    assert steps["extract"]["details"]["evidence"] > 5
    assert steps["narrative"]["details"]["plan_scenes"]
    # regressions found in Phase 10: a consistent report (no discrepancies) must still be approvable, and the
    # screenplay stage must accept the narrative-derived plan, so the project reaches 100%
    assert steps["extract"]["details"]["discrepancies"] == 0
    assert steps["sync"]["details"]["progress"] == 100


def test_blocked_storyboard_is_fixed_as_a_reviewer_would():
    import httpx

    calls = []
    detail = ("Blocking problems: Scene 1: Shot 4: must not depict injury (workflow visual-safety rule). "
              "Scene 2: Shot 1: characters without a locked visual identity: Operator. "
              "Scene 2: Shot 9: characters without a locked visual identity: Operator.")

    class App:
        approvals = 0

        def request(self, method, path, json=None):
            calls.append((method, path, json))
            if path.endswith("/approve"):
                App.approvals += 1
                return httpx.Response(409, json={"detail": detail}) if App.approvals == 1 else httpx.Response(200, json={})
            if path.endswith("/storyboard/identities"):
                return httpx.Response(201, json={"identities": [{"id": 7, "name": json["name"]}]})
            if path.endswith("/storyboard"):
                return httpx.Response(200, json={"storyboard": {"generation_status": "complete"}})
            return httpx.Response(200, json={})

        post = lambda self, path, json=None: self.request("POST", path, json)  # noqa: E731

    r = Runner(App(), {"title": "[ACCEPTANCE] x", "workflow_id": "w"}, operator_approves=True, sleep=lambda s: None,
               log=lambda *_: None)
    r.pid = 1
    fixes = r.approve_storyboard(3)
    assert fixes[0] == "locked an anonymous look for 'Operator'"
    assert any(p.endswith("/identities/7/lock") for _, p, _ in calls)
    revise = [(p, b) for _, p, b in calls if p.endswith("/scenes/1/revise")]
    assert revise and "must not depict injury" in revise[0][1]["notes"]
    assert not any(p.endswith("/scenes/2/revise") for _, p, _ in calls)     # scene 2 only lacked an identity
