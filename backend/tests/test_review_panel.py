"""Phase 11.8: two independent reviewers (vision model + local image encoder) and one-frame-per-second sampling."""

import pytest

from app.editing import ffmpeg
from tests.test_editing import project_with_images
from tests.test_images_gpu import engines  # noqa: F401  (fixture)
from tests.test_review_gates import one_clip
from tests.test_video import video_comfy  # noqa: F401  (fixture)

TOOL = ffmpeg.discover()


# ---------------------------------------------------------------- pure logic

def test_samples_are_one_per_second_with_start_middle_and_end():
    from app.video.review import MAX_SAMPLES, sample_times
    assert len(sample_times(1.0)) == 3                     # never fewer than start, middle, end
    t = sample_times(4.8)
    assert len(t) == 5 and t[0] == 0.05 and t[-1] == pytest.approx(4.65)
    assert len(sample_times(60)) == MAX_SAMPLES


def test_the_encoder_flags_a_sharp_change_and_names_the_moment(monkeypatch):
    from app.video import review
    vectors = [[1, 0], [1, 0.05], [0.2, 1], [1, 0]]          # frame 3 is something else
    monkeypatch.setattr(review, "embed_images", lambda paths: vectors)
    out = review.embedding_review([None] * 4, [0.05, 1.0, 2.0, 3.0])
    assert out["most_changed"] == 2 and "2.0 s" in out["flags"][0]
    monkeypatch.setattr(review, "embed_images", lambda paths: None)
    assert review.embedding_review([None] * 4, [0, 1, 2, 3]) is None        # no encoder: no second reviewer


def test_drift_panel_marks_disagreement_as_contested():
    from app.images.drift import panel
    seen = {"present": True, "verdict": "consistent", "consistency": 100, "failed_checks": []}
    assert panel(seen, None, "character")["verdict"] == "consistent"                  # vision alone, as before
    assert panel(seen, 0.9, "character")["contested"] is False                         # both agree
    out = panel(seen, 0.1, "character")                                                # encoder: a different subject
    assert out["verdict"] == "contested" and out["vision_verdict"] == "consistent"
    drift = {**seen, "verdict": "drift", "consistency": 25}
    assert panel(drift, 0.95, "prop")["verdict"] == "contested"
    assert panel(drift, 0.45, "prop")["verdict"] == "drift"                            # encoder unsure: vision stands
    absent = {"present": False, "verdict": "absent"}
    assert panel(absent, 0.1, "character")["verdict"] == "absent"


# ---------------------------------------------------------------- through the API

@pytest.mark.skipif(not TOOL["available"], reason="FFmpeg not installed")
def test_encoder_alone_contests_a_clip_and_a_person_must_confirm(client, make_project, video_comfy, monkeypatch):  # noqa: F811
    from app.video import review

    def vectors(paths):
        out = [[1.0, 0.0] for _ in paths]
        out[len(out) // 2 + (1 if len(out) > 3 else 0)] = [0.1, 1.0]      # one sample looks very different
        return out
    monkeypatch.setattr(review, "embed_images", vectors)
    pid, _ = project_with_images(client, make_project, "Contested clip")
    clip = one_clip(client, pid)
    qa = clip["qa"]
    assert qa["status"] == "checked" and not qa["flags"] and qa["contested"]
    assert qa["reviewers"] == ["vision", "embedding"] and len(qa["samples"]) >= 3
    assert clip["status"] == "candidate"                                # contested is not rejected ...
    r = client.post(f"/api/assets/{clip['id']}/approve")
    assert r.status_code == 428 and "disagree" in r.json()["detail"]    # ... but needs a person
    r = client.post(f"/api/assets/{clip['id']}/approve", json={"acknowledge_flags": True, "note": "Watched"})
    assert r.status_code == 200


@pytest.mark.skipif(not TOOL["available"], reason="FFmpeg not installed")
def test_without_an_encoder_the_clip_check_is_unchanged(client, make_project, video_comfy):  # noqa: F811
    pid, _ = project_with_images(client, make_project, "No encoder")
    clip = one_clip(client, pid)
    assert clip["qa"]["reviewers"] == ["vision"] and clip["qa"]["contested"] == []
    assert client.post(f"/api/assets/{clip['id']}/approve").json()["status"] == "approved"


def test_encoder_files_without_onnxruntime_degrade_to_the_vision_reviewer(tmp_path, monkeypatch):
    """The installed app ships without onnxruntime/numpy: model files alone must not break anything."""
    from app.ai import embeddings
    (tmp_path / embeddings.MODEL_FILE).write_bytes(b"not used")
    (tmp_path / embeddings.META_FILE).write_text('{"name": "x"}', encoding="utf-8")

    class Missing:
        def __init__(self, folder):
            raise ModuleNotFoundError("No module named 'onnxruntime'")
    monkeypatch.setattr(embeddings, "EMBEDDING_DIR", tmp_path)
    monkeypatch.setattr(embeddings, "OnnxImageEmbedder", Missing)
    embeddings.set_image_embedder(None)
    try:
        s = embeddings.status()
        assert s["image_embedding"] is False and "onnxruntime" in s["detail"]
        assert embeddings.embed_images([tmp_path / "a.png"]) is None
        assert embeddings.image_similarity(tmp_path / "a.png", tmp_path / "b.png") is None
    finally:
        embeddings.set_image_embedder(None)
