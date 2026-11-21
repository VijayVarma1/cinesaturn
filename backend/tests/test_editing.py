"""Editing & assembly engine: timeline generation, validation, versioning, approval and FFmpeg preview renders."""

import pytest

from app.editing import ffmpeg
from app.editing.timeline import MOVEMENT_TO_MOTION, _map_transitions
from tests.test_images_gpu import approved_storyboard_project, engines  # noqa: F401  (fixture)

HAS_FFMPEG = ffmpeg.discover()["available"]


def project_with_images(client, make_project, title, approve=True):
    pid = approved_storyboard_project(client, make_project, title)
    client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
    shots = client.get(f"/api/projects/{pid}/images").json()["shots"]
    if approve:
        for s in shots:
            client.post(f"/api/assets/{s['assets'][0]['id']}/approve")
    return pid, shots


def test_transition_mapping_from_storyboard():
    shot = lambda t: {"shot": {"transition": t}}  # noqa: E731
    out, fade_in, fade_out = _map_transitions([shot("fade_in"), shot("dissolve"), shot("match_cut"),
                                               shot("fade_in"), shot("fade_out")])
    assert fade_in and fade_out
    assert out == ["cut", "dissolve", "fade_to_black", "cut", "cut"]  # fade_in mid-film -> fade through black
    assert MOVEMENT_TO_MOTION["dolly_in"] == "zoom_in" and MOVEMENT_TO_MOTION["handheld"] == "static"


def test_generated_fade_fits_a_short_last_shot():
    """Live finding: project 4 ends on a 1.0 s shot with a fade-out; generation must not create a blocking error."""
    from app.editing.timeline import build_content

    specs = [{"shot_id": f"S{i}", "scene": 1, "shot": {"transition": t, "duration_seconds": d, "movement": "static"}}
             for i, (t, d) in enumerate([("cut", 5.0), ("cut", 3.0), ("fade_out", 1.0)])]
    content = build_content(specs, {}, "16:9", 24)
    assert content["fade_out"] and content["fade_duration"] == 0.5


def test_requires_approved_storyboard(client, make_project, engines):  # noqa: F811
    pid = make_project("No storyboard")["id"]
    r = client.post(f"/api/projects/{pid}/timeline/generate", json={})
    assert r.status_code == 409 and "approved, current storyboard" in r.json()["detail"]


def test_generate_validate_edit_version_and_approve(client, make_project, engines):  # noqa: F811
    pid, shots = project_with_images(client, make_project, "Edit Me", approve=False)
    # images not yet approved -> timeline is generated but reports missing media
    tl = client.post(f"/api/projects/{pid}/timeline/generate", json={"format": "16:9"}).json()
    assert tl["version"] == 1 and len(tl["content"]["clips"]) == len(shots)
    assert tl["content"]["framing"] == "fit"
    assert any("no approved image" in e for e in tl["validation"]["errors"])
    assert client.post(f"/api/projects/{pid}/timeline/{tl['id']}/approve", json={}).status_code == 409

    for s in shots:
        client.post(f"/api/assets/{s['assets'][0]['id']}/approve")
    refreshed = client.post(f"/api/projects/{pid}/timeline/{tl['id']}/refresh-media").json()
    assert refreshed["version"] == 2 and refreshed["source"] == "refresh"
    assert refreshed["validation"]["errors"] == []
    assert refreshed["duration"] == pytest.approx(sum(c["duration"] for c in refreshed["content"]["clips"]) -
                                                  sum(c["transition_duration"] for c in refreshed["content"]["clips"][:-1]
                                                      if c["transition"] != "cut"))

    # edit: swap the first two clips, shorten one, add a dissolve; server keeps media references
    content = refreshed["content"]
    clips = content["clips"]
    clips[0], clips[1] = clips[1], clips[0]
    clips[0]["duration"], clips[0]["transition"], clips[0]["transition_duration"] = 2.0, "dissolve", 0.5
    clips[1]["asset_id"] = 999999  # a client cannot point a clip at another file
    edited = client.put(f"/api/projects/{pid}/timeline/{refreshed['id']}",
                        json={"content": content, "note": "Tighter open"}).json()
    assert edited["version"] == 3 and edited["parent_id"] == refreshed["id"]
    assert edited["content"]["clips"][1]["asset_id"] != 999999
    assert edited["validation"]["errors"] == []

    # stale edit -> conflict; bad transition -> 422; too-long transition -> blocking validation error
    assert client.put(f"/api/projects/{pid}/timeline/{refreshed['id']}", json={"content": content}).status_code == 409
    bad = {**edited["content"], "clips": [{**edited["content"]["clips"][0], "transition": "spin"}]
           + edited["content"]["clips"][1:]}
    assert client.put(f"/api/projects/{pid}/timeline/{edited['id']}", json={"content": bad}).status_code == 422
    long = {**edited["content"]}
    long["clips"] = [dict(c) for c in edited["content"]["clips"]]
    long["clips"][0]["transition_duration"] = 3.0
    v4 = client.put(f"/api/projects/{pid}/timeline/{edited['id']}", json={"content": long}).json()
    assert any("longer than half" in e for e in v4["validation"]["errors"])
    fixed = {**long, "clips": [dict(c) for c in long["clips"]]}
    fixed["clips"][0]["transition_duration"] = 0.5
    v5 = client.put(f"/api/projects/{pid}/timeline/{v4['id']}", json={"content": fixed}).json()

    # approval needs acknowledgement of warnings (scene order changed is not one here; storyboard order kept?)
    r = client.post(f"/api/projects/{pid}/timeline/{v5['id']}/approve", json={})
    if v5["validation"]["warnings"]:
        assert r.status_code == 428
        r = client.post(f"/api/projects/{pid}/timeline/{v5['id']}/approve", json={"acknowledge_warnings": True})
    assert r.status_code == 200 and r.json()["status"] == "approved"
    state = client.get(f"/api/projects/{pid}/timeline").json()
    assert [h["version"] for h in state["history"]] == [5, 4, 3, 2, 1] and state["approved_id"] == v5["id"]


