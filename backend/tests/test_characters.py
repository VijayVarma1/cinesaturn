"""Phase 11 rework (owner review of project #22): character identity, portraits and character-linked voices."""

import pytest

from app.ai.providers.comfyui import ComfyUIProvider
from app.core.database import SessionLocal
from app.storyboard.schemas import Shot, build_image_spec
from tests.test_images_gpu import approved_storyboard_project, engines  # noqa: F401  (fixture)
from tests.test_storyboard import st

KEEPER = {"id": 1, "kind": "character", "name": "Keeper", "version": 1, "presentation": "woman", "age": "late 70s",
          "prompt_fragment": "KEEPER: a woman in her late 70s, silver hair in a bun, grey wool coat"}
APPRENTICE = {"id": 2, "kind": "character", "name": "Apprentice", "version": 1, "presentation": "man",
              "age": "early 20s", "prompt_fragment": "APPRENTICE: a young man in his early 20s, dark hair, navy coat"}


def two_shot(**over):
    return Shot.model_validate({"shot_type": "two_shot", "camera_angle": "eye_level", "description": "They talk.",
                                "duration_seconds": 4, "characters": ["Keeper", "Apprentice"], **over})


def test_presentation_is_structured_and_editable(client, make_project, engines):  # noqa: F811
    pid = approved_storyboard_project(client, make_project, "Presentation")
    mara = next(i for i in st(client, pid)["identities"] if i["name"] == "Mara")
    assert mara["attributes"]["presentation"] == "woman"           # taken from 'weathered woman in her 50s'
    client.post(f"/api/projects/{pid}/storyboard/identities/{mara['id']}/unlock")
    url = f"/api/projects/{pid}/storyboard/identities/{mara['id']}"
    body = {"prompt_fragment": mara["prompt_fragment"]}
    assert client.put(url, json={**body, "presentation": "lady"}).status_code == 422
    r = client.put(url, json={**body, "presentation": "man", "age": "50s"})
    assert r.status_code == 200
    mara = next(i for i in st(client, pid)["identities"] if i["name"] == "Mara")
    assert mara["attributes"]["presentation"] == "man" and mara["attributes"]["age"] == "50s"
    assert any("prompt says 'woman'" in w for w in mara["warnings"])   # the text must agree


def test_characters_are_never_drawn_without_an_approved_portrait(client, make_project, engines):  # noqa: F811
    comfy, _ = engines
    pid = approved_storyboard_project(client, make_project, "No portrait", portraits=False)
    r = client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
    assert r.status_code == 409 and "Mara (no approved reference portrait)" in r.json()["detail"]
    assert not comfy.prompts


def test_two_characters_are_placed_and_each_face_confined_to_its_side():
    ids = {"Keeper": KEEPER, "Apprentice": APPRENTICE}
    spec = build_image_spec(shot=two_shot(), shot_id="P1-SB1-S01-01", identities=ids, style="", aspect_ratio="16:9",
                            negative_prompt="", disclosure_labels={}, assembly="1.4")
    assert spec["assembly"] == "1.4" and spec["character_layout"] == ["Keeper", "Apprentice"]
    assert spec["prompt"].endswith("the woman (late 70s) on the left, the man (early 20s) on the right")
    old = build_image_spec(shot=two_shot(), shot_id="P1-SB1-S01-01", identities=ids, style="", aspect_ratio="16:9",
                           negative_prompt="", disclosure_labels={}, assembly="1.3")
    assert "on the left" not in old["prompt"] and old["assembly"] == "1.3"         # finished projects unchanged

    refs = [{"adapter": "face", "weight": 0.75, "start_at": 0.0, "end_at": 1.0, "sha256": "a" * 64,
             "mask": {"index": 0, "of": 2}},
            {"adapter": "face", "weight": 0.75, "start_at": 0.0, "end_at": 1.0, "sha256": "b" * 64,
             "mask": {"index": 1, "of": 2}}]
    settings = {"reference": {"ipadapter_model": "plus.safetensors", "clip_vision_model": "clip.safetensors",
                              "face": {"ipadapter_model": "face.safetensors"}}}
    g = ComfyUIProvider.build_graph({**spec, "references": refs}, "ckpt", settings, "x", ["k.png", "a.png"])
    assert g["22"]["inputs"]["ipadapter_file"] == "face.safetensors"
    left, right = g["31"]["inputs"], g["33"]["inputs"]
    assert left["ipadapter"] == ["22", 0] and left["attn_mask"] == ["62", 0] and right["attn_mask"] == ["65", 0]
    assert g["62"]["inputs"]["x"] == 0 and g["65"]["inputs"]["x"] > 0            # left band, right band
    width = spec["width"]
    assert g["61"]["inputs"]["width"] < width and g["64"]["inputs"]["width"] < width


