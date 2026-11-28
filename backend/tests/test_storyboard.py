"""Storyboard engine tests (simulated Ollama answering identities, then shots)."""

import json

import httpx
import pytest

from app.ai.providers.ollama import OllamaProvider
from app.ai.registry import set_provider_instance
from app.storyboard.schemas import Shot, build_image_spec, check_shots
from app.workflows.registry import get_workflow
from tests.test_director import concept, plan
from tests.test_screenplay import good_scene, planned_project


def identity_reply():
    return {"identities": [
        {"kind": "character", "name": "Mara", "appearance": "Woman in her 50s, weathered face",
         "details": "Navy oilskin coat, wool cap", "palette": "navy, grey", "distinguishing_features": "Scar over left brow",
         "prompt_fragment": "MARA: weathered woman in her 50s, navy oilskin coat, grey wool cap, scar over left eyebrow"},
        {"kind": "location", "name": "Lighthouse", "appearance": "Stone tower on a black cliff",
         "details": "Spiral stair, brass lamp room", "palette": "slate, amber", "distinguishing_features": "Cracked lens",
         "prompt_fragment": "LIGHTHOUSE: whitewashed stone tower on a black basalt cliff, brass lamp room, cracked lens"},
        {"kind": "prop", "name": "Logbook", "appearance": "Leather logbook", "details": "", "palette": "brown",
         "distinguishing_features": "", "prompt_fragment": "LOGBOOK: water-stained leather keeper's logbook"},
    ]}


def shots_reply(total=None, **over):
    n = 3
    each = (total or 40) / n
    base = [{"shot_type": t, "camera_angle": "eye_level", "framing": "rule of thirds", "movement": m, "lens": "35mm",
             "lighting": "cold moonlight", "composition": "keeper small in frame", "description": d,
             "duration_seconds": each, "transition": "cut", "characters": ["Mara"], "location": "Lighthouse",
             "props": [], "provenance": "creative", "on_screen_text": ""}
            for t, m, d in [("wide", "static", "Mara climbs the gallery stairs in the wind."),
                            ("medium", "push_in", "Mara braces against the rail, watching the sea."),
                            ("close_up", "static", "Mara mouths the count of the flashes.")]]
    for shot in base:
        shot.update(over)
    return {"shots": base}


class SBOllama:
    def __init__(self):
        self.shots = lambda prompt: shots_reply()
        self.plan_reply = None
        self.requests: list[dict] = []

    def __call__(self, request):
        body = json.loads(request.content) if request.content else {}
        if request.url.path != "/api/chat":
            return httpx.Response(200, json={"models": []})
        self.requests.append(body)
        props = (body.get("format") or {}).get("properties", {})
        prompt = body["messages"][-1]["content"]
        if "identities" in props:
            reply = identity_reply()
        elif "shots" in props:
            reply = self.shots(prompt)
        elif "concepts" in props:
            reply = {"concepts": [concept(i) for i in range(1, body["format"]["properties"]["concepts"]["minItems"] + 1)]}
        elif "heading" in props:
            reply = good_scene(1)
        else:
            reply = self.plan_reply or plan()
        return httpx.Response(200, json={"model": body["model"], "message": {"content": json.dumps(reply)},
                                         "done_reason": "stop", "eval_count": 100, "eval_duration": 3_000_000_000})


@pytest.fixture
def sb_ollama():
    fake = SBOllama()
    set_provider_instance("ollama", OllamaProvider("ollama", "http://127.0.0.1:11434", 30, transport=httpx.MockTransport(fake)))
    yield fake
    set_provider_instance("ollama", None)


def st(client, pid):
    return client.get(f"/api/projects/{pid}/storyboard").json()


def screenplay_approved_project(client, make_project, title):
    pid = planned_project(client, make_project, title)
    client.post(f"/api/projects/{pid}/screenplay/generate")
    sid = client.get(f"/api/projects/{pid}/screenplay").json()["screenplay"]["id"]
    r = client.post(f"/api/projects/{pid}/screenplay/{sid}/approve", json={"acknowledge_warnings": True})
    assert r.status_code == 200, r.text
    return pid


def lock_all(client, pid):
    for identity in st(client, pid)["identities"]:
        client.post(f"/api/projects/{pid}/storyboard/identities/{identity['id']}/lock")


