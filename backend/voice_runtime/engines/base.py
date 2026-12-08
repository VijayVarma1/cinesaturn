"""
Voice engine contract (runs inside an isolated voice environment, never the backend's Python).

Every engine implements the same six operations, so the backend never depends on one model:
    health_check()          -> {"ok", "loaded", "device", "detail", "vram_reserved_bytes"}
    supported_languages()   -> {code: "supported" | "experimental" | "unsupported"}  (publisher claim, then
                               overridden by CineForge's measured matrix in the backend registry)
    get_capabilities()      -> {"cloning", "cross_language", "controls": {...}, "sample_rate", "max_reference_s"}
    prepare_reference(key, wav_path, transcript, lang) -> {"key", "seconds"}  (conditioning, NOT training)
    generate_speech(text, lang, reference_key, settings, out_wav) -> {"seconds", "sample_rate", ...}
    unload()                -> frees GPU memory; health_check() afterwards reports loaded=False

Reference conditioning: the engine reads a short clip of the speaker plus its exact transcript and conditions
each generation on it. No model weights are changed; nothing here is fine-tuning.
"""
import gc
import json
import wave
from pathlib import Path


class EngineError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def cuda_reserved() -> int:
    try:
        import torch
        return int(torch.cuda.memory_reserved()) if torch.cuda.is_available() else 0
    except Exception:
        return 0


def free_cuda() -> None:
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.synchronize()
            torch.cuda.empty_cache()
            torch.cuda.ipc_collect()
    except Exception:
        pass


def write_wav(path: str, samples, sample_rate: int) -> float:
    """float32 [-1, 1] mono -> 16-bit PCM WAV. Returns seconds."""
    import numpy as np
    x = np.clip(np.asarray(samples, dtype=np.float32).reshape(-1), -1.0, 1.0)
    pcm = (x * 32767.0).astype("<i2").tobytes()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm)
    return len(x) / float(sample_rate)


class VoiceEngine:
    name = "base"
    sample_rate = 24000

    def __init__(self, model_root: Path, device: str = "cuda"):
        self.model_root = Path(model_root)
        self.device = device
        self.references: dict[str, dict] = {}

    # --- contract ---------------------------------------------------------------
    def health_check(self) -> dict:
        return {"ok": True, "engine": self.name, "loaded": self.loaded, "device": self.device,
                "vram_reserved_bytes": cuda_reserved()}

    def supported_languages(self) -> dict:
        raise NotImplementedError

    def get_capabilities(self) -> dict:
        raise NotImplementedError

    def load(self) -> None:
        raise NotImplementedError

    def prepare_reference(self, key: str, wav_path: str, transcript: str, lang: str) -> dict:
        raise NotImplementedError

    def generate_speech(self, text: str, lang: str, reference_key: str, settings: dict, out_wav: str) -> dict:
        raise NotImplementedError

    def unload(self) -> None:
        raise NotImplementedError

    @property
    def loaded(self) -> bool:
        raise NotImplementedError


def manifest_path(model_root: Path, repo: str) -> Path:
    mf = json.loads((model_root / "manifest.json").read_text(encoding="utf-8"))
    entry = mf["models"].get(repo)
    if not entry:
        raise EngineError("model_missing", f"{repo} is not installed (run the voice runtime installer)")
    return model_root / entry["path"]
