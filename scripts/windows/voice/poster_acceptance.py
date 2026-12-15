"""Poster & Banner Studio acceptance on this PC: the 10 design scenarios of the requirement (section 18), with the real
text model (Ollama) for briefs and the real image engine (ComfyUI, RTX 3060) for artwork.

Separate test workspace: backend/data/test_output/poster_acceptance (own database, data folder and config copy). The
studio's data root, its database and the user's existing projects are never opened. Model files are read
from the normal model folders (read-only). Report: report.json and contact_sheet.jpg in the workspace."""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[3] / "backend"
WS = BACKEND / "data" / "test_output" / "poster_acceptance"
if WS.exists():
    shutil.rmtree(WS)
(WS / "config").mkdir(parents=True)
for f in (BACKEND / "config").glob("*.json"):
    shutil.copy2(f, WS / "config" / f.name)
studio_cfg = Path(os.environ.get("CF_STUDIO_CONFIG") or sys.exit("Set CF_STUDIO_CONFIG to the studio settings folder (read only)."))
for name in ("image_model_state.json", "image_models.json"):      # read-only copies: which models are validated
    if (studio_cfg / name).is_file():
        shutil.copy2(studio_cfg / name, WS / "config" / name)
os.environ.update({
    "CINEFORGE_DATA_DIR": str(WS / "data"), "CINEFORGE_DATABASE_URL": f"sqlite:///{(WS / 'acceptance.db').as_posix()}",
    "CINEFORGE_BACKUP_DIR": str(WS / "backups"), "CINEFORGE_CONFIG_DIR": str(WS / "config"),
    "CINEFORGE_COMFYUI_DIR": str(BACKEND.parent / "ai-engine" / "ComfyUI"), "CINEFORGE_COMFYUI_AUTOSTART": "0",
    "CINEFORGE_IMAGE_MODEL_WATCH": "0"})
sys.path.insert(0, str(BACKEND))

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

import main  # noqa: E402
from app.ai import comfyui_runtime  # noqa: E402
from app.design import service  # noqa: E402

R = {"started": time.strftime("%Y-%m-%dT%H:%M:%S"), "workspace": str(WS), "scenarios": {}}


def save():
    (WS / "report.json").write_text(json.dumps(R, indent=1, ensure_ascii=False), encoding="utf-8")


def smi():
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total,temperature.gpu",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10).stdout
        u, t, temp = [int(x) for x in out.strip().split(",")]
        return {"used_mib": u, "total_mib": t, "temp_c": temp}
    except Exception as exc:
        return {"error": str(exc)}


class Peak:
    def __init__(self):
        self.peak, self.stop = 0, False
        self.t = threading.Thread(target=self.run, daemon=True)
        self.t.start()

    def run(self):
        while not self.stop:
            r = smi()
            self.peak = max(self.peak, r.get("used_mib", 0))
            time.sleep(0.5)

    def done(self):
        self.stop = True
        self.t.join(2)
        return self.peak


ML = "Hindi सुरक्षा पहले · Gujarati સલામતી પ્રથમ · Bengali নিরাপত্তা প্রথম · Tamil பாதுகாப்பு முதலில் · " \
     "Telugu భద్రత ముందు · Kannada ಸುರಕ್ಷತೆ ಮೊದಲು · Malayalam സുരക്ഷ ആദ്യം · Punjabi ਸੁਰੱਖਿਆ ਪਹਿਲਾਂ · Odia ସୁରକ୍ଷା ପ୍ରଥମ"