def test_resolve_v14_puts_faces_first_with_masks(client, make_project, engines):  # noqa: F811
    from app.images.references import resolve_for_spec
    from app.models.storyboard import VisualIdentity
    pid = approved_storyboard_project(client, make_project, "Masks")
    with SessionLocal() as db:
        mara = db.query(VisualIdentity).filter_by(project_id=pid, name="Mara").one()
        spec = {"assembly": "1.4", "character_layout": ["Mara", "Mara"],
                "identity_refs": [{"id": mara.id, "kind": "character", "name": "Mara"}]}
        settings = {"reference": {"weights": {"character": 0.5}, "face": {"weight": 0.8, "start_at": 0.0}}}
        refs = resolve_for_spec(db, spec, settings)
    assert len(refs) == 1 and refs[0]["adapter"] == "face" and refs[0]["weight"] == 0.8 and "mask" not in refs[0]


# ---------------------------------------------------------------- voices

@pytest.fixture
def cast(client, make_project, monkeypatch):
    """A project with a woman, a man and a narrator, and an engine with one female and one male voice."""
    from app.audio import service
    from app.models import VoiceProfile
    from app.models.storyboard import VisualIdentity
    pid = make_project("Voices for characters")["id"]
    voices = [{"id": "Zira", "gender": "Female", "culture": "en-US"}, {"id": "David", "gender": "Male", "culture": "en-US"}]
    monkeypatch.setattr(service, "model_voices", lambda model_id: list(voices))
    with SessionLocal() as db:
        for name, kind, pres in (("Elderly Lighthouse Keeper", "character", "woman"), ("Young Apprentice", "character", "man")):
            db.add(VisualIdentity(project_id=pid, kind=kind, name=name, attributes={"presentation": pres},
                                  prompt_fragment=f"{name.upper()}: a {pres}", reference_asset_ids=[], locked=True))
        for speaker in ("Elderly Lighthouse Keeper", "Young Apprentice", "NARRATOR"):
            db.add(VoiceProfile(project_id=pid, speaker=speaker, model_id="sapi", voice=""))
        db.commit()
    return pid, voices


def profiles(pid):
    from app.models import VoiceProfile
    with SessionLocal() as db:
        return {p.speaker: p for p in db.query(VoiceProfile).filter_by(project_id=pid)}


def test_voice_follows_the_character_never_rotation(client, cast):
    from app.audio.service import assign_voices
    from app.models import Project
    pid, _ = cast
    with SessionLocal() as db:
        problems = assign_voices(db, db.get(Project, pid))
    p = profiles(pid)
    assert not problems
    assert p["Elderly Lighthouse Keeper"].voice == "Zira" and p["Elderly Lighthouse Keeper"].voice_gender == "female"
    assert p["Young Apprentice"].voice == "David" and p["Young Apprentice"].presentation == "man"
    assert p["Elderly Lighthouse Keeper"].identity_id and p["Elderly Lighthouse Keeper"].source == "auto"
    assert p["NARRATOR"].voice and p["Elderly Lighthouse Keeper"].language == "en-US"


