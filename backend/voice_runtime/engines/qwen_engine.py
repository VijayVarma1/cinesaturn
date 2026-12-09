"""Qwen3-TTS 12Hz Base (Qwen/Qwen3-TTS-12Hz-1.7B-Base, Apache-2.0): 10 languages (not Hindi/Gujarati), 3 s cloning."""
import time
from pathlib import Path

from .base import EngineError, VoiceEngine, free_cuda, manifest_path, write_wav

# publisher's list (model card); language names are what the library expects
NAMES = {"en": "English", "zh": "Chinese", "ja": "Japanese", "ko": "Korean", "de": "German", "fr": "French",
         "ru": "Russian", "pt": "Portuguese", "es": "Spanish", "it": "Italian"}


class QwenEngine(VoiceEngine):
    name = "qwen3-tts-1.7b-base"

    def __init__(self, model_root: Path, device: str = "cuda"):
        super().__init__(model_root, device)
        self.model = None
        self.prompts: dict[str, object] = {}

    @property
    def loaded(self) -> bool:
        return self.model is not None

    def supported_languages(self) -> dict:
        return {c: "supported" for c in NAMES}

    def get_capabilities(self) -> dict:
        return {"cloning": "reference_conditioning", "fine_tuning": False, "cross_language": "approximate",
                "controls": {"seed": "supported", "temperature": "experimental", "speed": "unavailable",
                             "emotion": "unavailable"},
                "sample_rate": self.sample_rate, "min_reference_s": 3, "max_reference_s": 30,
                "best_reference_s": [3, 15], "needs_transcript": True, "device": self.device}

    def load(self) -> None:
        if self.model is not None:
            return
        import torch
        from qwen_tts import Qwen3TTSModel
        path = manifest_path(self.model_root, "Qwen/Qwen3-TTS-12Hz-1.7B-Base")
        dev = "cuda:0" if self.device == "cuda" else "cpu"
        dtype = torch.bfloat16 if self.device == "cuda" else torch.float32
        self.model = Qwen3TTSModel.from_pretrained(str(path), device_map=dev, dtype=dtype)
        self.prompts = {}

    def prepare_reference(self, key: str, wav_path: str, transcript: str, lang: str) -> dict:
        self.load()
        t = time.perf_counter()
        self.prompts[key] = self.model.create_voice_clone_prompt(ref_audio=wav_path, ref_text=transcript,
                                                                 x_vector_only_mode=False)
        self.references[key] = {"wav": wav_path, "text": transcript, "lang": lang}
        return {"key": key, "prepare_s": round(time.perf_counter() - t, 3)}

    def generate_speech(self, text: str, lang: str, reference_key: str, settings: dict, out_wav: str) -> dict:
        self.load()
        if reference_key not in self.prompts:
            ref = self.references.get(reference_key)
            if not ref:
                raise EngineError("reference_missing", f"reference {reference_key} has not been prepared")
            self.prepare_reference(reference_key, ref["wav"], ref["text"], ref["lang"])
        language = NAMES.get(lang, "Auto")  # unsupported languages: the model is asked to infer (measured, not claimed)
        if settings.get("seed") is not None:
            import torch
            torch.manual_seed(int(settings["seed"]))
        t = time.perf_counter()
        wavs, sr = self.model.generate_voice_clone(text=text, language=language,
                                                   voice_clone_prompt=self.prompts[reference_key],
                                                   max_new_tokens=int(settings.get("max_new_tokens", self.token_cap(text))))
        wall = time.perf_counter() - t
        self.sample_rate = int(sr)
        seconds = write_wav(out_wav, wavs[0], int(sr))
        return {"seconds": round(seconds, 3), "sample_rate": int(sr), "wall_s": round(wall, 3), "language_used": language}

    @staticmethod
    def token_cap(text: str) -> int:
        """Codec frames are 12.5 per second. Allow 2.5x a slow reading pace (10 characters/s), at least 10 s, so a
        generation that does not stop is cut off (and then flagged by the duration check) instead of running on."""
        seconds = max(10.0, 2.5 * len(text) / 10.0)
        return int(min(4096, 12.5 * seconds))

    def unload(self) -> None:
        self.model = None
        self.prompts = {}
        free_cuda()
