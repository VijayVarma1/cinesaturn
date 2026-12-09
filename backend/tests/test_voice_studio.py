"""Voice Studio (0.20.0): consent gate, profiles, ingestion checks, paths, segmentation, routing, generation through
the REAL worker process (with the test-only engine - its output is a tone, not speech), library, backup, GPU owner.
Real speech inference is validated on the workstation (docs/voice-studio/MODEL_EVALUATION.md), never here."""
import io
import math
import os
import random
import struct
import wave
import zipfile
from pathlib import Path

import pytest

from app.editing import ffmpeg
from app.voice import registry, segment, storage

needs_ffmpeg = pytest.mark.skipif(not ffmpeg.discover().get("path"), reason="FFmpeg not installed")

STATEMENT = "I, Test Speaker, agree that CineForge may use my recorded voice to generate speech for our training videos."


def speechlike(seconds=6.0, rate=24000, noise=0.0005, seed=1) -> bytes:
    """Bursts of tone with pauses: a level pattern like speech (passes the checks), not speech."""
    rnd = random.Random(seed)
    buf = io.BytesIO()
    frames = []
    for i in range(int(seconds * rate)):
        t = i / rate
        on = (t % 0.45) < 0.3 and 0.2 < t < seconds - 0.2
        v = (0.35 * math.sin(2 * math.pi * 180 * t) if on else 0.0) + rnd.uniform(-noise, noise)
        frames.append(struct.pack("<h", int(max(-1, min(1, v)) * 32767)))
    with wave.open(buf, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes(b"".join(frames))
    return buf.getvalue()


def silence(seconds=5.0, rate=24000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes(b"\0\0" * int(seconds * rate))
    return buf.getvalue()


@pytest.fixture()
def test_engine(monkeypatch):
    monkeypatch.setenv("CINEFORGE_VOICE_TEST_ENGINE", "1")
    yield
    from app.voice import runtime
    runtime.stop_worker()


def make_profile(client, name="Narrator Test", speaker="Test Speaker", lang="en"):
    r = client.post("/api/voice/profiles", json={"name": name, "speaker_name": speaker, "default_language": lang})
    assert r.status_code == 201, r.text
    return r.json()


def upload(client, pid, data, lang="en", transcript="The morning shift starts at seven.", name="take.wav", **form):
    return client.post(f"/api/voice/profiles/{pid}/recordings", files={"file": (name, data, "audio/wav")},
                       data={"language": lang, "transcript": transcript, **form})


def consent(client, pid, languages=("en",), speaker="Test Speaker", **over):
    body = {"speaker_name": speaker, "relationship": "self", "recorded_by": speaker, "statement": STATEMENT,
            "method": "typed_attestation", "scope": {"clone": True, "generate": True, "languages": list(languages),
                                                     "uses": ["internal_training"]}, "confirm": True}
    body.update(over)
    return client.post(f"/api/voice/profiles/{pid}/consents", json=body)


# ------------------------------------------------------------------ pure functions

def test_segmentation_keeps_order_and_mapping_in_three_scripts():
    text = ("First sentence. Second one!\n\nसुबह की पाली सात बजे शुरू होती है। हर टीम बोर्ड देखती है।\n"
            "દરેક ટીમ સલામતી બોર્ડ જુએ છે.")
    segs = segment.segment(text, "hi", max_chars=60)
    norm = segment.normalise(text)
    assert [s["i"] for s in segs] == list(range(len(segs)))
    for s in segs:
        assert norm[s["start"]:s["end"]].strip() == s["text"]
    assert any(s["text"].endswith("।") for s in segs) and segs[0]["paragraph_end"]
    long = "word " * 400
    assert all(len(s["text"]) <= 100 for s in segment.segment(long, "en", max_chars=100))
    with pytest.raises(segment.SegmentError):
        segment.segment("   ")


def test_pronunciation_rules_change_spoken_text_only():
    assert segment.apply_pronunciations("Follow the SOP. SOPs too.", [{"from": "SOP", "to": "S O P"}]) == \
        "Follow the S O P. SOPs too."


def test_script_detection():
    assert registry.detect_language("Close the valve.")["language"] == "en"
    assert registry.detect_language("वाल्व बंद करें")["language"] == "hi"
    g = registry.detect_language("આજે new procedure")
    assert g["language"] == "gu" and g["mixed"]


def test_untested_languages_are_never_offered(monkeypatch):
    monkeypatch.delenv("CINEFORGE_VOICE_TEST_ENGINE", raising=False)
    registry.reload()
    offered = registry.offered_languages()
    for lang, row in registry.language_matrix().items():
        if row["status"] not in ("supported", "experimental"):
            assert lang not in offered
            with pytest.raises(registry.RoutingError):
                registry.route(lang)


def test_no_generation_offered_without_an_installed_engine(monkeypatch, tmp_path):
    from app.voice import runtime
    monkeypatch.delenv("CINEFORGE_VOICE_TEST_ENGINE", raising=False)
    monkeypatch.setenv("CINEFORGE_VOICE_RUNTIME_DIR", str(tmp_path / "no-runtime"))
    registry.reload()
    st = runtime.status()
    assert not st["installed"]
    assert st["languages"] == {}                       # nothing offered that would only fail
    assert st["validated_languages"]                   # the measured matrix is still shown


def test_paths_cannot_escape_the_voice_folder(tmp_path):
    with pytest.raises(storage.StorageError):
        storage.resolve("../../outside.txt")
    with pytest.raises(storage.StorageError):
        storage.export_target("relative/folder")
    with pytest.raises(storage.StorageError):
        storage.export_target(str(tmp_path / "missing"))
    assert storage.export_target(str(tmp_path)) == tmp_path.resolve()
    assert storage.safe_name("../../evil?.wav") == "evil_.wav"


# ------------------------------------------------------------------ profiles, ingestion, consent

@needs_ffmpeg
def test_upload_checks_and_originals_are_kept_unchanged(client):
    p = make_profile(client, "Checks")
    data = speechlike(6)
    r = upload(client, p["id"], data)
    assert r.status_code == 201, r.text
    rec = r.json()
    assert rec["status"] in ("ok", "warning") and rec["checks"]["reference_ready"]
    orig = storage.data_dir() / p["folder"] / "OriginalRecordings"
    files = list(orig.glob("rec_*"))
    assert len(files) == 1 and files[0].read_bytes() == data           # byte-identical original
    assert upload(client, p["id"], silence(5)).json()["status"] == "rejected"       # no speech
    short = upload(client, p["id"], speechlike(0.5)).json()
    assert short["status"] == "rejected" and any("too short" in x for x in short["checks"]["reasons"])
    bad = upload(client, p["id"], b"not audio at all" * 50, name="x.wav")
    assert bad.status_code == 422
    noisy = upload(client, p["id"], speechlike(6, noise=0.3)).json()
    assert noisy["status"] in ("rejected", "warning") and any("nois" in x for x in noisy["checks"]["reasons"])


@needs_ffmpeg
def test_consent_is_required_before_cloning_and_generation(client, test_engine):
    p = make_profile(client, "Consent gate")
    assert upload(client, p["id"], speechlike(6)).status_code == 201
    r = client.post(f"/api/voice/profiles/{p['id']}/references", json={"language": "en"})
    assert r.status_code == 403                                          # uploaded audio is not authorisation
    r = client.post("/api/voice/generate", json={"profile_id": p["id"], "text": "Hello.", "language": "en"})
    assert r.status_code == 403
    assert consent(client, p["id"], statement="too short").status_code == 422
    assert consent(client, p["id"], confirm=False).status_code == 422
    assert consent(client, p["id"], speaker="Someone Else").status_code == 422   # must be the profile's speaker
    assert consent(client, p["id"]).status_code == 201
    assert client.post(f"/api/voice/profiles/{p['id']}/references", json={"language": "en"}).status_code == 201
    prof = client.get(f"/api/voice/profiles/{p['id']}").json()
    assert prof["status"] == "ready" and prof["coverage"]["en"]["reference"]
    r = client.post("/api/voice/generate", json={"profile_id": p["id"], "text": "नमस्ते।", "language": "hi"})
    assert r.status_code == 403 and "language" in r.json()["detail"]["message"]   # language outside the scope
    audit = client.get(f"/api/voice/audit?profile_id={p['id']}").json()
    assert {"blocked", "consent_recorded", "reference_prepared"} <= {e["action"] for e in audit}


@needs_ffmpeg
def test_generation_through_the_worker_segments_regenerate_export_library(client, test_engine, tmp_path):
    p = make_profile(client, "Generator")
    upload(client, p["id"], speechlike(6))
    consent(client, p["id"], languages=["en", "hi"])
    client.post(f"/api/voice/profiles/{p['id']}/references", json={"language": "en"})
    text = "First sentence here. Second sentence follows!\n\nA new paragraph starts."
    r = client.post("/api/voice/generate", json={"profile_id": p["id"], "text": text, "language": "en",
                                                 "title": "Intro", "device": "cpu", "engine_id": "fake-test-engine", "max_chars": 40})
    assert r.status_code == 202, r.text
    a = client.get(f"/api/voice/generations/{r.json()['id']}").json()
    assert a["status"] == "ready", a
    assert [s["i"] for s in a["segments"]] == [0, 1, 2] and all(s["status"] == "done" for s in a["segments"])
    assert a["checks"]["order_ok"] and a["duration_s"] > 0
    assert a["segments"][1]["offset_s"] > a["segments"][0]["offset_s"]
    first = client.get(f"/api/voice/generations/{a['id']}/audio")
    assert first.status_code == 200 and first.content[:4] == b"RIFF"
    # one segment regenerated with new text: a new take of that segment and a new stitched take; old ones kept
    r = client.post(f"/api/voice/generations/{a['id']}/segments/1/regenerate", json={"text": "A changed second line."})
    b = client.get(f"/api/voice/generations/{a['id']}").json()
    assert b["status"] == "ready" and len(b["segments"][1]["takes"]) == 2 and len(b["segments"][0]["takes"]) == 1
    folder = storage.data_dir() / "GeneratedAudio" / "Standalone" / f"{a['id']:06d}"
    assert (folder / "take_01.wav").exists() and (folder / "take_02.wav").exists()
    # cross-language: Hindi with an English reference is allowed and labelled
    h = client.post("/api/voice/generate", json={"profile_id": p["id"], "text": "नमस्ते। आज बैठक है।",
                                                 "language": "hi", "device": "cpu", "engine_id": "fake-test-engine"}).json()
    assert h["settings"]["cross_language_reference"] is True
    # export WAV and MP3 to a folder the user chose; the original is unchanged
    before = (folder / "take_02.wav").read_bytes()
    for fmt in ("wav", "mp3"):
        e = client.post(f"/api/voice/library/{a['id']}/export", json={"folder": str(tmp_path), "format": fmt})
        assert e.status_code == 200, e.text
        assert Path(e.json()["path"]).exists() and Path(e.json()["path"]).parent == tmp_path.resolve()
    assert (folder / "take_02.wav").read_bytes() == before
    assert client.post(f"/api/voice/library/{a['id']}/export", json={"folder": "..\\..", "format": "wav"}).status_code == 400
    # library
    assert any(x["id"] == a["id"] for x in client.get("/api/voice/library?q=Intro").json())
    assert client.patch(f"/api/voice/library/{a['id']}", json={"title": "Renamed"}).json()["title"] == "Renamed"
    assert client.post(f"/api/voice/library/{a['id']}/delete", json={"confirm": False}).status_code == 422
    assert client.post(f"/api/voice/library/{a['id']}/delete", json={"confirm": True}).status_code == 200
    assert not folder.exists() and client.get(f"/api/voice/generations/{a['id']}").status_code == 404


@needs_ffmpeg
def test_revoked_consent_stops_generation_and_profile_changes_mark_audio_outdated(client, test_engine):
    p = make_profile(client, "Revocable")
    upload(client, p["id"], speechlike(6))
    c = consent(client, p["id"]).json()
    client.post(f"/api/voice/profiles/{p['id']}/references", json={"language": "en"})
    a = client.post("/api/voice/generate", json={"profile_id": p["id"], "text": "One line.", "language": "en",
                                                 "device": "cpu", "engine_id": "fake-test-engine"}).json()
    assert client.get(f"/api/voice/generations/{a['id']}").json()["outdated"] is False
    upload(client, p["id"], speechlike(5, seed=2), transcript="Another take.")            # the voice changed
    assert client.get(f"/api/voice/generations/{a['id']}").json()["outdated"] is True     # flagged, not regenerated
    client.post(f"/api/voice/profiles/{p['id']}/consents/{c['id']}/revoke", json={"reason": "withdrawn"})
    r = client.post("/api/voice/generate", json={"profile_id": p["id"], "text": "Again.", "language": "en"})
    assert r.status_code == 403
    assert client.get(f"/api/voice/profiles/{p['id']}").json()["status"] == "draft"


@needs_ffmpeg
def test_versions_export_restore_and_delete(client, test_engine, tmp_path):
    p = make_profile(client, "Portable")
    upload(client, p["id"], speechlike(6))
    consent(client, p["id"])
    client.post(f"/api/voice/profiles/{p['id']}/references", json={"language": "en"})
    other = make_profile(client, "Bystander", speaker="Other Person")
    upload(client, other["id"], speechlike(4, seed=3))
    vs = client.get(f"/api/voice/profiles/{p['id']}/versions").json()
    assert len(vs) >= 3
    diff = client.get(f"/api/voice/profiles/{p['id']}/compare?a={vs[0]['version']}&b={vs[-1]['version']}").json()
    assert diff["recordings_added"] and diff["references_added"]
    pkg = client.post(f"/api/voice/profiles/{p['id']}/export", json={"folder": str(tmp_path)}).json()
    with zipfile.ZipFile(pkg["path"]) as z:
        assert "manifest.json" in z.namelist() and any(n.startswith("profile/OriginalRecordings/") for n in z.namelist())
    restored = client.post("/api/voice/profiles/restore", json={"path": pkg["path"]}).json()
    assert restored["id"] != p["id"] and restored["consent"]["state"] == "active" and restored["references"]
    assert client.post(f"/api/voice/profiles/{p['id']}/delete", json={"confirm_name": "wrong"}).status_code == 422
    r = client.post(f"/api/voice/profiles/{p['id']}/delete", json={"confirm_name": "Portable"})
    assert r.status_code == 200
    assert not (storage.data_dir() / p["folder"]).exists()
    assert (storage.data_dir() / other["folder"] / "OriginalRecordings").exists()          # others untouched
    assert client.get(f"/api/voice/profiles/{other['id']}").status_code == 200


def test_trainer_scripts_cover_14_categories_in_three_languages(client):
    s = client.get("/api/voice/trainer/scripts").json()
    assert len(s["categories"]) == 14
    cats = {c["id"] for c in s["categories"]}
    assert {p["category"] for p in s["prompts"]} == cats
    langs = {p["language"] for p in s["prompts"]}
    assert {"en", "hi", "gu"} <= langs
    assert any(p["category"] == "code_mixed" and p["language"] == "gu" for p in s["prompts"])


# ------------------------------------------------------------------ backup, GPU owner

def test_backup_includes_a_voice_folder_on_another_drive(client, tmp_path, monkeypatch):
    from app.production import service as prod
    vdir = tmp_path / "VoiceElsewhere"
    (vdir / "Profiles" / "Profile_99" / "OriginalRecordings").mkdir(parents=True)
    (vdir / "Profiles" / "Profile_99" / "OriginalRecordings" / "rec.wav").write_bytes(b"RIFFdata")
    (vdir / "Temporary").mkdir()
    (vdir / "Temporary" / "worker.token").write_text("secret")
    monkeypatch.setenv("CINEFORGE_VOICE_DATA_DIR", str(vdir))
    out = prod.create_backup("voice test")
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
    assert "voice_data/Profiles/Profile_99/OriginalRecordings/rec.wav" in names
    assert not any("worker.token" in n for n in names)


def test_gpu_coordinator_voice_owner(client, monkeypatch):
    from app.ai import gpu
    from app.core.database import SessionLocal
    state = {"voice": {"running": True, "device": "cuda"}, "ollama": []}
    stops = []

    def readings():
        return {"ollama_loaded": list(state["ollama"]), "comfy": {"online": False}, "voice": dict(state["voice"]),
                "nvidia": {"memory_total_mib": 12288, "memory_used_mib": 800}, "at": "now"}

    def stop_worker(timeout=20):
        stops.append(1)
        state["voice"] = {"running": False}
        return {"stopped": True, "exit_code": 0}

    import app.voice.runtime as rt
    monkeypatch.setattr(gpu, "readings", readings)
    monkeypatch.setattr(rt, "stop_worker", stop_worker)
    with SessionLocal() as db:
        gpu._set(db, gpu.GPU_IDLE, "test", {})
        assert gpu.owner_from(readings()) == gpu.GPU_VOICE
        state["ollama"] = ["qwen3:14b"]
        assert gpu.owner_from(readings()) == gpu.GPU_RECOVERY        # two owners at once is never accepted
        state["ollama"] = []
        gpu.acquire(db, "text", sleep=lambda s: None)                   # text needs the GPU: the voice worker stops
        assert stops and gpu.current(db)["state"] == gpu.GPU_TEXT
        state["voice"] = {"running": False}
        gpu.acquire(db, "voice", sleep=lambda s: None)
        assert gpu.current(db)["state"] == gpu.GPU_VOICE
        # a second voice job while the engine runs: its own memory is not counted against it (found on Windows)
        state["voice"] = {"running": True, "device": "cuda"}
        gpu.acquire(db, "voice", required_bytes=8 * 1024**3, sleep=lambda s: None)
        assert gpu.current(db)["state"] == gpu.GPU_VOICE
        gpu._set(db, gpu.GPU_IDLE, "reset", {})


def test_worker_requires_its_token_and_listens_on_loopback_only(test_engine):
    import urllib.error
    import urllib.request
    from app.voice import runtime
    w = runtime.ensure_worker("fake-test-engine", "cpu")
    assert runtime.running() and w["token"] and len(w["token"]) >= 32
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(f"http://127.0.0.1:{w['port']}/health", timeout=5)
    assert e.value.code == 403
    assert runtime._request("/health", timeout=5)["engine"] == "fake-test-engine"
    assert runtime.stop_worker()["stopped"] and not runtime.running()
    assert not list((storage.data_dir() / "Temporary").glob("worker_*.token"))   # the token file is removed
