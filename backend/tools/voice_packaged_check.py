"""
Voice Studio in the PACKAGED backend (PyInstaller build in backend\\dist or an unpacked portable copy).

    python tools\\voice_packaged_check.py --exe <...\\cineforge-backend.exe> --home <empty test folder>
        --runtime <voice runtime dir> --bench <bench dir> --voice-data <relocated voice folder>

Starts the packaged service on a throw-away storage root (--home), then checks: health; Voice Studio without a
runtime (app usable, nothing offered); runtime folder configuration and model discovery; storage relocation;
profile + consent + reference + real generation through the bundled worker; stop (worker exits with the service);
restart (settings, profiles and audio persist; generation again). Writes <home>\\..\\packaged.json.
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import httpx

RESULTS = []


def record(item, status, detail=""):
    RESULTS.append({"item": item, "status": status, "detail": detail})
    print(f"[{status}] {item}: {detail}", flush=True)


def start(exe, home):
    p = subprocess.Popen([exe, "--home", str(home), "serve", "--watch-stdin"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    deadline = time.time() + 180
    while time.time() < deadline:
        line = p.stdout.readline()
        if not line:
            break
        if line.startswith("CINEFORGE_READY"):
            return p, json.loads(line[len("CINEFORGE_READY"):].strip())["url"]
        if line.startswith("CINEFORGE_"):
            break
    p.kill()
    raise RuntimeError(f"service did not start: {line!r}")


def stop(p):
    try:
        p.stdin.write("shutdown\n")
        p.stdin.flush()
        p.stdin.close()
    except OSError:
        pass
    try:
        p.wait(60)
    except subprocess.TimeoutExpired:
        p.kill()
    return p.returncode


def worker_processes():
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -like '*voice_runtime*worker.py*' } | Measure-Object | Select-Object -ExpandProperty Count"],
                         capture_output=True, text=True)
    try:
        return int(out.stdout.strip() or 0)
    except ValueError:
        return -1


def wait_gen(c, gid, timeout=900):
    t = time.time()
    while time.time() - t < timeout:
        g = c.get(f"/api/voice/generations/{gid}").json()
        if g["status"] in ("ready", "failed", "cancelled"):
            return g
        time.sleep(2)
    return g


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--home", required=True)
    ap.add_argument("--runtime", required=True)
    ap.add_argument("--bench", required=True)
    ap.add_argument("--voice-data", required=True)
    a = ap.parse_args()
    home = Path(a.home)
    home.mkdir(parents=True, exist_ok=True)
    refs = json.loads((Path(a.bench) / "references" / "references.json").read_text(encoding="utf-8"))
    p, url = start(a.exe, home)
    with httpx.Client(base_url=url, timeout=1800) as c:
        h = c.get("/api/health").json()
        record("packaged service health", "PASS" if h.get("status") == "healthy" and h.get("schema_revision") == "0014_voice_studio" else "FAIL",
               f"{h.get('status')} {h.get('schema_revision')} version {c.get('/').json().get('version')}")
        st = c.get("/api/voice/status").json()
        record("app usable without the voice runtime", "PASS" if not st["installed"] and st["runtime_dir"] is None and st["languages"] == {} else "FAIL",
               f"installed {st['installed']}, runtime_dir {st['runtime_dir']}, offered {list(st['languages'])}")
        r = c.put("/api/voice/settings", json={"data_dir": a.voice_data})
        st = c.get("/api/voice/status").json()
        record("storage relocation (voice data folder)", "PASS" if r.status_code == 200 and Path(st["data_dir"]) == Path(a.voice_data) else "FAIL",
               f"{r.status_code} -> {st['data_dir']}")
        r = c.put("/api/voice/settings", json={"runtime_dir": a.runtime})
        st = c.get("/api/voice/status").json()
        maya = next((e for e in st["engines"] if e["id"] == "maya2-native"), {})
        record("runtime folder configured; engines and models discovered", "PASS" if st["installed"] and maya.get("installed") else "FAIL",
               f"engines {[(e['id'], e['installed']) for e in st['engines']]}; maya revisions {maya.get('revisions')}; offered {list(st['languages'])}")
        pr = c.post("/api/voice/profiles", json={"name": "Packaged test", "speaker_name": "Maya built-in voice Malini", "default_language": "en"}).json()
        c.post(f"/api/voice/profiles/{pr['id']}/consents", json={"speaker_name": pr["speaker_name"], "relationship": "authorised",
               "recorded_by": "CineForge packaged check", "statement": "Licensed synthetic voice used to test the packaged build; no real person.",
               "method": "typed_attestation", "confirm": True, "scope": {"clone": True, "generate": True, "languages": ["en"], "uses": []}})
        c.post(f"/api/voice/profiles/{pr['id']}/recordings", files={"file": ("ref_en.wav", (Path(a.bench) / "references" / "ref_en.wav").read_bytes(), "audio/wav")},
               data={"language": "en", "transcript": refs["ref_en"]["text"]})
        ref = c.post(f"/api/voice/profiles/{pr['id']}/references", json={"language": "en"})
        t = time.time()
        g = c.post("/api/voice/generate", json={"profile_id": pr["id"], "text": "This sentence comes from the packaged CineForge build.", "language": "en"})
        g = wait_gen(c, g.json()["id"]) if g.status_code == 202 else {"status": g.text}
        record("real generation through the packaged backend and bundled worker", "PASS" if ref.status_code == 201 and g["status"] == "ready" else "FAIL",
               f"reference {ref.status_code}; {g['status']} {g.get('duration_s')} s audio in {time.time() - t:.0f} s; {g.get('error', '')}")
        st = c.get("/api/voice/status").json()
        record("runtime health check (engine process)", "PASS" if st["worker"].get("running") and st["worker"].get("engine") == "maya2-native" else "FAIL",
               json.dumps(st["worker"]))
        wav = Path(a.voice_data) / "GeneratedAudio" / "Standalone"
        record("generated audio stored in the relocated folder", "PASS" if any(wav.rglob("take_*.wav")) else "FAIL", str(wav))
    code = stop(p)
    time.sleep(5)
    n = worker_processes()
    record("stopping the service stops the voice engine", "PASS" if n == 0 else "FAIL", f"service exit {code}; voice worker processes left: {n}")
    p, url = start(a.exe, home)
    with httpx.Client(base_url=url, timeout=1800) as c:
        st = c.get("/api/voice/status").json()
        profs = c.get("/api/voice/profiles").json()
        lib = c.get("/api/voice/library").json()
        g = c.post("/api/voice/generate", json={"profile_id": profs[0]["id"], "text": "After a restart.", "language": "en"})
        g = wait_gen(c, g.json()["id"]) if g.status_code == 202 else {"status": g.text}
        record("restart: settings, profiles, audio persist; generation works", "PASS" if st["installed"] and len(profs) == 1 and lib and g["status"] == "ready" else "FAIL",
               f"runtime {st['runtime_dir']}, data {st['data_dir']}, {len(profs)} profile(s), {len(lib)} library item(s), {g['status']}")
        c.post("/api/voice/runtime/stop")
    stop(p)
    (home.parent / "packaged.json").write_text(json.dumps({"results": RESULTS}, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
