"""
CineForge AI Studio - post-installation acceptance of the INSTALLED program on an isolated storage root.

    python tools\\v1_installed_check.py --exe "%LOCALAPPDATA%\\CineForge AI Studio\\backend\\cineforge-backend.exe"
        --home <empty test root> --runtime <voice runtime dir> --refs <dir with references.json> --out <evidence dir>

The installed service is started with --home on a throw-away root, so the real installation's storage stays empty.
Checks: version/health, empty libraries on a fresh database, the eight workflows (a project in each), Voice Studio
(empty library, consent enforcement, quick clone EN/HI/GU, generation EN/HI/GU with the measured status, WAV and MP3
export, Audio Library, trainer scripts, save to a project), restart persistence, studio backup + verification, restore
into a second isolated root with hash checks and a usable restored profile. Writes <out>\\installed_check.json.
Synthetic references only (Maya built-in voices); no real person's voice.
"""
import argparse
import hashlib
import json
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import httpx

RESULTS = []
EXPECTED_VERSION = (Path(__file__).resolve().parents[2] / "VERSION").read_text(encoding="utf-8").strip()


def record(item, status, detail=""):
    RESULTS.append({"item": item, "status": status, "detail": detail})
    print(f"[{status}] {item}: {detail}", flush=True)


def ok(cond):
    return "PASS" if cond else "FAIL"


