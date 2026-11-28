"""Phase 7.1 (B-26): reference images for identities, IP-Adapter conditioning, drift check."""

import json

import httpx

from app.ai.providers.comfyui import ComfyUIProvider
from app.core.config import DATA_DIR
from tests.test_images_gpu import approved_storyboard_project, as_pre_phase11_storyboard, engines, png  # noqa: F401  (fixture)

GRAPH_BASE = {"3", "4", "5", "6", "7", "8", "9"}


def state(client, pid):
    return client.get(f"/api/projects/{pid}/storyboard").json()


def identity(client, pid, name):
    return next(i for i in state(client, pid)["identities"] if i["name"] == name)


def upload(client, pid, iid, data=None, name="ref.png"):
    return client.post(f"/api/projects/{pid}/storyboard/identities/{iid}/reference/upload",
                       files={"file": (name, data if data is not None else png(512, 768), "image/png")})


def test_upload_requires_locked_identity_and_a_real_image(client, make_project, engines):  # noqa: F811
    pid = approved_storyboard_project(client, make_project, "Refs")
    mara = identity(client, pid, "Mara")
    client.post(f"/api/projects/{pid}/storyboard/identities/{mara['id']}/unlock")
    assert upload(client, pid, mara["id"]).status_code == 409                      # unlocked: refused
    client.post(f"/api/projects/{pid}/storyboard/identities/{mara['id']}/lock")
    assert upload(client, pid, mara["id"], b"not an image").status_code == 422
    r = upload(client, pid, mara["id"])
    assert r.status_code == 200, r.text
    ref = identity(client, pid, "Mara")["reference"]
    assert ref["origin"] == "upload" and (ref["width"], ref["height"]) == (512, 768)
    first = ref["asset_id"]
    upload(client, pid, mara["id"], png(600, 600))                                  # replacing retires the old one
    assert identity(client, pid, "Mara")["reference"]["asset_id"] != first
    assert client.get(f"/api/assets/{first}").json()["status"] == "rejected"
    r = client.delete(f"/api/projects/{pid}/storyboard/identities/{mara['id']}/reference")
    assert r.status_code == 200 and identity(client, pid, "Mara")["reference"] is None


def test_without_references_the_graph_is_unchanged(client, make_project, engines):  # noqa: F811
    comfy, _ = engines
    pid = approved_storyboard_project(client, make_project, "Plain", portraits=False)
    as_pre_phase11_storyboard(pid)          # finished projects keep exactly their graphs
    client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
    assert comfy.prompts and all(set(g) == GRAPH_BASE for g in comfy.prompts) and not comfy.uploads
    assets = [a for s in client.get(f"/api/projects/{pid}/images").json()["shots"] for a in s["assets"]]
    assert all(a["references"] == [] for a in assets)


def test_references_refused_when_ipadapter_missing(client, make_project, engines):  # noqa: F811
    comfy, _ = engines
    pid = approved_storyboard_project(client, make_project, "No Adapter")
    comfy.ipadapter = False
    r = client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
    assert r.status_code == 409 and "IPAdapter" in r.json()["detail"] and not comfy.prompts


def test_reference_applied_frozen_and_verified(client, make_project, engines):  # noqa: F811
    comfy, _ = engines
    comfy.ipadapter = True
    pid = approved_storyboard_project(client, make_project, "Adapter")
    upload(client, pid, identity(client, pid, "Mara")["id"])
    ref = identity(client, pid, "Mara")["reference"]
    r = client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
    assert r.status_code == 202, r.text
    graph = comfy.prompts[0]
    adapters = [k for k, n in graph.items() if n["class_type"] == "IPAdapterAdvanced"]
    assert len(adapters) == 1 and graph["3"]["inputs"]["model"] == [adapters[0], 0]
    node = graph[adapters[0]]["inputs"]
    assert node["weight"] == 0.75 and node["model"] == ["4", 0]                     # Phase 11: face adapter weight
    load = graph[node["image"][0]]["inputs"]["image"]
    assert load == f"cineforge_refs/ref_{ref['sha256'][:16]}.png" and comfy.uploads
    assert graph["22"]["inputs"]["ipadapter_file"] == "ip-adapter-plus-face_sdxl_vit-h.safetensors"
    assert node["ipadapter"] == ["22", 0] and node["start_at"] == 0.0 and "attn_mask" not in node   # one person
    shot = client.get(f"/api/projects/{pid}/images").json()["shots"][0]
    asset = client.get(f"/api/assets/{shot['assets'][0]['id']}").json()
    frozen = asset["spec"]["references"] if "spec" in asset else None
    assert shot["assets"][0]["references"] == [{"identity": "Mara", "asset_id": ref["asset_id"]}]
    if frozen is not None:
        assert frozen[0]["sha256"] == ref["sha256"]
    # a reference changed on disk is never used silently
    path = DATA_DIR / client.get(f"/api/assets/{ref['asset_id']}").json()["relative_path"]
    path.write_bytes(png(64, 64))
    client.post(f"/api/projects/{pid}/images/generate", json={"mode": "selected", "shot_ids": [shot["shot_id"]]})
    job = client.get(f"/api/projects/{pid}/images").json()["shots"][0]["job"]
    assert job["status"] == "failed" and "changed on disk" in job["error"]


