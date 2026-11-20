import json

import pytest

from app.ai.registry import AIRegistryError, get_config, load_config, resolve_task


def test_shipped_config_is_valid_and_local_only():
    config = get_config()
    assert config.allow_remote_providers is False
    assert config.gpu_exclusive is True
    assert all(p.locality == "local" for p in config.providers)
    assert {"creative_concept", "production_plan", "screenplay", "storyboard_image"} <= set(config.tasks)


def test_engines_resolve_tasks_not_models():
    task, candidates = resolve_task("creative_concept")
    assert task.capability.value == "structured_output"
    assert candidates[0].model_name == "qwen3:14b"
    assert candidates[0].think is False  # structured tasks skip Qwen3 thinking


def test_disabled_providers_are_skipped():
    with pytest.raises(AIRegistryError, match="Unknown AI task"):
        resolve_task("nope")


def _write(tmp_path, **overrides):
    base = {
        "providers": [{"id": "ollama", "kind": "ollama", "base_url": "http://127.0.0.1:11434"}],
        "models": [{"id": "m", "provider": "ollama", "model_name": "m:1", "capabilities": ["text_generation"]}],
        "tasks": {"t": {"model": "m", "capability": "text_generation"}},
    }
    base.update(overrides)
    path = tmp_path / "ai.json"
    path.write_text(json.dumps(base), encoding="utf-8")
    return path


def test_valid_minimal_config(tmp_path):
    assert load_config(_write(tmp_path)).tasks["t"].model == "m"


def test_local_provider_must_be_loopback(tmp_path):
    path = _write(tmp_path, providers=[{"id": "ollama", "kind": "ollama", "base_url": "http://10.0.0.5:11434"}])
    with pytest.raises(AIRegistryError, match="marked local"):
        load_config(path)


def test_remote_provider_needs_explicit_approval(tmp_path):
    remote = [{"id": "ollama", "kind": "ollama", "base_url": "https://api.example.com", "locality": "remote"}]
    with pytest.raises(AIRegistryError, match="allow_remote_providers is false"):
        load_config(_write(tmp_path, providers=remote))
    assert load_config(_write(tmp_path, providers=remote, allow_remote_providers=True))


def test_task_capability_must_match_model(tmp_path):
    path = _write(tmp_path, tasks={"t": {"model": "m", "capability": "vision"}})
    with pytest.raises(AIRegistryError, match="needs 'vision'"):
        load_config(path)


def test_unknown_kind_and_model_rejected(tmp_path):
    with pytest.raises(AIRegistryError, match="unknown kind"):
        load_config(_write(tmp_path, providers=[{"id": "x", "kind": "magic", "base_url": "http://127.0.0.1:1"}]))
    with pytest.raises(AIRegistryError, match="unknown model"):
        load_config(_write(tmp_path, tasks={"t": {"model": "ghost", "capability": "text_generation"}}))
