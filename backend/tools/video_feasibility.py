"""
Phase 11.1 feasibility test: can this computer animate CineForge shots locally?

Runs two jobs in the local ComfyUI (default http://127.0.0.1:8188), one after the other, and records time and GPU
memory for each:
  1. movement  - Wan2.2 TI2V-5B: the storyboard frame 'cf_feas_motion.png' becomes a ~3 s clip (stormy sea)
  2. lip sync  - Wan2.2 S2V-14B (fp8, 4-step LoRA): 'cf_feas_face.png' speaks 'cf_feas_line.wav' (~5 s)
Inputs are copies of approved frames and a voice line from the [ACCEPTANCE] lighthouse film (#9), placed in
ComfyUI's input folder. Nothing in CineForge is changed. Clips go to ComfyUI/output/cineforge_feasibility/.

Before queueing, every node and model file is checked against ComfyUI's /object_info, so a missing model or a
renamed node is reported clearly instead of failing half-way. Ollama is asked to unload its models first (the GPU
coordinator's rule: never text and image/video engines on the GPU together).

Usage (Windows, conda env "cineforge", ComfyUI running):
    python -m tools.video_feasibility [--only motion|lipsync] [--comfy http://127.0.0.1:8188]
"""

import argparse
import json
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path

import httpx

NEG = ("blurry, distorted face, extra fingers, deformed hands, text, watermark, logo, static image, jitter, "
       "flicker, low quality")


def motion_graph(seed: int = 42) -> dict:
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "wan2.2_ti2v_5B_fp16.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "type": "wan", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "wan2.2_vae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": (
            "Stormy sea at dusk. Heavy waves roll in and crash against the black rocks below a white lighthouse, "
            "white spray bursts upward, dark clouds drift across the sky, the lighthouse lamp glows. Slow cinematic "
            "camera push-in. Realistic water motion.")}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": NEG}},
        "6": {"class_type": "LoadImage", "inputs": {"image": "cf_feas_motion.png"}},
        "7": {"class_type": "Wan22ImageToVideoLatent", "inputs": {"vae": ["3", 0], "width": 1280, "height": 704,
                                                               "length": 73, "batch_size": 1, "start_image": ["6", 0]}},
        "8": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["1", 0], "shift": 8.0}},
        "9": {"class_type": "KSampler", "inputs": {"model": ["8", 0], "seed": seed, "steps": 20, "cfg": 5.0,
                                                 "sampler_name": "uni_pc", "scheduler": "simple", "denoise": 1.0,
                                                 "positive": ["4", 0], "negative": ["5", 0], "latent_image": ["7", 0]}},
        "10": {"class_type": "VAEDecode", "inputs": {"samples": ["9", 0], "vae": ["3", 0]}},
        "11": {"class_type": "CreateVideo", "inputs": {"images": ["10", 0], "fps": 24.0}},
        "12": {"class_type": "SaveVideo", "inputs": {"video": ["11", 0], "filename_prefix": "cineforge_feasibility/motion",
                                                   "format": "auto", "codec": "auto"}},
    }


