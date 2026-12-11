"""
Image-generation diagnosis and calibration on the real GPU (Phase: image quality).

Phase "leak" (root cause): replays the exact CineForge ComfyUI graph of a Sunrise shot - same checkpoint, settings,
prompt and reference images, read-only from the studio's data folder - several times in a row and records, after every
image, ComfyUI's GPU memory (/system_stats), nvidia-smi, the time taken and image-integrity measurements. It compares
runs without references, with references, and after ComfyUI /free. Images and a report go to
backend/data/test_output/imagecal/<run>/. Nothing in the studio's database or assets is changed.

Also measures the existing Sunrise images (v0/v1/v2) with the same integrity metrics, as the "before" evidence.

    python -s tools/image_calibration.py leak|replay|suite  [--comfy http://127.0.0.1:8188] [--data G:/CineForgeData/data]

Phase "replay" re-runs the studio's own Sunrise requests (same seeds, settings, references) on a freshly freed
ComfyUI and compares them with the stored originals. Phase "suite" runs the calibration tests A-I (character-only,
location-only, prop-only and combined references; portrait, full body, control room, walkway, props, sunrise
establishing shot, close-up at a panel) in the three quality profiles, plus a reference-weight sweep, in an isolated
output folder - nothing in the studio's database or the Sunrise project is touched.
"""
from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

import httpx

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.ai.providers.comfyui import ComfyUIProvider  # noqa: E402

OUT_ROOT = BACKEND / "data" / "test_output" / "imagecal"


def log(msg):
    print(f"{datetime.now():%H:%M:%S} {msg}", flush=True)


# ------------------------------------------------------------------ measurements

def nvidia() -> dict:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total,utilization.gpu",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10).stdout
        used, total, util = [int(x) for x in out.strip().split(",")[:3]]
        return {"used_mib": used, "total_mib": total, "util": util}
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)[:100]}


def comfy_mem(client: httpx.Client) -> dict:
    try:
        dev = client.get("/system_stats", timeout=10).json()["devices"][0]
        mib = 1024 * 1024
        return {"vram_free_mib": dev["vram_free"] // mib, "torch_total_mib": dev["torch_vram_total"] // mib,
                "torch_free_mib": dev["torch_vram_free"] // mib}
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)[:100]}


def image_metrics(data: bytes) -> dict:
    from app.images.integrity import measure
    return measure(data)


# ------------------------------------------------------------------ generation

class Runner:
    def __init__(self, comfy: str, data_root: Path, out: Path):
        self.provider = ComfyUIProvider("comfyui", comfy, 900)
        self.client = httpx.Client(base_url=comfy, timeout=30)
        self.data_root = data_root
        self.out = out
        self.rows: list[dict] = []

    def free(self, label: str):
        self.client.post("/free", json={"unload_models": True, "free_memory": True})
        time.sleep(6)
        row = {"step": label, "event": "free", "comfy": comfy_mem(self.client), "nvidia": nvidia()}
        self.rows.append(row)
        log(f"{label}: /free -> {row['comfy']} nvidia {row['nvidia']}")

    def generate(self, label: str, spec: dict, checkpoint: str, settings: dict, with_refs: bool, seed: int):
        spec = {**spec, "seed": seed}
        refs = (spec.get("references") or []) if with_refs else []
        spec["references"] = refs
        images = [(self.data_root / r["relative_path"]).read_bytes() for r in refs]
        before = {"comfy": comfy_mem(self.client), "nvidia": nvidia()}
        started = time.perf_counter()
        error, reset = None, None
        try:
            result = self.provider.generate_image(spec, checkpoint, settings, f"cineforge_cal/{label}",
                                                  reference_images=images or None)
            data = result["image"]
            reset = result.get("cache_reset")
        except Exception as exc:  # noqa: BLE001
            error, data = f"{type(exc).__name__}: {str(exc)[:300]}", None
        seconds = round(time.perf_counter() - started, 1)
        after = {"comfy": comfy_mem(self.client), "nvidia": nvidia()}
        row = {"step": label, "event": "generate", "refs": [r["name"] + ("(face)" if r.get("adapter") == "face" else "")
                                                             for r in refs],
               "seed": seed, "seconds": seconds, "before": before, "after": after, "error": error, "cache_reset": reset}
        if data:
            path = self.out / f"{label}.png"
            path.write_bytes(data)
            row["file"] = path.name
            row["metrics"] = image_metrics(data)
        self.rows.append(row)
        log(f"{label}: {seconds}s refs={row['refs']} torch_total={after['comfy'].get('torch_total_mib')}MiB "
            f"nvidia={after['nvidia'].get('used_mib')}MiB metrics={row.get('metrics')} error={error}")
        return row


