"""
Voice Studio Windows acceptance run (real inference, real GPU coordinator, real Ollama). Not a unit test.

    conda run -n cineforge python tools\\voice_acceptance.py --runtime <voice runtime dir> --bench <bench dir> --out <dir>

Uses a SEPARATE database and data folder under --out (the studio's real projects are never touched), the
installed voice runtime, and the benchmark's reference clips. Those clips are Maya 2 Native's built-in SYNTHETIC
voices (Apache-2.0); no person's voice is cloned here. The owner's own voice is tested by the owner (USER_GUIDE).

Writes <out>/acceptance.json and a listening pack (<out>/listening/*.wav + index.md) for human review.
"""
import argparse
import json
import os
import shutil
import socket
import sys
import time
import traceback
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
RESULTS: list[dict] = []
BLOCKED: list[str] = []


def record(item: str, status: str, detail: str = "", **data):
    RESULTS.append({"item": item, "status": status, "detail": detail, **data})
    print(f"[{status}] {item}: {detail}", flush=True)


def guard_network():
    """Refuse (and record) any non-loopback connection from this process: proves the run is offline."""
    real = socket.create_connection
    real_connect = socket.socket.connect

    def allowed(host) -> bool:
        return str(host) in ("127.0.0.1", "localhost", "::1")

    def create_connection(address, *a, **kw):
        if not allowed(address[0]):
            BLOCKED.append(str(address[0]))
            raise OSError(f"network blocked by acceptance run: {address[0]}")
        return real(address, *a, **kw)

    def connect(self, address):
        if isinstance(address, tuple) and not allowed(address[0]):
            BLOCKED.append(str(address[0]))
            raise OSError(f"network blocked by acceptance run: {address[0]}")
        return real_connect(self, address)

    socket.create_connection = create_connection
    socket.socket.connect = connect


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runtime", required=True)
    ap.add_argument("--bench", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--skip-ollama", action="store_true")
    ap.add_argument("--exports", help="a folder outside the CineForge folder, as a user would choose")
    a = ap.parse_args()
    out = Path(a.out).resolve()
    if out.exists():
        shutil.rmtree(out)
    (out / "config").mkdir(parents=True)
    shutil.copy2(BACKEND / "config" / "ai_providers.json", out / "config" / "ai_providers.json")
    for src in ("render.json", "audio.json"):
        user = BACKEND / "config" / src
        if user.exists():
            shutil.copy2(user, out / "config" / src)
    os.environ.update({"CINEFORGE_DATABASE_URL": f"sqlite:///{(out / 'acceptance.db').as_posix()}",
                       "CINEFORGE_DATA_DIR": str(out / "data"), "CINEFORGE_BACKUP_DIR": str(out / "backups"),
                       "CINEFORGE_CONFIG_DIR": str(out / "config"), "CINEFORGE_VOICE_RUNTIME_DIR": a.runtime,
                       "HF_HUB_OFFLINE": "1"})
    guard_network()
    sys.path.insert(0, str(BACKEND))
    from fastapi.testclient import TestClient
    import main as app_main
    from app.ai import gpu
    from app.core.database import SessionLocal

    bench = Path(a.bench)
    refs = json.loads((bench / "references" / "references.json").read_text(encoding="utf-8"))
    listening = out / "listening"
    listening.mkdir()
    exports = Path(a.exports) if a.exports else out / "exports"
    exports.mkdir(parents=True, exist_ok=True)
    index = ["# Voice Studio acceptance - listening pack", "",
             "Reference voices: Maya 2 Native built-in synthetic voices (Apache-2.0). Listen for: right language, "
             "every word spoken, same voice as the reference, no cut-offs, natural pauses.", ""]
    t_start = time.time()

    with TestClient(app_main.app) as c:
        st = c.get("/api/voice/status").json()
        record("runtime installed", "PASS" if st["installed"] else "FAIL",
               ", ".join(f"{e['id']}={'ok' if e['installed'] else 'missing'}" for e in st["engines"]))
        offered = st["languages"]
        record("languages offered", "INFO", ", ".join(f"{k}:{v['status']}" for k, v in offered.items()))

        # ---- profiles (3 authorised synthetic voices + 1 without consent)
        made = {}
        for key, lang in (("ref_en", "en"), ("ref_hi", "hi"), ("ref_gu", "gu")):
            r = refs[key]
            p = c.post("/api/voice/profiles", json={"name": f"Validation {lang.upper()} ({r['voice']})",
                                                     "speaker_name": f"Maya built-in voice {r['voice']}",
                                                     "description": r["source"], "default_language": lang}).json()
            made[lang] = p
        nocon = c.post("/api/voice/profiles", json={"name": "No consent", "speaker_name": "Unknown person",
                                                    "default_language": "en"}).json()
        record("at least 3 profiles", "PASS" if len(made) == 3 else "FAIL", f"{len(made) + 1} created")

        wav = (bench / "references" / "ref_en.wav").read_bytes()
        up = c.post(f"/api/voice/profiles/{nocon['id']}/recordings", files={"file": ("x.wav", wav, "audio/wav")},
                    data={"language": "en", "transcript": refs["ref_en"]["text"]})
        blocked_ref = c.post(f"/api/voice/profiles/{nocon['id']}/references", json={"language": "en"}).status_code
        blocked_gen = c.post("/api/voice/generate", json={"profile_id": nocon["id"], "text": "Hello.", "language": "en"}).status_code
        record("consent blocks unauthorised cloning", "PASS" if up.status_code == 201 and blocked_ref == 403 and blocked_gen == 403 else "FAIL",
               f"upload {up.status_code}, prepare {blocked_ref}, generate {blocked_gen}")

        for lang, p in made.items():
            key = f"ref_{lang}"
            stmt = (f"Licensed synthetic voice '{refs[key]['voice']}' from Maya 2 Native (Apache-2.0), used to validate "
                    f"CineForge Voice Studio. No real person's voice is involved.")
            cr = c.post(f"/api/voice/profiles/{p['id']}/consents", json={
                "speaker_name": p["speaker_name"], "relationship": "authorised", "recorded_by": "CineForge validation run",
                "statement": stmt, "method": "typed_attestation", "confirm": True,
                "scope": {"clone": True, "generate": True, "languages": ["en", "hi", "gu"], "uses": ["internal_training"]}})
            rec = c.post(f"/api/voice/profiles/{p['id']}/recordings",
                         files={"file": (f"{key}.wav", (bench / "references" / f"{key}.wav").read_bytes(), "audio/wav")},
                         data={"language": lang, "transcript": refs[key]["text"]}).json()
            ref = c.post(f"/api/voice/profiles/{p['id']}/references", json={"language": lang})
            record(f"quick clone {lang}", "PASS" if cr.status_code == 201 and ref.status_code == 201 else "FAIL",
                   f"consent {cr.status_code}, recording {rec.get('status')} {rec.get('checks', {}).get('reasons')}, reference {ref.status_code}")

        # ---- generation EN / HI / GU, long script, code-switching
        texts = json.loads((BACKEND / "voice_runtime" / "bench_texts.json").read_text(encoding="utf-8"))["tests"]
        jobs = [("en", "en", "en_short"), ("hi", "hi", "hi_short"), ("gu", "gu", "gu_short"), ("hi", "hi", "en_hi_mix"),
                ("gu", "gu", "en_gu_mix"), ("en", "hi", "hi_short"), ("hi", "gu", "gu_short")]
        gens = {}
        for prof_lang, lang, tid in jobs:
            if lang not in offered:
                record(f"generate {tid} with {prof_lang} voice", "NOT TESTED", f"{lang} not offered (not validated)")
                continue
            t0 = time.time()
            r = c.post("/api/voice/generate", json={"profile_id": made[prof_lang]["id"], "text": texts[tid]["text"],
                                                    "language": lang, "title": f"{tid} ({prof_lang} voice)"})
            g = c.get(f"/api/voice/generations/{r.json()['id']}").json() if r.status_code == 202 else r.json()
            ok = r.status_code == 202 and g.get("status") == "ready"
            gens[(prof_lang, tid)] = g
            record(f"generate {tid} with {prof_lang} voice", "PASS" if ok else "FAIL",
                   f"{g.get('status')} {g.get('duration_s')} s in {time.time() - t0:.1f} s; flags {g.get('checks', {}).get('flags')}; {g.get('error', '')}",
                   cross_language=g.get("settings", {}).get("cross_language_reference"))
            if ok:
                name = f"{len(index):02d}_{tid}_{prof_lang}voice.wav"
                shutil.copy2(Path(os.environ["CINEFORGE_DATA_DIR"]) / "voice_studio" / g["segments"][0]["takes"][0]["file"].rsplit("/", 1)[0] / f"take_{g['checks']['take']:02d}.wav", listening / name)
                index.append(f"- `{name}` — {g['language_name']}, voice {made[prof_lang]['name']}" +
                             (" (cross-language reference)" if g["settings"].get("cross_language_reference") else "") +
                             f": {texts[tid]['text']}")

        long_text = "\n\n".join([texts["en_long"]["text"]] * 3)
        r = c.post("/api/voice/generate", json={"profile_id": made["en"]["id"], "text": long_text, "language": "en",
                                                "title": "Long script (3 paragraphs)"})
        g = c.get(f"/api/voice/generations/{r.json()['id']}").json() if r.status_code == 202 else {"error": r.text}
        segs = g.get("segments", []) if g.get("status") == "ready" else []
        order_ok = [s["i"] for s in segs] == list(range(len(segs))) and all(
            segs[i]["offset_s"] < segs[i + 1]["offset_s"] for i in range(len(segs) - 1)) if segs else False
        covered = " ".join(s["text"] for s in segs).replace(" ", "") == long_text.replace("\n", "").replace(" ", "")
        record("long script intact", "PASS" if g.get("status") == "ready" and order_ok and covered else "FAIL",
               f"{len(segs)} segments, {g.get('duration_s')} s, order {order_ok}, text fully covered {covered}, flags {g.get('checks', {}).get('flags')}")
        if g.get("status") == "ready":
            shutil.copy2(Path(os.environ["CINEFORGE_DATA_DIR"]) / "voice_studio" / g["segments"][0]["takes"][0]["file"].rsplit("/", 1)[0] / f"take_{g['checks']['take']:02d}.wav", listening / "90_long_script_en.wav")
            index.append("- `90_long_script_en.wav` — long English script, 3 paragraphs, stitched from segments")
            rg = c.post(f"/api/voice/generations/{g['id']}/segments/2/regenerate", json={"text": "This sentence was regenerated on its own."})
            g2 = c.get(f"/api/voice/generations/{g['id']}").json()
            record("segment regeneration", "PASS" if g2["status"] == "ready" and len(g2["segments"][2]["takes"]) == 2
                   and all(len(s["takes"]) == 1 for k, s in enumerate(g2["segments"]) if k != 2) else "FAIL",
                   f"take {g2['checks'].get('take')}, segment 3 takes {len(g2['segments'][2]['takes'])}")
            fmt_ok = []
            for fmt in ("wav", "mp3"):
                e = c.post(f"/api/voice/library/{g['id']}/export", json={"folder": str(exports), "format": fmt})
                fmt_ok.append(e.status_code == 200 and Path(e.json()["path"]).exists())
            record("WAV/MP3 export to a chosen folder", "PASS" if all(fmt_ok) else "FAIL", str(exports))

        # ---- GPU coordinator: voice <-> Ollama handover (measured)
        with SessionLocal() as db:
            state = gpu.current(db)["state"]
        record("GPU coordinator owner after voice generation", "PASS" if state == "voice" else "FAIL", state)
        if not a.skip_ollama:
            from app.ai.jobs import create_text_job, run_job, serialize_job
            with SessionLocal() as db:
                job = create_text_job(db, task="diagnostic", prompt="Reply with the single word: ready.")
                jid = job.id
            t0 = time.time()
            run_job(jid)
            with SessionLocal() as db:
                from app.models import GenerationJob
                j = serialize_job(db.get(GenerationJob, jid))
                state = gpu.current(db)["state"]
            from app.voice import runtime
            record("handover voice -> Ollama", "PASS" if j["status"] == "succeeded" and state == "text" and not runtime.running() else "FAIL",
                   f"text job {j['status']} in {time.time() - t0:.1f} s, owner {state}, voice worker running {runtime.running()}")
            t0 = time.time()
            r = c.post("/api/voice/generate", json={"profile_id": made["en"]["id"], "text": "Back to the voice engine.", "language": "en"})
            g = c.get(f"/api/voice/generations/{r.json()['id']}").json() if r.status_code == 202 else {"status": r.text}
            with SessionLocal() as db:
                ev = gpu.current(db)
            record("handover Ollama -> voice", "PASS" if g["status"] == "ready" and ev["state"] == "voice" and not ev["evidence"].get("ollama_loaded") else "FAIL",
                   f"{g['status']} in {time.time() - t0:.1f} s, owner {ev['state']}, ollama loaded {ev['evidence'].get('ollama_loaded')}")
        comfy = gpu.readings()["comfy"].get("online")
        if comfy:
            with SessionLocal() as db:
                gpu.acquire(db, "image", required_bytes=1)
                s1 = gpu.current(db)["state"]
                gpu.acquire(db, "voice")
                s2 = gpu.current(db)["state"]
            record("handover voice <-> ComfyUI", "PASS" if s1 == "image" and s2 == "voice" else "FAIL", f"{s1} -> {s2}")
        else:
            record("handover voice <-> ComfyUI", "NOT TESTED", "ComfyUI was not running")

        # ---- CPU mode
        r = c.post("/api/voice/generate", json={"profile_id": made["en"]["id"], "text": "CPU test.", "language": "en", "device": "cpu"})
        record("CPU mode refused for a GPU-only engine", "PASS" if r.status_code == 422 else "FAIL", f"{r.status_code} {r.json().get('detail')}")

        # ---- projects of all 8 workflows: generated audio becomes a project asset
        wf = [w["id"] for w in c.get("/api/workflows").json()]
        lib = c.get("/api/voice/library?language=en&sort=oldest").json()
        source = next((x for x in lib if x["status"] == "ready"), None)
        if source is None:
            record("generated audio in all 8 workflows' projects", "NOT TESTED", "no generated audio")
            wf = []
        ok = []
        for w in wf:
            p = c.post("/api/projects", json={"title": f"Voice acceptance {w}", "genre": "Other", "description": "Voice Studio acceptance",
                                              "workflow_id": w}).json()
            s = c.post(f"/api/voice/library/{source['id']}/save-to-project", json={"project_id": p["id"]})
            audio = c.get(f"/api/projects/{p['id']}/audio")
            found = s.status_code == 201 and (audio.status_code != 200 or any(
                x["id"] == s.json()["project_asset_id"] for x in audio.json().get("imported", [])))
            ok.append((w, found))
        if wf:
          record("generated audio in all 8 workflows' projects", "PASS" if len(ok) == 8 and all(f for _, f in ok) else "FAIL",
               ", ".join(f"{w}:{'ok' if f else 'missing'}" for w, f in ok))

        # project speaker -> studio voice (Audio Studio speech engine), real inference
        from app.ai.registry import get_provider
        prov = get_provider("voice_studio")
        voices = prov.voices()
        tmp = out / "speaker_line.wav"
        try:
            info = prov.synthesize("The narrator reads this line in the authorised voice.", str(made["en"]["id"]), {}, tmp)
            record("project speaker mapped to a studio voice (speech engine)", "PASS" if tmp.exists() and tmp.stat().st_size > 1000 else "FAIL",
                   f"{len(voices)} voices offered; {info}")
        except Exception as exc:
            record("project speaker mapped to a studio voice (speech engine)", "FAIL", repr(exc))

        # ---- backup
        b = c.post("/api/system/backups", json={"note": "voice acceptance"})
        listed = c.get("/api/system/backups").json()
        name = listed[0]["name"] if listed else None
        v = c.post(f"/api/system/backups/{name}/verify").json() if name else {}
        import zipfile
        from app.production.service import STUDIO_BACKUPS
        with zipfile.ZipFile(STUDIO_BACKUPS / name) as z:
            voice_files = [n for n in z.namelist() if "/voice_studio/Profiles/" in n or n.startswith("voice_data/")]
        record("backup includes voice data", "PASS" if v.get("ok") and voice_files else "FAIL",
               f"{b.status_code} {name}: {v.get('files_checked')} files verified, {len(voice_files)} voice files")

    # ---- restart: a new app lifespan over the same data
    with TestClient(app_main.app) as c:
        n = len(c.get("/api/voice/profiles").json())
        lib = c.get("/api/voice/library").json()
        record("restart keeps profiles and audio", "PASS" if n == 4 and lib else "FAIL", f"{n} profiles, {len(lib)} library items")
        from app.voice import runtime
        runtime.stop_worker()

    record("offline (no non-local connection from the backend process)", "PASS" if not BLOCKED else "FAIL",
           f"blocked attempts: {sorted(set(BLOCKED))}")
    (listening / "index.md").write_text("\n".join(index) + "\n", encoding="utf-8")
    (out / "acceptance.json").write_text(json.dumps({"results": RESULTS, "minutes": round((time.time() - t_start) / 60, 1)},
                                                    ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("written", out / "acceptance.json")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        sys.exit(1)
