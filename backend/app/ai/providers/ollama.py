import json
import re
import time

import httpx

from app.ai.base import (
    BaseProvider,
    ChatMessage,
    GenerationResult,
    InvalidOutputError,
    ModelNotFoundError,
    ProviderError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)

_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL)
DEFAULT_NUM_PREDICT = 4096


def parse_json_output(text: str):
    """Parse model JSON output, tolerating a leading <think> block or ``` fences."""
    cleaned = _THINK_BLOCK.sub("", text).strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise InvalidOutputError(f"The model did not return valid JSON ({exc.msg} at char {exc.pos}).") from exc


class OllamaProvider(BaseProvider):
    """Ollama native API (http://127.0.0.1:11434)."""

    kind = "ollama"

    def _client(self, timeout: float | None = None) -> httpx.Client:
        return httpx.Client(
            base_url=self.base_url,
            timeout=timeout or self.timeout_seconds,
            transport=self._transport,
        )

    def _request(self, method: str, path: str, *, timeout: float | None = None, **kwargs) -> dict:
        try:
            with self._client(timeout) as client:
                response = client.request(method, path, **kwargs)
        except httpx.ConnectError as exc:
            raise ProviderUnavailableError(
                f"Ollama is not reachable at {self.base_url}. Start Ollama and try again.",
                retryable=True,
            ) from exc
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(
                f"Ollama did not respond within {timeout or self.timeout_seconds:.0f}s.",
                retryable=True,
            ) from exc

        if response.status_code == 404:
            detail = _error_text(response)
            raise ModelNotFoundError(f"{detail}. Install it with: ollama pull <model>")
        if response.status_code >= 400:
            raise ProviderError(f"Ollama returned {response.status_code}: {_error_text(response)}")
        return response.json()

    def health(self) -> dict:
        try:
            data = self._request("GET", "/api/version", timeout=3)
            return {"status": "online", "version": data.get("version")}
        except ProviderError as exc:
            return {"status": "offline", "detail": exc.message}

    def list_models(self) -> list[str]:
        data = self._request("GET", "/api/tags", timeout=5)
        return [item["name"] for item in data.get("models", [])]

    def loaded_models(self) -> list[dict]:
        data = self._request("GET", "/api/ps", timeout=5)
        return [
            {
                "name": item.get("name"),
                "size_bytes": item.get("size"),
                "vram_bytes": item.get("size_vram"),
                "context_length": item.get("context_length"),
                "expires_at": item.get("expires_at"),
            }
            for item in data.get("models", [])
        ]

    def unload(self, model_name: str | None = None) -> list[str]:
        names = [model_name] if model_name else [m["name"] for m in self.loaded_models()]
        for name in names:
            self._request("POST", "/api/generate", json={"model": name, "keep_alive": 0}, timeout=30)
        return names

    def generate_text(
        self,
        model_name: str,
        messages: list[ChatMessage],
        *,
        json_schema: dict | None = None,
        options: dict | None = None,
        think: bool | None = None,
        keep_alive: str | None = None,
    ) -> GenerationResult:
        payload: dict = {
            "model": model_name,
            "messages": [
                {"role": m.role, "content": m.content, **({"images": m.images} if m.images else {})}
                for m in messages
            ],
            "stream": False,
        }
        options = dict(options or {})
        # Phase 8 (H-08): a generation is never unbounded. Without num_predict Ollama can loop until the
        # context is full (seen in Phase 7.2); fall back to the context size, or a safe default.
        options.setdefault("num_predict", int(options.get("num_ctx") or DEFAULT_NUM_PREDICT))
        payload["options"] = options
        if json_schema:
            payload["format"] = bounded_schema(json_schema)
        if think is not None:
            payload["think"] = think
        if keep_alive is not None:
            payload["keep_alive"] = keep_alive

        started = time.perf_counter()
        data = self._request("POST", "/api/chat", json=payload)
        elapsed = int((time.perf_counter() - started) * 1000)

        text = (data.get("message") or {}).get("content", "") or ""
        if json_schema and data.get("done_reason") == "length":
            raise InvalidOutputError(
                "The model ran out of room before finishing (context or output limit). "
                "Ask for less, or raise num_ctx for this model in config/ai_providers.json."
            )

        def ms(key: str) -> int | None:
            return int(data[key] / 1_000_000) if data.get(key) else None

        result = GenerationResult(
            text=_THINK_BLOCK.sub("", text).strip(),
            prompt_tokens=data.get("prompt_eval_count"),
            completion_tokens=data.get("eval_count"),
            duration_ms=int(data["total_duration"] / 1_000_000) if data.get("total_duration") else elapsed,
            load_ms=ms("load_duration"),
            generation_ms=ms("eval_duration"),
            provider_model=data.get("model", model_name),
        )
        if json_schema:
            result.data = parse_json_output(text)
        return result

    def embed(self, model_name: str, texts: list[str], *, options: dict | None = None) -> list[list[float]]:
        """Phase 11.8: text embeddings for document search. Runs on the CPU (num_gpu 0) unless the model's options
        say otherwise, so it never needs the GPU coordinator."""
        opts = {"num_gpu": 0, **(options or {})}
        data = self._request("POST", "/api/embed", json={"model": model_name, "input": texts, "options": opts,
                                                          "truncate": True})
        return [list(map(float, v)) for v in data.get("embeddings") or []]


def _error_text(response: httpx.Response) -> str:
    try:
        return response.json().get("error") or response.text
    except ValueError:
        return response.text[:300]


DEFAULT_MAX_ITEMS = 60


def bounded_schema(schema):
    """Copy of a JSON schema in which every array has maxItems.

    Constrained decoding follows the schema; an unbounded array lets a looping model append items until a
    timeout (Phase 7.2 live: one storyboard scene ran 600 s). Explicit limits are kept."""
    if isinstance(schema, list):
        return [bounded_schema(s) for s in schema]
    if not isinstance(schema, dict):
        return schema
    out = {k: bounded_schema(v) for k, v in schema.items()}
    if out.get("type") == "array" and "maxItems" not in out:
        out["maxItems"] = max(DEFAULT_MAX_ITEMS, int(out.get("minItems", 0)))
    return out
