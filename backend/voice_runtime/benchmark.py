"""
Voice Studio benchmark: real inference with each engine on identical references and texts.

    python benchmark.py make_refs --models <voice>\\models --out <dir>            (Maya env: builds the references)
    python benchmark.py run --engine maya2-native --models <voice>\\models --out <dir> [--device cuda|cpu]

References: the benchmark has no human recordings. It uses Maya 2 Native's own built-in synthetic voices
(Apache-2.0, published for any use) to make three reference clips (EN, HI, GU, three different voices).
Every engine is then conditioned on exactly the same three files. Limitation (recorded in the results):
identity scores for Maya may be optimistic because the references came from Maya itself.

GPU safety: the run refuses to start while Ollama has a model loaded or ComfyUI is running a job; it does not
unload anything itself (inside CineForge that is the GPU coordinator's job).
"""
import argparse
import json
import os
import platform
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def nvidia_used_mib():
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10).stdout.strip().splitlines()[0]
        used, total = (int(x) for x in out.split(","))
        return used, total
    except Exception:
        return None, None


def gpu_guard():
    problems = []
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/ps", timeout=3) as r:
            loaded = [m.get("name") for m in json.load(r).get("models", [])]
        if loaded:
            problems.append(f"Ollama has models loaded: {loaded}")
    except Exception:
        pass
    try:
        with urllib.request.urlopen("http://127.0.0.1:8188/queue", timeout=3) as r:
            q = json.load(r)
        if q.get("queue_running"):
            problems.append("ComfyUI is running a job")
    except Exception:
        pass
    used, total = nvidia_used_mib()
    if used is not None and total - used < 9000:
        problems.append(f"only {total - used} MiB GPU memory free (another program holds {used} MiB)")
    return problems


def load_texts():
    return json.loads((HERE / "bench_texts.json").read_text(encoding="utf-8"))


