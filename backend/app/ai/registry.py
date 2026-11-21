"""
AI provider / model / task registry.

Configuration lives in backend/config/ai_providers.json (override with
CINEFORGE_AI_CONFIG). Three layers:

  providers  - where a runtime lives (Ollama, LM Studio, llama.cpp, ComfyUI...)
  models     - a concrete model on a provider, with capabilities and VRAM
  tasks      - what the platform needs ("creative_concept", "screenplay"...)
               mapped to a model. Engines only ever ask for a task.

Confidentiality: only loopback providers are allowed by default. A
non-local provider is rejected unless BOTH the provider is marked
"locality": "remote" AND "allow_remote_providers" is true.
"""

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field, model_validator

from app.ai.base import BaseProvider, Capability
from app.ai.providers import PROVIDER_KINDS
from app.core.config import CONFIG_DIR

LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


class AIRegistryError(Exception):
    pass


class ProviderConfig(BaseModel):
    id: str = Field(pattern=r"^[a-z][a-z0-9_\-]*$")
    kind: str
    base_url: str
    enabled: bool = True
    locality: Literal["local", "remote"] = "local"
    timeout_seconds: float = Field(default=600, gt=0, le=3600)
    api_key_env: str | None = None  # name of an env var; keys never live in the config file
    description: str = ""

    @model_validator(mode="after")
    def _check(self):
        if self.kind not in PROVIDER_KINDS:
            raise ValueError(f"provider '{self.id}': unknown kind '{self.kind}'")
        host = urlparse(self.base_url).hostname
        if host is None:
            raise ValueError(f"provider '{self.id}': invalid base_url")
        if self.locality == "local" and host not in LOOPBACK_HOSTS:
            raise ValueError(
                f"provider '{self.id}' is marked local but points at '{host}'. "
                "Use a loopback address or mark it 'remote' (requires approval)."
            )
        return self


class ModelConfig(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_.\-]*$")
    provider: str
    model_name: str
    capabilities: list[Capability] = Field(min_length=1)
    vram_gb: float | None = None
    context_length: int | None = None
    default_options: dict = Field(default_factory=dict)
    think: bool | None = None
    keep_alive: str | None = None
    notes: str = ""


class TaskConfig(BaseModel):
    model: str
    capability: Capability
    fallbacks: list[str] = Field(default_factory=list)
    options: dict = Field(default_factory=dict)
    think: bool | None = None
    description: str = ""


class AIConfig(BaseModel):
    allow_remote_providers: bool = False
    gpu_exclusive: bool = True
    providers: list[ProviderConfig]
    models: list[ModelConfig]
    tasks: dict[str, TaskConfig]

    @model_validator(mode="after")
    def _cross_check(self):
        providers = {p.id: p for p in self.providers}
        if len(providers) != len(self.providers):
            raise ValueError("duplicate provider ids")
        models = {m.id: m for m in self.models}
        if len(models) != len(self.models):
            raise ValueError("duplicate model ids")

        from app.core import config as core_config

        for provider in self.providers:
            if provider.locality == "remote" and provider.enabled and core_config.OFFLINE:
                raise ValueError(
                    f"provider '{provider.id}' is remote, but offline mode is on. Disable the provider or turn "
                    "offline mode off (CINEFORGE_OFFLINE)."
                )
            if provider.locality == "remote" and provider.enabled and not self.allow_remote_providers:
                raise ValueError(
                    f"provider '{provider.id}' is remote, but allow_remote_providers is false. "
                    "Confidential project data stays local unless this is explicitly approved."
                )
        for model in self.models:
            if model.provider not in providers:
                raise ValueError(f"model '{model.id}' uses unknown provider '{model.provider}'")
        for name, task in self.tasks.items():
            for model_id in [task.model, *task.fallbacks]:
                if model_id not in models:
                    raise ValueError(f"task '{name}' uses unknown model '{model_id}'")
                if task.capability not in models[model_id].capabilities:
                    raise ValueError(
                        f"task '{name}' needs '{task.capability.value}', which model '{model_id}' does not have"
                    )
        return self


def config_path() -> Path:
    override = os.environ.get("CINEFORGE_AI_CONFIG")
    return Path(override).expanduser() if override else CONFIG_DIR / "ai_providers.json"


def load_config(path: Path | None = None) -> AIConfig:
    path = path or config_path()
    try:
        return AIConfig.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError as exc:
        raise AIRegistryError(f"AI configuration not found: {path}") from exc
    except (json.JSONDecodeError, ValueError) as exc:
        raise AIRegistryError(f"Invalid AI configuration {path.name}: {exc}") from exc


@lru_cache(maxsize=1)
def get_config() -> AIConfig:
    return load_config()


_provider_instances: dict[str, BaseProvider] = {}


def get_provider(provider_id: str) -> BaseProvider:
    if provider_id in _provider_instances:
        return _provider_instances[provider_id]
    config = next((p for p in get_config().providers if p.id == provider_id), None)
    if config is None:
        raise AIRegistryError(f"Unknown provider '{provider_id}'")
    cls = PROVIDER_KINDS[config.kind]
    kwargs = {}
    if config.kind == "openai_compatible" and config.api_key_env:
        kwargs["api_key"] = os.environ.get(config.api_key_env)
    instance = cls(config.id, config.base_url, config.timeout_seconds, **kwargs)
    _provider_instances[provider_id] = instance
    return instance


def set_provider_instance(provider_id: str, instance: BaseProvider | None) -> None:
    """Replace a provider instance (tests, or after a config change)."""
    if instance is None:
        _provider_instances.pop(provider_id, None)
    else:
        _provider_instances[provider_id] = instance


def get_model(model_id: str) -> ModelConfig:
    model = next((m for m in get_config().models if m.id == model_id), None)
    if model is None:
        raise AIRegistryError(f"Unknown model '{model_id}'")
    return model


def provider_enabled(provider_id: str) -> bool:
    config = next((p for p in get_config().providers if p.id == provider_id), None)
    return bool(config and config.enabled)


def resolve_task(task: str) -> tuple[TaskConfig, list[ModelConfig]]:
    """The task's configuration and its candidate models (primary first) on enabled providers."""
    config = get_config().tasks.get(task)
    if config is None:
        raise AIRegistryError(f"Unknown AI task '{task}'")
    candidates = [get_model(model_id) for model_id in [config.model, *config.fallbacks]]
    candidates = [m for m in candidates if provider_enabled(m.provider)]
    if not candidates:
        raise AIRegistryError(f"No enabled provider can run task '{task}'")
    return config, candidates


def reload_registry() -> None:
    get_config.cache_clear()
    _provider_instances.clear()
    get_config()
