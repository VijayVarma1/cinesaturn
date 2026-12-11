"""Image-quality transformation: technical validation and approval integrity (enforced by the backend)."""

import io
import os

from PIL import Image

from app.core.database import SessionLocal
from app.images.validation import technical_check
from app.models.gpu_asset import Asset
from tests.test_images_gpu import approved_storyboard_project, engines, png  # noqa: F401  (fixture)


def noise_png(w=1344, h=768) -> bytes:
    """What a diverged generation looks like: fragmented colour noise."""
    im = Image.frombytes("RGB", (w // 4, h // 4), os.urandom((w // 4) * (h // 4) * 3)).resize((w, h), Image.NEAREST)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def flat_png(w=640, h=360) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (20, 20, 20)).save(buf, "PNG")
    return buf.getvalue()


def test_technical_check_separates_noise_blank_and_good_images():
    assert technical_check(png())["status"] == "passed"
    noisy = technical_check(noise_png())
    assert noisy["status"] == "failed" and "noise" in noisy["reasons"][0]
    assert technical_check(flat_png())["status"] == "failed"
    broken = technical_check(b"\x89PNG not really")
    assert broken["status"] == "failed" and "cannot be read" in broken["reasons"][0]
    sized = technical_check(png(), expected=(1344, 768))
    assert sized["status"] == "passed" and "1536x640" in sized["notes"][0]     # recorded, not a picture defect


def first_asset(client, pid):
    return client.get(f"/api/projects/{pid}/images").json()["shots"][0]["assets"][0]


def test_every_new_image_is_validated_and_shows_its_state(client, make_project, engines):  # noqa: F811
    pid = approved_storyboard_project(client, make_project, "Validated")
    assert client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"}).status_code == 202
    a = first_asset(client, pid)
    assert a["review"]["technical"]["status"] == "passed"
    assert a["review"]["state"] in ("technically_validated", "awaiting_review")
    assert a["review"]["can_approve"] is True and a["review"]["reference"]["advisory"] is True
    assert a["generation"]["workflow"]["3"]["class_type"] == "KSampler"      # exact workflow kept with the image


def test_corrupted_image_cannot_be_approved_or_satisfy_the_stage(client, make_project, engines):  # noqa: F811
    comfy, _ = engines
    pid = approved_storyboard_project(client, make_project, "Corrupted")
    original_view = comfy.__call__

    class Noisy:
        def __call__(self, request):
            if request.url.path == "/view":
                import httpx
                return httpx.Response(200, content=noise_png())
            return original_view(request)

    from app.ai.providers.comfyui import ComfyUIProvider
    from app.ai.registry import set_provider_instance
    import httpx
    set_provider_instance("comfyui", ComfyUIProvider("comfyui", "http://127.0.0.1:8188", 30,
                                                     transport=httpx.MockTransport(Noisy())))
    client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
    a = first_asset(client, pid)
    assert a["review"]["state"] == "technical_failed" and a["review"]["can_approve"] is False
    r = client.post(f"/api/assets/{a['id']}/approve", json={"acknowledge_flags": True})
    assert r.status_code == 409 and "Technical check failed" in r.json()["detail"]   # not even with acknowledgement
    assert first_asset(client, pid)["status"] == "candidate"
    # rejecting keeps it in history
    assert client.post(f"/api/assets/{a['id']}/reject").status_code == 200
    assert first_asset(client, pid)["status"] == "rejected"


def test_reference_problems_need_a_person_who_looked(client, make_project, engines, monkeypatch):  # noqa: F811
    pid = approved_storyboard_project(client, make_project, "Drifted")
    client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
    a = first_asset(client, pid)
    from app.images import drift
    monkeypatch.setattr(drift, "report", lambda db, project_id: {a["id"]: [
        {"identity": "Mara", "identity_kind": "character", "job_status": "failed", "error": "The backend restarted"}]})
    shot = client.get(f"/api/projects/{pid}/images").json()["shots"][0]["assets"][0]
    assert shot["review"]["reference"]["status"] == "problems"
    assert "not verified" in shot["review"]["needs_acknowledgement"][0]
    r = client.post(f"/api/assets/{a['id']}/approve")
    assert r.status_code == 428 and "Look at this image" in r.json()["detail"]
    r = client.post(f"/api/assets/{a['id']}/approve", json={"acknowledge_flags": True, "note": "Checked her face"})
    assert r.status_code == 200
    approved = first_asset(client, pid)
    approval = approved["review"]["approval"]
    assert approved["status"] == "approved" and approval["acknowledged"] and approval["by"]
    with SessionLocal() as db:
        assert approval["sha256"] == db.get(Asset, a["id"]).sha256              # bound to this exact file


def test_existing_approvals_are_not_rewritten(client, make_project, engines):  # noqa: F811
    pid = approved_storyboard_project(client, make_project, "Legacy")
    client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
    a = first_asset(client, pid)
    with SessionLocal() as db:                         # an approval made before the validation layer existed
        asset = db.get(Asset, a["id"])
        asset.status = "approved"
        gen = dict(asset.generation)
        gen.pop("validation", None)
        asset.generation = gen
        db.commit()
    after = first_asset(client, pid)
    assert after["status"] == "approved" and after["review"]["approved_before_validation"] is True
    assert after["review"]["technical"]["status"] == "passed"                 # measured for information
