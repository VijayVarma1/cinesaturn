"""Phase 0 live check for Poster & Banner Studio on this PC: one text-free SDXL poster artwork (832x1248) and a
Real-ESRGAN x4plus upscale through ComfyUI's built-in nodes, with time and GPU memory measured. Uses its own folder
(backend/data/test_output/poster_phase0), never the studio's data root or any project. Report: report.json there."""
import io, json, subprocess, sys, threading, time, uuid
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[3] / "backend"
sys.path.insert(0, str(BACKEND))
OUT = BACKEND / "data" / "test_output" / "poster_phase0"
OUT.mkdir(parents=True, exist_ok=True)

import httpx  # noqa: E402
from PIL import Image  # noqa: E402
import os  # noqa: E402
os.environ.setdefault("CINEFORGE_COMFYUI_DIR", str(BACKEND.parent / "ai-engine" / "ComfyUI"))
from app.ai import comfyui_runtime  # noqa: E402

report = {"started": time.strftime("%Y-%m-%dT%H:%M:%S")}
BASE = "http://127.0.0.1:8188"
UPSCALER = "RealESRGAN_x4plus.pth"


def save():
    (OUT / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")


def smi():
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=10)
        used, total = [int(x) for x in r.stdout.strip().split(",")]
        return used, total
    except Exception:
        return None, None


class Peak:
    def __init__(self):
        self.peak = 0; self.stop = False
        self.t = threading.Thread(target=self.run, daemon=True); self.t.start()

    def run(self):
        while not self.stop:
            u, _ = smi()
            if u: self.peak = max(self.peak, u)
            time.sleep(0.5)

    def done(self):
        self.stop = True; self.t.join(2); return self.peak


def run_graph(graph, timeout=900):
    cid = uuid.uuid4().hex
    r = httpx.post(f"{BASE}/prompt", json={"prompt": graph, "client_id": cid}, timeout=30)
    r.raise_for_status()
    pid = r.json()["prompt_id"]
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        h = httpx.get(f"{BASE}/history/{pid}", timeout=30).json()
        if pid in h:
            entry = h[pid]
            st = entry.get("status", {})
            if st.get("status_str") == "error":
                raise RuntimeError(json.dumps(st)[:1500])
            imgs = [i for o in entry.get("outputs", {}).values() for i in o.get("images", [])]
            if imgs:
                i = imgs[0]
                data = httpx.get(f"{BASE}/view", params={"filename": i["filename"], "subfolder": i["subfolder"],
                                                         "type": i["type"]}, timeout=120).content
                return data, round(time.monotonic() - t0, 2)
        time.sleep(1)
    raise TimeoutError("ComfyUI did not finish")


def step(name, fn):
    t0 = time.monotonic()
    try:
        report[name] = {"ok": True, **fn(), "wall_s": round(time.monotonic() - t0, 2)}
    except Exception as exc:
        report[name] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:2000], "wall_s": round(time.monotonic() - t0, 2)}
    print(name, json.dumps(report[name])[:800], flush=True)
    save()
    return report[name]


def ensure():
    up = comfyui_runtime.probe(BASE)
    if up:
        return {"already_running": True}
    res = comfyui_runtime.start(timeout=600)
    ok = comfyui_runtime.ensure_ready(timeout=600)
    return {"already_running": False, "start": str(res)[:600], "ready": ok, "started": bool(comfyui_runtime.probe(BASE)),
            "log": comfyui_runtime.log_tail(8)}


step("comfyui", ensure)
report["gpu_idle_mib"] = smi()

info = {}
def discover():
    ck = httpx.get(f"{BASE}/object_info/CheckpointLoaderSimple", timeout=30).json()
    names = ck["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0]
    up = httpx.get(f"{BASE}/object_info/UpscaleModelLoader", timeout=30).json()
    ups = up["UpscaleModelLoader"]["input"]["required"]["model_name"][0]
    info["ckpt"] = next((n for n in names if "juggernaut" in n.lower()), names[0] if names else None)
    return {"checkpoints": names, "upscale_models": ups, "chosen": info["ckpt"], "upscaler_present": UPSCALER in ups}
step("discover", discover)

PROMPT = ("minimalist industrial safety poster artwork, a factory worker in a yellow hard hat and high-visibility vest "
          "standing in a clean modern plant, dramatic soft light, large plain dark-blue empty area in the upper third "
          "for a headline, professional graphic design background, high detail")
NEG = "text, letters, words, typography, caption, watermark, logo, signature, label, writing, blurry, deformed"


def gen():
    g = {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": info["ckpt"]}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": PROMPT, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": NEG, "clip": ["4", 1]}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": 832, "height": 1248, "batch_size": 1}},
        "3": {"class_type": "KSampler", "inputs": {"seed": 20261215, "steps": 30, "cfg": 5.0, "sampler_name": "dpmpp_2m",
              "scheduler": "karras", "denoise": 1.0, "model": ["4", 0], "positive": ["6", 0], "negative": ["7", 0],
              "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "cineforge_poster_phase0/art", "images": ["8", 0]}},
    }
    pk = Peak()
    data, s = run_graph(g)
    peak = pk.done()
    (OUT / "artwork_832x1248.png").write_bytes(data)
    im = Image.open(io.BytesIO(data))
    return {"seconds": s, "size": im.size, "bytes": len(data), "gpu_peak_mib": peak, "prompt": PROMPT, "negative": NEG}
art = step("artwork", gen)


def upscale():
    up = httpx.post(f"{BASE}/upload/image", files={"image": ("cf_phase0_art.png",
                    (OUT / "artwork_832x1248.png").read_bytes(), "image/png")}, data={"overwrite": "true"}, timeout=60).json()
    g = {
        "1": {"class_type": "LoadImage", "inputs": {"image": up["name"]}},
        "2": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": UPSCALER}},
        "3": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["2", 0], "image": ["1", 0]}},
        "4": {"class_type": "SaveImage", "inputs": {"filename_prefix": "cineforge_poster_phase0/x4", "images": ["3", 0]}},
    }
    pk = Peak()
    data, s = run_graph(g)
    peak = pk.done()
    (OUT / "upscaled_x4.png").write_bytes(data)
    im = Image.open(io.BytesIO(data)).convert("RGB")
    res = {"seconds": s, "size": im.size, "png_bytes": len(data), "gpu_peak_mib": peak}
    for f, name in ((2, "HD"), (3, "SuperHD")):
        t0 = time.monotonic()
        small = im.resize((832 * f, 1248 * f), Image.LANCZOS)
        p = OUT / f"{name}_{832*f}x{1248*f}.png"
        small.save(p)
        res[name] = {"size": small.size, "png_bytes": p.stat().st_size, "resize_s": round(time.monotonic() - t0, 2)}
    t0 = time.monotonic()
    im.save(OUT / "UltraHD_q92.jpg", quality=92)
    res["UltraHD_jpeg_q92_bytes"] = (OUT / "UltraHD_q92.jpg").stat().st_size
    res["jpeg_s"] = round(time.monotonic() - t0, 2)
    return res
if art["ok"]:
    step("upscale", upscale)
    step("upscale_warm", upscale)   # second run: model already loaded

report["gpu_after_mib"] = smi()
try:
    report["stop"] = str(comfyui_runtime.stop("poster phase0 check finished"))[:300]
except Exception as exc:
    report["stop"] = f"{exc}"
report["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
save()
print("DONE", flush=True)
