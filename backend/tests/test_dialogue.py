"""Phase 11 rework: dialogue -> character -> shot mapping, lip-sync coverage and the completion block."""

import pytest

from app.core.database import SessionLocal
from app.editing import ffmpeg
from tests.test_audio import approve_all_speech, speech  # noqa: F401  (fixture)
from tests.test_editing import project_with_images
from tests.test_images_gpu import engines  # noqa: F401  (fixture)
from tests.test_video import video_comfy, video_graphs  # noqa: F401  (fixture)

pytestmark = pytest.mark.skipif(not ffmpeg.discover()["available"], reason="FFmpeg not installed")


def shot(sid, scene, kind, chars):
    return sid, {"scene": scene, "shot": {"shot_type": kind, "characters": chars}, "identity_refs": []}


def line(key, scene, speaker, kind="dialogue", parenthetical=None):
    return {"key": key, "scene": scene, "speaker": speaker, "kind": kind, "parenthetical": parenthetical, "text": key}


def test_proposal_puts_each_line_on_a_shot_of_its_speaker():
    from types import SimpleNamespace

    from app.video.dialogue import propose
    specs = dict([shot("S1", 1, "wide", ["Keeper", "Apprentice"]), shot("S2", 1, "medium", ["Keeper"]),
                  shot("S3", 1, "close_up", ["Apprentice"]), shot("S4", 1, "two_shot", ["Keeper", "Apprentice"]),
                  shot("S5", 1, "close_up", ["Keeper"]), shot("S6", 2, "wide", [])])
    lines = [line("L1", 1, "Keeper"), line("L2", 1, "Keeper"), line("L3", 1, "Apprentice"), line("L4", 1, "Keeper"),
             line("L5", 1, "NARRATOR", kind="narration"), line("L6", 1, "Apprentice", parenthetical="V.O."),
             line("L7", 2, "Keeper")]
    with SessionLocal() as db:
        m = propose(db, SimpleNamespace(id=999999), lines, specs)
    assert m["L1"]["shot_id"] == "S2"                     # the keeper alone and close, not the wide two-person shot
    assert m["L2"]["shot_id"] == "S2"                     # her next line stays on the shot already showing her
    assert m["L3"]["shot_id"] == "S3"                     # another speaker: the next shot showing the apprentice
    assert m["L4"]["shot_id"] == "S5"                     # back to the keeper, later in the scene
    assert m["L5"]["mode"] == m["L6"]["mode"] == "voice_over"
    assert m["L7"]["shot_id"] is None and "scene 2" in m["L7"]["reason"]     # nobody shows her: uncovered


@pytest.fixture
def short_lines(speech, monkeypatch):  # noqa: F811
    """Spoken lines of about 1.5 s (the fake engine otherwise makes 18 s tones from long fixture lines)."""
    from tests.test_audio import tone

    def synth(self, text, voice, settings, out_path):
        self.calls.append((text, voice, settings))
        out_path.write_bytes(tone(1.5))
        return {"engine": "fake", "elapsed_ms": 1}
    monkeypatch.setattr(type(speech), "synthesize", synth)
    return speech


def coverage(client, pid):
    r = client.get(f"/api/projects/{pid}/video/dialogue")
    assert r.status_code == 200, r.text
    return r.json()


def test_coverage_report_and_a_persons_choices(client, make_project, engines, speech):  # noqa: F811
    pid, _ = project_with_images(client, make_project, "Coverage")
    report = coverage(client, pid)
    rows = {r["line_key"]: r for r in report["lines"]}
    assert report["required"] is False                    # no clip yet: a still-image film is not blocked
    dialogue = [r for r in rows.values() if r["mode"] == "lipsync"]
    assert dialogue and all(r["speaker"] in r["shot_characters"] for r in dialogue if r["shot_id"])
    assert all(r["mode"] == "voice_over" for r in rows.values() if r["kind"] == "narration")
    first = dialogue[0]
    assert "no approved speech take" in first["problems"] and first["lipsync"]["status"] == "missing"

    url = f"/api/projects/{pid}/video/dialogue/{first['line_key']}"
    from app.models.storyboard import VisualIdentity
    with SessionLocal() as db:                             # a shot that shows somebody else
        other = client.get(f"/api/projects/{pid}/video").json()["shots"][0]
        db.add(VisualIdentity(project_id=pid, kind="character", name="Stranger", attributes={"presentation": "man"},
                              prompt_fragment="STRANGER: a man", reference_asset_ids=[], locked=True))
        db.commit()
    import app.video.dialogue as d
    real = d._characters
    d._characters = lambda spec: ["Stranger"] if spec["shot_id"] == other["shot_id"] else real(spec)
    try:
        bad = client.put(url, json={"mode": "lipsync", "shot_id": other["shot_id"]})
    finally:
        d._characters = real
    assert bad.status_code == 422 and "does not show" in bad.json()["detail"]
    vo = client.put(url, json={"mode": "voice_over", "note": "heard from the stairwell"}).json()
    row = next(r for r in vo["lines"] if r["line_key"] == first["line_key"])
    assert row["mode"] == "voice_over" and row["reason"] == "chosen by a person"
    back = client.put(url, json={"mode": "auto"}).json()
    assert next(r for r in back["lines"] if r["line_key"] == first["line_key"])["mode"] == "lipsync"