def test_no_matching_voice_is_reported_and_blocks_speech(client, cast, monkeypatch):
    from app.audio import service
    from app.models import Project
    pid, voices = cast
    monkeypatch.setattr(service, "model_voices", lambda model_id: [voices[1]])        # only a male voice
    with SessionLocal() as db:
        problems = service.assign_voices(db, db.get(Project, pid))
    assert any("Elderly Lighthouse Keeper is a woman: no female voice" in m for m in problems)
    assert profiles(pid)["Elderly Lighthouse Keeper"].voice == ""                     # never a male voice instead


def test_a_person_can_override_and_the_mismatch_stays_visible(client, cast):
    from app.audio.service import assign_voices, serialize_profile
    from app.models import Project
    pid, _ = cast
    with SessionLocal() as db:
        assign_voices(db, db.get(Project, pid))
    keeper = profiles(pid)["Elderly Lighthouse Keeper"]
    r = client.put(f"/api/projects/{pid}/audio/voices/{keeper.id}",
                   json={"voice": "David", "accent": "Scottish", "style": "slow, gravelly"})
    assert r.status_code == 200
    keeper = profiles(pid)["Elderly Lighthouse Keeper"]
    assert keeper.source == "user" and keeper.voice == "David" and keeper.accent == "Scottish"
    with SessionLocal() as db:
        assign_voices(db, db.get(Project, pid))                                      # never overrides a person's choice
    keeper = profiles(pid)["Elderly Lighthouse Keeper"]
    assert keeper.voice == "David"
    assert serialize_profile(keeper)["problem"] == "Elderly Lighthouse Keeper is a woman but the voice 'David' is male."


def test_people_who_are_not_characters_block_the_storyboard():
    """Stage-1 live run (project #24): the screenplay added a young girl nobody planned; she had no portrait."""
    from app.storyboard.schemas import check_shots, unplanned_people
    people = {"Old fisherwoman": "woman"}

    def sh(description, chars):
        return Shot.model_validate({"shot_type": "medium", "camera_angle": "eye_level", "description": description,
                                    "duration_seconds": 3, "characters": chars, "location": "Pier"})
    assert unplanned_people(sh("The old fisherwoman watches the young girl run toward her", ["Old fisherwoman"]), people) == ["girl"]
    assert unplanned_people(sh("The woman mends her net", ["Old fisherwoman"]), people) == []      # it is her
    assert unplanned_people(sh("Her granddaughter laughs", ["Old fisherwoman"]), people) == ["granddaughter"]
    assert unplanned_people(sh("A man walks past", []), people) == ["man"]
    shots = [sh("The old fisherwoman watches the young girl run toward her", ["Old fisherwoman"])]
    kinds = {"character": {"Old fisherwoman"}, "location": {"Pier"}}
    common = dict(target_seconds=None, speaking_characters=set(), identities=kinds, allowed_shot_types=["medium"],
                  allowed_provenance=["creative"], evidence_available=False)
    assert any("'girl' appears in the shot" in e for e in check_shots(shots, people=people, **common)["errors"])
    assert not check_shots(shots, **common)["errors"]           # storyboards before spec 1.4: no new check


def test_a_character_named_by_the_last_word_of_its_name_is_drawn_from_its_portrait():
    fisher = {"id": 3, "kind": "character", "name": "Old fisherwoman", "version": 1, "presentation": "woman",
              "age": "late 70s", "prompt_fragment": "OLD FISHERWOMAN: a woman in her late 70s, blue shawl"}
    shot = Shot.model_validate({"shot_type": "close_up", "camera_angle": "low", "duration_seconds": 3,
                                "description": "Close-up of the fisherwoman's hands mending a net.", "characters": []})
    spec = build_image_spec(shot=shot, shot_id="X", identities={"Old fisherwoman": fisher}, style="", aspect_ratio="16:9",
                            negative_prompt="", disclosure_labels={}, assembly="1.4")
    assert [r["name"] for r in spec["identity_refs"]] == ["Old fisherwoman"] and "blue shawl" in spec["prompt"]
    old = build_image_spec(shot=shot, shot_id="X", identities={"Old fisherwoman": fisher}, style="", aspect_ratio="16:9",
                           negative_prompt="", disclosure_labels={}, assembly="1.3")
    assert old["identity_refs"] == []
