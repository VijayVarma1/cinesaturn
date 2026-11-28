"""Phase 11: animated video - movement and lip-sync clips from approved frames, review, timeline and render."""

import hashlib
import json
import subprocess

import httpx
import pytest

from app.ai.providers.comfyui import ComfyUIProvider
from app.ai.registry import set_provider_instance
from app.core.config import DATA_DIR
from app.core.database import SessionLocal
from app.editing import ffmpeg
from app.models.gpu_asset import Asset
from tests.test_editing import project_with_images
from tests.test_images_gpu import FakeComfy, engines  # noqa: F401  (fixture)

TOOL = ffmpeg.discover()
pytestmark = pytest.mark.skipif(not TOOL["available"], reason="FFmpeg not installed")
MODELS = {"UNETLoader": ("unet_name", ["wan2.2_ti2v_5B_fp16.safetensors", "wan2.2_s2v_14B_fp8_scaled.safetensors"]),
          "CLIPLoader": ("clip_name", ["umt5_xxl_fp8_e4m3fn_scaled.safetensors"]),
          "VAELoader": ("vae_name", ["wan2.2_vae.safetensors", "wan_2.1_vae.safetensors"]),
          "AudioEncoderLoader": ("audio_encoder_name", ["wav2vec2_large_english_fp16.safetensors"]),
          "LoraLoaderModelOnly": ("lora_name", ["wan2.2_t2v_lightx2v_4steps_lora_v1.1_high_noise.safetensors"])}
NODES = ["Wan22ImageToVideoLatent", "ModelSamplingSD3", "CreateVideo", "SaveVideo", "AudioEncoderEncode", "LoadAudio",
         "WanSoundImageToVideo"]


def mp4(width: int, height: int, seconds: float, fps: int) -> bytes:
    out = subprocess.run([TOOL["path"], "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                          f"testsrc=size={width}x{height}:rate={fps}:duration={seconds}", "-pix_fmt", "yuv420p",
                          "-f", "mp4", "-movflags", "frag_keyframe+empty_moov", "pipe:1"],
                         capture_output=True, check=True, stdin=subprocess.DEVNULL)
    return out.stdout


class VideoComfy(FakeComfy):
    """The simulated ComfyUI also knows the Wan 2.2 video nodes and models, and returns real (tiny) MP4 clips."""

    def __init__(self, models=MODELS):
        super().__init__()
        self.models = models
        self.videos: dict[str, dict] = {}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/object_info":
            info = {n: {"input": {"required": {}}} for n in NODES}
            for node, (field, values) in self.models.items():
                info[node] = {"input": {"required": {field: [values] if node != "UNETLoader"
                                                     else ["COMBO", {"options": values}]}}}
            return httpx.Response(200, json=info)
        if path == "/prompt":
            graph = json.loads(request.content)["prompt"]
            latent = next((n["inputs"] for n in graph.values()
                           if n["class_type"] in ("Wan22ImageToVideoLatent", "WanSoundImageToVideo")), None)
            if latent is not None:
                self.prompts.append(graph)
                pid = f"v{len(self.prompts)}"
                fps = int(next(n for n in graph.values() if n["class_type"] == "CreateVideo")["inputs"]["fps"])
                self.videos[pid] = {"w": latent["width"], "h": latent["height"], "s": (latent["length"] - 1) / fps,
                                    "fps": fps}
                return httpx.Response(200, json={"prompt_id": pid, "number": 1, "node_errors": {}})
        if path.startswith("/history/") and path.rsplit("/", 1)[1] in self.videos:
            pid = path.rsplit("/", 1)[1]
            return httpx.Response(200, json={pid: {"status": {"status_str": "success", "completed": True}, "outputs": {
                "12": {"images": [{"filename": f"{pid}.mp4", "subfolder": "cineforge_video", "type": "output"}],
                       "animated": [True]}}}})
        if path == "/view" and request.url.params.get("filename", "").endswith(".mp4"):
            v = self.videos[request.url.params["filename"][:-4]]
            return httpx.Response(200, content=mp4(v["w"], v["h"], v["s"], v["fps"]))
        return super().__call__(request)


