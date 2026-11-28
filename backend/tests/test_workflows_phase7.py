"""Phase 7: workflow expansion, optional stages, native vertical/square composition, workflow defaults."""

import pytest

from app.director.prompts import system_prompt as director_prompt
from app.screenplay.prompts import system_prompt as screenplay_prompt
from app.storyboard.schemas import IMAGE_SPEC_VERSION, Shot, build_image_spec
from app.workflows.registry import get_workflow, list_workflows
from app.workflows.stages import STAGE_CATALOGUE
from tests.helpers import COMPLETE_BRIEFS, save_complete_brief
from tests.test_images_gpu import engines  # noqa: F401  (fixture)
from tests.test_director import plan
from tests.test_storyboard import lock_all, sb_ollama, shots_reply  # noqa: F401  (fixture)

NEW = ["product_explainer", "corporate_films", "education_training", "documentaries", "marketing_promotional",
       "creative_storytelling"]
SHARED = {k for k, s in STAGE_CATALOGUE.items() if s.domain == "core"}

PE_BRIEF = {"product_name": "Brightpath route planner", "product_information": "A desktop app that plans delivery routes.",
            "features": ["Imports addresses from a spreadsheet", "Plans routes in one click"],
            "benefits": ["Fewer miles driven", "Drivers get printed route sheets"],
            "audience": "Small delivery businesses", "duration": "30 seconds",
            "call_to_action": "Try the free demo at example.com", "aspect_ratio": "9:16", "language": "English"}


def stage(client, pid, key, status):
    return client.patch(f"/api/projects/{pid}/stages/{key}", json={"status": status})


@pytest.mark.parametrize("wid", NEW)
def test_new_workflows_are_complete_configurations_of_the_shared_engines(wid):
    wf = get_workflow(wid)
    assert wf is not None and wf.status == "active"
    keys = [s.key for s in wf.stages]
    assert set(keys) <= SHARED, "new workflows reuse the shared engines only"
    assert {"creative_brief", "screenplay", "storyboard", "image_generation", "audio_production", "editing",
            "quality_review", "final_export"} <= set(keys)
    assert next(s for s in wf.stages if s.key == "video_generation").optional is True
    assert wf.director and wf.director.enabled and wf.director.concept_stage in keys and wf.director.constraints
    assert any(f.key == "aspect_ratio" for f in wf.brief_fields)
    assert wf.screenplay.conventions and wf.audio.narration_style and wf.render.default_format in wf.render.formats
    assert wf.validation.max_film_seconds
    assert "Conventions for this workflow" in screenplay_prompt(wf)
    assert "Audio conventions" in director_prompt(wf)
    assert not wf.director.plan_source            # only LFI derives its plan from a narrative


def test_existing_workflows_unchanged_except_optional_video():
    film, lfi = get_workflow("ai_filmmaking"), get_workflow("industrial_safety_lfi")
    assert film.screenplay.conventions == [] and film.audio.narration_style == "" and film.storyboard.generated_image_label == ""
    assert lfi.director.plan_source == "learning_narrative" and lfi.storyboard.generated_image_label
    for wf in (film, lfi):
        assert [s.key for s in wf.stages if s.optional] == ["video_generation"]
    assert len(list_workflows()) == 8


def test_optional_stage_can_be_skipped_but_required_cannot(client, make_project):
    pid = make_project("Skip", workflow_id="corporate_films")["id"]
    r = stage(client, pid, "screenplay", "skipped")
    assert r.status_code == 409 and "optional" in r.json()["detail"]
    r = stage(client, pid, "video_generation", "skipped")
    assert r.status_code == 409 and "earlier stages are not finished" in r.json()["detail"]
    stages = client.get(f"/api/projects/{pid}/stages").json()["stages"]
    video = next(s for s in stages if s["key"] == "video_generation")
    assert video["optional"] is True and next(s for s in stages if s["key"] == "screenplay")["optional"] is False


