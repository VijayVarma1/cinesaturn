"""Audio engine: speech lines (exact text), voices, takes, import, versioned mix, mixdown + QA, subtitles, mux."""

import io
import json
import math
import struct
import wave

import pytest

from app.ai.providers.tts import SpeechProvider, WindowsSapiProvider
from app.ai.registry import set_provider_instance
from app.editing import ffmpeg
from tests.test_editing import project_with_images
from tests.test_images_gpu import engines  # noqa: F401  (fixture)

HAS_FFMPEG = ffmpeg.discover()["available"]
needs_ffmpeg = pytest.mark.skipif(not HAS_FFMPEG, reason="FFmpeg not installed")


def tone(seconds: float, freq: float = 220.0, amp: float = 0.4, rate: int = 48000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(amp * 32767 * math.sin(2 * math.pi * freq * i / rate)))
                               for i in range(int(seconds * rate))))
    return buf.getvalue()


class FakeSpeech(SpeechProvider):
    """Deterministic stand-in: a tone whose length follows the word count. Records every call."""
    supports = {"rate": True, "pitch": False, "volume": True}

    def __init__(self):
        super().__init__("windows_sapi", "process://localhost", 30)
        self.calls = []
        self.fail = False

    def health(self):
        return {"status": "online", "voices": 2}

    def voices(self):
        return [{"id": "Voice A", "gender": "Female", "culture": "en-US"}, {"id": "Voice B", "gender": "Male", "culture": "en-US"}]

    def synthesize(self, text, voice, settings, out_path):
        if self.fail:
            from app.ai.base import ProviderError
            raise ProviderError("engine crashed", code="provider_error")
        self.calls.append((text, voice, settings))
        out_path.write_bytes(tone(max(0.8, len(text.split()) / 3 / settings.get("speed", 1.0))))
        return {"engine": "fake", "elapsed_ms": 1}


@pytest.fixture
def speech():
    fake = FakeSpeech()
    set_provider_instance("windows_sapi", fake)
    yield fake
    set_provider_instance("windows_sapi", None)


def audio_project(client, make_project, title):
    pid, _ = project_with_images(client, make_project, title)
    client.post(f"/api/projects/{pid}/timeline/generate", json={})
    return pid


def approve_all_speech(client, pid):
    state = client.get(f"/api/projects/{pid}/audio").json()
    for ln in state["lines"]:
        client.post(f"/api/assets/{ln['takes'][-1]['id']}/approve")
    return client.get(f"/api/projects/{pid}/audio").json()


def test_lines_are_exact_screenplay_text_and_takes_are_versioned(client, make_project, engines, speech):  # noqa: F811
    pid = audio_project(client, make_project, "Speech")
    state = client.get(f"/api/projects/{pid}/audio").json()
    lines = state["lines"]
    assert lines and {ln["kind"] for ln in lines} <= {"narration", "dialogue"}
    r = client.post(f"/api/projects/{pid}/audio/speech", json={})
    assert r.status_code == 202 and r.json()["queued"] == len(lines)
    assert [c[0] for c in speech.calls] == [ln["text"] for ln in lines]   # exact approved text, in order
    state = client.get(f"/api/projects/{pid}/audio").json()
    take = state["lines"][0]["takes"][0]
    assert take["status"] == "candidate" and take["spec"]["text"] == lines[0]["text"]
    assert take["generation"]["provider"] == "windows_sapi" and take["duration"] > 0
    assert {p["speaker"] for p in state["profiles"]} == set(state["speakers"])   # one voice per speaker

    # nothing missing -> 409; a selected line gets a new take; approving one take demotes the other
    assert client.post(f"/api/projects/{pid}/audio/speech", json={}).status_code == 409
    key = lines[0]["key"]
    client.post(f"/api/projects/{pid}/audio/speech", json={"mode": "selected", "line_keys": [key]})
    takes = client.get(f"/api/projects/{pid}/audio").json()["lines"][0]["takes"]
    assert [t["variant"] for t in takes] == [0, 1]
    client.post(f"/api/assets/{takes[0]['id']}/approve")
    client.post(f"/api/assets/{takes[1]['id']}/approve")
    takes = client.get(f"/api/projects/{pid}/audio").json()["lines"][0]["takes"]
    assert [t["status"] for t in takes] == ["candidate", "approved"]
    assert client.post(f"/api/projects/{pid}/audio/speech", json={"mode": "selected", "line_keys": ["nope"]}).status_code == 422