def test_identities_proposed_then_locked_and_protected(client, make_project, sb_ollama):
    pid = screenplay_approved_project(client, make_project, "Identities")
    state = st(client, pid)
    assert state["missing_or_unlocked"] == ["character: Mara", "location: Lighthouse"]

    client.post(f"/api/projects/{pid}/storyboard/identities/propose")
    state = st(client, pid)  # proposals are stored by the background job
    by_name = {i["name"]: i for i in state["identities"]}
    assert set(by_name) == {"Mara", "Lighthouse", "Logbook"} and not any(i["locked"] for i in by_name.values())
    prompt = sb_ollama.requests[-1]["messages"][-1]["content"]
    assert "- Mara: Keeper" in prompt and "Screenplay action (excerpt)" in prompt

    mara = by_name["Mara"]
    edited = client.put(f"/api/projects/{pid}/storyboard/identities/{mara['id']}",
                        json={"prompt_fragment": "MARA: woman, 50s, red coat", "appearance": "x"}).json()
    assert next(i for i in edited["identities"] if i["name"] == "Mara")["version"] == 2

    client.post(f"/api/projects/{pid}/storyboard/identities/{mara['id']}/lock")
    assert client.put(f"/api/projects/{pid}/storyboard/identities/{mara['id']}",
                      json={"prompt_fragment": "changed"}).status_code == 409
    # Re-proposing never overwrites a locked identity
    client.post(f"/api/projects/{pid}/storyboard/identities/propose")
    state = st(client, pid)
    assert next(i for i in state["identities"] if i["name"] == "Mara")["prompt_fragment"] == "MARA: woman, 50s, red coat"


def test_storyboard_requires_screenplay_and_locked_identities(client, make_project, sb_ollama):
    pid = planned_project(client, make_project, "No Script")
    r = client.post(f"/api/projects/{pid}/storyboard/generate")
    assert r.status_code == 409 and "approved screenplay" in r.json()["detail"]

    pid = screenplay_approved_project(client, make_project, "Unlocked")
    client.post(f"/api/projects/{pid}/storyboard/identities/propose")
    r = client.post(f"/api/projects/{pid}/storyboard/generate")
    assert r.status_code == 409 and "Lock a visual identity" in r.json()["detail"]


def test_full_storyboard_prompts_built_from_identities(client, make_project, sb_ollama):
    pid = screenplay_approved_project(client, make_project, "Full Board")
    client.post(f"/api/projects/{pid}/storyboard/identities/propose")
    lock_all(client, pid)
    client.post(f"/api/projects/{pid}/storyboard/generate")
    board = st(client, pid)["storyboard"]
    assert board["generation_status"] == "complete" and board["shot_count"] == 9

    shot_req = [r for r in sb_ollama.requests if "shots" in (r.get("format") or {}).get("properties", {})]
    assert len(shot_req) == 3  # one request per scene
    schema = shot_req[0]["format"]["properties"]["shots"]["items"]["properties"]
    assert schema["characters"]["items"]["enum"] == ["Mara"]        # may only reference identities
    assert schema["provenance"]["enum"] == ["creative"]
    assert "never describe their appearance" in shot_req[0]["messages"][-1]["content"]

    shot = board["scenes"][0]["shots"][0]
    spec = shot["image_spec"]
    assert "weathered woman in her 50s, navy oilskin coat" in spec["prompt"]   # identity text injected by code
    assert "whitewashed stone tower" in spec["prompt"]
    assert spec["width"] == 1344 and spec["height"] == 768 and spec["spec_version"] == "1.1" and spec["assembly"] == "1.4"
    assert spec["disclosure_label"] is None and spec["provenance"] == "creative"
    assert {r["name"] for r in spec["identity_refs"]} == {"Mara", "Lighthouse"}
    assert shot["shot_id"].startswith(f"P{pid}-SB1-S01-")
    assert spec["seed"] == build_image_spec(shot=Shot.model_validate(shots_reply()["shots"][0]), shot_id=shot["shot_id"],
                                            identities={}, style="", aspect_ratio="16:9", negative_prompt="",
                                            disclosure_labels={})["seed"]  # deterministic


def test_identity_change_makes_storyboard_stale_and_gates_stage(client, make_project, sb_ollama):
    pid = screenplay_approved_project(client, make_project, "Stale Board")
    client.post(f"/api/projects/{pid}/storyboard/identities/propose")
    lock_all(client, pid)
    client.post(f"/api/projects/{pid}/storyboard/generate")
    board = st(client, pid)["storyboard"]
    assert board["current"] is True

    mara = next(i for i in st(client, pid)["identities"] if i["name"] == "Mara")
    client.post(f"/api/projects/{pid}/storyboard/identities/{mara['id']}/unlock")
    client.put(f"/api/projects/{pid}/storyboard/identities/{mara['id']}", json={"prompt_fragment": "MARA: new look"})
    client.post(f"/api/projects/{pid}/storyboard/identities/{mara['id']}/lock")
    assert st(client, pid)["storyboard"]["current"] is False
    r = client.post(f"/api/projects/{pid}/storyboard/{board['id']}/approve", json={"acknowledge_warnings": True})
    assert r.status_code == 409 and "changed since" in r.json()["detail"]


