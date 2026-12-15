"""
ComfyUI image-generation provider (local, http://127.0.0.1:8188).

Uses ComfyUI's HTTP API only: POST /prompt (API-format graph), GET
/history/{id}, GET /view, GET /queue, GET /system_stats, POST /free.
The graph mirrors the manually verified CineForge_First_Image_Workflow
(checkpoint -> 2x CLIP text encode -> empty latent -> KSampler -> VAE
decode -> save), built from a provider-independent image_spec.

Reference images (Phase 7.1, B-26): when a spec carries `references`, each
reference image is uploaded to ComfyUI's input folder and applied with the
IPAdapter Plus custom node (ComfyUI_IPAdapter_plus) before the sampler. A spec
without references produces exactly the original graph.

Reference-graph cache reset (image-quality root cause, Dec 2026): ComfyUI caches every node's output between
prompts. ComfyUI_IPAdapter_plus (a0f451a) adds its attention patch to the patch object of the model coming from the
previous IPAdapter node (set_model_patch_replace -> Attn2Replace.add), and that object is shared with the cached
output of the upstream node. When a later IPAdapter node re-runs (a different reference image, weight or mask) while
an upstream IPAdapter node is served from the cache - the character's face is the first reference of almost every
shot - the new patch is appended to the cached one, so the adapters stack up from image to image: GPU memory grows by
about 0.8-1.6 GB per image and the pictures turn into distorted, then pure noise, output. Measured on the RTX 3060
by the maintainers' calibration tool (phases leak and replay; docs/release/IMAGE_QUALITY.md). Seed-only changes do not re-run the IPAdapter nodes and are
safe. So before a graph whose reference part differs from the previous graph sent to that ComfyUI, the provider
resets ComfyUI's cache (POST /free) and waits until the reset has been applied.
"""

import hashlib
import json
import threading
import time
import uuid

import httpx

from app.ai.base import BaseProvider, ProviderError, ProviderTimeoutError, ProviderUnavailableError


# the reference part of the last graph sent to each ComfyUI (base_url -> signature); "" = a graph without references
_LAST_REFERENCE_GRAPH: dict[str, str] = {}
# the checkpoint of the last graph sent to each ComfyUI (multi-model: a different checkpoint is loaded only after the
# previous one was unloaded, so two SDXL checkpoints never share the 12 GB card)
_LAST_CHECKPOINT: dict[str, str] = {}
_REFERENCE_LOCK = threading.Lock()
RESET_SETTLE_S = 10.0
RESET_MIN_WAIT_S = 1.0
RESET_LOADED_USED_BYTES = 4 * 1024 ** 3   # the card holds this much or more: the SDXL checkpoint is loaded
RESET_RELEASED_BYTES = 2 * 1024 ** 3      # free memory rose at least this much: the models were unloaded

# nodes whose outputs feed (or are) the IPAdapter chain; everything else (prompts, sampler, seed) may change freely
_REFERENCE_NODE_TYPES = {"CheckpointLoaderSimple", "IPAdapterModelLoader", "CLIPVisionLoader", "LoadImage",
                         "IPAdapterAdvanced", "SolidMask", "MaskComposite"}


def reference_signature(graph: dict) -> str:
    """Identity of a graph's reference (IPAdapter) part; '' when the graph applies no reference."""
    if not any(n.get("class_type") == "IPAdapterAdvanced" for n in graph.values()):
        return ""
    part = {k: n for k, n in sorted(graph.items()) if n.get("class_type") in _REFERENCE_NODE_TYPES}
    return hashlib.sha256(json.dumps(part, sort_keys=True).encode()).hexdigest()


def forget_reference_graphs() -> None:
    """ComfyUI was (re)started or freed elsewhere: the next reference graph resets the cache again."""
    with _REFERENCE_LOCK:
        _LAST_REFERENCE_GRAPH.clear()
        _LAST_CHECKPOINT.clear()