SCENARIOS = [
    {"key": "01_promotional", "title": "Monsoon sale promotion", "category": "sale", "format_id": "poster_2x3",
     "quality": "sd", "style": "bold", "ai": True,
     "request": 'Promotional poster for our store\'s Monsoon Sale, "Up to 40% off" on umbrellas and raincoats, '
                '20 to 27 July 2026, Ring Road showroom. Colourful, cheerful, rain theme.'},
    {"key": "02_safety", "title": "Work at height safety", "category": "safety", "format_id": "a3_p", "quality": "hd",
     "style": "photographic", "ai": True, "project": True,
     "request": 'Industrial safety poster in Hindi and English: headline "ऊँचाई पर काम — हार्नेस ज़रूर पहनें" and '
                '"Work at height: always wear your harness". Show a worker on scaffolding wearing a full-body harness.'},
    {"key": "03_corporate_banner", "title": "Annual meet banner", "category": "announcement",
     "format_id": "banner_horizontal", "quality": "sd", "style": "corporate", "model": "realvis",
     "brief": {"headline": "Annual Partners Meet 2026", "subheading": "Growing together", "cta": "Hall A, 10:00",
               "visual_description": "modern corporate conference hall with soft blue lighting, abstract light trails"}},
    {"key": "04_infographic", "title": "Five steps of hand washing", "category": "infographic", "format_id": "square",
     "quality": "sd", "style": "illustration",
     "brief": {"headline": "Wash your hands in 5 steps", "body": "1 Wet  ·  2 Soap  ·  3 Scrub 20 seconds  ·  4 Rinse  ·  5 Dry",
               "visual_description": "clean flat illustration background, soft teal and white shapes, water droplets"}},
    {"key": "05_product", "title": "Cold brew coffee ad", "category": "product", "format_id": "ig_post",
     "quality": "super_hd", "style": "photographic", "regenerate": True,
     "brief": {"headline": "Cold Brew. Slow made.", "cta": "Order today", "visual_description":
               "a glass bottle of cold brew coffee with ice on a dark wooden table, condensation, dramatic side light"}},
    {"key": "06_event", "title": "Navratri garba night", "category": "festival", "format_id": "a4_p", "quality": "sd",
     "style": "festive",
     "brief": {"headline": "ગરબા નાઇટ", "subheading": "Navratri Garba Night", "date_time": "Saturday 7 pm",
               "visual_description": "colourful festive lights, dandiya sticks and traditional decorations, night"}},
    {"key": "07_social", "title": "Webinar story", "category": "social", "format_id": "ig_story", "quality": "sd",
     "style": "minimal",
     "brief": {"headline": "Free webinar", "subheading": "Local AI for small teams", "cta": "Link in bio",
               "visual_description": "minimal gradient background with soft abstract glowing shapes, purple and blue"}},
    {"key": "08_multilingual", "title": "Safety first in ten languages", "category": "safety", "format_id": "poster_3x4",
     "quality": "sd", "style": "abstract",
     "brief": {"headline": "Safety First", "body": ML,
               "visual_description": "abstract calm background, soft yellow and charcoal diagonal shapes"}},
    {"key": "09_print_a2", "title": "Factory open day A2", "category": "event", "format_id": "a2_p",
     "quality": "ultra_hd", "style": "cinematic", "export_pdf": True,
     "brief": {"headline": "Factory Open Day", "subheading": "See how we make it", "cta": "Families welcome",
               "visual_description": "wide view of a clean modern factory floor with warm light, no people in front"}},
    {"key": "10_ultra_export", "title": "Mountain retreat Ultra HD", "category": "travel", "format_id": "poster_2x3",
     "quality": "ultra_hd", "style": "cinematic", "export_scale": 2,
     "brief": {"headline": "Find your quiet", "cta": "Hill retreat",
               "visual_description": "misty mountain valley at sunrise, pine forest, calm lake, cinematic"}},
]


def step(sc, name, fn):
    t0 = time.monotonic()
    try:
        out = fn()
        sc[name] = {"ok": True, "s": round(time.monotonic() - t0, 2), **(out or {})}
    except Exception as exc:
        sc[name] = {"ok": False, "s": round(time.monotonic() - t0, 2), "error": f"{type(exc).__name__}: {exc}"[:800]}
    print(sc.get("key", ""), name, json.dumps(sc[name], ensure_ascii=False)[:300], flush=True)
    save()
    return sc[name]


def wait_art(c, did, aid, timeout=900):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        d = c.get(f"/api/design/{did}").json()
        a = next(x for x in d["artworks"] if x["id"] == aid)
        if a["status"] in ("succeeded", "failed"):
            return a
        time.sleep(2)
    raise TimeoutError("artwork did not finish")