def test_reference_candidates_and_promoting_shots(client, make_project, engines):  # noqa: F811
    comfy, _ = engines
    comfy.native_size, comfy.ipadapter = True, True
    pid = approved_storyboard_project(client, make_project, "Candidates")
    house = identity(client, pid, "Lighthouse")
    r = client.post(f"/api/projects/{pid}/storyboard/identities/{house['id']}/reference/generate", json={"count": 2})
    assert r.status_code == 202 and r.json()["queued"] == 2
    cands = identity(client, pid, "Lighthouse")["reference_candidates"]
    assert len(cands) == 2 and (cands[0]["width"], cands[0]["height"]) == (1344, 768)
    assert "people" in comfy.prompts[-1]["7"]["inputs"]["text"]                     # location: no people
    assert all(set(g) == GRAPH_BASE for g in comfy.prompts)                          # candidates use no references
    assert (cands[0]["width"], cands[0]["height"]) == (1344, 768)
    shots = client.get(f"/api/projects/{pid}/images").json()["shots"]
    assert not any(a["shot_id"].startswith("REF-") for s in shots for a in s["assets"])
    ok = client.post(f"/api/projects/{pid}/storyboard/identities/{house['id']}/reference",
                     json={"asset_id": cands[1]["asset_id"]})
    assert ok.status_code == 200 and identity(client, pid, "Lighthouse")["reference"]["origin"] == "generated_candidate"
    # shot images must be approved first; a crop keeps only the subject
    client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
    shot_asset = client.get(f"/api/projects/{pid}/images").json()["shots"][0]["assets"][0]
    mara = identity(client, pid, "Mara")
    body = {"asset_id": shot_asset["id"], "crop": [100, 50, 400, 450]}
    assert client.post(f"/api/projects/{pid}/storyboard/identities/{mara['id']}/reference", json=body).status_code == 409
    client.post(f"/api/assets/{shot_asset['id']}/approve")
    assert client.post(f"/api/projects/{pid}/storyboard/identities/{mara['id']}/reference", json=body).status_code == 200
    ref = identity(client, pid, "Mara")["reference"]
    assert (ref["width"], ref["height"]) == (300, 400) and ref["crop"] == [100, 50, 400, 450]
    bad = {"asset_id": shot_asset["id"], "crop": [0, 0, 9999, 10]}
    assert client.post(f"/api/projects/{pid}/storyboard/identities/{mara['id']}/reference", json=bad).status_code == 422


def test_references_locked_with_the_image_stage(client, make_project, engines):  # noqa: F811
    pid = approved_storyboard_project(client, make_project, "Locked")
    from app.core.database import SessionLocal
    from app.director.service import _stage
    with SessionLocal() as db:                       # as if a reviewer had moved the stage to review
        _stage(db, pid, "image_generation").status = "in_review"
        db.commit()
    r = upload(client, pid, identity(client, pid, "Mara")["id"])
    assert r.status_code == 409 and "Reopen" in r.json()["detail"]


