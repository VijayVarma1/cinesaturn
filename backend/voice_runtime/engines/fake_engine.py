"""TEST-ONLY engine: writes a tone whose length follows the text. Never offered to users; used by automated tests
of the worker protocol and the backend pipeline. Its output is not speech."""
import math
import time
from pathlib import Path

from .base import EngineError, VoiceEngine, write_wav


class FakeEngine(VoiceEngine):
    name = "fake-test-engine"
    sample_rate = 24000

    def __init__(self, model_root: Path, device: str = "cpu"):
        super().__init__(model_root, device)
        self._loaded = False

    @property
    def loaded(self) -> bool:
        return self._loaded

    def supported_languages(self) -> dict:
        return {"en": "supported", "hi": "supported", "gu": "supported"}

    def get_capabilities(self) -> dict:
        return {"cloning": "reference_conditioning", "fine_tuning": False, "cross_language": "approximate",
                "controls": {"seed": "supported"}, "sample_rate": self.sample_rate, "min_reference_s": 1,
                "max_reference_s": 30, "needs_transcript": True, "device": self.device, "test_only": True}

    def load(self) -> None:
        self._loaded = True

    def prepare_reference(self, key, wav_path, transcript, lang):
        self.load()
        if not Path(wav_path).exists():
            raise EngineError("reference_missing", "reference file not found")
        self.references[key] = {"wav": wav_path, "text": transcript, "lang": lang}
        return {"key": key, "prepare_s": 0.0}

    def generate_speech(self, text, lang, reference_key, settings, out_wav):
        self.load()
        if reference_key not in self.references:
            raise EngineError("reference_missing", f"reference {reference_key} has not been prepared")
        if lang not in self.supported_languages():
            raise EngineError("language", f"unsupported language {lang}")
        t = time.perf_counter()
        n = int(self.sample_rate * max(0.4, 0.06 * len(text)))
        samples = [0.3 * math.sin(2 * math.pi * 220 * i / self.sample_rate) for i in range(n)]
        sec = write_wav(out_wav, samples, self.sample_rate) if _np() else _write_plain(out_wav, samples, self.sample_rate)
        return {"seconds": round(sec, 3), "sample_rate": self.sample_rate, "wall_s": round(time.perf_counter() - t, 3)}

    def unload(self) -> None:
        self._loaded = False


def _np() -> bool:
    try:
        import numpy  # noqa: F401
        return True
    except ImportError:
        return False


def _write_plain(path, samples, sr) -> float:
    import struct
    import wave
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, s)) * 32767)) for s in samples))
    return len(samples) / sr