def test_native_vertical_and_square_specs_landscape_untouched():
    cfg = get_workflow("marketing_promotional").storyboard
    shot = Shot(shot_type="close_up", camera_angle="eye_level", description="A hand holds the phone showing the app.",
                duration_seconds=3, transition="cut", characters=[], location="")
    def spec(aspect):
        return build_image_spec(shot=shot, shot_id="X", identities={}, style="", aspect_ratio=aspect,
                                negative_prompt="", disclosure_labels={},
                                composition_guidance=cfg.composition_guidance.get(aspect, ""))
    v, sq, land = spec("9:16"), spec("1:1"), spec("16:9")
    assert (v["width"], v["height"]) == (768, 1344) and v["spec_version"] == "1.2" and "vertical 9:16 frame" in v["prompt"]
    assert (sq["width"], sq["height"]) == (1024, 1024) and "square 1:1 frame" in sq["prompt"]
    assert land["spec_version"] == IMAGE_SPEC_VERSION and "frame" not in land["prompt"].split(",")[1]


def test_workflow_requires_subtitles_for_final_render(client, make_project):
    pid = make_project("Ad", workflow_id="marketing_promotional")["id"]
    r = client.post(f"/api/projects/{pid}/timeline/1/final", json={"subtitles": "none"})
    assert r.status_code == 422 and "must carry subtitles" in r.json()["detail"]


def test_product_explainer_vertical_through_the_shared_pipeline(client, make_project, engines, sb_ollama):  # noqa: F811
    comfy, _ = engines
    comfy.native_size = True
    sb_ollama.plan_reply = plan(total=30)
    def shots(prompt):
        reply = shots_reply(total=10)
        reply["shots"][2].update(shot_type="text_card", description="Text card: 'It's simple. Try the demo at example.com.'",
                                 characters=[], location="")
        return reply
    sb_ollama.shots = shots
    pid = make_project("Explainer", workflow_id="product_explainer")["id"]
    r = client.put(f"/api/projects/{pid}/brief", json={"data": PE_BRIEF})
    assert r.status_code == 200 and r.json()["complete"], r.text
    for s in ("in_progress", "in_review", "approved"):
        assert stage(client, pid, "creative_brief", s).status_code == 200
    client.post(f"/api/projects/{pid}/director/concepts", json={})
    cid = client.get(f"/api/projects/{pid}/director").json()["concepts"]["id"]
    client.post(f"/api/projects/{pid}/director/concepts/{cid}/select", json={"concept_id": "C1"})
    client.post(f"/api/projects/{pid}/director/plan", json={})
    plan_id = client.get(f"/api/projects/{pid}/director").json()["plan"]["id"]
    assert client.post(f"/api/projects/{pid}/director/plan/{plan_id}/approve").status_code == 200
    system = sb_ollama.requests[0]["messages"][0]["content"]
    assert "Product Explainer" in system and "call to action" in system.lower()   # workflow conventions reach the model
    client.post(f"/api/projects/{pid}/screenplay/generate")
    sid = client.get(f"/api/projects/{pid}/screenplay").json()["screenplay"]["id"]
    assert client.post(f"/api/projects/{pid}/screenplay/{sid}/approve", json={"acknowledge_warnings": True}).status_code == 200
    client.post(f"/api/projects/{pid}/storyboard/identities/propose")
    lock_all(client, pid)
    from tests.test_images_gpu import approve_portraits
    approve_portraits(client, pid)                   # Phase 11: characters are drawn from approved portraits
    client.post(f"/api/projects/{pid}/storyboard/generate")
    shot_prompts = [r["messages"][-1]["content"] for r in sb_ollama.requests if "shots" in (r.get("format") or {}).get("properties", {})]
    assert shot_prompts and all("Frame format: 9:16" in p for p in shot_prompts)
    sb = client.get(f"/api/projects/{pid}/storyboard").json()["storyboard"]
    specs = [sh["image_spec"] for sc in sb["scenes"] for sh in sc["shots"]]
    assert all((s["width"], s["height"], s["spec_version"]) == (768, 1344, "1.2") for s in specs)
    assert client.post(f"/api/projects/{pid}/storyboard/{sb['id']}/approve", json={"acknowledge_warnings": True}).status_code == 200
    client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
    shots = client.get(f"/api/projects/{pid}/images").json()["shots"]
    cards = [s for s in shots if s["shot"]["shot_type"] == "text_card"]
    assert cards and all(not s["assets"] for s in cards)          # never sent to the diffusion model
    painted = len(comfy.prompts)
    r = client.post(f"/api/projects/{pid}/images/text-cards", json={})
    assert r.status_code == 201 and len(comfy.prompts) == painted
    made = r.json()["created"]
    assert {a["status"] for a in made} == {"candidate"}              # a human still approves each card
    assert made[0]["generation"]["text"] == "It's simple. Try the demo at example.com."
    shots = client.get(f"/api/projects/{pid}/images").json()["shots"]
    assert all(s["assets"][0]["width"] == 768 and s["assets"][0]["height"] == 1344 for s in shots)
    for s in shots:
        client.post(f"/api/assets/{s['assets'][0]['id']}/approve")
    tl = client.post(f"/api/projects/{pid}/timeline/generate", json={}).json()   # no format: from the brief
    assert tl["content"]["format"] == "9:16" and tl["content"]["framing"] == "fill"
    assert not any("keeps only" in w for w in tl["validation"]["warnings"])     # nothing is cropped away
    state = client.get(f"/api/projects/{pid}/timeline").json()
    assert state["default_format"] == "9:16" and state["render_defaults"]["default_format"] == "16:9"
    # sync marks done what approved work supports and skips the optional video stage
    r = client.post(f"/api/projects/{pid}/stages/sync").json()
    assert {"stage": "video_generation", "result": "skipped"} in r["changes"]