def start(exe, home):
    p = subprocess.Popen([exe, "--home", str(home), "serve", "--watch-stdin"], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    deadline = time.time() + 240
    line = ""
    while time.time() < deadline:
        line = p.stdout.readline()
        if not line:
            break
        if line.startswith("CINEFORGE_READY"):
            return p, json.loads(line[len("CINEFORGE_READY"):].strip())["url"]
        if line.startswith("CINEFORGE_FAILED"):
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
        p.wait(90)
    except subprocess.TimeoutExpired:
        p.kill()
    return p.returncode


def wait_gen(c, gid, timeout=900):
    t, g = time.time(), {}
    while time.time() - t < timeout:
        g = c.get(f"/api/voice/generations/{gid}").json()
        if g["status"] in ("ready", "failed", "cancelled"):
            return g
        time.sleep(2)
    return g


def generate(c, pid, text, lang):
    r = c.post("/api/voice/generate", json={"profile_id": pid, "text": text, "language": lang})
    if r.status_code != 202:
        return {"status": f"HTTP {r.status_code}: {r.text[:200]}"}, 0.0
    t = time.time()
    g = wait_gen(c, r.json()["id"])
    return g, time.time() - t


TEXTS = {"en": "Welcome to CineForge. This sentence was spoken by the installed application.",
         "hi": "सिनेफोर्ज में आपका स्वागत है। यह वाक्य स्थापित एप्लिकेशन ने बोला है।",
         "gu": "સિનેફોર્જમાં આપનું સ્વાગત છે. આ વાક્ય સ્થાપિત એપ્લિકેશન દ્વારા બોલાયું છે."}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", required=True)
    ap.add_argument("--home", required=True)
    ap.add_argument("--runtime", required=True)
    ap.add_argument("--refs", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    home, out = Path(a.home), Path(a.out)
    home.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    exports = out / "exports"
    exports.mkdir(exist_ok=True)
    refs = json.loads((Path(a.refs) / "references.json").read_text(encoding="utf-8"))
    state = {}

    p, url = start(a.exe, home)
    with httpx.Client(base_url=url, timeout=1800) as c:
        root = c.get("/").json()
        h = c.get("/api/health").json()
        record("installed service: version and health", ok(root.get("version") == EXPECTED_VERSION and h.get("version") == EXPECTED_VERSION
                                                            and h.get("status") == "healthy" and h.get("schema_revision") == "0014_voice_studio"),
               f"version {root.get('version')}, {h.get('status')}, schema {h.get('schema_revision')}, workflows {h.get('workflows')}")
        empty = {"projects": len(c.get("/api/projects").json()), "voice_profiles": len(c.get("/api/voice/profiles").json()),
                 "audio_library": len(c.get("/api/voice/library").json()), "assets": c.get("/api/assets").json()["total"]}
        record("fresh database initialises with empty libraries", ok(not any(empty.values())), json.dumps(empty))
        paths = c.get("/api/system/paths").json()
        record("storage root of the isolated test", ok(Path(paths.get("root", "")).resolve() == home.resolve()), f"{paths.get('root')}")

        wfs = c.get("/api/workflows").json()
        created = []
        for w in wfs:
            r = c.post("/api/projects", json={"title": f"[ACCEPTANCE 1.0.0] {w['name']}", "workflow_id": w["id"]})
            if r.status_code in (200, 201):
                pid = r.json()["id"]
                st = c.get(f"/api/projects/{pid}/stages").json()
                created.append((w["id"], pid, len(st.get("stages", st if isinstance(st, list) else []))))
        record("eight workflows available; a new project created in each", ok(len(wfs) == 8 and len(created) == 8 and all(n > 0 for *_, n in created)),
               f"{len(wfs)} workflows; projects {[(w, n) for w, _, n in created]}")
        state["project_ids"] = [pid for _, pid, _ in created]

        # ---- Voice Studio
        r = c.put("/api/voice/settings", json={"runtime_dir": a.runtime})
        st = c.get("/api/voice/status").json()
        langs = {k: v["status"] for k, v in st["languages"].items()}
        record("voice runtime discovered by the installed app", ok(r.status_code == 200 and st["installed"]),
               f"engines {[(e['id'], e['installed']) for e in st['engines']]}; offered {langs}")
        record("language status: EN/HI supported, GU experimental", ok(langs.get("en") == "supported" and langs.get("hi") == "supported"
                                                                     and langs.get("gu") == "experimental"), json.dumps(langs))
        record("Guided Voice Trainer available (scripts)", ok(bool(c.get("/api/voice/trainer/scripts").json())), "")
        pr = c.post("/api/voice/profiles", json={"name": "Acceptance voice", "speaker_name": "Maya built-in voice (synthetic)",
                                                 "default_language": "en"}).json()
        pid = pr["id"]
        for lang in ("en", "hi", "gu"):
            key = f"ref_{lang}"
            r = c.post(f"/api/voice/profiles/{pid}/recordings",
                       files={"file": (f"{key}.wav", (Path(a.refs) / f"{key}.wav").read_bytes(), "audio/wav")},
                       data={"language": lang, "transcript": refs[key]["text"]})
            state.setdefault("uploads", []).append(r.status_code)
        blocked = c.post(f"/api/voice/profiles/{pid}/references", json={"language": "en"})
        gen_blocked = c.post("/api/voice/generate", json={"profile_id": pid, "text": "Not allowed.", "language": "en"})
        record("consent enforcement (no consent: reference and generation refused)",
               ok(state["uploads"] == [201, 201, 201] and blocked.status_code == 403 and gen_blocked.status_code == 403),
               f"uploads {state['uploads']}, prepare {blocked.status_code}, generate {gen_blocked.status_code}")
        cons = c.post(f"/api/voice/profiles/{pid}/consents", json={
            "speaker_name": pr["speaker_name"], "relationship": "authorised", "recorded_by": "CineForge acceptance",
            "statement": "Licensed synthetic voice used for the 1.0.0 acceptance test; no real person.",
            "method": "typed_attestation", "confirm": True,
            "scope": {"clone": True, "generate": True, "languages": ["en", "hi", "gu"], "uses": []}})
        refs_ok = [c.post(f"/api/voice/profiles/{pid}/references", json={"language": lang}).status_code for lang in ("en", "hi", "gu")]
        record("quick clone: consent recorded, references prepared EN/HI/GU", ok(cons.status_code == 201 and refs_ok == [201, 201, 201]),
               f"consent {cons.status_code}, references {refs_ok}")
        takes = {}
        for lang in ("en", "hi", "gu"):
            g, secs = generate(c, pid, TEXTS[lang], lang)
            takes[lang] = g
            record(f"{lang.upper()} generation ({langs.get(lang)})", ok(g.get("status") == "ready"),
                   f"{g.get('status')}; {g.get('duration_s')} s audio in {secs:.0f} s {g.get('error', '') or ''}")
        en = takes["en"]
        files = {}
        for fmt in ("wav", "mp3"):
            r = c.post(f"/api/voice/library/{en.get('id')}/export", json={"folder": str(exports), "format": fmt, "filename": f"accept_en_{fmt}"})
            f = next(exports.glob(f"accept_en_{fmt}*.{fmt}"), None)
            head = f.read_bytes()[:4] if f else b""
            files[fmt] = (r.status_code, f.stat().st_size if f else 0, head)
        record("WAV export", ok(files["wav"][0] == 200 and files["wav"][1] > 1000 and files["wav"][2] == b"RIFF"), f"{files['wav'][:2]}")
        record("MP3 export", ok(files["mp3"][0] == 200 and files["mp3"][1] > 1000 and (files["mp3"][2][:3] == b"ID3" or files["mp3"][2][0] == 0xFF)),
               f"{files['mp3'][:2]}")
        lib = c.get("/api/voice/library").json()
        record("Audio Library lists the generated audio", ok(len(lib) >= 3), f"{len(lib)} items")
        r = c.post(f"/api/voice/library/{en.get('id')}/save-to-project", json={"project_id": state["project_ids"][0]})
        record("studio voice saved to a project (Audio Studio asset)", ok(r.status_code == 201), f"{r.status_code}")
        state["voice_profile"] = pid
        c.post("/api/voice/runtime/stop")
    stop(p)

    # ---- restart persistence
    p, url = start(a.exe, home)
    with httpx.Client(base_url=url, timeout=1800) as c:
        n_proj = len(c.get("/api/projects").json())
        n_prof = len(c.get("/api/voice/profiles").json())
        n_lib = len(c.get("/api/voice/library").json())
        st = c.get("/api/voice/status").json()
        record("restart: projects, profile, library and voice settings persist", ok(n_proj == 8 and n_prof == 1 and n_lib >= 3 and st["installed"]),
               f"{n_proj} projects, {n_prof} profile, {n_lib} library items, runtime {st['runtime_dir']}")
        # ---- studio backup
        before = {b["name"] for b in c.get("/api/system/backups").json()}
        c.post("/api/system/backups", json={"note": "1.0.0 acceptance"})
        new, t = None, time.time()
        while time.time() - t < 600 and not new:
            time.sleep(3)
            new = next((b for b in c.get("/api/system/backups").json() if b["name"] not in before), None)
        ver = c.post(f"/api/system/backups/{new['name']}/verify").json() if new else {}
        record("fresh studio backup created and verified (SHA-256 of every file)",
               ok(bool(new) and ver.get("files_checked", 0) > 0 and not ver.get("hash_mismatches")),
               f"{new and new['name']}; {new and new.get('files')} files; verify checked {ver.get('files_checked')}, mismatches {ver.get('hash_mismatches')}")
    stop(p)

    # ---- restore into a second isolated root
    if new:
        zpath = next(home.rglob(new["name"]))
        with zipfile.ZipFile(zpath) as z:
            names = z.namelist()
        r2 = home.parent / (home.name + "_restored")
        r2.mkdir(exist_ok=True)
        res = subprocess.run([a.exe, "--home", str(r2), "restore", str(zpath), "--apply"], capture_output=True, text=True, timeout=900)
        record("restore into an isolated environment", ok(res.returncode == 0), (res.stdout + res.stderr).strip()[-300:])
        p, url = start(a.exe, r2)
        with httpx.Client(base_url=url, timeout=1800) as c:
            projs = c.get("/api/projects").json()
            profs = c.get("/api/voice/profiles").json()
            c.put("/api/voice/settings", json={"runtime_dir": a.runtime})
            g, secs = generate(c, profs[0]["id"], TEXTS["gu"], "gu") if profs else ({"status": "no profile"}, 0)
            record("restored projects and voice profile", ok(len(projs) == 8 and len(profs) == 1), f"{len(projs)} projects, {len(profs)} profiles; zip entries {len(names)}")
            record("restored voice profile usable (real generation)", ok(g.get("status") == "ready"), f"{g.get('status')} in {secs:.0f} s")
            c.post("/api/voice/runtime/stop")
        stop(p)
        # hashes: every voice file in the restored voice folder matches the source voice folder
        src_v, dst_v = home / "data" / "voice_studio", r2 / "data" / "voice_studio"
        def hashes(root):
            return {str(f.relative_to(root)): hashlib.sha256(f.read_bytes()).hexdigest() for f in root.rglob("*")
                    if f.is_file() and "Temporary" not in f.parts}
        hs, hd = hashes(src_v), hashes(dst_v)
        mism = [k for k in hs if hd.get(k) != hs[k]]
        record("file hashes after restore (voice recordings, references, generated audio)", ok(hs and not mism),
               f"{len(hs)} files compared, {len(mism)} mismatches")
    (out / "installed_check.json").write_text(json.dumps({"results": RESULTS}, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0 if all(r["status"] == "PASS" for r in RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
