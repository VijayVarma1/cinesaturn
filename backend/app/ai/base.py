"""
Provider-independent AI interfaces.

Engines (screenplay, storyboard, image, video, audio...) ask for a
*task*; the registry resolves the task to a model and the model to a
provider. No engine imports a specific provider or model name.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Capability(str, Enum):
    TEXT_GENERATION = "text_generation"
    STRUCTURED_OUTPUT = "structured_output"
    REASONING = "reasoning"
    VISION = "vision"
    IMAGE_GENERATION = "image_generation"
    VIDEO_GENERATION = "video_generation"
    LIP_SYNC = "lip_sync"
    SPEECH_SYNTHESIS = "speech_synthesis"
    TEXT_EMBEDDING = "text_embedding"


TEXT_CAPABILITIES = {Capability.TEXT_GENERATION, Capability.STRUCTURED_OUTPUT, Capability.REASONING, Capability.VISION}


class ProviderError(Exception):
    """Base class. `code` is stable and safe to show; `message` explains."""

    code = "provider_error"

    def __init__(self, message: str, *, code: str | None = None, retryable: bool = False):
        super().__init__(message)
        self.message = message
        self.retryable = retryable
        if code:
            self.code = code


class ProviderUnavailableError(ProviderError):
    code = "provider_unavailable"


class ProviderTimeoutError(ProviderError):
    code = "provider_timeout"


class ModelNotFoundError(ProviderError):
    code = "model_not_found"


class InvalidOutputError(ProviderError):
    code = "invalid_output"


class CapabilityNotSupportedError(ProviderError):
    code = "capability_not_supported"


@dataclass
class ChatMessage:
    role: str  # system | user | assistant
    content: str
    images: list[str] = field(default_factory=list)  # base64, for vision models


@dataclass
class GenerationResult:
    text: str
    data: Any = None  # parsed JSON when a schema was requested
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    duration_ms: int | None = None
    load_ms: int | None = None
    generation_ms: int | None = None
    provider_model: str | None = None


class BaseProvider:
    """Every provider reports health; capabilities decide what else it supports."""

    kind = "base"

    def __init__(self, provider_id: str, base_url: str, timeout_seconds: float = 600, transport=None):
        self.provider_id = provider_id
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self._transport = transport  # injectable for tests

    def health(self) -> dict:
        raise NotImplementedError

    def list_models(self) -> list[str]:
        return []

    def loaded_models(self) -> list[dict]:
        return []

    def unload(self, model_name: str | None = None) -> list[str]:
        return []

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
        raise CapabilityNotSupportedError(f"Provider '{self.provider_id}' does not generate text.")