def video_graphs(comfy) -> list[dict]:
    return [g for g in comfy.prompts if any(n["class_type"] in ("Wan22ImageToVideoLatent", "WanSoundImageToVideo")
                                            for n in g.values())]


class Vision:
    """Stand-in for the local vision model's answers (clip checks, film review). `stranger` makes a person walk in."""

    def __init__(self):
        self.stranger, self.calls = False, []

    def __call__(self, db, prompt, system, schema, images, project_id, meta):
        self.calls.append(meta)
        if "people_start" in schema["properties"]:
            return {"people_start": 1, "people_middle": 2 if self.stranger else 1, "people_end": 2 if self.stranger else 1,
                    "new_person_appears": self.stranger, "same_faces": True, "notes": ""}
        return {"people": 1, "person_speaking_visible": True, "main_person": "woman", "notes": ""}


@pytest.fixture
def video_comfy(engines, monkeypatch):  # noqa: F811
    comfy = VideoComfy()
    set_provider_instance("comfyui", ComfyUIProvider("comfyui", "http://127.0.0.1:8188", 30,
                                                     transport=httpx.MockTransport(comfy)))
    from app.video import review, service
    comfy.vision = Vision()
    monkeypatch.setattr(review, "_vision", comfy.vision)
    service._support_cache.clear()
    yield comfy
    service._support_cache.clear()


