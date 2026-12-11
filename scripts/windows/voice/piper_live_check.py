"""Live Piper check on this Windows PC (real downloads, real runtime, real speech). Uses its own folder
(backend/data/test_output/piper_live), never the studio's data root. Writes piper_live_report.json there."""
import json, shutil, subprocess, sys, time, urllib.request
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[3] / "backend"
sys.path.insert(0, str(BACKEND))
OUT = BACKEND / "data" / "test_output" / "piper_live"
OUT.mkdir(parents=True, exist_ok=True)

from app.voice import piper  # noqa: E402

piper.root = lambda: OUT / "piper"
report = {"started": time.strftime("%Y-%m-%dT%H:%M:%S"), "root": str(OUT / "piper")}


def gpu_procs():
    try:
        r = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader"],
                           capture_output=True, text=True, timeout=20)
        return r.stdout.strip()
    except Exception as exc:
        return f"n/a ({exc})"


def step(name, fn):
    t0 = time.monotonic()
    try:
        res = fn()
        report[name] = {"ok": True, "s": round(time.monotonic() - t0, 2), "result": res}
    except piper.PiperError as exc:
        report[name] = {"ok": False, "s": round(time.monotonic() - t0, 2), "error": exc.message, "code": exc.code}
    except Exception as exc:
        report[name] = {"ok": False, "s": round(time.monotonic() - t0, 2), "error": f"{type(exc).__name__}: {exc}"}
    print(name, json.dumps(report[name])[:600], flush=True)
    json.dump(report, open(OUT / "piper_live_report.json", "w"), indent=1)
    return report[name]


step("catalogue", lambda: piper.refresh_catalogue())
cat = piper.catalogue()
report["catalogue_languages"] = len(cat["languages"])
wanted = [k for k in ("en_GB-alba-medium", "hi_IN-pratham-medium", "en_US-ryan-medium", "hi_IN-priyamvada-medium")
          if any(v["key"] == k for v in cat["voices"])][:3]
report["chosen"] = wanted
if not piper.python_exe().exists():
    step("runtime_install", lambda: piper.install_runtime())
step("runtime_status", lambda: piper.runtime_status())
step("runtime_validate", lambda: piper.validate_runtime())
for k in wanted:
    if not (piper.voices_dir() / k).exists():
        step(f"install_{k}", lambda k=k: {x: piper.install_voice(k).get(x) for x in
                                         ("state", "sample_rate", "speakers", "licence", "validation", "size_bytes")})
    else:
        def reval(k=k):
            v = piper.voice(k)
            card = (piper.voices_dir() / k / "MODEL_CARD").read_text(encoding="utf-8", errors="replace")
            v["licence"] = piper.classify_licence(card)
            piper._write_meta(k, v)
            return {x: piper.validate_voice(k).get(x) for x in ("state", "licence", "validation", "size_bytes")}
        step(f"validate_{k}", reval)
TEXT = {"en": ("CineForge turns a brief into a finished film. Every image, clip and take is reviewed by a person. "
               "Piper reads this narration on the processor, without the graphics card, and without the internet."),
        "hi": "सिनेफोर्ज एक छोटी कहानी को पूरी फ़िल्म में बदलता है। हर दृश्य को एक व्यक्ति देखता और स्वीकार करता है।"}
report["gpu_before"] = gpu_procs()
for k in wanted:
    lang = "hi" if k.startswith("hi") else "en"
    for i in range(3):
        step(f"synth_{k}_{i}", lambda k=k, lang=lang: piper.test_voice(k, TEXT[lang], {"speed": 1.0}))
report["gpu_during_after"] = gpu_procs()


def offline():
    def blocked(*a, **kw):
        raise OSError("network blocked for this check")
    real = urllib.request.urlopen
    urllib.request.urlopen = blocked
    try:
        return piper.test_voice(wanted[0], TEXT["en"], {"speed": 1.1})
    finally:
        urllib.request.urlopen = real


if wanted:
    step("offline_synthesis", offline)
    # corrupt-model check on a copy (the installed voice is left intact)
    src = piper.voices_dir() / wanted[0]
    bad = piper.voices_dir() / (wanted[0] + "-corrupt-copy")
    if bad.exists():
        shutil.rmtree(bad)
    shutil.copytree(src, bad)
    meta = json.loads((bad / "voice.json").read_text(encoding="utf-8"))
    meta["key"] = bad.name
    (bad / "voice.json").write_text(json.dumps(meta), encoding="utf-8")
    with open(bad / meta["model_file"], "r+b") as f:
        f.seek(5000)
        f.write(b"\0" * 4096)
    step("corrupt_model_validate", lambda: piper.validate_voice(bad.name)["state"])
    step("corrupt_model_remove", lambda: piper.remove_voice(bad.name))
report["status"] = piper.status()["runtime"]
report["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
json.dump(report, open(OUT / "piper_live_report.json", "w"), indent=1)
print("DONE")