def test_voice_profiles_drive_generation_and_lock(client, make_project, engines, speech):  # noqa: F811
    pid = audio_project(client, make_project, "Voices")
    profiles = client.post(f"/api/projects/{pid}/audio/voices/init").json()
    narrator = next(p for p in profiles if p["speaker"] == "NARRATOR") if any(p["speaker"] == "NARRATOR" for p in profiles) else profiles[0]
    r = client.put(f"/api/projects/{pid}/audio/voices/{narrator['id']}", json={"voice": "Voice B", "speed": 1.25, "locked": True})
    assert r.status_code == 200 and r.json()["locked"]
    assert client.put(f"/api/projects/{pid}/audio/voices/{narrator['id']}", json={"voice": "Voice A"}).status_code == 409
    assert client.put(f"/api/projects/{pid}/audio/voices/{narrator['id']}", json={"model_id": "nope", "unlock": True}).status_code == 422
    client.post(f"/api/projects/{pid}/audio/speech", json={})
    used = [c for c in speech.calls if c[1] == "Voice B"]
    assert used and all(c[2]["speed"] == 1.25 for c in used)
    assert [v["id"] for v in client.get("/api/audio/models/sapi/voices").json()] == ["Voice A", "Voice B"]


def test_failed_speech_job_is_reported(client, make_project, engines, speech):  # noqa: F811
    pid = audio_project(client, make_project, "Fail")
    speech.fail = True
    client.post(f"/api/projects/{pid}/audio/speech", json={})
    line = client.get(f"/api/projects/{pid}/audio").json()["lines"][0]
    assert line["job"]["status"] == "failed" and "engine crashed" in line["job"]["error"] and not line["takes"]


def test_windows_speech_unavailable_off_windows():
    import os
    if os.name == "nt":
        pytest.skip("runs the real engine on Windows")
    health = WindowsSapiProvider("windows_sapi", "process://localhost", 5).health()
    assert health["status"] == "offline" and "only available on Windows" in health["detail"]


@needs_ffmpeg
def test_import_requires_licence_basis_and_real_audio(client, make_project, engines, speech):  # noqa: F811
    pid = audio_project(client, make_project, "Import")
    send = lambda name, data, **form: client.post(f"/api/projects/{pid}/audio/import",  # noqa: E731
                                                   files={"file": (name, data)}, data=form)
    assert send("x.wav", tone(1), category="music", licence="stolen").status_code == 422
    assert send("x.wav", tone(1), category="music", licence="licensed").status_code == 422   # no source note
    assert send("x.exe", b"MZ", category="music", licence="original").status_code == 415
    assert send("x.wav", b"not audio at all", category="sfx", licence="original").status_code == 422
    r = send("Bed Track.wav", tone(3, 110), category="music", licence="licensed", source_note="Studio library #42, licence L-7")
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "candidate" and body["spec"]["licence"] == "licensed" and abs(body["duration"] - 3) < 0.05