def test_card_text_and_native_render():
    import io

    from PIL import Image

    from app.images.text_cards import card_text, render_card
    assert card_text("Text card: 'It's hard to keep going when the light isn't right.'") == \
        "It's hard to keep going when the light isn't right."
    assert card_text('Text on screen: "Learn more at example.com."') == "Learn more at example.com."
    assert card_text("Text card displayed at the bottom of the frame: 'Find your perfect light.'") == "Find your perfect light."
    assert card_text("Plain words only") == "Plain words only"
    for size in ((768, 1344), (1024, 1024), (1536, 640)):
        assert Image.open(io.BytesIO(render_card("A long sentence " * 12, *size))).size == size


def test_identity_proposal_asks_for_presentation(client, make_project, sb_ollama):  # noqa: F811
    from tests.test_storyboard import screenplay_approved_project
    pid = screenplay_approved_project(client, make_project, "Presentation")
    client.post(f"/api/projects/{pid}/storyboard/identities/propose")
    prompt = next(r for r in sb_ollama.requests if "identities" in (r.get("format") or {}).get("properties", {}))
    assert "man, woman, boy, girl" in prompt["messages"][-1]["content"]


def test_generated_transitions_fit_short_shots():
    from app.editing.timeline import build_content
    def spec(i, d, t):
        return {"shot_id": f"S{i}", "scene": 1, "disclosure_label": None,
                "shot": {"duration_seconds": d, "transition": t, "movement": "static", "description": ""}}
    content = build_content([spec(1, 4, "fade_to_black"), spec(2, 0.5, "dissolve"), spec(3, 0.5, "cut"),
                             spec(4, 3, "cut")], {})
    c = content["clips"]
    assert c[0]["transition"] != "cut" and c[0]["transition_duration"] <= 0.25
    assert c[1]["transition"] != "cut" and c[1]["transition_duration"] <= 0.25
    for a, b in zip(c, c[1:]):
        if a["transition"] != "cut":
            assert a["transition_duration"] <= min(a["duration"], b["duration"]) / 2


def test_model_schemas_are_bounded():
    from app.ai.providers.ollama import bounded_schema
    from app.storyboard.schemas import MAX_SHOTS, shot_json_schema
    s = shot_json_schema(["wide"], ["creative"], ["Mara"], ["Lighthouse"], ["Lamp"])
    shots = s["properties"]["shots"]
    assert shots["maxItems"] == MAX_SHOTS and shots["items"]["properties"]["characters"]["maxItems"] == 8
    assert shots["items"]["properties"]["description"]["maxLength"] == 600
    raw = {"type": "object", "properties": {"a": {"type": "array", "items": {"type": "array", "items": {}}},
                                            "b": {"type": "array", "maxItems": 3}, "c": {"type": "array", "minItems": 90}}}
    b = bounded_schema(raw)
    assert b["properties"]["a"]["maxItems"] == 60 and b["properties"]["a"]["items"]["maxItems"] == 60
    assert b["properties"]["b"]["maxItems"] == 3 and b["properties"]["c"]["maxItems"] == 90
    assert "maxItems" not in raw["properties"]["a"]                      # caller's schema untouched


