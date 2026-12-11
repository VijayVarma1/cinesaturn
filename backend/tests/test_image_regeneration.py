"""Failure-aware regeneration: only the parameters related to the stated failure change; history is kept."""

import pytest

from app.images import regeneration
from tests.test_images_gpu import approved_storyboard_project, engines  # noqa: F401  (fixture)

SETTINGS = {"steps": 30, "cfg": 4.5, "sampler": "dpmpp_2m"}
REFS = [{"name": "Engineer", "kind": "character", "adapter": "face", "weight": 0.85},
        {"name": "Vest", "kind": "prop", "adapter": "plus", "weight": 0.6},
        {"name": "Control Room", "kind": "location", "adapter": "plus", "weight": 0.35}]


def test_identity_raises_only_that_reference_within_limits():
    settings, refs, notes = regeneration.plan("identity", SETTINGS, REFS, "Vest")
    assert settings == SETTINGS
    assert [r["weight"] for r in refs] == [0.85, 0.7, 0.35] and "Vest" in notes[0]
    _, refs, _ = regeneration.plan("identity", SETTINGS, REFS, "Engineer")
    assert refs[0]["weight"] == 0.9 and refs[0]["start_at"] == 0.2            # capped at 0.9, face earlier
    _, again, notes = regeneration.plan("identity", SETTINGS, refs, "Engineer")
    assert again[0]["weight"] == 0.9 and "limit" in " ".join(notes)
    assert REFS[1]["weight"] == 0.6                                          # inputs untouched
    with pytest.raises(ValueError):
        regeneration.plan("identity", SETTINGS, REFS, "Nobody")


def test_anatomy_and_composition_touch_only_their_parameters():
    settings, refs, _ = regeneration.plan("anatomy", SETTINGS, REFS)
    assert settings["steps"] == 36 and settings["cfg"] == 4.0 and settings["sampler"] == "dpmpp_2m"
    assert [r["weight"] for r in refs] == [0.85, 0.6, 0.25]
    settings, refs, _ = regeneration.plan("composition", SETTINGS, REFS)
    assert settings == SETTINGS and [r["weight"] for r in refs] == [0.85, 0.6, 0.25]
    for reason in ("corrupted", "lighting", "other"):
        settings, refs, notes = regeneration.plan(reason, SETTINGS, REFS)
        assert settings == SETTINGS and refs == REFS and notes


def test_regenerate_endpoint_makes_a_new_version_and_keeps_history(client, make_project, engines):  # noqa: F811
    comfy, _ = engines
    pid = approved_storyboard_project(client, make_project, "Regen")
    client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
    shots = client.get(f"/api/projects/{pid}/images").json()["shots"]
    first, other = shots[0]["assets"][0], shots[1]["assets"][0]
    client.post(f"/api/assets/{other['id']}/approve")
    before = len(comfy.prompts)
    r = client.post(f"/api/assets/{first['id']}/regenerate", json={"reason": "anatomy"})
    assert r.status_code == 202, r.text
    assert len(comfy.prompts) == before + 1
    graph = comfy.prompts[-1]
    assert graph["3"]["inputs"]["steps"] == 36 and graph["3"]["inputs"]["seed"] != first["seed"]   # never a blind retry
    state = client.get(f"/api/projects/{pid}/images").json()["shots"]
    versions = state[0]["assets"]
    assert [a["variant"] for a in versions] == [0, 1] and versions[0]["id"] == first["id"]          # history kept
    regen = client.get(f"/api/assets/{versions[1]['id']}").json()["spec"]["regeneration"]
    assert regen["from_asset_id"] == first["id"] and regen["reason"] == "anatomy" and regen["adjustments"]
    assert state[1]["assets"][0]["status"] == "approved"                                           # other shot untouched
    assert client.post(f"/api/assets/{first['id']}/regenerate", json={"reason": "bogus"}).status_code == 422


def test_rejecting_everything_always_allows_another_try(client, make_project, engines):  # noqa: F811
    pid = approved_storyboard_project(client, make_project, "Retry")
    client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
    sid = client.get(f"/api/projects/{pid}/images").json()["shots"][0]["shot_id"]
    for _ in range(6):
        for a in client.get(f"/api/projects/{pid}/images").json()["shots"][0]["assets"]:
            if a["status"] != "rejected":
                client.post(f"/api/assets/{a['id']}/reject")
        r = client.post(f"/api/projects/{pid}/images/generate", json={"mode": "selected", "shot_ids": [sid]})
        assert r.status_code == 202, r.text


def test_quality_profiles_are_listed_and_applied(client, make_project, engines):  # noqa: F811
    comfy, _ = engines
    listed = client.get("/api/images/profiles").json()
    assert [p["key"] for p in listed] == ["standard", "gpu_production", "high_quality"]
    assert [p["key"] for p in listed if p["default"]] == ["gpu_production"]
    pid = approved_storyboard_project(client, make_project, "Profiles")
    r = client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing", "profile": "high_quality"})
    assert r.status_code == 202, r.text
    graph = comfy.prompts[-1]
    assert graph["11"]["inputs"]["denoise"] == 0.45 and graph["8"]["inputs"]["samples"] == ["11", 0]
    asset = client.get(f"/api/projects/{pid}/images").json()["shots"][0]["assets"][0]
    assert asset["generation"]["settings"]["quality_profile"] == "high_quality"
    # a regeneration keeps the profile of the image it replaces
    client.post(f"/api/assets/{asset['id']}/regenerate", json={"reason": "other"})
    assert "11" in comfy.prompts[-1]
    assert client.post(f"/api/projects/{pid}/images/generate",
                       json={"mode": "missing", "profile": "ultra"}).status_code == 422
