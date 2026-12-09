"""
Voice Studio release acceptance (Windows workstation; real Maya, real FFmpeg, real Ollama/ComfyUI where named).
Every stage uses its OWN database and data folders under --out; the studio's real projects, database and backups are
never opened. Reference voices are Maya 2 Native's licensed synthetic voices (benchmark references).

    python tools\\voice_release_acceptance.py film   --out <dir> --runtime <voice runtime> --bench <bench dir>
    python tools\\voice_release_acceptance.py gpu    --out <dir> --runtime ... --bench ...
    python tools\\voice_release_acceptance.py backup --out <dir> --runtime ... --bench ...   (backup -> isolated restore -> checks)
    python tools\\voice_release_acceptance.py restored --out <restore dir> --runtime ...      (internal: runs in the restored env)

Writes <out>/<stage>.json with PASS / FAIL / NOT TESTED items and the measurements.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
RESULTS: list[dict] = []


def record(item, status, detail="", **data):
    RESULTS.append({"item": item, "status": status, "detail": detail, **data})
    print(f"[{status}] {item}: {detail}", flush=True)


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def nvidia_used() -> int | None:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10).stdout.strip().splitlines()[0]
        return int(out)
    except Exception:
        return None


TEST_ENGINE = False   # --test-engine: dry run of the orchestration on a machine without the voice runtime


def setup_env(out: Path, runtime: str, voice_dir: Path | None = None, fresh: bool = True):
    if fresh and out.exists():
        shutil.rmtree(out)
    (out / "config").mkdir(parents=True, exist_ok=True)
    shutil.copy2(BACKEND / "config" / "ai_providers.json", out / "config" / "ai_providers.json")
    os.environ.update({"CINEFORGE_DATABASE_URL": f"sqlite:///{(out / 'cineforge.db').as_posix()}",
                       "CINEFORGE_DATA_DIR": str(out / "data"), "CINEFORGE_BACKUP_DIR": str(out / "backups"),
                       "CINEFORGE_CONFIG_DIR": str(out / "config"), "CINEFORGE_VOICE_RUNTIME_DIR": runtime,
                       "HF_HUB_OFFLINE": "1", "PYTHONUTF8": "1",
                       "CINEFORGE_COMFYUI_AUTOSTART": "0"})   # these stages manage ComfyUI themselves
    if voice_dir:
        os.environ["CINEFORGE_VOICE_DATA_DIR"] = str(voice_dir)
    if TEST_ENGINE:
        cfg = json.loads((BACKEND / "config" / "voice_engines.json").read_text(encoding="utf-8"))
        cfg["routing"] = {k: "fake-test-engine" for k in ("en", "hi", "gu")}
        (out / "config" / "voice_engines.override.json").write_text(json.dumps(cfg), encoding="utf-8")
        os.environ["CINEFORGE_VOICE_TEST_ENGINE"] = "1"
    sys.path.insert(0, str(BACKEND))


def make_profile(c, bench: Path, key: str, name: str) -> dict:
    refs = json.loads((bench / "references" / "references.json").read_text(encoding="utf-8"))
    r = refs[key]
    p = c.post("/api/voice/profiles", json={"name": name, "speaker_name": f"Maya built-in voice {r['voice']}",
                                            "description": r["source"], "default_language": r["lang"]}).json()
    c.post(f"/api/voice/profiles/{p['id']}/consents", json={
        "speaker_name": p["speaker_name"], "relationship": "authorised", "recorded_by": "CineForge release acceptance",
        "statement": f"Licensed synthetic voice {r['voice']} (Maya 2 Native, Apache-2.0) used for release acceptance; no real person.",
        "method": "typed_attestation", "confirm": True,
        "scope": {"clone": True, "generate": True, "languages": ["en", "hi", "gu"], "uses": ["internal_training"]}})
    c.post(f"/api/voice/profiles/{p['id']}/recordings",
           files={"file": (f"{key}.wav", (bench / "references" / f"{key}.wav").read_bytes(), "audio/wav")},
           data={"language": r["lang"], "transcript": r["text"]})
    ref = c.post(f"/api/voice/profiles/{p['id']}/references", json={"language": r["lang"]})
    assert ref.status_code == 201, ref.text
    return c.get(f"/api/voice/profiles/{p['id']}").json()


def generate(c, profile_id, text, lang, title="") -> dict:
    r = c.post("/api/voice/generate", json={"profile_id": profile_id, "text": text, "language": lang, "title": title})
    if r.status_code != 202:
        return {"status": "error", "error": r.text}
    return c.get(f"/api/voice/generations/{r.json()['id']}").json()


# ====================================================================== film (Workstream 3)

def stage_film(a):
    out = Path(a.out)
    setup_env(out, a.runtime)
    import httpx
    from fastapi.testclient import TestClient
    import main as app_main
    from app.ai.providers.comfyui import ComfyUIProvider
    from app.ai.providers.ollama import OllamaProvider
    from app.ai.registry import set_provider_instance
    from app.editing import ffmpeg, final
    from tests.test_images_gpu import FakeComfy, GpuOllama, approved_storyboard_project
    final.PROFILES["1080p"] = ("16:9", 640, 360)      # smaller frame for speed; audio path is the subject

    with TestClient(app_main.app) as c:
        # the story/storyboard/image stages use CineForge's test engines (synthetic screenplay, gradient frames);
        # everything audio is real: Voice Studio speech (Maya), FFmpeg mix and render
        comfy, oll = FakeComfy(), GpuOllama()
        set_provider_instance("comfyui", ComfyUIProvider("comfyui", "http://127.0.0.1:8188", 30, transport=httpx.MockTransport(comfy)))
        set_provider_instance("ollama", OllamaProvider("ollama", "http://127.0.0.1:11434", 30, transport=httpx.MockTransport(oll)))
        bench = Path(a.bench)
        narrator = make_profile(c, bench, "ref_en", "Film narrator (Malini)")
        actor = make_profile(c, bench, "ref_hi", "Film character (Vaidehi)")
        project = c.post("/api/projects", json={"title": "[VOICE ACCEPTANCE] Film integration", "genre": "Other",
                                                "description": "Dedicated Voice Studio integration test project"}).json()
        pid = project["id"]
        # reuse the proven test pipeline on THIS project id
        def make_project(title="x", workflow_id=None, **extra):
            return project
        pid = approved_storyboard_project(c, make_project, "film")
        c.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
        for s in c.get(f"/api/projects/{pid}/images").json()["shots"]:
            c.post(f"/api/assets/{s['assets'][0]['id']}/approve")
        tl = c.post(f"/api/projects/{pid}/timeline/generate", json={"format": "16:9"}).json()
        c.post(f"/api/projects/{pid}/audio/voices/init")
        state = c.get(f"/api/projects/{pid}/audio").json()
        speakers = {}
        for v in state["profiles"]:
            studio = narrator if v["speaker"].upper().startswith("NARRATOR") else actor
            r = c.put(f"/api/projects/{pid}/audio/voices/{v['id']}", json={"model_id": "voice-studio", "voice": str(studio["id"])})
            speakers[v["speaker"]] = (studio["name"], r.status_code)
        record("speakers mapped to studio voices", "PASS" if all(code == 200 for _, code in speakers.values()) else "FAIL",
               json.dumps(speakers))
        t0 = time.time()
        c.post(f"/api/projects/{pid}/audio/speech", json={})
        state = c.get(f"/api/projects/{pid}/audio").json()
        takes = [ln["takes"][-1] for ln in state["lines"] if ln["takes"]]
        engines = {t["generation"].get("provider") for t in takes}
        record("speech takes generated in studio voices (real Maya)", "PASS" if len(takes) == len(state["lines"]) and engines == {"voice_studio"}
               else "FAIL", f"{len(takes)}/{len(state['lines'])} lines in {time.time() - t0:.0f} s; providers {engines}; "
               f"jobs failed: {[ln['job'] for ln in state['lines'] if ln.get('job') and ln['job']['status'] == 'failed'][:2]}")
        kinds = {ln["kind"] for ln in state["lines"]}
        for ln in state["lines"]:
            if ln["takes"]:
                c.post(f"/api/assets/{ln['takes'][-1]['id']}/approve")
        # real voices speak at their own pace: lengthen the edit (as a user would) so every line fits the film
        speech_total = sum(ln["takes"][-1]["duration"] for ln in state["lines"] if ln["takes"])
        scenes = len({ln["scene"] for ln in state["lines"]})
        need = speech_total + 0.6 * len(state["lines"]) + 2.0 * scenes + 14   # + room for the closing library line
        tl_cur = c.get(f"/api/projects/{pid}/timeline").json()["latest"]
        have = sum(cl["duration"] for cl in tl_cur["content"]["clips"])
        if need > have:
            content = json.loads(json.dumps(tl_cur["content"]))
            for cl in content["clips"]:
                cl["duration"] = round(min(60.0, cl["duration"] * need / have), 2)
            r = c.put(f"/api/projects/{pid}/timeline/{tl_cur['id']}", json={"content": content, "note": "Longer shots for the real voices"})
            record("timeline lengthened for the spoken lines", "PASS" if r.status_code in (200, 201) else "FAIL",
                   f"{have:.1f} s -> {sum(cl['duration'] for cl in content['clips']):.1f} s for {speech_total:.1f} s of speech ({r.status_code})")
        mix = c.post(f"/api/projects/{pid}/audio/mix/generate").json()
        clips = mix["content"]["clips"]
        tracks = {cl["track"] for cl in clips if cl.get("asset_id")}
        record("narration and dialogue tracks", "PASS" if {"narration", "dialogue"} <= tracks else "FAIL",
               f"line kinds {sorted(kinds)}, tracks with audio {sorted(tracks)}")
        ordered = all(b["start"] >= a2["start"] + a2["duration"] - 1e-3 for a2, b in zip(clips, clips[1:]))
        durations_ok = all(abs(cl["duration"] - next(t["duration"] for ln in state["lines"] for t in ln["takes"] if t["id"] == cl["asset_id"])) < 0.01
                           for cl in clips if cl.get("asset_id"))
        record("audio positioning (scene order, no overlap, take durations)", "PASS" if ordered and durations_ok and not mix["validation"]["errors"]
               else "FAIL", f"{len(clips)} clips, errors {mix['validation']['errors'][:3]}")
        # segment replacement: one line regenerated, the mix picks up the new approved take
        key = state["lines"][1]["key"]
        old = next(cl for cl in clips if cl["line_key"] == key)["asset_id"]
        c.post(f"/api/projects/{pid}/audio/speech", json={"mode": "selected", "line_keys": [key]})
        st2 = c.get(f"/api/projects/{pid}/audio").json()
        new_take = next(ln for ln in st2["lines"] if ln["key"] == key)["takes"][-1]
        c.post(f"/api/assets/{new_take['id']}/approve")
        mix2 = c.post(f"/api/projects/{pid}/audio/mix/{mix['id']}/refresh-speech").json()
        now = next(cl for cl in mix2["content"]["clips"] if cl["line_key"] == key)["asset_id"]
        record("segment replacement (one line re-voiced)", "PASS" if now == new_take["id"] != old else "FAIL",
               f"line {key}: take {old} -> {now}")
        # a Voice Studio library item on the narration track
        lib = generate(c, narrator["id"], "This closing line was made in Voice Studio and placed on the timeline.", "en", "Closing line")
        saved = c.post(f"/api/voice/library/{lib['id']}/save-to-project", json={"project_id": pid}).json() if lib.get("status") == "ready" else {}
        content = json.loads(json.dumps(mix2["content"]))
        end = max(cl["start"] + cl["duration"] for cl in content["clips"])
        if saved.get("project_asset_id"):
            c.post(f"/api/assets/{saved['project_asset_id']}/approve")
            content["clips"].append({"id": "vs_closing", "track": "narration", "asset_id": saved["project_asset_id"],
                                     "start": round(end + 0.5, 3), "trim_in": 0, "duration": lib["duration_s"], "gain_db": 0,
                                     "fade_in": 0, "fade_out": 0.2, "loop": False})
        mix3 = c.put(f"/api/projects/{pid}/audio/mix/{mix2['id']}", json={"content": content, "note": "Voice Studio closing line"}).json()
        placed = any(cl["id"] == "vs_closing" for cl in mix3["content"]["clips"])
        record("Voice Studio library audio placed on the narration track", "PASS" if placed and not mix3["validation"]["errors"] else "FAIL",
               f"errors {mix3['validation']['errors'][:3]}")
        rendered = c.post(f"/api/projects/{pid}/audio/mix/{mix3['id']}/render").json()
        qa = (rendered.get("render") or {}).get("qa") or {"errors": [str(rendered)[:300]], "warnings": []}
        ap = c.post(f"/api/projects/{pid}/audio/mix/{mix3['id']}/approve", json={"acknowledge_warnings": True})
        record("mix render and approval", "PASS" if not qa["errors"] and ap.status_code == 200 else "FAIL",
               f"qa errors {qa['errors']}, warnings {qa['warnings'][:3]}, duration {qa.get('duration')}")
        tl_now = c.get(f"/api/projects/{pid}/timeline").json()["latest"]
        c.post(f"/api/projects/{pid}/timeline/{tl_now['id']}/approve", json={"acknowledge_warnings": True})
        r = c.post(f"/api/projects/{pid}/timeline/{tl_now['id']}/final", json={"intro_text": "Voice Studio acceptance", "intro_seconds": 2})
        job = next(j for j in c.get(f"/api/projects/{pid}/timeline").json()["renders"] if j["id"] == r.json().get("id"))
        film = None
        if job["status"] == "succeeded":
            from app.core.database import SessionLocal
            from app.editing.render import render_file
            with SessionLocal() as db:
                film = render_file(db, job["id"])
        record("final film rendered", "PASS" if job["status"] == "succeeded" else "FAIL",
               f"{job['status']} {job.get('error') or ''} qa errors {(job.get('output') or {}).get('qa', {}).get('errors')}")
        if job["status"] == "succeeded":
            info = ffmpeg.probe(ffmpeg.discover()["ffprobe"], film) if film and film.exists() else {}
            vd = subprocess.run([ffmpeg.discover()["path"], "-hide_banner", "-i", str(film), "-af", "volumedetect", "-vn", "-f", "null", "-"],
                                capture_output=True, text=True).stderr if film else ""
            mean = next((l.split("mean_volume:")[1].strip() for l in vd.splitlines() if "mean_volume" in l), "?")
            mixdur = qa.get("duration")
            record("final audio integrity", "PASS" if film and film.exists() and mean != "?" and float(mean.split()[0]) > -45 else "FAIL",
                   f"film {film.name if film else None}, duration {info.get('duration')}, mix {mixdur}, mean volume {mean}")
            shutil.copy2(film, out / "voice_acceptance_film.mp4")
        ids = (tl_now["id"], mix3["id"])
    with TestClient(app_main.app) as c:
        a2 = c.get(f"/api/projects/{pid}/audio").json()
        t2 = c.get(f"/api/projects/{pid}/timeline").json()
        record("timeline and mix persist after restart", "PASS" if t2["latest"]["id"] == ids[0] and a2["mix"]["latest"]["id"] == ids[1]
               and a2["mix"]["latest"]["status"] == "approved" else "FAIL", f"timeline {t2['latest']['id']}, mix {a2['mix']['latest']['id']} {a2['mix']['latest']['status']}")
        from app.voice import runtime
        runtime.stop_worker()


# ====================================================================== gpu (Workstream 5)

def stage_gpu(a):
    out = Path(a.out)
    setup_env(out, a.runtime)
    from fastapi.testclient import TestClient
    import main as app_main
    from app.ai import gpu
    from app.ai.jobs import GPU_LOCK, create_text_job, run_job, serialize_job
    from app.ai.registry import get_provider
    from app.core.database import SessionLocal
    from app.models import GenerationJob
    from app.voice import runtime
    log = []

    def snap(step):
        with SessionLocal() as db:
            st = gpu.current(db)["state"]
        r = gpu.readings()
        entry = {"step": step, "owner": st, "nvidia_used_mib": nvidia_used(), "ollama_loaded": r["ollama_loaded"],
                 "comfy_online": r["comfy"].get("online"), "comfy_queue": r["comfy"].get("queue_running"),
                 "voice_worker": runtime.running(), "t": time.strftime("%H:%M:%S")}
        log.append(entry)
        print("GPU", json.dumps(entry), flush=True)
        return entry

    with TestClient(app_main.app) as c:
        bench = Path(a.bench)
        p = make_profile(c, bench, "ref_en", "GPU test voice")
        base = snap("start")
        t0 = time.time()
        g1 = generate(c, p["id"], "First voice segment before the image engine runs.", "en")
        s1 = snap("after voice 1")
        record("1 voice generation (Maya)", "PASS" if g1["status"] == "ready" else "FAIL", f"{time.time() - t0:.1f} s, {g1.get('duration_s')} s audio")
        with GPU_LOCK, SessionLocal() as db:
            gpu.release(db)
        s2 = snap("voice released")
        record("2 voice released, memory measured", "PASS" if not s2["voice_worker"] and s2["nvidia_used_mib"] is not None
               and s2["nvidia_used_mib"] < s1["nvidia_used_mib"] - 4000 else "FAIL",
               f"{s1['nvidia_used_mib']} -> {s2['nvidia_used_mib']} MiB (start {base['nvidia_used_mib']})")
        comfy = get_provider("comfyui")
        if not gpu.readings()["comfy"].get("online"):
            record("3-5 real ComfyUI image", "NOT TESTED", "ComfyUI not running")
        else:
            t0 = time.time()
            with GPU_LOCK, SessionLocal() as db:
                gpu.acquire(db, "image", required_bytes=7 * 1024**3)
                s3 = snap("image acquired")
                spec = {"prompt": "a quiet harbour at dawn, fishing boats, soft light, photographic", "negative_prompt": "text, watermark",
                        "width": 832, "height": 480, "seed": 20261209}
                try:
                    res = comfy.generate_image(spec, "juggernautXL_ragnarok.safetensors", {"steps": 20, "cfg": 4.5}, "cineforge/voice_gpu_test", timeout=900)
                    (out / "gpu_test_image.png").write_bytes(res["image"])
                    ok, detail = res["image"][:8] == b"\x89PNG\r\n\x1a\n", f"{len(res['image'])} bytes in {res['duration_ms'] / 1000:.1f} s"
                except Exception as exc:
                    ok, detail = False, repr(exc)
                s4 = snap("image generated (ComfyUI holds the model)")
                record("3-4 real ComfyUI image job (SDXL Juggernaut, 832x480, 20 steps)", "PASS" if ok else "FAIL", detail,
                       vram=[s3["nvidia_used_mib"], s4["nvidia_used_mib"]])
                gpu.release(db)
                s5 = snap("ComfyUI released (/free, measured)")
            record("5 ComfyUI released", "PASS" if s5["owner"] == "idle" and s5["nvidia_used_mib"] < s4["nvidia_used_mib"] - 3000 else "FAIL",
                   f"{s4['nvidia_used_mib']} -> {s5['nvidia_used_mib']} MiB, owner {s5['owner']}")
        t0 = time.time()
        g2 = generate(c, p["id"], "Second voice segment after the image engine released the card.", "en")
        s6 = snap("after voice 2")
        record("6-7 Maya loaded again, second segment", "PASS" if g2["status"] == "ready" and s6["owner"] == "voice" else "FAIL",
               f"{time.time() - t0:.1f} s (includes engine start), {s6['nvidia_used_mib']} MiB")
        # Ollama handover both ways
        with SessionLocal() as db:
            jid = create_text_job(db, task="diagnostic", prompt="Reply with the single word: ready.").id
        t0 = time.time()
        run_job(jid)
        with SessionLocal() as db:
            j = serialize_job(db.get(GenerationJob, jid))
        s7 = snap("Ollama text job")
        record("Ollama handover (voice -> text)", "PASS" if j["status"] == "succeeded" and s7["owner"] == "text" and not s7["voice_worker"] else "FAIL",
               f"{j['status']} in {time.time() - t0:.1f} s; loaded {s7['ollama_loaded']}")
        g3 = generate(c, p["id"], "Third segment after Ollama.", "en")
        s8 = snap("after voice 3")
        record("Ollama handover (text -> voice)", "PASS" if g3["status"] == "ready" and not s8["ollama_loaded"] and s8["owner"] == "voice" else "FAIL",
               f"ollama loaded {s8['ollama_loaded']}")
        # queue behaviour: a voice job waits while another GPU job holds the lock
        import threading
        holder = threading.Thread(target=lambda: (GPU_LOCK.acquire(), time.sleep(8), GPU_LOCK.release()))
        holder.start()
        time.sleep(0.5)
        t0 = time.time()
        g4 = generate(c, p["id"], "Queued segment.", "en")
        waited = time.time() - t0
        holder.join()
        record("queue: a voice job waits for the GPU lock", "PASS" if g4["status"] == "ready" and waited >= 7 else "FAIL", f"waited {waited:.1f} s")
        with GPU_LOCK, SessionLocal() as db:
            gpu.release(db)
        snap("end (released)")
    (out / "gpu_log.json").write_text(json.dumps(log, indent=1), encoding="utf-8")


# ====================================================================== backup (Workstream 4)

def stage_backup(a):
    out = Path(a.out)
    voice_dir = out / "VoiceData_on_other_folder"
    setup_env(out / "source", a.runtime, voice_dir)
    from fastapi.testclient import TestClient
    import main as app_main
    from app.production import service as prod
    expect = {}
    with TestClient(app_main.app) as c:
        bench = Path(a.bench)
        profs = [make_profile(c, bench, k, f"Backup test {k}") for k in ("ref_en", "ref_hi", "ref_gu")]
        g = generate(c, profs[1]["id"], "बैकअप से पहले बनाई गई पंक्ति।", "hi", "Before backup")
        proj = c.post("/api/projects", json={"title": "[VOICE ACCEPTANCE] Backup", "genre": "Other", "description": "x"}).json()
        saved = c.post(f"/api/voice/library/{g['id']}/save-to-project", json={"project_id": proj["id"]}).json()
        # what must come back
        from app.core.database import SessionLocal
        from app.models import Asset
        from app.models.voice_studio import (VoiceStudioAsset, VoiceStudioConsent, VoiceStudioRecording,
                                             VoiceStudioReference)
        from app.voice import storage
        with SessionLocal() as db:
            expect["recordings"] = {r.id: (r.original_path, r.original_sha256) for r in db.query(VoiceStudioRecording)}
            expect["references"] = {r.id: (r.path, r.sha256) for r in db.query(VoiceStudioReference)}
            expect["consents"] = sorted((c2.profile_id, c2.statement) for c2 in db.query(VoiceStudioConsent))
            expect["generated"] = {x.id: (x.final_path, sha(storage.resolve(x.final_path))) for x in db.query(VoiceStudioAsset) if x.final_path}
            pa = db.get(Asset, saved["project_asset_id"])
            expect["project_asset"] = (pa.relative_path, pa.sha256)
        expect["profiles"] = sorted(p["name"] for p in c.get("/api/voice/profiles").json())
        b = prod.create_backup("voice release acceptance")
        v = prod.verify_backup(b.name)
        record("full studio backup written and verified", "PASS" if v["ok"] else "FAIL", f"{b.name}: {v['files_checked']} files")
        from app.voice import runtime
        runtime.stop_worker()
    (out / "expect.json").write_text(json.dumps(expect, ensure_ascii=False, default=list), encoding="utf-8")
    restore = out / "restored"
    (restore / "config").mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, CINEFORGE_DATABASE_URL=f"sqlite:///{(restore / 'cineforge.db').as_posix()}",
               CINEFORGE_DATA_DIR=str(restore / "data"), CINEFORGE_BACKUP_DIR=str(restore / "backups"),
               CINEFORGE_CONFIG_DIR=str(restore / "config"), CINEFORGE_VOICE_DATA_DIR=str(restore / "VoiceData"))
    shutil.copy2(BACKEND / "config" / "ai_providers.json", restore / "config" / "ai_providers.json")
    r = subprocess.run([sys.executable, "-m", "app.tools.restore_backup", str(b), "--apply", "--port", "18999"],
                       cwd=str(BACKEND), env=env, capture_output=True, text=True)
    record("restore into an isolated environment", "PASS" if r.returncode == 0 else "FAIL", (r.stdout + r.stderr).strip()[-400:])
    if TEST_ENGINE:
        shutil.copy2(out / "source" / "config" / "voice_engines.override.json", restore / "config" / "voice_engines.override.json")
    r = subprocess.run([sys.executable, str(Path(__file__)), "restored", "--out", str(restore), "--runtime", a.runtime,
                        "--expect", str(out / "expect.json")] + (["--test-engine"] if TEST_ENGINE else []), cwd=str(BACKEND), env=env, capture_output=True, text=True)
    print(r.stdout[-4000:], r.stderr[-2000:])
    try:
        RESULTS.extend(json.loads((restore / "restored.json").read_text(encoding="utf-8"))["results"])
    except (OSError, ValueError):
        record("checks in the restored environment", "FAIL", "no result file")


def stage_restored(a):
    out = Path(a.out)
    sys.path.insert(0, str(BACKEND))
    if TEST_ENGINE:
        os.environ["CINEFORGE_VOICE_TEST_ENGINE"] = "1"
    expect = json.loads(Path(a.expect).read_text(encoding="utf-8"))
    from fastapi.testclient import TestClient
    import main as app_main
    from app.core.config import DATA_DIR
    from app.core.database import SessionLocal
    from app.models.voice_studio import VoiceStudioConsent, VoiceStudioRecording, VoiceStudioReference
    from app.voice import storage
    with TestClient(app_main.app) as c:
        names = sorted(p["name"] for p in c.get("/api/voice/profiles").json())
        record("profiles restored", "PASS" if names == expect["profiles"] else "FAIL", f"{names}")
        bad = []
        with SessionLocal() as db:
            for rid, (path, h) in expect["recordings"].items():
                r = db.get(VoiceStudioRecording, int(rid))
                if r is None or sha(storage.resolve(path)) != h or r.original_sha256 != h:
                    bad.append(f"recording {rid}")
            for rid, (path, h) in expect["references"].items():
                r = db.get(VoiceStudioReference, int(rid))
                if r is None or sha(storage.resolve(path)) != h:
                    bad.append(f"reference {rid}")
            consents = sorted((x.profile_id, x.statement) for x in db.query(VoiceStudioConsent))
        for gid, (path, h) in expect["generated"].items():
            if sha(storage.resolve(path)) != h:
                bad.append(f"generated {gid}")
        pa_path, pa_sha = expect["project_asset"]
        if sha(DATA_DIR / pa_path) != pa_sha:
            bad.append("project asset")
        record("hashes of recordings, references, generated audio, project asset", "PASS" if not bad else "FAIL",
               f"{len(expect['recordings'])} recordings, {len(expect['references'])} references, {len(expect['generated'])} generated, 1 project asset; mismatches {bad}")
        record("consent records restored", "PASS" if consents == [tuple(x) for x in expect["consents"]] else "FAIL", f"{len(consents)} records")
        record("voice data restored to the configured voice folder", "PASS" if str(storage.data_dir()).endswith("VoiceData") and
               any(storage.data_dir().rglob("*.wav")) else "FAIL", str(storage.data_dir()))
        prof = next(p for p in c.get("/api/voice/profiles").json() if p["name"].endswith("ref_gu"))
        g = generate(c, prof["id"], "પુનઃસ્થાપિત અવાજથી બનાવેલી પંક્તિ.", "gu", "After restore")
        record("restored profile usable (real generation)", "PASS" if g.get("status") == "ready" else "FAIL", f"{g.get('status')} {g.get('error', '')}")
        from app.voice import runtime
        runtime.stop_worker()
    (out / "restored.json").write_text(json.dumps({"results": RESULTS}, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["film", "gpu", "backup", "restored"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--runtime", required=True)
    ap.add_argument("--bench")
    ap.add_argument("--expect")
    ap.add_argument("--test-engine", action="store_true")
    a = ap.parse_args()
    global TEST_ENGINE
    TEST_ENGINE = a.test_engine
    t = time.time()
    try:
        {"film": stage_film, "gpu": stage_gpu, "backup": stage_backup, "restored": stage_restored}[a.stage](a)
    except Exception:
        traceback.print_exc()
        record(f"{a.stage} stage", "FAIL", traceback.format_exc()[-600:])
    if a.stage != "restored":
        Path(a.out).mkdir(parents=True, exist_ok=True)
        (Path(a.out) / f"{a.stage}.json").write_text(json.dumps({"results": RESULTS, "minutes": round((time.time() - t) / 60, 1)},
                                                                ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
