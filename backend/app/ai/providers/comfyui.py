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
"""

import time
import uuid

import httpx

from app.ai.base import BaseProvider, ProviderError, ProviderTimeoutError, ProviderUnavailableError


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
        try:
            data = self._call("GET", "/system_stats", timeout=3).json()
        except ProviderError as exc:
            return {"status": "offline", "detail": exc.message}
        return {
            "status": "online",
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
        return list(spec[0]) if spec and isinstance(spec[0], list) else []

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
        missing = [f for f, have in ((ref["ipadapter_model"], adapters), (ref["clip_vision_model"], encoders))
                   if f not in have]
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
            return graph
        if len(reference_names or []) != len(refs):
            raise ProviderError("Reference images were not uploaded to ComfyUI.")
        ref = settings.get("reference") or {}
        graph["20"] = {"class_type": "IPAdapterModelLoader", "inputs": {"ipadapter_file": ref["ipadapter_model"]}}
        graph["21"] = {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": ref["clip_vision_model"]}}
        model = ["4", 0]
        for i, (r, name) in enumerate(zip(refs, reference_names)):
            load, apply = str(30 + 2 * i), str(31 + 2 * i)
            graph[load] = {"class_type": "LoadImage", "inputs": {"image": name}}
            graph[apply] = {"class_type": "IPAdapterAdvanced", "inputs": {
                "model": model, "ipadapter": ["20", 0], "image": [load, 0], "clip_vision": ["21", 0],
                "weight": float(r["weight"]), "weight_type": ref.get("weight_type", "linear"),
                "combine_embeds": "concat", "start_at": float(ref.get("start_at", 0.0)),
                "end_at": float(ref.get("end_at", 1.0)), "embeds_scaling": ref.get("embeds_scaling", "V only"),
            }}
            model = [apply, 0]
        graph["3"]["inputs"]["model"] = model
        return graph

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
        }