def speech_take(project_id: int, seconds: float = 2.0, scene: int = 1, speaker: str = "Keeper") -> int:
    """An approved speech take (as Audio Studio would produce)."""
    rel = f"audio/project_{project_id}/speech/test_line.wav"
    path = DATA_DIR / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([TOOL["path"], "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    f"sine=frequency=220:duration={seconds}", "-ar", "48000", "-ac", "1", str(path)],
                   check=True, stdin=subprocess.DEVNULL)
    with SessionLocal() as db:
        a = Asset(project_id=project_id, kind="audio", status="approved", shot_id=None, variant=0, relative_path=rel,
                  sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                  spec={"category": "dialogue", "text": "Every night, love.", "speaker": speaker, "scene": scene,
                        "duration": seconds}, generation={})
        db.add(a)
        db.commit()
        return a.id


def test_movement_clips_are_made_from_approved_frames_reviewed_and_rendered(client, make_project, video_comfy):
    pid, shots = project_with_images(client, make_project, "Animated")
    state = client.get(f"/api/projects/{pid}/video").json()
    assert state["unavailable"] == {"movement": None, "lipsync": None}
    animatable = [s for s in state["shots"] if s["image_asset_id"] and s["shot_type"] != "text_card" and not s["speaks"]]
    assert any(s["speaks"] for s in state["shots"])               # speaking shots get lip-sync clips instead
    r = client.post(f"/api/projects/{pid}/video/generate", json={"mode": "missing"})
    assert r.status_code == 202, r.text
    assert r.json()["queued"] == len(animatable)

    graph = video_graphs(video_comfy)[0]
    latent = next(n for n in graph.values() if n["class_type"] == "Wan22ImageToVideoLatent")["inputs"]
    assert (latent["width"], latent["height"]) == (832, 480) and (latent["length"] - 1) % 4 == 0
    assert next(n for n in graph.values() if n["class_type"] == "UNETLoader")["inputs"]["unet_name"] \
        == "wan2.2_ti2v_5B_fp16.safetensors"
    assert any(name.startswith("frame_") for name, _ in video_comfy.uploads)   # the approved frame, uploaded

    state = client.get(f"/api/projects/{pid}/video").json()
    clip = state["shots"][0]["clips"][0]
    assert clip["mode"] == "movement" and clip["status"] == "candidate" and clip["source_image_id"]
    assert client.get(f"/api/assets/{clip['id']}/file").headers["content-type"] == "video/mp4"
    # a second 'missing' run has nothing to do
    assert client.post(f"/api/projects/{pid}/video/generate", json={"mode": "missing"}).status_code == 409

    # approval is per shot and kind (does not touch the shot's approved image)
    assert client.post(f"/api/assets/{clip['id']}/approve").json()["status"] == "approved"
    tl = client.post(f"/api/projects/{pid}/timeline/generate", json={"format": "16:9"}).json()
    first = tl["content"]["clips"][0]
    assert first["video_asset_id"] == clip["id"] and first["asset_id"] and first["use_video"]
    assert not tl["validation"]["errors"], tl["validation"]["errors"]

    job = client.post(f"/api/projects/{pid}/timeline/{tl['id']}/render", json={"scene": first["scene"]})
    assert job.status_code == 202, job.text
    done = client.get(f"/api/projects/{pid}/timeline").json()["renders"][0]
    assert done["status"] == "succeeded", done["error"]
    assert abs(done["output"]["duration"] - done["output"]["expected_duration"]) < 0.25

    # rejecting the clip later makes the timeline invalid, exactly like an image
    client.post(f"/api/assets/{clip['id']}/reject", json={"note": "hands look wrong"})
    v = client.get(f"/api/projects/{pid}/timeline").json()["latest"]["validation"]
    assert any("animated clip" in e for e in v["errors"])


def test_lipsync_clip_speaks_an_approved_line(client, make_project, video_comfy):
    pid, shots = project_with_images(client, make_project, "Lip sync")
    shot = next(s for s in client.get(f"/api/projects/{pid}/video").json()["shots"] if s["image_asset_id"]
                and s["shot_type"] != "text_card")
    line = speech_take(pid, seconds=2.0, scene=shot["scene"])
    assert any(ln["asset_id"] == line for ln in client.get(f"/api/projects/{pid}/video").json()["lines"])
    r = client.post(f"/api/projects/{pid}/video/lipsync", json={"shot_id": shot["shot_id"], "speech_asset_id": line})
    assert r.status_code == 202, r.text
    graph = video_graphs(video_comfy)[-1]
    s2v = next(n for n in graph.values() if n["class_type"] == "WanSoundImageToVideo")["inputs"]
    assert s2v["length"] == 41 and (s2v["width"], s2v["height"]) == (832, 480)    # 2.0 s + 0.4 s tail at 16 fps
    assert next(n for n in graph.values() if n["class_type"] == "KSampler")["inputs"]["steps"] == 4
    assert any(name.startswith("line_") and name.endswith(".wav") for name, _ in video_comfy.uploads)
    clip = next(s for s in client.get(f"/api/projects/{pid}/video").json()["shots"]
                if s["shot_id"] == shot["shot_id"])["clips"][0]
    assert clip["mode"] == "lipsync" and clip["speech"]["asset_id"] == line and clip["fps"] == 16
    # only approved takes of this project can be spoken
    with SessionLocal() as db:
        db.get(Asset, line).status = "candidate"
        db.commit()
    assert client.post(f"/api/projects/{pid}/video/lipsync",
                       json={"shot_id": shot["shot_id"], "speech_asset_id": line}).status_code == 422


def test_acceptance_runner_animates_every_shot_and_lip_syncs_every_line(client, make_project, video_comfy,
                                                                        monkeypatch):
    from tests.test_acceptance_runner import Person
    from tests.test_audio import FakeSpeech, approve_all_speech, tone
    from tools.acceptance.runner import Runner
    from app.ai.registry import set_provider_instance
    fake = FakeSpeech()
    monkeypatch.setattr(FakeSpeech, "synthesize", lambda self, text, voice, settings, out: (
        out.write_bytes(tone(1.5)), {"engine": "fake", "elapsed_ms": 1})[1])
    set_provider_instance("windows_sapi", fake)
    try:
        pid, _ = project_with_images(client, make_project, "Runner video")
        client.post(f"/api/projects/{pid}/audio/voices/init")
        client.post(f"/api/projects/{pid}/audio/speech", json={})
        approve_all_speech(client, pid)
        person = Person()
        runner = Runner(client, {"title": "[ACCEPTANCE] video", "workflow_id": "ai_filmmaking", "video": {"animate": "all"}},
                        operator_approves=True, sleep=lambda _: None, log=lambda *_: None, reviewer=person)
        runner.pid = pid
        out = runner.video()
    finally:
        set_provider_instance("windows_sapi", None)
    assert person.gates == ["clips"]                                      # a person looked at every clip
    state = client.get(f"/api/projects/{pid}/video").json()
    moving = [s for s in state["shots"] if s["shot_type"] != "text_card"]
    assert all(s["approved_clip_id"] for s in moving)
    modes = {s["shot_id"]: next(c["mode"] for c in s["clips"] if c["status"] == "approved") for s in moving}
    assert {modes[sid] for sid in out["lipsync_shots"]} == {"lipsync"}
    assert {m for sid, m in modes.items() if sid not in out["lipsync_shots"]} == {"movement"}
    assert all(c["passed"] for c in runner.report["checks"]), runner.report["checks"]

def test_standard_mode_and_missing_models_are_refused_clearly(client, make_project, video_comfy, monkeypatch):
    from app.core import config
    from app.video import service

    pid, _ = project_with_images(client, make_project, "No video")
    monkeypatch.setattr(config, "OPERATING_MODE", "standard")
    r = client.post(f"/api/projects/{pid}/video/generate", json={"mode": "missing"})
    assert r.status_code == 409 and "Standard Mode" in r.json()["detail"]
    assert client.get(f"/api/projects/{pid}/video").json()["unavailable"]["movement"] == "Standard Mode is selected."
    monkeypatch.setattr(config, "OPERATING_MODE", "auto")
    video_comfy.models = {k: v for k, v in MODELS.items() if k != "VAELoader"} | {"VAELoader": ("vae_name", [])}
    service._support_cache.clear()
    r = client.post(f"/api/projects/{pid}/video/generate", json={"mode": "missing"})
    assert r.status_code == 409 and "download-video-models.ps1" in r.json()["detail"]
    assert not video_graphs(video_comfy)


def test_clip_timing_filters():
    from app.editing.ffmpeg import _video_timing

    base = {"duration": 4.0, "video_seconds": 3.0, "video_mode": "movement"}
    steps = _video_timing(base, 24)
    assert steps[0] == "setpts=1.2500*PTS" and steps[-1] == "tpad=stop_mode=clone:stop_duration=4.000"
    lip = {"duration": 5.0, "video_seconds": 3.0, "video_mode": "lipsync", "video_offset": 0.6}
    steps = _video_timing(lip, 24)
    assert not any(s.startswith("setpts") for s in steps)             # speech is never re-timed
    assert steps[-1].endswith("start_mode=clone:start_duration=0.600")


def test_frame_counts_follow_wan_rules():
    from app.video.service import frame_count

    assert frame_count(3.0, 24, 81) == (73, False)
    assert frame_count(10.0, 24, 81) == (81, True)
    assert frame_count(0.2, 24, 81) == (17, False)


def test_shot_cast_comes_from_character_identity_refs():
    from app.video.service import _characters
    spec = {"shot": {"shot_type": "close_up"},
            "identity_refs": [{"kind": "character", "name": "Elderly Lighthouse Keeper"},
                              {"kind": "location", "name": "Ruined Lighthouse"}]}
    assert _characters(spec) == ["Elderly Lighthouse Keeper"]
    assert _characters({"shot": {"characters": ["Mara"]}, "identity_refs": []}) == ["Mara"]
    assert _characters({"shot": {}}) == []


def test_stage_sync_completes_the_video_stage_only_with_approved_clips(client, make_project, video_comfy):
    pid, _ = project_with_images(client, make_project, "Stage sync with clips")
    client.post(f"/api/projects/{pid}/video/generate", json={"mode": "missing"})
    clip = next(c for s in client.get(f"/api/projects/{pid}/video").json()["shots"] for c in s["clips"])
    assert client.post(f"/api/assets/{clip['id']}/approve").json()["status"] == "approved"
    r = client.post(f"/api/projects/{pid}/stages/sync").json()
    assert {c["stage"]: c["result"] for c in r["changes"]}["video_generation"] == "completed"
    assert {s["key"]: s["status"] for s in r["stages"]}["video_generation"] == "completed"

    pid2, _ = project_with_images(client, make_project, "Stage sync without clips")
    r = client.post(f"/api/projects/{pid2}/stages/sync").json()
    assert {s["key"]: s["status"] for s in r["stages"]}["video_generation"] == "skipped"


def test_mix_starts_a_lip_synced_line_with_its_shot(client, make_project, video_comfy):
    from app.audio.service import lines
    from app.models import Project
    pid, _ = project_with_images(client, make_project, "Lip sync in the mix")
    with SessionLocal() as db:
        line_list = lines(db, db.get(Project, pid))[1]
    shots = [s for s in client.get(f"/api/projects/{pid}/video").json()["shots"]
             if s["image_asset_id"] and s["shot_type"] != "text_card"]
    ln = next(ln for ln in line_list if sum(s["scene"] == ln["scene"] for s in shots) > 1)
    target = [s for s in shots if s["scene"] == ln["scene"]][-1]       # not the scene's first shot
    take = speech_take(pid, seconds=1.2, scene=ln["scene"])
    with SessionLocal() as db:                                         # the take records this screenplay line
        a = db.get(Asset, take)
        a.shot_id, a.spec = ln["key"], {**a.spec, "text": ln["text"], "speaker": ln["speaker"], "duration": 1.2}
        db.commit()
    r = client.post(f"/api/projects/{pid}/video/lipsync", json={"shot_id": target["shot_id"], "speech_asset_id": take})
    assert r.status_code == 202, r.text
    clip = next(s for s in client.get(f"/api/projects/{pid}/video").json()["shots"]
                if s["shot_id"] == target["shot_id"])["clips"][0]
    client.post(f"/api/assets/{clip['id']}/approve")
    tl = client.post(f"/api/projects/{pid}/timeline/generate", json={"format": "16:9"}).json()
    lip_clip = next(c for c in tl["content"]["clips"] if c["shot_id"] == target["shot_id"])
    assert lip_clip["duration"] >= clip["seconds"] + 1.0 - 0.01      # the shot is long enough for the whole line
    t, shot_start = 0.0, None
    for i, c in enumerate(tl["content"]["clips"]):
        if c["shot_id"] == target["shot_id"]:
            shot_start = t
        t += c["duration"] - (c["transition_duration"] if c["transition"] != "cut" and i + 1 < len(tl["content"]["clips"]) else 0)
    mix = client.post(f"/api/projects/{pid}/audio/mix/generate").json()
    placed = next(c for c in mix["content"]["clips"] if c.get("asset_id") == take)
    assert placed["start"] >= shot_start and abs(placed["start"] - (shot_start + 0.15)) < 0.4, (placed["start"], shot_start)
    assert not [w for w in mix["validation"]["warnings"] if "lip-sync" in w], mix["validation"]["warnings"]


def test_a_lip_sync_shot_is_long_enough_for_its_clip():
    from types import SimpleNamespace as NS
    from app.editing.timeline import LIPSYNC_ROOM, build_content
    specs = [{"shot_id": f"P1-SB1-S01-0{i}", "scene": 1, "disclosure_label": None,
              "shot": {"duration_seconds": 2.0, "movement": "static", "transition": "dissolve", "description": ""}}
             for i in (1, 2, 3)]
    stills = {s["shot_id"]: NS(id=i, sha256="x", width=1344, height=768) for i, s in enumerate(specs, 1)}
    videos = {"P1-SB1-S01-02": NS(id=9, sha256="v", spec={"mode": "lipsync", "seconds": 2.812}),
              "P1-SB1-S01-03": NS(id=10, sha256="w", spec={"mode": "movement", "seconds": 3.375})}
    clips = build_content(specs, stills, videos=videos)["clips"]
    assert clips[1]["duration"] == round(2.812 + LIPSYNC_ROOM, 2)     # lengthened for the whole line
    assert clips[0]["duration"] == 2.0 and clips[2]["duration"] == 2.0  # movement clips keep the storyboard length