def test_approval_with_acknowledgement_and_exports(client, make_project, sb_ollama):
    pid = screenplay_approved_project(client, make_project, "Approve Board")
    client.post(f"/api/projects/{pid}/storyboard/identities/propose")
    lock_all(client, pid)
    sb_ollama.shots = lambda prompt: shots_reply(total=300)  # far longer than the scenes -> warnings
    client.post(f"/api/projects/{pid}/storyboard/generate")
    board = st(client, pid)["storyboard"]
    assert board["warning_count"] >= 1 and board["error_count"] == 0

    assert client.post(f"/api/projects/{pid}/storyboard/{board['id']}/approve").status_code == 428
    state = client.post(f"/api/projects/{pid}/storyboard/{board['id']}/approve", json={"acknowledge_warnings": True}).json()
    assert state["approved_id"] == board["id"] and state["storyboard"]["approval"]["warnings_acknowledged"]

    specs = client.get(f"/api/projects/{pid}/storyboard/{board['id']}/image-specs.json").json()
    assert specs["format"] == "cineforge.image_generation_specs" and len(specs["shots"]) == 9
    assert specs["shots"][0]["prompt"] and specs["shots"][0]["shot"]["shot_type"] == "wide"
    csv_text = client.get(f"/api/projects/{pid}/storyboard/{board['id']}/shot-list.csv").text
    assert csv_text.splitlines()[0].startswith("shot_id,scene,shot_type") and len(csv_text.splitlines()) == 10


def test_revise_scene_and_invalid_output(client, make_project, sb_ollama):
    pid = screenplay_approved_project(client, make_project, "Revise Board")
    client.post(f"/api/projects/{pid}/storyboard/identities/propose")
    lock_all(client, pid)
    client.post(f"/api/projects/{pid}/storyboard/generate")
    board_id = st(client, pid)["storyboard"]["id"]

    sb_ollama.shots = lambda prompt: shots_reply(shot_type="aerial")
    client.post(f"/api/projects/{pid}/storyboard/{board_id}/scenes/2/revise", json={"notes": "Open with an aerial."})
    scene = st(client, pid)["storyboard"]["scenes"][1]
    assert scene["shots"][0]["shot_type"] == "aerial" and scene["revision"] == 2 and scene["history_count"] == 1
    assert "REVISION requested" in sb_ollama.requests[-1]["messages"][-1]["content"]

    sb_ollama.shots = lambda prompt: {"shots": [{"shot_type": "teleport"}]}
    client.post(f"/api/projects/{pid}/storyboard/{board_id}/scenes/2/revise", json={"notes": "again"})
    scene = st(client, pid)["storyboard"]["scenes"][1]
    assert scene["status"] == "ready" and scene["error"].startswith("Revision failed, previous version kept")


def test_lfi_conventions_and_provenance_rules():
    lfi = get_workflow("industrial_safety_lfi").storyboard
    film = get_workflow("ai_filmmaking").storyboard
    assert set(lfi.provenance) == {"evidence_reference", "verified_reconstruction", "illustrative"}
    assert "ILLUSTRATIVE" in lfi.disclosure_labels["illustrative"]
    assert "diagram" in lfi.shot_types and "aerial" not in lfi.shot_types
    assert film.provenance == ["creative"]

    ids = {"character": {"Operator"}, "location": {"Pump Bay"}, "prop": set()}
    evidence = Shot.model_validate({**shots_reply()["shots"][0], "characters": ["Operator"], "location": "Pump Bay",
                                    "provenance": "evidence_reference", "shot_type": "medium"})
    result = check_shots([evidence], target_seconds=None, speaking_characters=set(), identities=ids,
                         allowed_shot_types=lfi.shot_types, allowed_provenance=lfi.provenance, evidence_available=False)
    assert any("no verified evidence records" in e for e in result["errors"])

    illustrative = evidence.model_copy(update={"provenance": "illustrative"})
    spec = build_image_spec(shot=illustrative, shot_id="X", identities={}, style="", aspect_ratio="16:9",
                            negative_prompt=lfi.negative_prompt, disclosure_labels=lfi.disclosure_labels)
    assert spec["disclosure_label"].startswith("ILLUSTRATIVE")
    assert "real incident photograph" in spec["negative_prompt"] or "photojournalism" in spec["negative_prompt"]


