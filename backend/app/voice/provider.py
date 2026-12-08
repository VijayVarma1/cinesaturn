"""
Voice Studio as a speech model for project speakers (Audio Studio, all eight workflows).

A project speaker (narrator or character) can use model "voice-studio" with voice = a studio profile id. Lines
are then spoken in that authorised voice. Consent is checked for every line; the GPU is taken through the
coordinator ("voice" owner, GPU_LOCK). The take records the profile version, so Audio Studio can flag it as
possibly outdated when the voice changes later - nothing is regenerated automatically.
"""
import time
from pathlib import Path

from sqlalchemy import select

from app.ai.base import ProviderError, ProviderUnavailableError
from app.ai.providers.tts import SpeechProvider
from app.core.database import SessionLocal
from app.models.voice_studio import VoiceStudioProfile
from app.voice import audio_io, consent, profiles, registry, runtime, storage
from app.voice.consent import audit


class VoiceStudioProvider(SpeechProvider):
    supports = {"rate": False, "pitch": False, "volume": False}

    def health(self) -> dict:
        try:
            st = runtime.status()
        except Exception as exc:  # optional component: report, never raise
            return {"status": "offline", "detail": f"Voice Studio status unavailable: {exc}"}
        if not st["installed"]:
            return {"status": "offline", "detail": "Voice runtime not installed (Voice Studio -> Runtime)."}
        n = len(self.voices())
        return {"status": "online" if n else "offline", "voices": n,
                "detail": f"{n} authorised voice profile(s)" if n else "No ready voice profile (consent + reference)."}

    def voices(self) -> list[dict]:
        out = []
        with SessionLocal() as db:
            for p in db.scalars(select(VoiceStudioProfile).where(VoiceStudioProfile.status == "ready")):
                c = consent.active(db, p.id)
                if consent.covers(c, "generate") is None:
                    langs = [x for x in c.scope.get("languages", []) if x == "*" or x in registry.offered_languages()]
                    out.append({"id": str(p.id), "name": f"{p.name} — {p.speaker_name}", "gender": "",
                                "culture": p.default_language, "languages": langs, "voice_studio": True,
                                "version": p.version})
        return out

    def synthesize(self, text: str, voice: str | None, settings: dict, out_path: Path) -> dict:
        from app.ai import gpu
        from app.ai.jobs import GPU_LOCK

        if not voice or not str(voice).isdigit():
            raise ProviderError("Choose a Voice Studio profile for this speaker.", code="no_voice")
        started = time.monotonic()
        with SessionLocal() as db:
            p = db.get(VoiceStudioProfile, int(voice))
            if p is None:
                raise ProviderError("The Voice Studio profile no longer exists.", code="no_voice")
            det = registry.detect_language(text).get("language")
            lang = settings.get("language") or (det if det in registry.offered_languages() else p.default_language)
            try:
                consent.require(db, p, "generate", lang)
                eng, _status = registry.route(lang)
            except (consent.ConsentError, registry.RoutingError) as exc:
                raise ProviderError(exc.message, code=getattr(exc, "code", "voice_studio")) from exc
            refs = profiles.active_references(db, p.id)
            ref = refs.get(lang) or refs.get(p.default_language) or next(iter(refs.values()), None)
            if ref is None:
                raise ProviderError(f"Voice profile '{p.name}' has no prepared reference.", code="no_reference")
            tmp = storage.ensure_layout() / "Temporary" / f"line_{int(time.time() * 1000)}.wav"
            device = "cpu" if eng.get("test_only") else "cuda"
            try:
                with GPU_LOCK:
                    if device == "cuda" and eng.get("gpu", True):
                        gpu.acquire(db, "voice", required_bytes=int(eng.get("vram_mib", 0)) * 1024 * 1024)
                    runtime.ensure_worker(eng["id"], device)
                    runtime.load()
                    key = f"p{p.id}_r{ref.id}"
                    runtime.prepare(key, storage.resolve(ref.path), ref.transcript, ref.language, ref.sha256)
                    info = runtime.generate(text, lang, key, {}, tmp)
                audio_io.to_working_wav(tmp, Path(out_path), 48000)
            except (runtime.RuntimeUnavailable, gpu.GpuUnavailable, audio_io.AudioError) as exc:
                raise ProviderUnavailableError(getattr(exc, "message", str(exc)), code="voice_studio") from exc
            finally:
                tmp.unlink(missing_ok=True)
            audit(db, "generated_line", p.id, language=lang, engine=eng["id"], characters=len(text))
            db.commit()
            return {"engine": eng["id"], "voice_studio_profile_id": p.id, "voice_profile_version": p.version,
                    "reference_id": ref.id, "language": lang, "cross_language_reference": ref.language != lang,
                    "elapsed_ms": int((time.monotonic() - started) * 1000), "engine_wall_s": info.get("wall_s")}