def test_drift_check_is_advisory_and_uses_paths(client, make_project, engines):  # noqa: F811
    comfy, ollama = engines
    comfy.ipadapter = True
    pid = approved_storyboard_project(client, make_project, "Drift")
    upload(client, pid, identity(client, pid, "Mara")["id"])
    client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
    seen = []
    original = ollama.__class__.__call__

    def vision(self, request):
        body = json.loads(request.content) if request.content else {}
        if request.url.path == "/api/chat" and "present" in (body.get("format") or {}).get("properties", {}):
            seen.append(body)
            reply = {"present": True, "differences": ["different coat"], "colours_match": False, "shape_matches": True, "details_match": False, "same_subject": True}
            return httpx.Response(200, json={"model": body["model"], "message": {"content": json.dumps(reply)},
                                             "done_reason": "stop", "eval_count": 20, "eval_duration": 1_000_000_000})
        return original(self, request)
    ollama.__class__ = type("VisionOllama", (ollama.__class__,), {"__call__": vision})

    before = {a["id"]: a["status"] for s in client.get(f"/api/projects/{pid}/images").json()["shots"] for a in s["assets"]}
    r = client.post(f"/api/projects/{pid}/images/consistency", json={})
    assert r.status_code == 202 and r.json()["queued"] == len(before)
    assert seen and len(seen[0]["messages"][-1]["images"]) == 2                    # reference + frame
    shots = client.get(f"/api/projects/{pid}/images").json()["shots"]
    results = [c for s in shots for a in s["assets"] for c in a["consistency"]]
    assert results and all(c["verdict"] == "drift" and c["generated_with_reference"] for c in results)
    assert results[0]["consistency"] == 50 and results[0]["failed_checks"] == ["colours_match", "details_match"]
    assert {a["id"]: a["status"] for s in shots for a in s["assets"]} == before     # advisory only
    job = client.get(f"/api/ai/jobs/{r.json()['job_ids'][0]}").json()
    assert job["status"] == "succeeded"


def test_drift_needs_a_reference(client, make_project, engines):  # noqa: F811
    pid = approved_storyboard_project(client, make_project, "No Ref", portraits=False)
    as_pre_phase11_storyboard(pid)
    client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
    r = client.post(f"/api/projects/{pid}/images/consistency", json={})
    assert r.status_code == 409 and "reference image" in r.json()["detail"]


def test_graph_builder_chains_adapters():
    spec = {"prompt": "p", "negative_prompt": "n", "width": 768, "height": 1344, "seed": 1,
            "references": [{"weight": 0.6, "sha256": "a" * 64}, {"weight": 0.5, "sha256": "b" * 64}]}
    settings = {"reference": {"ipadapter_model": "ip.safetensors", "clip_vision_model": "clip.safetensors"}}
    g = ComfyUIProvider.build_graph(spec, "ckpt", settings, "x", ["r1.png", "r2.png"])
    assert g["31"]["inputs"]["model"] == ["4", 0] and g["33"]["inputs"]["model"] == ["31", 0]
    assert g["3"]["inputs"]["model"] == ["33", 0] and g["32"]["inputs"]["image"] == "r2.png"
    assert set(ComfyUIProvider.build_graph({**spec, "references": []}, "ckpt", settings, "x")) == GRAPH_BASE


def test_drift_verdict_is_derived_not_self_reported():
    from app.images.drift import verdict
    assert verdict({"present": False})["verdict"] == "absent"
    ok = {"present": True, "colours_match": True, "shape_matches": True, "details_match": True, "same_subject": True}
    assert verdict(ok) == {"present": True, "consistency": 100, "failed_checks": [], "verdict": "consistent"}
    assert verdict({**ok, "same_subject": False})["verdict"] == "drift"
    assert verdict({**ok, "colours_match": None})["failed_checks"] == ["colours_match"]   # missing answer never passes


def test_duplicate_identity_refs_apply_once(client, make_project, engines):  # noqa: F811
    from app.core.database import SessionLocal
    from app.images.references import resolve_for_spec
    pid = approved_storyboard_project(client, make_project, "Dupes")
    upload(client, pid, identity(client, pid, "Mara")["id"])
    mara = identity(client, pid, "Mara")
    spec = {"identity_refs": [{"id": mara["id"]}, {"id": mara["id"]}]}
    with SessionLocal() as db:
        refs = resolve_for_spec(db, spec, {"reference": {"weights": {"character": 0.5}}})
    assert len(refs) == 1


def test_reference_framing_follows_style_and_kind():
    from types import SimpleNamespace as I

    from app.images.references import reference_framing
    frog = I(kind="character", prompt_fragment="FROG: an animal, a small green frog")
    girl = I(kind="character", prompt_fragment="GIRL: a girl of ten in a yellow raincoat")
    lamp = I(kind="prop", prompt_fragment="LAMP: a desk lamp")
    p, w, h = reference_framing(frog, "Storybook watercolour")
    assert p.startswith("Storybook watercolour style") and "person" not in p and (w, h) == (1024, 1024)
    p, w, h = reference_framing(girl, "Storybook watercolour")
    assert "one person alone" in p and "face clearly visible" in p and (w, h) == (896, 1152)
    assert reference_framing(lamp, "")[0].startswith("product photograph")