@needs_ffmpeg
def test_mix_generate_edit_render_qa_approve_and_gate(client, make_project, engines, speech):  # noqa: F811
    pid = audio_project(client, make_project, "Mix")
    assert client.post(f"/api/projects/{pid}/audio/mix/generate").status_code == 201  # placeholders allowed
    client.post(f"/api/projects/{pid}/audio/speech", json={})
    state = approve_all_speech(client, pid)
    mix = client.post(f"/api/projects/{pid}/audio/mix/generate").json()
    assert mix["version"] == 2 and mix["validation"]["errors"] == []
    clips = mix["content"]["clips"]
    assert [c["line_key"] for c in clips] == [ln["key"] for ln in state["lines"]]
    assert all(b["start"] >= a["start"] + a["duration"] for a, b in zip(clips, clips[1:]))   # no overlaps
    assert [s["text"].replace("\n", " ") for s in mix["content"]["subtitles"]] == [ln["text"] for ln in state["lines"]]

    # approval needs a render of exactly this version
    assert client.post(f"/api/projects/{pid}/audio/mix/{mix['id']}/approve", json={"acknowledge_warnings": True}).status_code == 409
    rendered = client.post(f"/api/projects/{pid}/audio/mix/{mix['id']}/render").json()
    qa = rendered["render"]["qa"]
    assert rendered["render_current"] and qa["errors"] == []
    assert abs(qa["duration"] - mix["validation"]["duration"]) <= 0.05 and qa["peak_db"] > -60
    wav = client.get(f"/api/audio/mix/{mix['id']}/file")
    assert wav.status_code == 200 and wav.content[:4] == b"RIFF"

    # add licensed music (looped, faded) under the speech, then edits make the render stale
    music = client.post(f"/api/projects/{pid}/audio/import", files={"file": ("m.wav", tone(2, 110, 0.3))},
                        data={"category": "music", "licence": "original"}).json()
    content = json.loads(json.dumps(rendered["content"]))
    content["clips"].append({"id": "music1", "track": "music", "asset_id": music["id"], "start": 0, "trim_in": 0,
                             "duration": min(10, rendered["validation"]["duration"]), "gain_db": -6, "fade_in": 1,
                             "fade_out": 1, "loop": True})
    v3 = client.put(f"/api/projects/{pid}/audio/mix/{mix['id']}", json={"content": content, "note": "Music bed"}).json()
    assert any("music1: audio take v0 is candidate" in e for e in v3["validation"]["errors"])   # unapproved audio
    client.post(f"/api/assets/{music['id']}/approve")
    v3 = client.get(f"/api/projects/{pid}/audio").json()["mix"]["latest"]
    assert v3["validation"]["errors"] == [] and not v3["render_current"]
    v3 = client.post(f"/api/projects/{pid}/audio/mix/{v3['id']}/render").json()
    assert v3["render"]["qa"]["errors"] == []
    r = client.post(f"/api/projects/{pid}/audio/mix/{v3['id']}/approve", json={})
    if v3["validation"]["warnings"] or v3["render"]["qa"]["warnings"]:
        assert r.status_code == 428
        r = client.post(f"/api/projects/{pid}/audio/mix/{v3['id']}/approve", json={"acknowledge_warnings": True})
    assert r.status_code == 200 and r.json()["status"] == "approved"

    # stage gate
    for key, steps in (("story_development", ("in_progress", "in_review", "approved")),
                       ("screenplay", ("in_progress", "in_review", "approved")),
                       ("characters_locations", ("in_progress", "completed")),
                       ("storyboard", ("in_progress", "in_review", "approved")),
                       ("image_generation", ("in_progress", "completed")),
                       ("video_generation", ("in_progress", "completed")),
                       ("audio_production", ("in_progress", "completed"))):
        for status in steps:
            assert client.patch(f"/api/projects/{pid}/stages/{key}", json={"status": status}).status_code == 200, key