def test_rejecting_an_image_invalidates_the_timeline(client, make_project, engines):  # noqa: F811
    pid, shots = project_with_images(client, make_project, "Reject Later")
    tl = client.post(f"/api/projects/{pid}/timeline/generate", json={"format": "9:16"}).json()
    assert tl["content"]["framing"] == "fill" and tl["validation"]["errors"] == []
    assert any("keeps only 23% of each frame" in w for w in tl["validation"]["warnings"])
    client.post(f"/api/assets/{shots[2]['assets'][0]['id']}/reject")
    again = client.get(f"/api/projects/{pid}/timeline/{tl['id']}").json()
    assert any("is rejected; only approved images" in e for e in again["validation"]["errors"])


def test_scene_order_and_omission_warnings(client, make_project, engines):  # noqa: F811
    pid, _ = project_with_images(client, make_project, "Reorder")
    tl = client.post(f"/api/projects/{pid}/timeline/generate", json={}).json()
    content = tl["content"]
    clips = content["clips"]
    last_scene = [c for c in clips if c["scene"] == clips[-1]["scene"]]
    if clips[0]["scene"] == clips[-1]["scene"]:
        pytest.skip("fixture storyboard has a single scene")
    content["clips"] = last_scene[:1] + [c for c in clips if c is not last_scene[0]][:-2]
    v2 = client.put(f"/api/projects/{pid}/timeline/{tl['id']}", json={"content": content}).json()
    warnings = " ".join(v2["validation"]["warnings"])
    assert "Scene order changed" in warnings and "not in the timeline" in warnings


def test_editing_stage_gate(client, make_project, engines, monkeypatch):  # noqa: F811
    # The audio stage (before editing) has its own gate, covered in test_audio.py; satisfied here explicitly.
    import app.audio.mix as audio_mix
    monkeypatch.setattr(audio_mix, "audio_approved_reason", lambda db, project: None)
    pid, _ = project_with_images(client, make_project, "Gate")
    for key, steps in (("story_development", ("in_progress", "in_review", "approved")),
                       ("screenplay", ("in_progress", "in_review", "approved")),
                       ("characters_locations", ("in_progress", "completed")),
                       ("storyboard", ("in_progress", "in_review", "approved")),
                       ("image_generation", ("in_progress", "completed")),
                       ("video_generation", ("in_progress", "completed")),
                       ("audio_production", ("in_progress", "completed"))):
        for status in steps:
            assert client.patch(f"/api/projects/{pid}/stages/{key}", json={"status": status}).status_code == 200
    assert client.patch(f"/api/projects/{pid}/stages/editing", json={"status": "in_progress"}).status_code == 200
    blocked = client.patch(f"/api/projects/{pid}/stages/editing", json={"status": "completed"})
    assert blocked.status_code == 409 and "no approved timeline" in blocked.json()["detail"]
    tl = client.post(f"/api/projects/{pid}/timeline/generate", json={}).json()
    client.post(f"/api/projects/{pid}/timeline/{tl['id']}/approve", json={"acknowledge_warnings": True})
    assert client.patch(f"/api/projects/{pid}/stages/editing", json={"status": "completed"}).status_code == 200
    # completed editing stage locks the timeline
    assert client.post(f"/api/projects/{pid}/timeline/generate", json={}).status_code == 409


def test_filter_graph_structure():
    clips = [{"duration": 3.0, "transition": "dissolve", "transition_duration": 0.5, "motion": "zoom_in",
              "motion_strength": 0.1, "focus_x": 0.5, "focus_y": 0.5},
             {"duration": 2.0, "transition": "cut", "transition_duration": 0.75, "motion": "pan_left",
              "motion_strength": 0.1, "focus_x": 0.2, "focus_y": 0.5},
             {"duration": 2.5, "transition": "cut", "transition_duration": 0.75, "motion": "static",
              "motion_strength": 0.1, "focus_x": 0.5, "focus_y": 0.5}]
    content = {"fps": 24, "framing": "fill", "fade_in": True, "fade_out": True, "fade_duration": 1.0}
    args, length = ffmpeg.build_command("ffmpeg", clips, [("a.png", 1536, 640)] * 3, content,
                                        __import__("pathlib").Path("o.mp4"), 1080, 1920)
    graph = args[args.index("-filter_complex") + 1]
    assert length == pytest.approx(3.0 + 2.0 - 0.5 + 2.5)
    assert "xfade=transition=fade:duration=0.5:offset=2.500" in graph and "concat=n=2" in graph
    assert "crop=360:640:588:0" in graph and "crop=360:640:235:0" in graph  # 9:16 crops around focus_x
    assert "fade=t=out:st=6.000" in graph and "-an" in args


