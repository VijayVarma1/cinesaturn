"""Maya 2 Native (maya-research/maya2-native, Apache-2.0): 12 languages incl. Hindi and Gujarati, zero-shot cloning."""
import os
import time
from pathlib import Path

from .base import EngineError, VoiceEngine, free_cuda, manifest_path, write_wav

LANGS = ["as", "bn", "en", "gu", "hi", "kn", "ml", "mr", "or", "pa", "ta", "te"]


class MayaEngine(VoiceEngine):
    name = "maya2-native"
    sample_rate = 24000

    def __init__(self, model_root: Path, device: str = "cuda"):
        super().__init__(model_root, device)
        self.tts = None

    @property
    def loaded(self) -> bool:
        return self.tts is not None

    def supported_languages(self) -> dict:
        return {c: "supported" for c in LANGS}

    def get_capabilities(self) -> dict:
        return {"cloning": "reference_conditioning", "fine_tuning": False, "cross_language": "approximate",
                "controls": {"seed": "supported", "temperature": "experimental", "speed": "unavailable",
                             "emotion": "unavailable", "style_tags": "experimental"},
                "sample_rate": self.sample_rate, "min_reference_s": 3, "max_reference_s": 30,
                "best_reference_s": [3, 10], "needs_transcript": True, "device": self.device}

    def load(self) -> None:
        if self.tts is not None:
            return
        if self.device != "cuda":
            raise EngineError("cpu_unsupported", "Maya 2 Native's engine is CUDA-only (Triton kernels); no CPU mode")
        rel = manifest_path(self.model_root, "maya-research/maya2-native")
        os.environ["MAYA3_MIMI_DIR"] = str(manifest_path(self.model_root, "kyutai/mimi"))
        os.environ["MAYA3_ECAPA_DIR"] = str(manifest_path(self.model_root, "speechbrain/spkrec-ecapa-voxceleb"))
        from maya3 import Maya3TTS
        self.tts = Maya3TTS.from_pretrained(str(rel), max_seats=1)
        # references prepared before an unload are rebuilt from their files on demand
        for key, ref in list(self.references.items()):
            ref["registered"] = False

    def prepare_reference(self, key: str, wav_path: str, transcript: str, lang: str) -> dict:
        self.load()
        if lang not in LANGS:
            raise EngineError("language", f"reference language {lang} is not supported by Maya")
        t = time.perf_counter()
        self.tts.register_voice(key, ref_audio=wav_path, ref_text=transcript, lang=lang)
        self.references[key] = {"wav": wav_path, "text": transcript, "lang": lang, "registered": True}
        return {"key": key, "prepare_s": round(time.perf_counter() - t, 3)}

    def _ensure(self, key: str) -> None:
        ref = self.references.get(key)
        if ref is None:
            raise EngineError("reference_missing", f"reference {key} has not been prepared")
        if not ref.get("registered"):
            self.prepare_reference(key, ref["wav"], ref["text"], ref["lang"])

    def generate_speech(self, text: str, lang: str, reference_key: str, settings: dict, out_wav: str) -> dict:
        self.load()
        if lang not in LANGS:
            raise EngineError("language", f"Maya does not support language {lang}")
        self._ensure(reference_key)
        kw = {"normalize": True}
        if settings.get("seed") is not None:
            kw["seed"] = int(settings["seed"])
        if settings.get("temperature") is not None:
            kw["temperature"] = float(settings["temperature"])
        t = time.perf_counter()
        wav, info = self.tts.generate(text, lang=lang, voice=reference_key, return_info=True, **kw)
        wall = time.perf_counter() - t
        seconds = write_wav(out_wav, wav, self.sample_rate)
        return {"seconds": round(seconds, 3), "sample_rate": self.sample_rate, "wall_s": round(wall, 3),
                "end_reason": str((info or {}).get("reason", "")), "pieces": (info or {}).get("pieces")}

    def unload(self) -> None:
        if self.tts is not None:
            try:
                self.tts.close()
            finally:
                self.tts = None
        free_cuda()