def test_every_line_lip_synced_and_completion_blocked_until_then(client, make_project, engines, short_lines, video_comfy):  # noqa: F811
    pid, _ = project_with_images(client, make_project, "Every line")
    client.post(f"/api/projects/{pid}/timeline/generate", json={})
    client.post(f"/api/projects/{pid}/audio/voices/init")
    client.post(f"/api/projects/{pid}/audio/speech", json={})
    approve_all_speech(client, pid)

    # one movement clip makes this an animated film: from now on dialogue coverage is required
    state = client.get(f"/api/projects/{pid}/video").json()
    still = next(s for s in state["shots"] if not s["speaks"] and s["shot_type"] != "text_card")
    client.post(f"/api/projects/{pid}/video/generate", json={"mode": "selected", "shot_ids": [still["shot_id"]]})
    report = coverage(client, pid)
    assert report["required"] and not report["complete"]
    speaking = report["summary"]["lipsync_shots"]
    assert speaking

    r = client.post(f"/api/projects/{pid}/video/lipsync-all")
    assert r.status_code == 202 and r.json()["queued"] == len(speaking)
    assert client.post(f"/api/projects/{pid}/video/lipsync-all").status_code == 409     # nothing left to make
    graphs = [g for g in video_graphs(video_comfy) if any(n["class_type"] == "WanSoundImageToVideo" for n in g.values())]
    assert len(graphs) == len(speaking)
    report = coverage(client, pid)
    assert all(r["lipsync"]["status"] == "candidate" for r in report["lines"] if r["mode"] == "lipsync")
    assert not report["complete"]                         # a clip waiting for review is not lip sync yet

    clips = {s["shot_id"]: s["clips"] for s in client.get(f"/api/projects/{pid}/video").json()["shots"]}
    multi = [c for sid in speaking for c in clips[sid] if len(c["speech_lines"] or []) > 1]
    for sid in speaking:
        clip = next(c for c in clips[sid] if c["mode"] == "lipsync")
        assert [x["offset"] for x in clip["speech_lines"]][0] == 0.0
        client.post(f"/api/assets/{clip['id']}/approve")
    for c in multi:                                       # lines of one shot follow each other with the mix's gap
        a, b = c["speech_lines"][:2]
        assert abs(b["offset"] - (a["offset"] + a["duration"] + 0.35)) < 0.01
    report = coverage(client, pid)
    lip = [r for r in report["lines"] if r["mode"] == "lipsync"]
    assert all(r["lipsync"]["status"] == "approved" for r in lip)


def test_long_lines_are_reported_not_silently_cut(client, make_project, engines, speech, video_comfy):  # noqa: F811
    pid, _ = project_with_images(client, make_project, "Long lines")
    client.post(f"/api/projects/{pid}/audio/voices/init")
    client.post(f"/api/projects/{pid}/audio/speech", json={})       # the fixture lines are 18 s long
    approve_all_speech(client, pid)
    report = coverage(client, pid)
    lip = [r for r in report["lines"] if r["mode"] == "lipsync"]
    assert lip and all(any("one lip-sync clip holds up to" in p for p in r["problems"]) for r in lip)
    r = client.post(f"/api/projects/{pid}/video/lipsync-all")
    assert r.status_code == 409 and "No lip-sync clip could be queued" in r.json()["detail"]


def test_final_render_refused_while_dialogue_is_uncovered(client, make_project, engines, speech, video_comfy):  # noqa: F811
    pid, _ = project_with_images(client, make_project, "Blocked film")
    tl = client.post(f"/api/projects/{pid}/timeline/generate", json={}).json()
    state = client.get(f"/api/projects/{pid}/video").json()
    still = next(s for s in state["shots"] if not s["speaks"] and s["shot_type"] != "text_card")
    client.post(f"/api/projects/{pid}/video/generate", json={"mode": "selected", "shot_ids": [still["shot_id"]]})
    r = client.post(f"/api/projects/{pid}/timeline/{tl['id']}/final", json={})
    assert r.status_code == 409 and "Dialogue coverage is incomplete" in r.json()["detail"]


def test_two_lines_on_one_shot_are_joined_at_their_offsets(client, make_project):
    import hashlib
    import io
    import wave

    from app.core.config import DATA_DIR
    from app.models.gpu_asset import Asset
    from app.video.dialogue import speech_plan
    from app.video.service import _speech_audio
    from tests.test_audio import tone
    pid = make_project("Joined lines")["id"]
    with SessionLocal() as db:
        takes = []
        for i, seconds in enumerate((1.2, 0.8)):
            rel = f"audio/project_{pid}/speech/joined_{i}.wav"
            (DATA_DIR / rel).parent.mkdir(parents=True, exist_ok=True)
            data = tone(seconds)
            (DATA_DIR / rel).write_bytes(data)
            a = Asset(project_id=pid, kind="audio", status="approved", shot_id=f"L1-01-0{i}", variant=0,
                      relative_path=rel, sha256=hashlib.sha256(data).hexdigest(),
                      spec={"duration": seconds, "text": f"line {i}"}, generation={})
            db.add(a)
            db.flush()
            takes.append(a)
        plan = speech_plan(takes)
        assert [p["offset"] for p in plan] == [0.0, 1.55]          # 1.2 s + the mix's 0.35 s gap
        audio = _speech_audio({"speech_lines": plan, "speech": plan[0]}, db)
    with wave.open(io.BytesIO(audio)) as w:
        assert abs(w.getnframes() / w.getframerate() - (1.55 + 0.8)) < 0.05