@pytest.mark.skipif(not HAS_FFMPEG, reason="FFmpeg (with libx264, xfade, zoompan) not installed")
def test_preview_render_scene_and_film(client, make_project, engines):  # noqa: F811
    pid, _ = project_with_images(client, make_project, "Render")
    tl = client.post(f"/api/projects/{pid}/timeline/generate", json={"format": "16:9"}).json()
    scene = tl["content"]["clips"][0]["scene"]
    job = client.post(f"/api/projects/{pid}/timeline/{tl['id']}/render", json={"scene": scene})
    assert job.status_code == 202, job.text
    renders = client.get(f"/api/projects/{pid}/timeline").json()["renders"]
    done = renders[0]
    assert done["status"] == "succeeded", done["error"]
    assert done["output"]["video"]["width"] == 640 and done["output"]["video"]["height"] == 360
    assert abs(done["output"]["duration"] - done["output"]["expected_duration"]) < 0.25
    video = client.get(f"/api/renders/{done['id']}/file")
    assert video.status_code == 200 and video.content[4:8] == b"ftyp"
    # final renders are Phase 4
    assert client.post(f"/api/projects/{pid}/timeline/{tl['id']}/render", json={"kind": "final"}).status_code == 422


@pytest.mark.skipif(not HAS_FFMPEG, reason="FFmpeg not installed")
def test_render_refuses_tampered_image(client, make_project, engines):  # noqa: F811
    from app.core.config import DATA_DIR
    from tests.test_images_gpu import png

    pid, shots = project_with_images(client, make_project, "Tamper")
    tl = client.post(f"/api/projects/{pid}/timeline/generate", json={}).json()
    first = tl["content"]["clips"][0]
    detail = client.get(f"/api/assets/{first['asset_id']}").json()
    (DATA_DIR / detail["relative_path"]).write_bytes(png(64, 32))
    client.post(f"/api/projects/{pid}/timeline/{tl['id']}/render", json={"scene": first["scene"]})
    job = client.get(f"/api/projects/{pid}/timeline").json()["renders"][0]
    assert job["status"] == "failed" and "SHA-256" in job["error"]


def test_render_unavailable_without_ffmpeg(client, make_project, engines, monkeypatch):  # noqa: F811
    pid, _ = project_with_images(client, make_project, "No FFmpeg")
    tl = client.post(f"/api/projects/{pid}/timeline/generate", json={}).json()
    monkeypatch.setattr(ffmpeg, "discover", lambda: {"available": False, "detail": "FFmpeg was not found."})
    r = client.post(f"/api/projects/{pid}/timeline/{tl['id']}/render", json={})
    assert r.status_code == 409 and "FFmpeg was not found" in r.json()["detail"]


@pytest.mark.skipif(not HAS_FFMPEG, reason="FFmpeg not installed")
@pytest.mark.parametrize("force_file", [False, True])
def test_cut_then_transition_renders(tmp_path, force_file):
    """Live finding: a dissolve/fade after a cut failed (concat timebase 1/1000000 vs 1/fps)."""
    from tests.test_images_gpu import png

    img = tmp_path / "frame.png"
    img.write_bytes(png(384, 160))
    clip = lambda t: {"duration": 1.5, "transition": t, "transition_duration": 0.4, "motion": "zoom_in",  # noqa: E731
                      "motion_strength": 0.1, "focus_x": 0.5, "focus_y": 0.5}
    clips = [clip("cut"), clip("dissolve"), clip("cut"), clip("fade_to_black"), clip("wipe"), clip("cut")]
    content = {"fps": 24, "framing": "fit", "fade_in": True, "fade_out": True, "fade_duration": 0.5}
    tool = ffmpeg.discover()
    out = tmp_path / "o.mp4"
    args, expected = ffmpeg.build_command(tool["path"], clips, [(str(img), 384, 160)] * len(clips), content,
                                          out, 320, 180)
    args = ffmpeg.externalize_graph(args, tmp_path / "g.txt", tool["version"], threshold=0 if force_file else 10**9)
    assert ("-filter_complex" not in args) == force_file
    ffmpeg.run(args, expected, lambda v: None)
    info = ffmpeg.probe(tool["ffprobe"], out)
    assert abs(info["duration"] - expected) < 0.2 and expected == pytest.approx(9.0 - 3 * 0.4)


def test_major_version_parsing():
    assert ffmpeg.major_version("ffmpeg version 8.1-essentials_build-www.gyan.dev") == 8
    assert ffmpeg.major_version("ffmpeg version 4.4.2-0ubuntu0.22.04.1") == 4
    assert ffmpeg.major_version("ffmpeg version N-118000-g1234") == 99