def test_prompt_assembly_v11_selective_and_budgeted():
    long_fragment = "MARA: " + " ".join(["weathered"] * 30) + ". Second sentence about her coat. " + "x " * 40
    ids = {
        "Mara": {"id": 1, "kind": "character", "name": "Mara", "version": 1, "prompt_fragment": long_fragment},
        "Lighthouse": {"id": 2, "kind": "location", "name": "Lighthouse", "version": 1,
                       "prompt_fragment": "LIGHTHOUSE: stone tower on a cliff. Its beam sweeps the sea."},
        "Logbook": {"id": 3, "kind": "prop", "name": "Logbook", "version": 1, "prompt_fragment": "LOGBOOK: leather book"},
        "Rusted Key": {"id": 4, "kind": "prop", "name": "Rusted Key", "version": 1, "prompt_fragment": "KEY: iron key"},
    }
    shot = Shot.model_validate({**shots_reply()["shots"][0],
        "description": "Mara opens the logbook at the desk. The sound of waves echoes through the room.",
        "lighting": "beam dark, single lantern", "props": ["Logbook", "Rusted Key"]})
    spec = build_image_spec(shot=shot, shot_id="T1", identities=ids, style="Dark and atmospheric",
                            aspect_ratio="2.39:1", negative_prompt="n", disclosure_labels={})
    p = spec["prompt"]
    assert "LOGBOOK: leather book" in p and "KEY: iron key" not in p          # only props in frame
    assert spec["omitted_props"] == ["Rusted Key"]
    assert {r["name"] for r in spec["identity_refs"]} == {"Mara", "Lighthouse", "Logbook"}
    assert "echoes" not in p and spec["removed_non_visual"]                    # sounds removed
    assert p.index("beam dark") < p.index("LIGHTHOUSE:")                       # shot lighting before identity
    assert spec["prompt_words"] <= 45 + 15 + 40 + 35 + 15 + 15 + 12 + 20      # within budget
    assert (spec["width"], spec["height"]) == (1536, 640)


def test_transitions_use_fixed_vocabulary():
    from app.storyboard.schemas import TRANSITIONS, normalise_transition, shot_json_schema

    cases = {"fade in from previous scene's end": "fade_in", "smooth cut": "cut", "cut_to": "cut",
             "CUT TO:": "cut", "Fade to black.": "fade_to_black", "dissolve": "dissolve", "none": "none",
             "": "cut", "Match cut on the beam": "match_cut", "a very long poetic description of a transition": "cut"}
    for raw, expected in cases.items():
        assert normalise_transition(raw) == expected, raw
    long = Shot.model_validate({**shots_reply()["shots"][0], "transition": "fade in slowly from the previous scene's final image"})
    assert long.transition == "fade_in"
    schema = shot_json_schema(["wide"], ["creative"], [], [], [])
    assert schema["properties"]["shots"]["items"]["properties"]["transition"]["enum"] == TRANSITIONS


def test_shot_checks():
    ids = {"character": {"Mara"}, "location": {"Lighthouse"}, "prop": set()}
    shots = [Shot.model_validate(s) for s in shots_reply()["shots"]]
    film = get_workflow("ai_filmmaking").storyboard
    ok = check_shots(shots, target_seconds=40, speaking_characters={"Mara"}, identities=ids,
                     allowed_shot_types=film.shot_types, allowed_provenance=film.provenance, evidence_available=False)
    assert ok["errors"] == [] and ok["warnings"] == [] and ok["total_seconds"] == 40

    dup = [shots[0], shots[0].model_copy(update={"camera_angle": "high"})]
    w = check_shots(dup, target_seconds=None, speaking_characters={"Ghost"}, identities=ids,
                    allowed_shot_types=film.shot_types, allowed_provenance=film.provenance, evidence_available=False)["warnings"]
    assert any("repeats the description" in x for x in w) and any("Ghost" in x for x in w)

    same_setup = [shots[0], shots[0].model_copy(update={"description": "Different action entirely here."})]
    w = check_shots(same_setup, target_seconds=None, speaking_characters=set(), identities=ids,
                    allowed_shot_types=film.shot_types, allowed_provenance=film.provenance, evidence_available=False)["warnings"]
    assert any("identical setup" in x for x in w)

    stranger = shots[0].model_copy(update={"characters": ["Stranger"]})
    e = check_shots([stranger], target_seconds=None, speaking_characters=set(), identities=ids,
                    allowed_shot_types=film.shot_types, allowed_provenance=film.provenance, evidence_available=False)["errors"]
    assert any("without a locked visual identity" in x for x in e)