def make_refs(a):
    from engines.base import manifest_path, write_wav
    os.environ["MAYA3_MIMI_DIR"] = str(manifest_path(Path(a.models), "kyutai/mimi"))
    os.environ["MAYA3_ECAPA_DIR"] = str(manifest_path(Path(a.models), "speechbrain/spkrec-ecapa-voxceleb"))
    rel = manifest_path(Path(a.models), "maya-research/maya2-native")
    vj = json.loads((rel / "voices" / "voices.json").read_text(encoding="utf-8"))
    print("voices.json:", json.dumps(vj, ensure_ascii=False)[:3000])
    entries = vj if isinstance(vj, list) else vj.get("voices", vj)
    if isinstance(entries, dict):
        entries = [dict(v, id=k) if isinstance(v, dict) else {"id": k} for k, v in entries.items()]

    def langs_of(e):
        for k in ("languages", "langs", "train_langs", "training_languages", "lang"):
            if k in e:
                v = e[k]
                return v if isinstance(v, list) else [v]
        return []

    def vid(e):
        return e.get("id") or e.get("name") or e.get("voice")

    chosen = {}
    for ref, lang in (("ref_gu", "gu"), ("ref_hi", "hi"), ("ref_en", "en")):
        pool = [e for e in entries if lang in langs_of(e) and vid(e) not in chosen.values()]
        pool = pool or [e for e in entries if vid(e) not in chosen.values()]
        chosen[ref] = vid(pool[0])
    from maya3 import Maya3TTS
    tts = Maya3TTS.from_pretrained(str(rel), max_seats=1)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    texts = load_texts()["references"]
    meta = {}
    for ref, voice in chosen.items():
        t = texts[ref]
        wav = tts.generate(t["text"], lang=t["lang"], voice=voice, normalize=True, seed=7)
        sec = write_wav(str(out / f"{ref}.wav"), wav, 24000)
        meta[ref] = {"voice": voice, "lang": t["lang"], "text": t["text"], "seconds": round(sec, 2),
                     "source": "Maya 2 Native built-in synthetic voice (Apache-2.0)"}
        print(ref, meta[ref], flush=True)
    tts.close()
    (out / "references.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


def run(a):
    import torch
    from engines import make
    problems = gpu_guard() if a.device == "cuda" else []
    if problems:
        print("REFUSED: " + "; ".join(problems))
        return 2
    texts = load_texts()
    refs_dir = Path(a.refs)
    refs = json.loads((refs_dir / "references.json").read_text(encoding="utf-8"))
    out = Path(a.out) / (f"{a.engine}_{a.device}" + (f"_{a.tag}" if a.tag else ""))
    out.mkdir(parents=True, exist_ok=True)
    res = {"engine": a.engine, "device": a.device, "host": platform.node(), "python": sys.version.split()[0],
           "torch": torch.__version__, "cuda": torch.version.cuda, "started": time.strftime("%Y-%m-%dT%H:%M:%S"),
           "nvidia_before_mib": nvidia_used_mib()[0], "items": [], "errors": []}
    eng = make(a.engine, Path(a.models), a.device)
    cuda = a.device == "cuda" and torch.cuda.is_available()
    if cuda:
        torch.cuda.reset_peak_memory_stats()
    t0, c0 = time.perf_counter(), time.process_time()
    try:
        eng.load()
    except Exception as exc:
        res["errors"].append({"stage": "load", "error": f"{type(exc).__name__}: {exc}"})
        (out / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        print("LOAD FAILED:", exc)
        return 1
    res["load_s"] = round(time.perf_counter() - t0, 2)
    print(f"loaded in {res['load_s']} s", flush=True)
    res["nvidia_after_load_mib"] = nvidia_used_mib()[0]
    if cuda:
        res["vram_after_load_reserved_mib"] = round(torch.cuda.memory_reserved() / 2**20)
    ref_ids = list(refs) if a.device == "cuda" else ["ref_en"]
    if a.refs_only:
        ref_ids = [r for r in ref_ids if r in a.refs_only.split(",")]
    for r in ref_ids:
        try:
            info = eng.prepare_reference(r, str(refs_dir / f"{r}.wav"), refs[r]["text"], refs[r]["lang"])
            res.setdefault("prepare", {})[r] = info
        except Exception as exc:
            res["errors"].append({"stage": f"prepare {r}", "error": f"{type(exc).__name__}: {exc}"})
    tests = texts["tests"] if a.device == "cuda" else {"en_short": texts["tests"]["en_short"]}
    if a.tests_only:
        tests = {k: v for k, v in tests.items() if k in a.tests_only.split(",")}
    plan = []
    for r in ref_ids:
        for tid, t in tests.items():
            for seed in (texts["repeats"].get(tid, [1]) if refs[r]["lang"] == t["lang"] else [1]):
                plan.append((r, tid, t, seed))
    for r, tid, t, seed in plan:
        name = f"{r}__{tid}__s{seed}"
        if cuda:
            torch.cuda.reset_peak_memory_stats()
        c1 = time.process_time()
        try:
            info = eng.generate_speech(t["text"], t["lang"], r, {"seed": seed}, str(out / f"{name}.wav"))
            item = {"name": name, "ref": r, "test": tid, "seed": seed, "lang": t["lang"], "chars": len(t["text"]), **info,
                    "rtf": round(info["wall_s"] / info["seconds"], 3) if info["seconds"] else None,
                    "cpu_s": round(time.process_time() - c1, 2)}
            if cuda:
                item["peak_vram_reserved_mib"] = round(torch.cuda.max_memory_reserved() / 2**20)
            res["items"].append(item)
            print(json.dumps(item, ensure_ascii=False), flush=True)
        except Exception as exc:
            res["errors"].append({"stage": name, "error": f"{type(exc).__name__}: {exc}"})
            print("ERROR", name, exc, flush=True)
        (out / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    res["nvidia_peak_note"] = "nvidia_after_load_mib includes every process on the card"
    t2 = time.perf_counter()
    eng.unload()
    res["unload_s"] = round(time.perf_counter() - t2, 2)
    time.sleep(2)
    res["nvidia_after_unload_mib"] = nvidia_used_mib()[0]
    if cuda:
        res["vram_after_unload_reserved_mib"] = round(torch.cuda.memory_reserved() / 2**20)
    res["process_cpu_s"] = round(time.process_time() - c0, 1)
    res["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    (out / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print("done", out)
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["make_refs", "run"])
    ap.add_argument("--engine", default="maya2-native")
    ap.add_argument("--models", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--refs")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--refs-only", default="")
    ap.add_argument("--tests-only", default="")
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    if a.mode == "make_refs":
        make_refs(a)
        return 0
    a.refs = a.refs or str(Path(a.out) / "references")
    return run(a)


if __name__ == "__main__":
    sys.exit(main())
