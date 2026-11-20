"""
OpenAI-compatible chat API, as served locally by LM Studio
(http://127.0.0.1:1234/v1) and llama.cpp's llama-server
(http://127.0.0.1:8080/v1). Only local endpoints are allowed unless the
registry explicitly approves a remote provider.
"""

import time

import httpx

from app.ai.base import (
    BaseProvider,
    ChatMessage,
    GenerationResult,
    ModelNotFoundError,
    ProviderError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from app.ai.providers.ollama import parse_json_output


class OpenAICompatibleProvider(BaseProvider):
    kind = "openai_compatible"

    def __init__(self, *args, api_key: str | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        self._api_key = api_key

    def _request(self, method: str, path: str, *, timeout: float | None = None, **kwargs) -> dict:
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        try:
            with httpx.Client(
                base_url=self.base_url,
                timeout=timeout or self.timeout_seconds,
                transport=self._transport,
                headers=headers,
            ) as client:
                response = client.request(method, path, **kwargs)
        except httpx.ConnectError as exc:
            raise ProviderUnavailableError(
                f"No server is reachable at {self.base_url}.", retryable=True
            ) from exc
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("The model server timed out.", retryable=True) from exc

        if response.status_code == 404:
            raise ModelNotFoundError(f"Not found at {self.base_url}{path}: {response.text[:200]}")
        if response.status_code >= 400:
            raise ProviderError(f"Server returned {response.status_code}: {response.text[:300]}")
        return response.json()

    def health(self) -> dict:
        try:
            self._request("GET", "/models", timeout=3)
            return {"status": "online"}
        except ProviderError as exc:
            return {"status": "offline", "detail": exc.message}

    def list_models(self) -> list[str]:
        return [item["id"] for item in self._request("GET", "/models", timeout=5).get("data", [])]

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
        options = options or {}
        payload: dict = {
            "model": model_name,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
        }
        for key in ("temperature", "top_p", "max_tokens", "seed"):
            if key in options:
                payload[key] = options[key]
        if "num_predict" in options and "max_tokens" not in payload:
            payload["max_tokens"] = options["num_predict"]
        if json_schema:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "output", "schema": json_schema, "strict": True},
            }

        started = time.perf_counter()
        data = self._request("POST", "/chat/completions", json=payload)
        elapsed = int((time.perf_counter() - started) * 1000)

        choice = (data.get("choices") or [{}])[0]
        text = (choice.get("message") or {}).get("content", "") or ""
        usage = data.get("usage") or {}
        result = GenerationResult(
            text=text.strip(),
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            duration_ms=elapsed,
            provider_model=data.get("model", model_name),
        )
        if json_schema:
            result.data = parse_json_output(text)
        return result