def unload_ollama():
    try:
        with httpx.Client(base_url="http://127.0.0.1:11434", timeout=20) as c:
            for m in c.get("/api/ps").json().get("models", []):
                c.post("/api/generate", json={"model": m["name"], "keep_alive": 0})
                log(f"unloaded Ollama model {m['name']}")
    except Exception as exc:  # noqa: BLE001
        log(f"Ollama not reachable ({exc}); continuing")


def existing(data_root: Path, out: Path) -> list[dict]:
    """The 'before' evidence: integrity metrics of the Sunrise images v0/v1/v2 (read-only)."""
    import sqlite3
    db = sqlite3.connect(f"file:{(data_root.parent / 'database' / 'cineforge.db').as_posix()}?mode=ro", uri=True)
    rows = []
    for shot, variant, status, rel, gen in db.execute(
            "select shot_id, variant, status, relative_path, generation from assets where kind='image' and project_id=1 "
            "and shot_id like 'P1-SB1-%' order by shot_id, variant"):
        path = data_root / rel
        if not path.exists():
            continue
        g = json.loads(gen or "{}")
        if not g.get("checkpoint"):
            continue   # video stills
        m = image_metrics(path.read_bytes())
        rows.append({"shot": shot, "variant": variant, "status": status, "duration_s": round((g.get("duration_ms") or 0) / 1000, 1), **m})
    (out / "sunrise_existing_metrics.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    log(f"measured {len(rows)} existing Sunrise images")
    return rows


def original_requests(data_root: Path) -> list[dict]:
    """Every Sunrise storyboard-image job request, in the order the studio ran them (read-only)."""
    import sqlite3
    db = sqlite3.connect(f"file:{(data_root.parent / 'database' / 'cineforge.db').as_posix()}?mode=ro", uri=True)
    rows = []
    for jid, started, status, dur, req in db.execute(
            "select id, started_at, status, duration_ms, request from generation_jobs where task='storyboard_image' "
            "and project_id=1 order by started_at"):
        q = json.loads(req)
        rows.append({"job": jid, "started": started, "status": status, "orig_seconds": round((dur or 0) / 1000, 1), **q})
    return rows


def replay(args, data_root: Path, out: Path) -> int:
    """Root-cause proof: replay the studio's own requests (same seed, settings, references) on a freshly freed
    ComfyUI. First the variants that came out distorted or as noise (v1/v2), then the original v0 sequence of
    different shots, recording GPU memory after every image to see whether it accumulates."""
    reqs = original_requests(data_root)
    late = [q for q in reqs if q["variant"] >= 1 and q["status"] == "succeeded"]
    first = [q for q in reqs if q["variant"] == 0]
    plan = late[-12:] + first
    r = Runner(args.comfy, data_root, out)
    stats = r.client.get("/system_stats").json()
    log(f"ComfyUI {stats['system'].get('comfyui_version')} pytorch {stats['system'].get('pytorch_version')}; "
        f"{len(reqs)} original requests, replaying {min(len(plan), args.limit)}")
    unload_ollama()
    r.free("start")
    for i, q in enumerate(plan[:args.limit]):
        label = f"R{i:02d}_{q['shot_id'][7:]}_v{q['variant']:02d}"
        row = r.generate(label, q["spec"], q["checkpoint"], q["settings"], True, q["spec"]["seed"])
        row.update({"shot_id": q["shot_id"], "variant": q["variant"], "orig_seconds": q["orig_seconds"],
                    "orig_status": q["status"], "orig_job": q["job"]})
        orig = data_root / "assets" / "project_1" / f"storyboard_{q['storyboard_id']}" / f"{q['shot_id']}_v{q['variant']:02d}.png"
        if orig.exists():
            row["orig_metrics"] = image_metrics(orig.read_bytes())
        (out / "report.json").write_text(json.dumps({"comfy_system": stats["system"], "rows": r.rows}, indent=1,
                                                    default=str), encoding="utf-8")
    r.free("end")
    (out / "report.json").write_text(json.dumps({"comfy_system": stats["system"], "rows": r.rows}, indent=1,
                                                default=str), encoding="utf-8")
    log(f"done: {out}")
    return 0


# ------------------------------------------------------------------ calibration suite (tests A-H, profiles)

PROFILES = {
    # name: settings overrides on top of the studio's image settings (ai_providers.json)
    "standard": {"steps": 22},
    "gpu_production": {},
    "high_quality": {"hires": {"scale": 1.5, "denoise": 0.45, "steps": 20, "method": "bislerp"}},
}

STYLE = ("cinematic film still, photorealistic, natural skin texture, detailed, sharp focus, 35mm film, "
         "dramatic but natural lighting")

SUITE = [
    # id, title, prompt, references (name -> adapter role), seed
    ("A", "Character portrait", "medium close-up portrait of a female process engineer in her thirties, short dark hair, "
     "safety glasses, calm focused expression, industrial background softly out of focus", ["Engineer"], 2101),
    ("B", "Full body", "full body shot of a female process engineer wearing a high-visibility orange safety vest over a "
     "dark work shirt, standing on an industrial walkway, hands at her sides", ["Engineer", "High-Visibility Vest"], 2102),
    ("C", "Control room", "wide shot of a refinery control room, rows of monitors and control consoles, blue screen glow, "
     "nobody in the room", ["Control Room"], 2103),
    ("D", "Walkway", "wide shot of an elevated steel grating walkway between pipe racks at a refinery, handrails, early "
     "morning light", ["Refinery Walkway", "Steel Grating"], 2104),
    ("E", "Prop", "product shot of a high-visibility orange safety vest with reflective silver stripes hanging on a hook "
     "in a refinery locker room", ["High-Visibility Vest"], 2105),
    ("F", "Character + location + prop", "medium shot of a female process engineer in a high-visibility safety vest "
     "standing at a console in a refinery control room, monitors behind her",
     ["Engineer", "High-Visibility Vest", "Control Room"], 2106),
    ("G", "Sunrise establishing", "establishing wide shot of a refinery at sunrise, distillation towers and pipe racks in "
     "silhouette against an orange sky, long shadows, light haze", ["Refinery Exterior"], 2107),
    ("H", "Close-up at a panel", "close-up of a female process engineer pressing a button on an industrial control panel, "
     "her face lit by the panel lights, shallow depth of field", ["Engineer", "Control Panel"], 2108),
    ("I", "Character + location", "medium wide shot of a female process engineer walking through a refinery control "
     "room, looking at the monitors", ["Engineer", "Control Room"], 2109),
]

# reference-weight calibration on the combined shot F (gpu_production): one change at a time
WEIGHT_SWEEP = [
    ("F-loc0.20", {"Control Room": 0.20}), ("F-loc0.50", {"Control Room": 0.50}),
    ("F-face0.70", {"Engineer": 0.70}), ("F-prop0.45", {"High-Visibility Vest": 0.45}),
]


class PeakVram:
    """Samples nvidia-smi every 0.5 s while a generation runs."""

    def __init__(self):
        import threading
        self.peak = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        while not self._stop.is_set():
            used = nvidia().get("used_mib")
            if used:
                self.peak = max(self.peak, used)
            self._stop.wait(0.5)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._thread.join(timeout=5)


def suite_references(data_root: Path) -> dict[str, dict]:
    """The Sunrise identities' frozen references, by name (read-only), with the studio's per-kind weights."""
    refs = {}
    for q in original_requests(data_root):
        for r in q["spec"].get("references") or []:
            refs[r["name"]] = r
    return refs


def suite(args, data_root: Path, out: Path) -> int:
    from app.ai.registry import get_config, resolve_task

    task, models = resolve_task("storyboard_image")
    model = models[0]
    base_settings = {**model.default_options, **task.options}
    refs_by_name = suite_references(data_root)
    r = Runner(args.comfy, data_root, out)
    stats = r.client.get("/system_stats").json()
    log(f"suite: model {model.id} ({model.model_name}); ComfyUI {stats['system'].get('comfyui_version')}; "
        f"references available: {sorted(refs_by_name)}")
    unload_ollama()
    r.free("start")
    plan = []
    wanted = set(args.only.split(",")) if args.only else None
    for test_id, title, prompt, names, seed in SUITE:
        for profile in PROFILES:
            plan.append((f"{test_id}_{profile}", test_id, title, prompt, names, seed, profile, {}))
    for label, change in WEIGHT_SWEEP:
        t = next(s for s in SUITE if s[0] == "F")
        plan.append((label, "F", t[1] + " (weight calibration)", t[2], t[3], t[4], "gpu_production", change))
    rows = []
    for label, test_id, title, prompt, names, seed, profile, change in plan:
        if wanted and test_id not in wanted and label not in wanted:
            continue
        settings = {**base_settings, **PROFILES[profile]}
        refs = []
        for n in names:
            ref = dict(refs_by_name[n])
            if n in change:
                ref["weight"] = change[n]
            refs.append(ref)
        spec = {"prompt": f"{prompt}, {STYLE}", "negative_prompt": "low quality, blurry, deformed hands, extra limbs, "
                "distorted face, text, watermark, logo, signature, jpeg artifacts, oversaturated, cartoon, illustration",
                "width": 1344, "height": 768, "seed": seed, "references": refs}
        with PeakVram() as peak:
            row = r.generate(label, spec, model.model_name, settings, True, seed)
        row.update({"test": test_id, "title": title, "profile": profile, "model": model.id,
                    "checkpoint": model.model_name, "resolution": "2016x1152" if settings.get("hires") else "1344x768",
                    "settings": {k: settings.get(k) for k in ("steps", "cfg", "sampler", "scheduler", "hires")},
                    "references_used": [{"name": x["name"], "adapter": x.get("adapter"), "weight": x["weight"]} for x in refs],
                    "weight_change": change, "peak_vram_mib": peak.peak, "prompt": spec["prompt"]})
        if row.get("file"):
            from app.images.validation import technical_check
            row["technical"] = technical_check((out / row["file"]).read_bytes())["status"]
        rows.append(row)
        log(f"   {label}: peak {peak.peak} MiB, technical {row.get('technical')}")
        (out / "report.json").write_text(json.dumps({"comfy_system": stats["system"], "device": stats["devices"][0],
                                                    "rows": r.rows}, indent=1, default=str), encoding="utf-8")
    r.free("end")
    log(f"done: {out}")
    return 0

# ------------------------------------------------------------------ multi-model (RealVisXL calibration, comparison)

RV = "RealVisXL_V5.0_fp16.safetensors"
JUG = "juggernautXL_ragnarok.safetensors"
RV_CONFIGS = [
    ("c1_2m_cfg4.5", {"steps": 30, "cfg": 4.5, "sampler": "dpmpp_2m", "scheduler": "karras"}),
    ("c2_2m_cfg6", {"steps": 30, "cfg": 6.0, "sampler": "dpmpp_2m", "scheduler": "karras"}),
    ("c3_sde_cfg5", {"steps": 30, "cfg": 5.0, "sampler": "dpmpp_sde", "scheduler": "karras"}),
    ("c4_2m50_cfg5", {"steps": 50, "cfg": 5.0, "sampler": "dpmpp_2m", "scheduler": "karras"}),
]


def _suite_spec(test_id, refs_by_name, seed=None):
    t = next(s for s in SUITE if s[0] == test_id)
    return t, {"prompt": f"{t[2]}, {STYLE}", "negative_prompt": "low quality, blurry, deformed hands, extra limbs, "
               "distorted face, text, watermark, logo, signature, jpeg artifacts, oversaturated, cartoon, illustration",
               "width": 1344, "height": 768, "seed": seed or t[4],
               "references": [dict(refs_by_name[n]) for n in t[3]]}


def _gen(r, label, spec, ckpt, settings, extra=None):
    with PeakVram() as peak:
        row = r.generate(label, spec, ckpt, settings, True, spec["seed"])
    row.update({"checkpoint": ckpt, "settings": {k: settings.get(k) for k in ("steps", "cfg", "sampler", "scheduler", "hires")},
                "peak_vram_mib": peak.peak, **(extra or {})})
    if row.get("file"):
        from app.images.validation import technical_check
        row["technical"] = technical_check((r.out / row["file"]).read_bytes())["status"]
    log(f"   {label}: {row['seconds']}s peak {peak.peak} MiB technical {row.get('technical')} reset={bool(row.get('cache_reset'))}")
    return row


def rvcal(args, data_root: Path, out: Path) -> int:
    """RealVisXL sampler/CFG calibration on three suite shots (portrait with face reference, combined, establishing)."""
    from app.ai.registry import resolve_task
    task, models_ = resolve_task("storyboard_image")
    base = {**models_[0].default_options, **task.options}
    refs = suite_references(data_root)
    r = Runner(args.comfy, data_root, out)
    stats = r.client.get("/system_stats").json()
    unload_ollama()
    r.free("start")
    for test_id in ("A", "F", "G"):
        _, spec = _suite_spec(test_id, refs)
        for label, conf in RV_CONFIGS:
            _gen(r, f"RV_{test_id}_{label}", spec, RV, {**base, **conf}, {"test": test_id, "config": label, "model": RV})
        (out / "report.json").write_text(json.dumps({"comfy_system": stats["system"], "rows": r.rows}, indent=1,
                                                    default=str), encoding="utf-8")
    r.free("end")
    log(f"done: {out}")
    return 0


def compare(args, data_root: Path, out: Path) -> int:
    """Juggernaut XL vs RealVisXL on the suite shots, then alternating models shot after shot (memory, switch cost),
    then GPU handover to Ollama and back, all through the provider used by the studio."""
    from app.ai.registry import resolve_task
    from app.images import model_registry
    task, models_ = resolve_task("storyboard_image")
    refs = suite_references(data_root)
    cfg_by = {}
    for ck in (JUG, RV):
        cfg_by[ck] = model_registry.model_settings(ck)[0]   # validated status is not required for calibration runs
    r = Runner(args.comfy, data_root, out)
    stats = r.client.get("/system_stats").json()
    log(f"compare: settings {json.dumps({k: {x: v.get(x) for x in ('steps', 'cfg', 'sampler', 'scheduler')} for k, v in cfg_by.items()})}")
    unload_ollama()
    r.free("start")
    # 1. load times: first image of each model right after a free
    for ck in (JUG, RV):
        r.free(f"before_load_{ck[:4]}")
        _, spec = _suite_spec("A", refs)
        _gen(r, f"LOAD_{ck[:4]}_A", spec, ck, cfg_by[ck], {"test": "A", "model": ck, "phase": "load"})
    # 2. same shots, both models (grouped by model = one switch)
    for ck in (JUG, RV):
        for test_id in "ABCDEFGHI":
            _, spec = _suite_spec(test_id, refs)
            _gen(r, f"CMP_{test_id}_{ck[:4]}", spec, ck, cfg_by[ck], {"test": test_id, "model": ck, "phase": "compare"})
        (out / "report.json").write_text(json.dumps({"comfy_system": stats["system"], "rows": r.rows}, indent=1,
                                                    default=str), encoding="utf-8")
    # 3. alternating models shot after shot (worst case for switching), with references
    seq = ["F", "H", "B", "I", "A", "F", "H", "B"]
    for i, test_id in enumerate(seq):
        ck = (JUG, RV)[i % 2]
        _, spec = _suite_spec(test_id, refs, seed=3000 + i)
        _gen(r, f"ALT{i}_{test_id}_{ck[:4]}", spec, ck, cfg_by[ck], {"test": test_id, "model": ck, "phase": "alternate"})
    # 4. High Quality profile with RealVisXL (refining pass)
    from app.images import profiles
    hq, _ = profiles.apply(cfg_by[RV], "high_quality")
    _, spec = _suite_spec("F", refs)
    _gen(r, "HQ_F_Real", spec, RV, hq, {"test": "F", "model": RV, "phase": "hq"})
    r.free("end_free")
    row = {"step": "after_free", "event": "free", "comfy": comfy_mem(r.client), "nvidia": nvidia()}
    r.rows.append(row)
    (out / "report.json").write_text(json.dumps({"comfy_system": stats["system"], "settings": cfg_by, "rows": r.rows},
                                                indent=1, default=str), encoding="utf-8")
    log(f"done: {out}")
    return 0


def handover(args, data_root: Path, out: Path) -> int:
    """GPU handover with the studio's coordinator: image (RealVisXL) -> Ollama -> voice engine -> image (Juggernaut)."""
    from app.ai import gpu
    from app.ai.jobs import GPU_LOCK
    from app.core.database import SessionLocal
    from app.images import model_registry
    refs = suite_references(data_root)
    r = Runner(args.comfy, data_root, out)
    events = []

    def note(label, reading=None):
        e = {"step": label, "at": datetime.now().isoformat(timespec="seconds"), "nvidia": nvidia(), "comfy": comfy_mem(r.client)}
        events.append(e)
        log(f"{label}: nvidia {e['nvidia'].get('used_mib')} MiB, comfy torch {e['comfy'].get('torch_total_mib')} MiB")

    with GPU_LOCK, SessionLocal() as db:
        t0 = time.perf_counter(); gpu.acquire(db, "image", required_bytes=7 * 1024 ** 3); note("image_owner")
        s = model_registry.model_settings(RV)[0]
        _, spec = _suite_spec("F", refs, seed=4100)
        _gen(r, "HO_1_Real", spec, RV, s, {"phase": "handover"}); note("after_realvis")
        t0 = time.perf_counter(); gpu.acquire(db, "text"); events.append({"step": "to_ollama_s", "seconds": round(time.perf_counter() - t0, 1)}); note("text_owner")
        try:
            with httpx.Client(base_url="http://127.0.0.1:11434", timeout=300) as c:
                names = [m["name"] for m in c.get("/api/tags").json().get("models", [])]
                small = sorted(names, key=lambda n: ("embed" in n, n))[0] if names else None
                if small:
                    t1 = time.perf_counter()
                    c.post("/api/generate", json={"model": small, "prompt": "Say OK.", "stream": False,
                                                  "options": {"num_predict": 5}})
                    events.append({"step": "ollama_generate", "model": small, "seconds": round(time.perf_counter() - t1, 1)})
        except Exception as exc:  # noqa: BLE001
            events.append({"step": "ollama_generate", "error": str(exc)[:200]})
        note("ollama_loaded")
        t0 = time.perf_counter(); gpu.acquire(db, "voice", required_bytes=4 * 1024 ** 3)
        events.append({"step": "to_voice_s", "seconds": round(time.perf_counter() - t0, 1)}); note("voice_owner (GPU free for the voice engine)")
        t0 = time.perf_counter(); gpu.acquire(db, "image", required_bytes=7 * 1024 ** 3)
        events.append({"step": "back_to_image_s", "seconds": round(time.perf_counter() - t0, 1)}); note("image_owner_again")
        s = model_registry.model_settings(JUG)[0]
        _gen(r, "HO_2_Jugg", spec, JUG, s, {"phase": "handover"}); note("after_juggernaut")
        gpu.release(db); note("released")
    (out / "report.json").write_text(json.dumps({"events": events, "rows": r.rows}, indent=1, default=str), encoding="utf-8")
    log(f"done: {out}")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["leak", "existing", "replay", "suite", "rvcal", "compare", "handover"])
    ap.add_argument("--only", default="", help="suite: comma-separated test ids or labels")
    ap.add_argument("--limit", type=int, default=40)
    ap.add_argument("--comfy", default="http://127.0.0.1:8188")
    ap.add_argument("--data", default="G:/CineForgeData/data")
    args = ap.parse_args()
    out = OUT_ROOT / datetime.now().strftime(f"{args.phase}_%Y%m%d_%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    data_root = Path(args.data)
    existing(data_root, out)
    if args.phase == "existing":
        return 0
    if args.phase == "replay":
        return replay(args, data_root, out)
    if args.phase == "suite":
        return suite(args, data_root, out)
    if args.phase in ("rvcal", "compare", "handover"):
        return {"rvcal": rvcal, "compare": compare, "handover": handover}[args.phase](args, data_root, out)
    specs = json.loads((OUT_ROOT / "sunrise_specs.json").read_text(encoding="utf-8"))
    shot = specs["P1-SB1-S04-02"]
    r = Runner(args.comfy, data_root, out)
    stats = r.client.get("/system_stats").json()
    log(f"ComfyUI {stats['system'].get('comfyui_version')} python {stats['system'].get('python_version', '')[:6]} "
        f"pytorch {stats['system'].get('pytorch_version')} device {stats['devices'][0]['name']}")
    unload_ollama()
    r.free("start")
    base = shot["spec"]["seed"]
    for k in range(3):
        r.generate(f"A{k}_norefs", shot["spec"], shot["checkpoint"], shot["settings"], False, base + k)
    for k in range(7):
        r.generate(f"B{k}_refs", shot["spec"], shot["checkpoint"], shot["settings"], True, base + k)
    r.free("after_B")
    for k in range(2):
        r.generate(f"C{k}_refs_after_free", shot["spec"], shot["checkpoint"], shot["settings"], True, base + k)
    report = {"comfy_system": stats["system"], "device": stats["devices"][0], "rows": r.rows}
    (out / "report.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
    log(f"done: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
