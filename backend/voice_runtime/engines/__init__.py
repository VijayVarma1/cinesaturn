from pathlib import Path

ENGINES = {"maya2-native": "maya_engine.MayaEngine", "qwen3-tts-1.7b-base": "qwen_engine.QwenEngine",
           "fake-test-engine": "fake_engine.FakeEngine"}


def make(engine_id: str, model_root: Path, device: str = "cuda"):
    import importlib
    mod, cls = ENGINES[engine_id].split(".")
    return getattr(importlib.import_module(f"engines.{mod}"), cls)(model_root, device)