with TestClient(main.app) as c:
    R["gpu_start"] = smi()
    opts = c.get("/api/design/options").json()
    ready = [m for m in opts["models"] if m["selectable"]]
    R["models_ready"] = [m["key"] for m in ready]
    jug = next((m["key"] for m in ready if "juggernaut" in m["key"].lower()), ready[0]["key"] if ready else None)
    rvx = next((m["key"] for m in ready if "realvis" in m["key"].lower()), jug)
    project = c.post("/api/projects", json={"title": "Poster acceptance project", "genre": "Safety Training",
                                            "description": "Acceptance test workspace only",
                                            "workflow_id": "education_training"}).json()
    R["project"] = {"id": project.get("id"), "title": project.get("title")}

    # ---- phase 1: designs and AI briefs (text model on the GPU)
    for s in SCENARIOS:
        sc = R["scenarios"].setdefault(s["key"], {"key": s["key"], "title": s["title"]})
        r = c.post("/api/design", json={"title": s["title"], "category": s["category"], "format_id": s["format_id"],
                                        "quality": s["quality"], "style": s["style"],
                                        "project_id": project["id"] if s.get("project") else None,
                                        "request": s.get("request", "")})
        sc["create"] = {"status": r.status_code}
        d = r.json()
        s["id"] = d["id"]
        sc["design_id"] = d["id"]
        sc["canvas"] = [d["width"], d["height"], d["dpi"]]
        fmt = next(f for f in opts["formats"] if f["id"] == s["format_id"])
        sc["dimensions_ok"] = (d["width"], d["height"]) == (fmt["width"], fmt["height"])
        if s.get("ai"):
            def brief(s=s):
                job = c.post("/api/design/brief", json={"request": s["request"], "category": s["category"]}).json()
                for _ in range(300):
                    res = c.post(f"/api/design/brief/{job['job_id']}", json={"request": s["request"]}).json()
                    if res["state"] in ("succeeded", "failed"):
                        break
                    time.sleep(2)
                s["brief"] = {k: v for k, v in (res.get("brief") or {}).items() if v} or {"key_message": s["request"]}
                return {"state": res["state"], "model": res.get("model"), "duration_ms": res.get("duration_ms"),
                        "removed": res.get("removed"), "headline": s["brief"].get("headline"),
                        "fields": sorted(s["brief"]), "error": res.get("error")}
            step(sc, "brief_ai", brief)
        s.setdefault("brief", {"key_message": s.get("request", "")})
        c.patch(f"/api/design/{d['id']}", json={"brief": {**s["brief"], "request": s.get("request", "")}})

    # ---- phase 2: artwork (image engine on the GPU)
    started = comfyui_runtime.start(timeout=600)
    R["comfyui"] = {"start": str(started)[:200], "ready": comfyui_runtime.ensure_ready(timeout=600)}
    for s in SCENARIOS:
        sc = R["scenarios"][s["key"]]
        model = rvx if s.get("model") == "realvis" else jug

        def art(s=s, model=model, seed=None):
            pk = Peak()
            a = c.post(f"/api/design/{s['id']}/artwork", json={"model_key": model, "quality": s["quality"],
                                                                 **({"seed": seed} if seed is not None else {})}).json()
            a = wait_art(c, s["id"], a["id"])
            peak = pk.done()
            if a["status"] != "succeeded":
                raise RuntimeError(a["error"])
            s["artwork"] = a["id"]
            return {"artwork_id": a["id"], "model": a["model_name"], "native": a["native"], "size": a["size"],
                    "label": a["label"], "timings": a["timings"], "upscale": a["upscale"],
                    "validation": (a.get("validation") or {}).get("status"), "gpu_peak_mib": peak}
        step(sc, "artwork", art)
        if s.get("regenerate"):
            def regen(s=s):
                first = s["artwork"]
                out = art(s=s, model=rvx, seed=12345)
                d = c.get(f"/api/design/{s['id']}").json()
                return {**out, "previous_kept": any(x["id"] == first and x["status"] == "succeeded" for x in d["artworks"]),
                        "artworks_total": len(d["artworks"]), "switched_model_to": rvx}
            step(sc, "regenerate_switch_model", regen)

    stopped = comfyui_runtime.stop("poster acceptance finished")
    R["comfyui"]["stop"] = str(stopped)[:200]
    time.sleep(5)
    R["gpu_after_image_phase"] = smi()

    # ---- phase 3: layout, checks, versions, exports (CPU)
    for s in SCENARIOS:
        sc = R["scenarios"][s["key"]]
        did = s["id"]
        if not s.get("artwork"):
            continue

        def lay(s=s, did=did):
            d = c.post(f"/api/design/{did}/layout", json={"artwork_id": s["artwork"]}).json()
            texts = [l for l in d["document"]["layers"] if l["type"] == "text"]
            pv = c.post(f"/api/design/{did}/preview", json={"guides": False}).json()
            exact = all(" ".join(x["text"] for x in pv["layouts"][l["id"]]["lines"]).replace(" ", "") ==
                        l["text"]["content"].replace("\n", "").replace(" ", "") for l in texts)
            missing = {l["name"]: pv["layouts"][l["id"]]["missing"] for l in texts if pv["layouts"][l["id"]]["missing"]}
            return {"layers": [l["name"] for l in d["document"]["layers"]], "text_exact": exact, "missing_glyphs": missing,
                    "fonts": sorted({f for l in texts for f in pv["layouts"][l["id"]]["fonts_used"]})}
        step(sc, "layout", lay)

        def check(did=did):
            q = c.post(f"/api/design/{did}/qa", json={}).json()
            return {"counts": q["counts"], "passed": q["passed"],
                    "problems": [f"{f['level']}:{f['code']}:{f['message'][:90]}" for f in q["findings"] if f["level"] != "info"],
                    "contrast": [f["message"][:70] for f in q["findings"] if f["code"] in ("contrast_ok", "low_contrast")],
                    "dpi": [f["message"][:70] for f in q["findings"] if f["code"] in ("dpi", "low_dpi")]}
        step(sc, "checks", check)

        def versions(did=did):
            v1 = c.post(f"/api/design/{did}/versions", json={"label": "acceptance v1"}).json()
            d = c.get(f"/api/design/{did}").json()
            doc = d["document"]
            head = next(l for l in doc["layers"] if l["type"] == "text")
            original = head["text"]["content"]
            head["text"]["content"] = original + " "             # a real edit, then restore v1
            head["y"] += 10
            c.patch(f"/api/design/{did}", json={"document": doc})
            v2 = c.post(f"/api/design/{did}/versions", json={"label": "moved"}).json()
            cmp = c.get(f"/api/design/{did}/compare", params={"a": v1["id"], "b": v2["id"]}).json()
            c.post(f"/api/design/{did}/versions/{v1['id']}/restore")
            ack = (v1["qa"]["counts"]["error"] > 0)
            ap = c.post(f"/api/design/{did}/versions/{v1['id']}/review",
                        json={"decision": "approve", "acknowledge_qa": ack}).json()
            again = c.get(f"/api/design/{did}").json()
            kept = [v for v in again["versions"] if v["id"] == v1["id"]][0]["digest"] == v1["digest"]
            s["v1"] = v1["id"]
            return {"v1": v1["number"], "v2": v2["number"], "changes": cmp["changes"], "approved": ap.get("status"),
                    "acknowledged_errors": ack, "v1_unchanged": kept}
        step(sc, "versions", versions)

        def export(s=s, did=did):
            out = {}
            fmts = ["png", "jpeg"] + (["pdf"] if s.get("export_pdf") else []) + (["webp"] if s["key"] == "07_social" else [])
            for fmt in fmts:
                e = c.post(f"/api/design/{did}/export", json={"format": fmt, "version_id": s["v1"],
                                                               "scale": s.get("export_scale", 1),
                                                               "add_to_project": bool(s.get("project")) and fmt == "png"})
                e = e.json() if e.status_code == 201 else {"error": e.text}
                if "error" in e:
                    out[fmt] = e
                    continue
                f = service.folder(did) / e["file"]
                import hashlib
                same = hashlib.sha256(f.read_bytes()).hexdigest() == e["sha256"]
                out[fmt] = {"size": [e["width"], e["height"]], "dpi": e["dpi"], "mb": round(e["bytes"] / 2**20, 2),
                            "verified": e["details"]["verified"], "sha_matches_file": same,
                            "render_s": round(e["details"]["render_ms"] / 1000, 2), "asset_id": e["asset_id"]}
                if fmt == "png":
                    s["png"] = str(f)
            return out
        step(sc, "export", export)

    # ---- Asset Library and persistence (fresh read of the database)
    lib = c.get("/api/assets", params={"project_id": project["id"]}).json()
    R["asset_library"] = {"total": lib["total"], "items": [{"id": i["id"], "kind": i["kind"], "status": i["status"],
                                                            "source": (i.get("spec") or {}).get("source")} for i in lib["items"]]}
    listing = c.get("/api/design").json()
    R["persistence"] = {"designs_listed": len(listing),
                        "files_present": all((service.folder(s["id"]) / "exports").exists() for s in SCENARIOS if s.get("artwork"))}
    R["standalone"] = sum(1 for d in listing if d["project_id"] is None)

R["gpu_end"] = smi()
# contact sheet of the exported PNGs
thumbs = []
for s in SCENARIOS:
    if s.get("png"):
        im = Image.open(s["png"]).convert("RGB")
        im.thumbnail((420, 420))
        thumbs.append(im)
if thumbs:
    sheet = Image.new("RGB", (5 * 430 + 10, 2 * 430 + 10), (24, 24, 28))
    for i, im in enumerate(thumbs):
        sheet.paste(im, (10 + (i % 5) * 430 + (420 - im.width) // 2, 10 + (i // 5) * 430 + (420 - im.height) // 2))
    sheet.save(WS / "contact_sheet.jpg", quality=88)
R["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
save()
print("DONE", flush=True)
