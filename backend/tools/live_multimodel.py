"""
Live multi-model acceptance (RTX 3060, real ComfyUI) through CineForge's own HTTP API.

Runs the real backend in-process against an ISOLATED studio (its own database, data and settings folders under
backend/data/test_output/live_multimodel/<run>/) - the user's G:\\CineForgeData and the Sunrise project are never
opened. Image generation, model discovery and model validation use the real ComfyUI and the real model folders;
only the screenplay/storyboard text comes from the test suite's scripted language model, so the run takes minutes
instead of an hour of LLM work. Reference portraits are the test suite's synthetic portraits.

    python -s tools/live_multimodel.py run              # validate models, per-shot models, generate, regenerate both ways
    python -s tools/live_multimodel.py verify --dir X   # "after restart": a new process on the same studio
    python -s tools/live_multimodel.py discover --dir X # a third model placed in the folder: found, validated, used
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND / "data" / "test_output" / "live_multimodel"
JUG = "juggernautXL_ragnarok.safetensors"
RV = "RealVisXL_V5.0_fp16.safetensors"


def log(msg):
    print(f"{datetime.now():%H:%M:%S} {msg}", flush=True)


def nvidia_used():
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10).stdout
        return int(out.strip().splitlines()[0])
    except Exception:  # noqa: BLE001
        return None


def setup(run_dir: Path, fresh: bool):
    if fresh:
        (run_dir / "config").mkdir(parents=True, exist_ok=True)
        for f in ("ai_providers.json", "image_models.json"):
            shutil.copy2(BACKEND / "config" / f, run_dir / "config" / f)
    os.environ["CINEFORGE_DATABASE_URL"] = f"sqlite:///{(run_dir / 'studio.db').as_posix()}"
    os.environ["CINEFORGE_DATA_DIR"] = str(run_dir / "data")
    os.environ["CINEFORGE_BACKUP_DIR"] = str(run_dir / "backups")
    os.environ["CINEFORGE_CONFIG_DIR"] = str(run_dir / "config")
    os.environ["CINEFORGE_EMBEDDING_DIR"] = str(run_dir / "no_image_encoder")
    os.environ["CINEFORGE_COMFYUI_AUTOSTART"] = "0"     # use the running ComfyUI; never start or stop it
    os.environ["CINEFORGE_IMAGE_MODEL_WATCH"] = "0"
    sys.path.insert(0, str(BACKEND))


def client_and_fakes():
    import httpx
    from fastapi.testclient import TestClient

    import main
    from app.ai.providers.ollama import OllamaProvider
    from app.ai.registry import set_provider_instance
    from tests.test_images_gpu import GpuOllama

    set_provider_instance("ollama", OllamaProvider("ollama", "http://127.0.0.1:11434", 60,
                                                   transport=httpx.MockTransport(GpuOllama())))
    return TestClient(main.app)


def wait_ready(c, keys, report, timeout=900):
    t0 = time.time()
    while time.time() - t0 < timeout:
        models = {m["key"]: m for m in c.get("/api/images/models", params={"refresh": True}).json()["models"]}
        states = {k: models.get(k, {}).get("status") for k in keys}
        if all(s in ("ready", "failed_to_load") for s in states.values()):
            report["validation"] = {k: {x: models[k].get(x) for x in ("status", "detail", "validation", "sha256", "checksum_matches")}
                                    for k in keys}
            return models
        time.sleep(5)
    raise SystemExit(f"validation did not finish: {states}")


def assets_of(c, pid, sid):
    shot = next(s for s in c.get(f"/api/projects/{pid}/images").json()["shots"] if s["shot_id"] == sid)
    return shot


def summary(a):
    g = a.get("generation") or {}
    return {"id": a["id"], "variant": a["variant"], "status": a["status"], "model_key": a.get("model_key"),
            "model_name": a.get("model_name"), "seed": a["seed"], "size": f"{a['width']}x{a['height']}",
            "seconds": round((g.get("duration_ms") or 0) / 1000, 1),
            "settings": {k: (g.get("settings") or {}).get(k) for k in ("steps", "cfg", "sampler", "scheduler", "quality_profile")},
            "cache_reset": g.get("cache_reset"), "technical": ((a.get("review") or {}).get("technical") or {}).get("status"),
            "file": a.get("relative_path")}


def run(args):
    run_dir = ROOT / datetime.now().strftime("run_%Y%m%d_%H%M%S")
    setup(run_dir, fresh=True)
    report = {"run_dir": str(run_dir), "started": datetime.now().isoformat(timespec="seconds"), "steps": []}

    def save():
        (run_dir / "report.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")

    with client_and_fakes() as c:
        listed = c.get("/api/images/models", params={"refresh": True}).json()
        report["discovered"] = [{k: m[k] for k in ("key", "display_name", "status", "architecture")} for m in listed["models"]]
        log(f"discovered: {[(m['key'], m['status']) for m in listed['models']]}")
        for k in (JUG, RV):
            r = c.post("/api/images/models/validate", json={"key": k})
            log(f"validate {k}: {r.status_code}")
            # validations share the GPU lock: wait for each before starting the next
            wait_ready(c, [k], report)
        models = wait_ready(c, [JUG, RV], report)
        log(f"validated: {[(k, models[k]['status'], (models[k]['validation'] or {}).get('plain_seconds')) for k in (JUG, RV)]}")
        save()

        from tests.test_images_gpu import approved_storyboard_project

        def make_project(title="Live", **extra):
            r = c.post("/api/projects", json={"title": title, **extra})
            assert r.status_code == 201, r.text
            return r.json()

        pid = approved_storyboard_project(c, make_project, "[LIVE TEST] Multi-model")
        shots = [s for s in c.get(f"/api/projects/{pid}/images").json()["shots"] if s["shot"]["shot_type"] != "text_card"]
        report["project_id"] = pid
        plan = [(shots[i]["shot_id"], (JUG, RV)[i % 2]) for i in range(min(4, len(shots)))]
        for sid, key in plan:
            r = c.put(f"/api/projects/{pid}/images/shots/{sid}/settings", json={"model": key})
            assert r.status_code == 200, r.text
        report["plan"] = plan
        log(f"per-shot models: {plan}")

        before = nvidia_used()
        t0 = time.perf_counter()
        r = c.post(f"/api/projects/{pid}/images/generate", json={"mode": "selected", "shot_ids": [p[0] for p in plan]})
        assert r.status_code == 202, r.text
        report["steps"].append({"step": "generate 4 shots, alternating models", "seconds": round(time.perf_counter() - t0, 1),
                                "nvidia_before": before, "nvidia_after": nvidia_used()})
        for sid, key in plan:
            a = assets_of(c, pid, sid)["assets"][-1]
            ok = a.get("model_key") == key
            report["steps"].append({"step": f"{sid} made with {key}", "ok": ok, "asset": summary(a)})
            log(f"{sid}: {a.get('model_name')} ok={ok} {summary(a)['seconds']}s technical={summary(a)['technical']}")
        save()

        # the same shot with the other model, then back (regeneration switches model; history kept)
        sid, key = plan[0]
        first = assets_of(c, pid, sid)["assets"][-1]
        c.post(f"/api/assets/{first['id']}/reject", json={"note": "live test: compare with RealVisXL"})
        r = c.post(f"/api/assets/{first['id']}/regenerate", json={"reason": "identity", "model": RV})
        assert r.status_code == 202, r.text
        second = assets_of(c, pid, sid)["assets"][-1]
        r = c.post(f"/api/assets/{second['id']}/regenerate", json={"reason": "other", "model": JUG})
        assert r.status_code == 202, r.text
        history = assets_of(c, pid, sid)["assets"]
        report["regeneration"] = {"shot": sid, "history": [summary(a) for a in history],
                                  "notes": [a.get("regeneration") for a in history]}
        models_in_history = [a.get("model_key") for a in history]
        report["steps"].append({"step": "history keeps every version with its own model", "ok":
                                models_in_history == [JUG, RV, JUG] and history[0]["status"] == "rejected",
                                "models": models_in_history})
        log(f"history {sid}: {models_in_history}")
        # approve the RealVisXL version; the approval binds to its file
        r = c.post(f"/api/assets/{history[1]['id']}/approve", json={"acknowledge_flags": True, "note": "live test"})
        appr = assets_of(c, pid, sid)["assets"][1]["review"]["approval"]
        report["steps"].append({"step": "approve the RealVisXL version", "status": r.status_code, "approval": appr})
        report["nvidia_end"] = nvidia_used()
        save()
    log(f"done: {run_dir}")
    print(run_dir)
    return 0


def verify(args):
    run_dir = Path(args.dir)
    setup(run_dir, fresh=False)
    report = json.loads((run_dir / "report.json").read_text(encoding="utf-8"))
    with client_and_fakes() as c:
        models = {m["key"]: m for m in c.get("/api/images/models").json()["models"]}
        pid = report["project_id"]
        shots = {s["shot_id"]: s for s in c.get(f"/api/projects/{pid}/images").json()["shots"]}
        out = {"models_after_restart": {k: models[k]["status"] for k in (JUG, RV) if k in models},
               "selections_after_restart": {sid: shots[sid]["generation_settings"]["model_key"] for sid, _ in report["plan"]},
               "expected": dict(report["plan"])}
        out["selections_ok"] = out["selections_after_restart"] == out["expected"]
        sid = report["regeneration"]["shot"]
        out["history_after_restart"] = [(a["variant"], a.get("model_key"), a["status"]) for a in shots[sid]["assets"]]
        report["after_restart"] = out
        log(json.dumps(out))
    (run_dir / "report.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
    return 0


def discover(args):
    """A third compatible checkpoint placed in the model folder: found, validated and used - no code change."""
    run_dir = Path(args.dir)
    setup(run_dir, fresh=False)
    report = json.loads((run_dir / "report.json").read_text(encoding="utf-8"))
    new = args.model
    with client_and_fakes() as c:
        listed = {m["key"]: m for m in c.post("/api/images/models/rescan").json()["models"]}
        found = listed.get(new)
        res = {"found": bool(found), "status_on_discovery": found and found["status"],
               "display_name": found and found["display_name"], "settings_source": found and found["settings_source"]}
        log(f"discovery: {res}")
        if found:
            c.post("/api/images/models/validate", json={"key": new})
            m = wait_ready(c, [new], {})[new]
            res.update(status_after_validation=m["status"], validation=m["validation"], sha256=m["sha256"])
            if m["selectable"]:
                pid = report["project_id"]
                sid = report["plan"][1][0]
                c.put(f"/api/projects/{pid}/images/shots/{sid}/settings", json={"model": new})
                r = c.post(f"/api/projects/{pid}/images/generate", json={"mode": "selected", "shot_ids": [sid]})
                a = assets_of(c, pid, sid)["assets"][-1]
                res["generated"] = {"status": r.status_code, **summary(a)}
                c.put(f"/api/projects/{pid}/images/shots/{sid}/settings", json={"model": report["plan"][1][1]})
        report["discovery"] = res
    (run_dir / "report.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
    log(json.dumps(res, default=str)[:1500])
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["run", "verify", "discover"])
    ap.add_argument("--dir")
    ap.add_argument("--model", default="sd_xl_base_1.0.safetensors")
    args = ap.parse_args()
    if args.phase != "run" and not args.dir:
        runs = sorted(ROOT.glob("run_*"))
        args.dir = str(runs[-1])
    return {"run": run, "verify": verify, "discover": discover}[args.phase](args)


if __name__ == "__main__":
    raise SystemExit(main())
