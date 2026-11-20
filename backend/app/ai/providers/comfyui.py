"""
ComfyUI image-generation provider.

Sprint 2 registers ComfyUI in the shared provider registry and reports
its health and GPU memory. Prompt submission (API-format workflows,
job polling, output registration) arrives with the Image Generation
Engine in Sprint 5.
"""

import httpx

from app.ai.base import BaseProvider


class ComfyUIProvider(BaseProvider):
    kind = "comfyui"

    def health(self) -> dict:
        try:
            with httpx.Client(base_url=self.base_url, timeout=3, transport=self._transport) as client:
                response = client.get("/system_stats")
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            return {"status": "offline", "detail": f"ComfyUI is not reachable at {self.base_url} ({type(exc).__name__})."}

        devices = data.get("devices") or []
        return {
            "status": "online",
            "version": (data.get("system") or {}).get("comfyui_version"),
            "devices": [
                {
                    "name": d.get("name"),
                    "vram_total_bytes": d.get("vram_total"),
                    "vram_free_bytes": d.get("vram_free"),
                }
                for d in devices
            ],
        }