def test_identity_names_follow_the_screenplay():
    from types import SimpleNamespace as P

    from app.storyboard.service import canonical_names
    props = [P(kind="character", name="The Woman"), P(kind="location", name="the Suburban Home!"),
             P(kind="character", name="Presenter (hand)"), P(kind="prop", name="The Cup")]
    canonical_names(props, [("character", "Woman"), ("location", "Suburban Home"), ("character", "Presenter")])
    assert [p.name for p in props] == ["Woman", "Suburban Home", "Presenter", "The Cup"]


def test_card_and_label_text_fit_every_frame():
    from app.editing.final import text_size, wrap_text
    for w, h in ((1920, 1080), (1080, 1920), (1080, 1080)):
        size = text_size(w, h, 14, 24)
        assert size == min(w, h) // 14
        lines = wrap_text("Fictional product used for acceptance testing. " * 2, size, w).split("\n")
        assert all(len(ln) * 0.56 * size <= w * 0.86 for ln in lines)
    label = wrap_text("ILLUSTRATIVE — AI-GENERATED, NOT ARCHIVE FOOTAGE", text_size(1080, 1920, 32, 16), 1080, fill=0.6)
    assert all(len(ln) * 0.56 * 33 <= 1080 * 0.6 for ln in label.split("\n"))


def test_style_leads_and_named_characters_are_attached():
    shot = Shot(shot_type="close_up", camera_angle="eye_level", description="The vibrant paper boat bobs in a puddle.",
                duration_seconds=3, transition="cut", characters=[], location="")
    ids = {"Paper Boat": {"id": 1, "kind": "character", "version": 1,
                          "prompt_fragment": "PAPER BOAT: an object, a white folded paper boat"},
           "Harbour Master": {"id": 2, "kind": "character", "version": 1, "prompt_fragment": "HARBOUR MASTER: a man"}}
    spec = build_image_spec(shot=shot, shot_id="X", identities=ids, style="Storybook watercolour", aspect_ratio="16:9",
                            negative_prompt="", disclosure_labels={})
    assert spec["prompt"].startswith("Storybook watercolour style. close up shot") and spec["spec_version"] == "1.3"
    assert "PAPER BOAT" in spec["prompt"] and "HARBOUR MASTER" not in spec["prompt"]
    plain = build_image_spec(shot=shot, shot_id="X", identities={}, style="", aspect_ratio="16:9",
                             negative_prompt="", disclosure_labels={})
    assert plain["spec_version"] == IMAGE_SPEC_VERSION and plain["prompt"].startswith("close up shot")


def test_existing_storyboards_keep_their_prompt_assembly(client, make_project, sb_ollama, monkeypatch):  # noqa: F811
    from app.core.database import SessionLocal
    from app.models.storyboard import Storyboard
    from tests.test_storyboard import lock_all, screenplay_approved_project
    monkeypatch.setitem(COMPLETE_BRIEFS, "ai_filmmaking", {**COMPLETE_BRIEFS["ai_filmmaking"], "visual_style": "Dark and atmospheric"})
    pid = screenplay_approved_project(client, make_project, "Pinned")
    client.post(f"/api/projects/{pid}/storyboard/identities/propose")
    lock_all(client, pid)
    client.post(f"/api/projects/{pid}/storyboard/generate")
    def spec():
        sb = client.get(f"/api/projects/{pid}/storyboard").json()["storyboard"]
        return sb["scenes"][0]["shots"][0]["image_spec"]
    new = spec()
    with SessionLocal() as db:                       # as if planned before Phase 7.2
        db.query(Storyboard).filter(Storyboard.project_id == pid).update({"spec_assembly": None})
        db.commit()
    old = spec()
    assert new["spec_version"] == "1.3" and old["spec_version"] == IMAGE_SPEC_VERSION
    assert new["prompt"] != old["prompt"]