class ComfyUIProvider(BaseProvider):
    kind = "comfyui"

    def _client(self, timeout: float = 10) -> httpx.Client:
        return httpx.Client(base_url=self.base_url, timeout=timeout, transport=self._transport)

    def _call(self, method: str, path: str, timeout: float = 10, **kwargs) -> httpx.Response:
        try:
            with self._client(timeout) as client:
                response = client.request(method, path, **kwargs)
        except httpx.ConnectError as exc:
            raise ProviderUnavailableError(
                f"ComfyUI is not reachable at {self.base_url}. Start ComfyUI and try again.", retryable=True
            ) from exc
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("ComfyUI did not respond in time.", retryable=True) from exc
        if response.status_code >= 400:
            raise ProviderError(f"ComfyUI returned {response.status_code}: {response.text[:400]}")
        return response

    # ------------------------------------------------------------ status

    def health(self) -> dict:
        from app.ai import comfyui_runtime as rt
        try:
            data = self._call("GET", "/system_stats", timeout=3).json()
        except ProviderError as exc:
            st = rt.status(check=False)
            if st["state"] in (rt.STARTING, rt.FAILED):   # Cinesaturn is starting it, or the start failed
                return {"status": st["state"], "detail": st.get("error") or st.get("detail"), "managed": st.get("managed"),
                        "log_tail": st.get("log_tail")}
            return {"status": "offline", "detail": st.get("detail") if st.get("detail") and st["detail"] != "Not started yet."
                    else exc.message}
        return {
            "status": "online",
            "managed": bool(rt.status(check=False).get("managed")),
            "version": (data.get("system") or {}).get("comfyui_version"),
            "devices": [
                {"name": d.get("name"), "vram_total_bytes": d.get("vram_total"), "vram_free_bytes": d.get("vram_free")}
                for d in data.get("devices") or []
            ],
        }

    def gpu_reading(self) -> dict:
        """What ComfyUI's process holds right now. Offline -> holds nothing."""
        try:
            stats = self._call("GET", "/system_stats", timeout=3).json()
            queue = self._call("GET", "/queue", timeout=3).json()
        except ProviderError:
            return {"online": False}
        cuda = next((d for d in stats.get("devices") or [] if d.get("type") == "cuda"), None) or \
            ((stats.get("devices") or [{}])[0])
        return {
            "online": True,
            "vram_total": cuda.get("vram_total", 0),
            "vram_free": cuda.get("vram_free", 0),
            "torch_vram_total": cuda.get("torch_vram_total", 0),
            "torch_vram_free": cuda.get("torch_vram_free", 0),
            "queue_running": len(queue.get("queue_running") or []),
            "queue_pending": len(queue.get("queue_pending") or []),
        }

    def list_models(self) -> list[str]:
        data = self._call("GET", "/object_info/CheckpointLoaderSimple", timeout=10).json()
        info = data.get("CheckpointLoaderSimple", {}).get("input", {}).get("required", {}).get("ckpt_name", [[]])
        return list(info[0]) if info and isinstance(info[0], list) else []

    def free(self) -> None:
        """Request unload. ComfyUI applies it asynchronously; callers must verify with gpu_reading()."""
        try:
            self._call("POST", "/free", json={"unload_models": True, "free_memory": True}, timeout=10)
        except ProviderUnavailableError:
            pass  # offline holds nothing
        with _REFERENCE_LOCK:
            _LAST_REFERENCE_GRAPH[self.base_url] = ""   # cache cleared: the next graph starts from scratch
            _LAST_CHECKPOINT.pop(self.base_url, None)    # models unloaded

    def reset_cache(self, sleep=time.sleep, settle: float = RESET_SETTLE_S) -> dict:
        """Clear ComfyUI's node cache and unload its models, and wait until ComfyUI has applied it.

        ComfyUI applies /free between prompts, so a prompt sent too early would still run on the stale cache.
        Proof of the reset: the queue is idle and, when a model was loaded, the card's free memory came back
        (ComfyUI's own torch counter is not reliable under cudaMallocAsync, so the device reading is used)."""
        before = self.gpu_reading()
        if not before.get("online"):
            raise ProviderUnavailableError(f"ComfyUI is not reachable at {self.base_url}. Start ComfyUI and try again.")
        loaded = before.get("vram_total", 0) - before.get("vram_free", 0) > RESET_LOADED_USED_BYTES
        self._call("POST", "/free", json={"unload_models": True, "free_memory": True}, timeout=10)
        started = time.monotonic()
        sleep(RESET_MIN_WAIT_S)
        while True:
            reading = self.gpu_reading()
            idle = reading.get("online") and not reading.get("queue_running") and not reading.get("queue_pending")
            released = reading.get("vram_free", 0) - before.get("vram_free", 0) >= RESET_RELEASED_BYTES
            waited = time.monotonic() - started
            if idle and (not loaded or released):
                break
            if idle and waited >= settle:
                # ComfyUI applies the reset as soon as its worker is idle; memory held by another program can keep
                # the reading from rising. Recorded, not hidden.
                break
            if waited >= 3 * settle:
                raise ProviderError("ComfyUI did not clear its memory before the next image. Try again; if it "
                                    "repeats, restart ComfyUI from Settings.", code="cache_reset_timeout")
            sleep(0.5)
        mib = 1024 * 1024
        return {"waited_ms": int((time.monotonic() - started) * 1000), "model_was_loaded": bool(loaded),
                "release_confirmed": bool(not loaded or released),
                "vram_free_before_mib": before.get("vram_free", 0) // mib,
                "vram_free_after_mib": reading.get("vram_free", 0) // mib}

    def prepare_reference_graph(self, graph: dict, sleep=time.sleep) -> dict | None:
        """Reset ComfyUI's cache when this graph's reference part differs from the previous graph's (see module doc).
        Returns what the reset measured, or None when no reset was needed."""
        signature = reference_signature(graph)
        checkpoint = ((graph.get("4") or {}).get("inputs") or {}).get("ckpt_name")
        with _REFERENCE_LOCK:
            previous = _LAST_REFERENCE_GRAPH.get(self.base_url)
            needed = bool(signature) and signature != previous
            # model switch: unload the previous checkpoint before the next one is loaded (also when no reference)
            previous_checkpoint = _LAST_CHECKPOINT.get(self.base_url)
            switch = bool(checkpoint) and previous_checkpoint is not None and checkpoint != previous_checkpoint
            if needed or switch:
                result = self.reset_cache(sleep=sleep)
                result["reason"] = "model switch" if switch else "reference change"
                if switch:
                    result["previous_checkpoint"] = previous_checkpoint
            _LAST_REFERENCE_GRAPH[self.base_url] = signature
            if checkpoint:
                _LAST_CHECKPOINT[self.base_url] = checkpoint
        return result if (needed or switch) else None

    def unload(self, model_name: str | None = None) -> list[str]:
        self.free()
        return ["comfyui"]

    # ------------------------------------------------------------ reference images

    def _choices(self, node: str, field: str) -> list[str] | None:
        """Options ComfyUI offers for a node input, or None when the node is not installed."""
        data = self._call("GET", f"/object_info/{node}", timeout=10).json()
        info = (data.get(node) or {}).get("input", {})
        if not info:
            return None
        spec = {**info.get("required", {}), **info.get("optional", {})}.get(field, [[]])
        if spec and isinstance(spec[0], list):
            return list(spec[0])
        # newer ComfyUI built-in nodes: ["COMBO", {"options": [...]}]
        if spec and spec[0] == "COMBO" and len(spec) > 1 and isinstance(spec[1], dict):
            return list(spec[1].get("options") or [])
        return []

    def reference_support(self, settings: dict) -> str | None:
        """None when reference images can be used with these settings, otherwise the reason they cannot."""
        ref = settings.get("reference") or {}
        if not ref.get("ipadapter_model") or not ref.get("clip_vision_model"):
            return "Reference images are not configured for this image model (settings.reference in ai_providers.json)."
        try:
            if self._choices("IPAdapterAdvanced", "weight_type") is None:
                return ("The IPAdapter Plus nodes are not loaded in ComfyUI. Install custom_nodes/ComfyUI_IPAdapter_plus "
                        "and restart ComfyUI.")
            adapters = self._choices("IPAdapterModelLoader", "ipadapter_file") or []
            encoders = self._choices("CLIPVisionLoader", "clip_name") or []
        except ProviderError as exc:
            return exc.message
        wanted = [(ref["ipadapter_model"], adapters), (ref["clip_vision_model"], encoders)]
        if (ref.get("face") or {}).get("ipadapter_model"):
            wanted.append((ref["face"]["ipadapter_model"], adapters))     # Phase 11: character faces
        missing = [f for f, have in wanted if f not in have]
        if missing:
            return f"ComfyUI cannot find {', '.join(missing)} (ai-engine/models/ipadapter and clip_vision). Restart ComfyUI after copying."
        return None

    def upload_reference(self, data: bytes, name: str) -> str:
        """Store a reference image in ComfyUI's input folder; returns the LoadImage name."""
        result = self._call("POST", "/upload/image", timeout=30,
                            files={"image": (name, data, "image/png")},
                            data={"overwrite": "true", "type": "input", "subfolder": "cineforge_refs"}).json()
        sub = result.get("subfolder") or ""
        return f"{sub}/{result['name']}" if sub else result["name"]

    # ------------------------------------------------------------ generation

    @staticmethod
    def build_graph(spec: dict, checkpoint: str, settings: dict, filename_prefix: str,
                    reference_names: list[str] | None = None) -> dict:
        graph = ComfyUIProvider._base_graph(spec, checkpoint, settings, filename_prefix)
        refs = spec.get("references") or []
        if not refs:
            return ComfyUIProvider._hires(graph, spec, settings)
        if len(reference_names or []) != len(refs):
            raise ProviderError("Reference images were not uploaded to ComfyUI.")
        ref = settings.get("reference") or {}
        face = ref.get("face") or {}
        graph["20"] = {"class_type": "IPAdapterModelLoader", "inputs": {"ipadapter_file": ref["ipadapter_model"]}}
        graph["21"] = {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": ref["clip_vision_model"]}}
        if any(r.get("adapter") == "face" for r in refs):
            graph["22"] = {"class_type": "IPAdapterModelLoader", "inputs": {"ipadapter_file": face["ipadapter_model"]}}
        model = ["4", 0]
        for i, (r, name) in enumerate(zip(refs, reference_names)):
            load, apply = str(30 + 2 * i), str(31 + 2 * i)
            is_face = r.get("adapter") == "face"
            graph[load] = {"class_type": "LoadImage", "inputs": {"image": name}}
            graph[apply] = {"class_type": "IPAdapterAdvanced", "inputs": {
                "model": model, "ipadapter": ["22" if is_face else "20", 0], "image": [load, 0],
                "clip_vision": ["21", 0], "weight": float(r["weight"]),
                "weight_type": (face if is_face else ref).get("weight_type", "linear"),
                "combine_embeds": "concat",
                "start_at": float(r.get("start_at", (face if is_face else ref).get("start_at", 0.0))),
                "end_at": float(r.get("end_at", (face if is_face else ref).get("end_at", 1.0))),
                "embeds_scaling": ref.get("embeds_scaling", "V only"),
            }}
            if r.get("mask"):
                graph[apply]["inputs"]["attn_mask"] = ComfyUIProvider._band_mask(graph, i, r["mask"], spec)
            model = [apply, 0]
        graph["3"]["inputs"]["model"] = model
        return ComfyUIProvider._hires(graph, spec, settings)

    @staticmethod
    def _hires(graph: dict, spec: dict, settings: dict) -> dict:
        """High Quality profile: a second, partial-denoise pass on a 1.5x upscaled latent (built-in ComfyUI nodes
        only, no extra models). The second pass uses the same (reference-conditioned) model and prompts."""
        hires = settings.get("hires") or {}
        if not hires:
            return graph
        graph["10"] = {"class_type": "LatentUpscaleBy", "inputs": {
            "samples": ["3", 0], "upscale_method": hires.get("method", "bislerp"), "scale_by": float(hires.get("scale", 1.5))}}
        first = graph["3"]["inputs"]
        graph["11"] = {"class_type": "KSampler", "inputs": {
            **first, "seed": int(spec["seed"]) + 1, "steps": int(hires.get("steps", 20)),
            "denoise": float(hires.get("denoise", 0.45)), "latent_image": ["10", 0]}}
        graph["8"]["inputs"]["samples"] = ["11", 0]
        return graph

    @staticmethod
    def _band_mask(graph: dict, i: int, mask: dict, spec: dict) -> list:
        """A vertical band of the frame (left to right) for one character's face reference, with a soft overlap."""
        width, height = int(spec["width"]), int(spec["height"])
        n, k = max(1, int(mask["of"])), int(mask["index"])
        band = width / n
        overlap = int(band * 0.12)
        x0 = max(0, int(k * band) - overlap)
        x1 = min(width, int((k + 1) * band) + overlap)
        base, fill, comp = str(60 + 3 * i), str(61 + 3 * i), str(62 + 3 * i)
        graph[base] = {"class_type": "SolidMask", "inputs": {"value": 0.0, "width": width, "height": height}}
        graph[fill] = {"class_type": "SolidMask", "inputs": {"value": 1.0, "width": x1 - x0, "height": height}}
        graph[comp] = {"class_type": "MaskComposite", "inputs": {"destination": [base, 0], "source": [fill, 0],
                                                                 "x": x0, "y": 0, "operation": "add"}}
        return [comp, 0]

    @staticmethod
    def _base_graph(spec: dict, checkpoint: str, settings: dict, filename_prefix: str) -> dict:
        return {
            "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": checkpoint}},
            "6": {"class_type": "CLIPTextEncode", "inputs": {"text": spec["prompt"], "clip": ["4", 1]}},
            "7": {"class_type": "CLIPTextEncode", "inputs": {"text": spec.get("negative_prompt", ""), "clip": ["4", 1]}},
            "5": {"class_type": "EmptyLatentImage",
                  "inputs": {"width": spec["width"], "height": spec["height"], "batch_size": 1}},
            "3": {"class_type": "KSampler", "inputs": {
                "seed": spec["seed"], "steps": settings.get("steps", 30), "cfg": settings.get("cfg", 4.5),
                "sampler_name": settings.get("sampler", "dpmpp_2m"), "scheduler": settings.get("scheduler", "karras"),
                "denoise": 1.0, "model": ["4", 0], "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["5", 0],
            }},
            "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
            "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": filename_prefix, "images": ["8", 0]}},
        }

    def generate_image(self, spec: dict, checkpoint: str, settings: dict, filename_prefix: str,
                       timeout: float | None = None, poll: float = 1.0, sleep=time.sleep,
                       reference_images: list[bytes] | None = None) -> dict:
        """Submit, wait, download. Returns {"image": bytes, "prompt_id", "filename", "duration_ms"}."""
        names = [self.upload_reference(data, f"ref_{r['sha256'][:16]}.png")
                 for r, data in zip(spec.get("references") or [], reference_images or [])]
        graph = self.build_graph(spec, checkpoint, settings, filename_prefix, names)
        started = time.perf_counter()
        reset = self.prepare_reference_graph(graph, sleep=sleep)
        submitted = self._call("POST", "/prompt", json={"prompt": graph, "client_id": f"cineforge-{uuid.uuid4()}"},
                               timeout=30).json()
        if submitted.get("node_errors"):
            raise ProviderError(f"ComfyUI rejected the workflow: {str(submitted['node_errors'])[:400]}")
        prompt_id = submitted["prompt_id"]

        deadline = time.monotonic() + (timeout or self.timeout_seconds)
        while True:
            history = self._call("GET", f"/history/{prompt_id}", timeout=10).json().get(prompt_id)
            if history:
                status = history.get("status") or {}
                if status.get("status_str") == "error":
                    messages = [m for m in status.get("messages", []) if m and m[0] == "execution_error"]
                    detail = messages[0][1].get("exception_message") if messages else "execution error"
                    raise ProviderError(f"ComfyUI failed to generate the image: {str(detail)[:400]}")
                images = [img for out in (history.get("outputs") or {}).values() for img in out.get("images", [])]
                if images:
                    break
            if time.monotonic() > deadline:
                raise ProviderTimeoutError("ComfyUI did not finish the image in time.")
            sleep(poll)

        image = images[0]
        data = self._call("GET", "/view", timeout=60, params={
            "filename": image["filename"], "subfolder": image.get("subfolder", ""), "type": image.get("type", "output"),
        }).content
        return {
            "image": data,
            "prompt_id": prompt_id,
            "filename": image["filename"],
            "duration_ms": int((time.perf_counter() - started) * 1000),
            "cache_reset": reset,
            "graph": graph,
        }

    # ------------------------------------------------------------ upscaling (Poster & Banner Studio)
    # ComfyUI's built-in UpscaleModelLoader + ImageUpscaleWithModel (tiled automatically, spandrel loader). Verified
    # on the RTX 3060 with Real-ESRGAN x4plus: 832x1248 -> 3328x4992 in 14.3 s, 8.6 GB peak (Phase 0, Dec 2026).

    def upscale_models(self) -> list[str]:
        return self._choices("UpscaleModelLoader", "model_name") or []

    def upscale_image(self, data: bytes, model_name: str, filename_prefix: str, timeout: float | None = None,
                      poll: float = 1.0, sleep=time.sleep) -> dict:
        """Upscale one image with an upscale model. Returns {"image": bytes, "prompt_id", "duration_ms", "graph"}."""
        if model_name not in self.upscale_models():
            raise ProviderError(f"The upscale model {model_name} is not installed in ComfyUI's upscale_models folder.",
                                code="model_not_found")
        name = self.upload_reference(data, f"cf_up_{hashlib.sha256(data).hexdigest()[:16]}.png")
        graph = {
            "1": {"class_type": "LoadImage", "inputs": {"image": name}},
            "2": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": model_name}},
            "3": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["2", 0], "image": ["1", 0]}},
            "4": {"class_type": "SaveImage", "inputs": {"filename_prefix": filename_prefix, "images": ["3", 0]}},
        }
        started = time.perf_counter()
        submitted = self._call("POST", "/prompt", json={"prompt": graph, "client_id": f"cineforge-{uuid.uuid4()}"},
                               timeout=30).json()
        if submitted.get("node_errors"):
            raise ProviderError(f"ComfyUI rejected the upscale workflow: {str(submitted['node_errors'])[:400]}")
        prompt_id = submitted["prompt_id"]
        deadline = time.monotonic() + (timeout or self.timeout_seconds)
        while True:
            history = self._call("GET", f"/history/{prompt_id}", timeout=10).json().get(prompt_id)
            if history:
                status = history.get("status") or {}
                if status.get("status_str") == "error":
                    messages = [m for m in status.get("messages", []) if m and m[0] == "execution_error"]
                    detail = messages[0][1].get("exception_message") if messages else "execution error"
                    raise ProviderError(f"ComfyUI failed to upscale the image: {str(detail)[:400]}")
                images = [img for out in (history.get("outputs") or {}).values() for img in out.get("images", [])]
                if images:
                    break
            if time.monotonic() > deadline:
                raise ProviderTimeoutError("ComfyUI did not finish upscaling in time.")
            sleep(poll)
        image = images[0]
        out = self._call("GET", "/view", timeout=120, params={
            "filename": image["filename"], "subfolder": image.get("subfolder", ""), "type": image.get("type", "output"),
        }).content
        return {"image": out, "prompt_id": prompt_id, "duration_ms": int((time.perf_counter() - started) * 1000),
                "graph": graph}

    # ------------------------------------------------------------ video (Phase 11)
    # Graphs are the ones verified on the RTX 3060 in the Phase 11.1 feasibility test (Wan2.2 TI2V-5B movement,
    # Wan2.2 S2V-14B lip sync), built from a provider-independent video spec.

    VIDEO_NODES = {"movement": ["UNETLoader", "CLIPLoader", "VAELoader", "Wan22ImageToVideoLatent", "ModelSamplingSD3",
                                "CreateVideo", "SaveVideo"],
                   "lipsync": ["UNETLoader", "LoraLoaderModelOnly", "CLIPLoader", "VAELoader", "AudioEncoderLoader",
                               "AudioEncoderEncode", "LoadAudio", "WanSoundImageToVideo", "ModelSamplingSD3",
                               "CreateVideo", "SaveVideo"]}

    def video_support(self, mode: str, model_file: str, settings: dict) -> str | None:
        """None when ComfyUI can run this kind of clip, otherwise a reason a person can act on."""
        try:
            info = self._call("GET", "/object_info", timeout=30).json()
        except ProviderError as exc:
            return exc.message
        missing_nodes = [n for n in self.VIDEO_NODES[mode] if n not in info]
        if missing_nodes:
            return f"ComfyUI lacks the video nodes {', '.join(missing_nodes)}. Update ComfyUI (0.46 or newer)."

        def options(node, field):
            spec = {**info[node]["input"].get("required", {}), **info[node]["input"].get("optional", {})}.get(field, [[]])
            if spec and spec[0] == "COMBO" and isinstance(spec[1], dict):
                return list(spec[1].get("options") or [])
            return list(spec[0]) if spec and isinstance(spec[0], list) else []

        wanted = [("UNETLoader", "unet_name", model_file), ("CLIPLoader", "clip_name", settings["text_encoder"]),
                  ("VAELoader", "vae_name", settings["vae"])]
        if mode == "lipsync":
            wanted += [("AudioEncoderLoader", "audio_encoder_name", settings["audio_encoder"]),
                       ("LoraLoaderModelOnly", "lora_name", settings["lora"])]
        missing = [f for node, field, f in wanted if f not in options(node, field)]
        if missing:
            return (f"ComfyUI cannot find {', '.join(missing)}. Run scripts\\windows\\download-video-models.ps1, "
                    "then restart ComfyUI.")
        return None

    def upload_input(self, data: bytes, name: str, mime: str) -> str:
        """Store an image or audio file in ComfyUI's input folder (cineforge_video/); returns its loader name."""
        result = self._call("POST", "/upload/image", timeout=60, files={"image": (name, data, mime)},
                            data={"overwrite": "true", "type": "input", "subfolder": "cineforge_video"}).json()
        sub = result.get("subfolder") or ""
        return f"{sub}/{result['name']}" if sub else result["name"]

    @staticmethod
    def video_graph(spec: dict, model_file: str, settings: dict, image_name: str, filename_prefix: str,
                    audio_name: str | None = None) -> dict:
        s = settings
        common = {
            "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": s["text_encoder"], "type": "wan", "device": "default"}},
            "3": {"class_type": "VAELoader", "inputs": {"vae_name": s["vae"]}},
            "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": spec["prompt"]}},
            "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": spec.get("negative_prompt", "")}},
            "6": {"class_type": "LoadImage", "inputs": {"image": image_name}},
            "10": {"class_type": "VAEDecode", "inputs": {"samples": ["9", 0], "vae": ["3", 0]}},
            "12": {"class_type": "SaveVideo", "inputs": {"video": ["11", 0], "filename_prefix": filename_prefix,
                                                       "format": "auto", "codec": "auto"}},
        }
        sampler = {"seed": spec["seed"], "steps": s["steps"], "cfg": s["cfg"], "sampler_name": s["sampler"],
                   "scheduler": s["scheduler"], "denoise": 1.0}
        if spec["mode"] == "movement":
            return {**common,
                    "1": {"class_type": "UNETLoader", "inputs": {"unet_name": model_file, "weight_dtype": "default"}},
                    "7": {"class_type": "Wan22ImageToVideoLatent", "inputs": {
                        "vae": ["3", 0], "width": spec["width"], "height": spec["height"], "length": spec["frames"],
                        "batch_size": 1, "start_image": ["6", 0]}},
                    "8": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["1", 0], "shift": s["shift"]}},
                    "9": {"class_type": "KSampler", "inputs": {**sampler, "model": ["8", 0], "positive": ["4", 0],
                                                             "negative": ["5", 0], "latent_image": ["7", 0]}},
                    "11": {"class_type": "CreateVideo", "inputs": {"images": ["10", 0], "fps": float(spec["fps"])}}}
        if not audio_name:
            raise ProviderError("A lip-sync clip needs its speech line.")
        return {**common,
                "1": {"class_type": "UNETLoader", "inputs": {"unet_name": model_file, "weight_dtype": "default"}},
                "13": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": s["lora"],
                                                                     "strength_model": 1.0}},
                "8": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["13", 0], "shift": s["shift"]}},
                "14": {"class_type": "AudioEncoderLoader", "inputs": {"audio_encoder_name": s["audio_encoder"]}},
                "15": {"class_type": "LoadAudio", "inputs": {"audio": audio_name}},
                "16": {"class_type": "AudioEncoderEncode", "inputs": {"audio_encoder": ["14", 0], "audio": ["15", 0]}},
                "7": {"class_type": "WanSoundImageToVideo", "inputs": {
                    "positive": ["4", 0], "negative": ["5", 0], "vae": ["3", 0], "width": spec["width"],
                    "height": spec["height"], "length": spec["frames"], "batch_size": 1,
                    "audio_encoder_output": ["16", 0], "ref_image": ["6", 0]}},
                "9": {"class_type": "KSampler", "inputs": {**sampler, "model": ["8", 0], "positive": ["7", 0],
                                                         "negative": ["7", 1], "latent_image": ["7", 2]}},
                "11": {"class_type": "CreateVideo", "inputs": {"images": ["10", 0], "fps": float(spec["fps"])}}}

    def generate_video(self, spec: dict, model_file: str, settings: dict, image: bytes, filename_prefix: str,
                       audio: bytes | None = None, timeout: float | None = None, poll: float = 5.0,
                       sleep=time.sleep) -> dict:
        """Upload the frame (and speech), run the graph, download the clip. Returns {"video": bytes, ...}."""
        key = spec["source_image"]["sha256"][:16]
        image_name = self.upload_input(image, f"frame_{key}.png", "image/png")
        audio_name = self.upload_input(audio, f"line_{spec['speech']['sha256'][:16]}.wav", "audio/wav") \
            if spec["mode"] == "lipsync" and audio is not None else None
        graph = self.video_graph(spec, model_file, settings, image_name, filename_prefix, audio_name)
        started = time.perf_counter()
        submitted = self._call("POST", "/prompt", json={"prompt": graph, "client_id": f"cineforge-{uuid.uuid4()}"},
                               timeout=60).json()
        if submitted.get("node_errors"):
            raise ProviderError(f"ComfyUI rejected the video workflow: {str(submitted['node_errors'])[:400]}")
        prompt_id = submitted["prompt_id"]
        deadline = time.monotonic() + (timeout or max(self.timeout_seconds, 7200))
        while True:
            history = self._call("GET", f"/history/{prompt_id}", timeout=30).json().get(prompt_id)
            if history:
                status = history.get("status") or {}
                if status.get("status_str") == "error":
                    messages = [m for m in status.get("messages", []) if m and m[0] == "execution_error"]
                    detail = messages[0][1].get("exception_message") if messages else "execution error"
                    raise ProviderError(f"ComfyUI failed to generate the clip: {str(detail)[:400]}")
                files = [f for out in (history.get("outputs") or {}).values() for items in out.values()
                         if isinstance(items, list) for f in items
                         if isinstance(f, dict) and str(f.get("filename", "")).lower().endswith((".mp4", ".webm", ".mov"))]
                if files:
                    break
                if status.get("completed"):
                    raise ProviderError("ComfyUI finished but saved no video file.")
            if time.monotonic() > deadline:
                raise ProviderTimeoutError("ComfyUI did not finish the clip in time.")
            sleep(poll)
        f = files[0]
        data = self._call("GET", "/view", timeout=300, params={
            "filename": f["filename"], "subfolder": f.get("subfolder", ""), "type": f.get("type", "output")}).content
        return {"video": data, "prompt_id": prompt_id, "filename": f["filename"],
                "duration_ms": int((time.perf_counter() - started) * 1000)}