def lipsync_graph(seed: int = 20) -> dict:
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "wan2.2_s2v_14B_fp8_scaled.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "strength_model": 1.0,
                                                            "lora_name": "wan2.2_t2v_lightx2v_4steps_lora_v1.1_high_noise.safetensors"}},
        "3": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["2", 0], "shift": 8.0}},
        "4": {"class_type": "CLIPLoader", "inputs": {"clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "type": "wan", "device": "default"}},
        "5": {"class_type": "VAELoader", "inputs": {"vae_name": "wan_2.1_vae.safetensors"}},
        "6": {"class_type": "AudioEncoderLoader", "inputs": {"audio_encoder_name": "wav2vec2_large_english_fp16.safetensors"}},
        "7": {"class_type": "LoadAudio", "inputs": {"audio": "cf_feas_line.wav"}},
        "8": {"class_type": "AudioEncoderEncode", "inputs": {"audio_encoder": ["6", 0], "audio": ["7", 0]}},
        "9": {"class_type": "LoadImage", "inputs": {"image": "cf_feas_face.png"}},
        "10": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["4", 0], "text": (
            "An elderly lighthouse keeper with grey hair and a red scarf speaks softly and warmly, his lips moving "
            "with the words, small natural head movements, eyes blinking, wind moving his hair. The lighthouse "
            "behind him. Cinematic, realistic.")}},
        "11": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["4", 0], "text": NEG}},
        "12": {"class_type": "WanSoundImageToVideo", "inputs": {"positive": ["10", 0], "negative": ["11", 0], "vae": ["5", 0],
                                                              "width": 832, "height": 480, "length": 77, "batch_size": 1,
                                                              "audio_encoder_output": ["8", 0], "ref_image": ["9", 0]}},
        "13": {"class_type": "KSampler", "inputs": {"model": ["3", 0], "seed": seed, "steps": 4, "cfg": 1.0,
                                                  "sampler_name": "uni_pc", "scheduler": "simple", "denoise": 1.0,
                                                  "positive": ["12", 0], "negative": ["12", 1], "latent_image": ["12", 2]}},
        "14": {"class_type": "VAEDecode", "inputs": {"samples": ["13", 0], "vae": ["5", 0]}},
        "15": {"class_type": "CreateVideo", "inputs": {"images": ["14", 0], "fps": 16.0, "audio": ["7", 0]}},
        "16": {"class_type": "SaveVideo", "inputs": {"video": ["15", 0], "filename_prefix": "cineforge_feasibility/lipsync",
                                                   "format": "auto", "codec": "auto"}},
    }


JOBS = {"motion": motion_graph, "lipsync": lipsync_graph}


def check_and_fill(graph: dict, info: dict) -> list[str]:
    """Check every node and widget value against ComfyUI's /object_info; fill required widgets the graph leaves out
    with ComfyUI's own default. Returns the problems found (empty = ready to queue)."""
    problems = []
    for nid, node in graph.items():
        spec = info.get(node["class_type"])
        if spec is None:
            problems.append(f"node {nid}: ComfyUI has no '{node['class_type']}' node (update ComfyUI?)")
            continue
        required = (spec.get("input") or {}).get("required") or {}
        for name, definition in required.items():
            kind = definition[0] if isinstance(definition, (list, tuple)) and definition else definition
            opts = definition[1] if isinstance(definition, (list, tuple)) and len(definition) > 1 and isinstance(definition[1], dict) else {}
            if isinstance(kind, dict) and "options" in kind:          # combo given as a dict
                kind = kind["options"]
            elif kind == "COMBO" and isinstance(opts.get("options"), list):   # newer ComfyUI: ["COMBO", {"options": [...]}]
                kind = opts["options"]
            if name not in node["inputs"]:
                if isinstance(kind, list) and kind:
                    node["inputs"][name] = kind[0]
                elif "default" in opts:
                    node["inputs"][name] = opts["default"]
                elif isinstance(kind, str) and kind.isupper():
                    problems.append(f"node {nid} ({node['class_type']}): input '{name}' ({kind}) is not connected")
                continue
            value = node["inputs"][name]
            if isinstance(kind, list) and not isinstance(value, list) and value not in kind:
                problems.append(f"node {nid} ({node['class_type']}): '{value}' is not available for '{name}'"
                                + (" - model file missing? Run download-video-models.ps1 and restart ComfyUI"
                                   if str(value).endswith(".safetensors") else
                                   " - input file missing in ComfyUI/input" if "cf_feas" in str(value) else ""))
    return problems