@needs_ffmpeg
def test_qa_detects_clipping_and_missing_speech(client, make_project, engines, speech):  # noqa: F811
    pid = audio_project(client, make_project, "QA")
    client.post(f"/api/projects/{pid}/audio/speech", json={})
    approve_all_speech(client, pid)
    mix = client.post(f"/api/projects/{pid}/audio/mix/generate").json()
    content = json.loads(json.dumps(mix["content"]))
    content["tracks"]["narration"]["mute"] = True
    content["tracks"]["dialogue"]["mute"] = True
    silent = client.put(f"/api/projects/{pid}/audio/mix/{mix['id']}", json={"content": content}).json()
    qa = client.post(f"/api/projects/{pid}/audio/mix/{silent['id']}/render").json()["render"]["qa"]
    assert any("silent" in e for e in qa["errors"])
    content["tracks"]["narration"]["mute"] = content["tracks"]["dialogue"]["mute"] = False
    for c in content["clips"]:
        c["gain_db"] = 12
    loud = client.put(f"/api/projects/{pid}/audio/mix/{silent['id']}", json={"content": content}).json()
    qa = client.post(f"/api/projects/{pid}/audio/mix/{loud['id']}/render").json()["render"]["qa"]
    assert any("clipping" in e for e in qa["errors"])
    assert client.post(f"/api/projects/{pid}/audio/mix/{loud['id']}/approve", json={"acknowledge_warnings": True}).status_code == 409


@needs_ffmpeg
def test_subtitles_export_import_and_overlap(client, make_project, engines, speech):  # noqa: F811
    pid = audio_project(client, make_project, "Subs")
    client.post(f"/api/projects/{pid}/audio/speech", json={})
    approve_all_speech(client, pid)
    mix = client.post(f"/api/projects/{pid}/audio/mix/generate").json()
    srt = client.get(f"/api/projects/{pid}/audio/mix/{mix['id']}/subtitles.srt").text
    vtt = client.get(f"/api/projects/{pid}/audio/mix/{mix['id']}/subtitles.vtt").text
    assert srt.startswith("1\n00:00:") and " --> " in srt and vtt.startswith("WEBVTT")
    imported = client.post(f"/api/projects/{pid}/audio/mix/{mix['id']}/subtitles",
                           json={"text": "1\n00:00:01,000 --> 00:00:03,500\nBonjour.\n\n2\n00:00:03,000 --> 00:00:05,000\nEncore."}).json()
    assert imported["version"] == 2 and any("overlap" in e for e in imported["validation"]["errors"])
    assert client.post(f"/api/projects/{pid}/audio/mix/{imported['id']}/subtitles", json={"text": "garbage"}).status_code == 422


@needs_ffmpeg
def test_preview_with_audio_and_subtitles(client, make_project, engines, speech):  # noqa: F811
    pid = audio_project(client, make_project, "Mux")
    client.post(f"/api/projects/{pid}/audio/speech", json={})
    approve_all_speech(client, pid)
    mix = client.post(f"/api/projects/{pid}/audio/mix/generate").json()
    assert client.post(f"/api/projects/{pid}/audio/mix/{mix['id']}/preview").status_code == 409   # nothing rendered
    client.post(f"/api/projects/{pid}/audio/mix/{mix['id']}/render")
    tl = client.get(f"/api/projects/{pid}/timeline").json()["latest"]
    client.post(f"/api/projects/{pid}/timeline/{tl['id']}/render", json={})
    job = client.post(f"/api/projects/{pid}/audio/mix/{mix['id']}/preview")
    assert job.status_code == 201, job.text
    import subprocess
    from app.models.editing import RenderJob
    from app.core.database import SessionLocal
    from app.core.config import DATA_DIR
    with SessionLocal() as db:
        out = DATA_DIR / db.get(RenderJob, job.json()["id"]).relative_path
    streams = json.loads(subprocess.run([ffmpeg.discover()["ffprobe"], "-v", "error", "-show_streams", "-of", "json", str(out)],
                                        capture_output=True, text=True).stdout)["streams"]
    assert {s["codec_type"] for s in streams} == {"video", "audio", "subtitle"}


def test_asset_file_serves_audio_with_audio_type(client, make_project, engines, speech):  # noqa: F811
    pid = audio_project(client, make_project, "Serve")
    client.post(f"/api/projects/{pid}/audio/speech", json={})
    take = client.get(f"/api/projects/{pid}/audio").json()["lines"][0]["takes"][0]
    r = client.get(f"/api/assets/{take['id']}/file")
    assert r.status_code == 200 and r.headers["content-type"].startswith("audio/") and r.content[:4] == b"RIFF"