class VramSampler:
    """Peak GPU memory (nvidia-smi) while a job runs."""

    def __init__(self):
        self.exe = shutil.which("nvidia-smi")
        self.peak, self.samples, self._stop = 0, [], threading.Event()

    def read(self) -> int | None:
        if not self.exe:
            return None
        try:
            out = subprocess.run([self.exe, "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
            return int(out.stdout.strip().splitlines()[0])
        except Exception:  # noqa: BLE001 - a reading is optional
            return None

    def _run(self):
        while not self._stop.is_set():
            v = self.read()
            if v is not None:
                self.peak = max(self.peak, v)
                self.samples.append(v)
            self._stop.wait(2)

    def __enter__(self):
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._t.join(timeout=5)


def unload_ollama(base="http://127.0.0.1:11434") -> list[str]:
    try:
        loaded = [m["name"] for m in httpx.get(f"{base}/api/ps", timeout=5).json().get("models", [])]
        for name in loaded:
            httpx.post(f"{base}/api/generate", json={"model": name, "keep_alive": 0}, timeout=60)
        return loaded
    except Exception:  # noqa: BLE001 - Ollama may simply not be running
        return []


def run_job(client: httpx.Client, name: str, graph: dict, max_minutes: int, log=print) -> dict:
    pid = client.post("/prompt", json={"prompt": graph, "client_id": str(uuid.uuid4())})
    if pid.status_code != 200:
        return {"job": name, "status": "rejected", "error": pid.text[:2000]}
    prompt_id = pid.json()["prompt_id"]
    start = time.monotonic()
    with VramSampler() as vram:
        while True:
            time.sleep(5)
            h = client.get(f"/history/{prompt_id}").json().get(prompt_id)
            elapsed = time.monotonic() - start
            if h:
                break
            if elapsed > max_minutes * 60:
                client.post("/interrupt")
                return {"job": name, "status": "timeout", "minutes": round(elapsed / 60, 1)}
            if int(elapsed) % 60 < 5:
                log(f"  {name}: {elapsed / 60:.0f} min, GPU {vram.peak} MiB peak so far")
    status = (h.get("status") or {}).get("status_str")
    files = [f"{v.get('subfolder', '')}/{v['filename']}" for out in (h.get("outputs") or {}).values()
             for key in ("images", "videos", "gifs", "files") for v in out.get(key, []) if isinstance(v, dict) and "filename" in v]
    messages = [m for m in (h.get("status") or {}).get("messages", []) if m and m[0] == "execution_error"]
    return {"job": name, "status": "succeeded" if status == "success" else (status or "unknown"),
            "minutes": round((time.monotonic() - start) / 60, 1), "vram_peak_mib": vram.peak or None,
            "outputs": files, "error": (messages[0][1].get("exception_message") if messages else None)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--comfy", default="http://127.0.0.1:8188")
    ap.add_argument("--only", choices=sorted(JOBS))
    ap.add_argument("--max-minutes", type=int, default=90, help="per job")
    ap.add_argument("--out", default="data/test_output/video_feasibility")
    ap.add_argument("--check", action="store_true", help="only check nodes and model files, queue nothing")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    report = {"started": time.strftime("%Y-%m-%dT%H:%M:%S"), "comfy": args.comfy, "jobs": []}
    with httpx.Client(base_url=args.comfy, timeout=60) as client:
        try:
            stats = client.get("/system_stats").json()
        except httpx.HTTPError:
            raise SystemExit(f"ComfyUI is not reachable at {args.comfy}. Start it with start-comfyui.ps1 first.")
        report["comfyui"] = (stats.get("system") or {}).get("comfyui_version")
        report["gpu"] = [{"name": d.get("name"), "vram_total_mib": int((d.get("vram_total") or 0) / 2**20)}
                         for d in stats.get("devices", [])]
        info = client.get("/object_info").json()
        names = [args.only] if args.only else list(JOBS)
        graphs = {n: JOBS[n]() for n in names}
        problems = {n: check_and_fill(g, info) for n, g in graphs.items()}
        for n, p in problems.items():
            print(f"{n}: " + ("ready" if not p else "NOT READY\n  - " + "\n  - ".join(p)))
        report["preflight"] = problems
        if args.check or any(problems.values()):
            (out / "preflight.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            raise SystemExit(0 if args.check and not any(problems.values()) else 2)
        report["ollama_unloaded"] = unload_ollama()
        for n, g in graphs.items():
            print(f"\n=== {n} ({time.strftime('%H:%M:%S')}) ===")
            result = run_job(client, n, g, args.max_minutes)
            print(json.dumps(result, indent=2))
            report["jobs"].append(result)
    report["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    path = out / f"feasibility_{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nReport: {path}\nClips: ComfyUI/output/cineforge_feasibility/")


if __name__ == "__main__":
    main()
