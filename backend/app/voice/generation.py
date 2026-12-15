"""
Text-to-Voice: script -> segments -> one engine call per segment -> stitched original.

* Consent is checked when the job is created AND again when it runs (a consent revoked meanwhile stops it).
* Runs on the existing generation_jobs table (task "voice_generation") and the GPU coordinator ("voice" owner,
  under the process-wide GPU_LOCK). CPU mode only for engines measured to work on the CPU.
* Every segment take and every stitched take is kept; nothing is overwritten. Regenerating one segment makes a new
  take of that segment and a new stitched take.
* Cancel stops after the current segment (an engine call cannot be interrupted safely mid-way).
"""
import threading
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import gpu
from app.ai.jobs import GPU_LOCK
from app.core.database import SessionLocal
from app.core.logging import get_logger
from app.models import GenerationJob
from app.models.project import Project, utc_now
from app.models.voice_studio import VoiceStudioAsset, VoiceStudioProfile
from app.voice import audio_io, consent, piper, profiles, registry, runtime, segment, storage
from app.voice.consent import audit

_log = get_logger("voice.generation")
TASK = "voice_generation"
CANCEL: set[int] = set()
_IDLE_TIMER: list = [None]
IDLE_RELEASE_S = 600
CHARS_PER_S = {"en": (6, 30), "default": (3, 25)}   # plausible speaking rates; outside -> flagged, not hidden


class GenerationError(Exception):
    def __init__(self, message: str, status: int = 400, code: str = "voice_generation"):
        super().__init__(message)
        self.message, self.status, self.code = message, status, code


def _reference_for(db: Session, p: VoiceStudioProfile, language: str):
    refs = profiles.active_references(db, p.id)
    if language in refs:
        return refs[language], False
    if not refs:
        raise GenerationError("This voice has no prepared reference yet. Prepare one in the profile first.", 409,
                              "no_reference")
    pref = refs.get(p.default_language) or next(iter(refs.values()))
    return pref, True


PIPER_BATCH = 12   # segments per Piper process (cancel is checked between batches)


def create(db: Session, data: dict) -> VoiceStudioAsset:
    if (data.get("engine_id") or "") == "piper":
        return _create_piper(db, data)
    p = profiles.get(db, int(data.get("profile_id") or 0))
    if p.status == "archived":
        raise GenerationError("This voice profile is archived.", 409)
    language = (data.get("language") or p.default_language or "en").strip()
    consent.require(db, p, "generate", language, data.get("use"))
    eng, lang_status = registry.route(language, data.get("engine_id"), bool(data.get("allow_fallback")))
    device = data.get("device") or ("cpu" if eng.get("test_only") else "cuda")
    if device == "cpu" and not eng.get("cpu"):
        raise GenerationError(f"{eng.get('label')} has no CPU mode.", 422, "cpu_unsupported")
    ref, cross = _reference_for(db, p, language)
    text = segment.normalise(data.get("text", ""))
    try:
        segs = segment.segment(text, language, data.get("max_chars"))
    except segment.SegmentError as exc:
        raise GenerationError(str(exc), 422, "text") from exc
    rules = [r for r in data.get("pronunciations") or [] if isinstance(r, dict)][:200]
    for s in segs:
        s["spoken"] = segment.apply_pronunciations(s["text"], rules)
    project_id = data.get("project_id")
    if project_id is not None and db.get(Project, int(project_id)) is None:
        raise GenerationError("Project not found.", 404)
    controls = {k: v for k, v in (data.get("settings") or {}).items() if k in ("seed", "temperature")}
    settings = {"device": device, "gap_s": min(2.0, max(0.0, float(data.get("gap_s", 0.3)))),
                "paragraph_gap_s": min(4.0, max(0.0, float(data.get("paragraph_gap_s", 0.7)))),
                "pronunciations": rules, "controls": controls, "language_status": lang_status,
                "cross_language_reference": cross, "reference_id": ref.id, "reference_language": ref.language,
                "reference_sha256": ref.sha256, "use": data.get("use")}
    mf = runtime.manifest().get("models", {})
    revision = ",".join(f"{r.split('/')[-1]}@{mf[r]['revision'][:10]}" for r in eng.get("model_repos", []) if r in mf)
    a = VoiceStudioAsset(project_id=int(project_id) if project_id is not None else None, profile_id=p.id,
                         profile_version=p.version, title=(data.get("title") or text[:60]).strip()[:200], text=text,
                         language=language, engine_id=eng["id"], model_revision=revision[:64], settings=settings,
                         segments=segs, status="queued", checks={})
    db.add(a)
    db.flush()
    sub = f"GeneratedAudio/Projects/project_{a.project_id}/{a.id:06d}" if a.project_id else f"GeneratedAudio/Standalone/{a.id:06d}"
    a.folder = sub
    (storage.ensure_layout() / sub).mkdir(parents=True, exist_ok=True)
    job = GenerationJob(id=str(uuid.uuid4()), project_id=a.project_id, task=TASK, provider_id="voice_studio",
                        model_id=eng["id"], status="queued",
                        request={"asset_id": a.id, "profile_id": p.id, "language": language, "segments": len(segs),
                                 "characters": len(text), "device": device})
    db.add(job)
    a.job_id = job.id
    audit(db, "generate_requested", p.id, asset_id=a.id, language=language, engine=eng["id"], segments=len(segs),
          characters=len(text), cross_language=cross)
    db.commit()
    return a


def _create_piper(db: Session, data: dict) -> VoiceStudioAsset:
    """Text-to-speech with an installed, validated Piper voice. No voice profile and no consent step: Piper voices
    are pre-trained dataset voices, not a person's cloned voice. CPU only; never takes the GPU."""
    settings_in = data.get("settings") or {}
    key = str(settings_in.get("piper_voice") or "")
    try:
        v = piper.voice(key)
    except piper.PiperError as exc:
        raise GenerationError(exc.message, exc.status, "piper_voice") from exc
    if not v["selectable"]:
        raise GenerationError("This Piper voice is not validated yet. Validate it in Settings -> Piper text-to-speech.",
                              409, "piper_voice")
    family = (v.get("language_family") or (v.get("language_code") or "en").split("_")[0])
    text = segment.normalise(data.get("text", ""))
    try:
        segs = segment.segment(text, family, data.get("max_chars"))
    except segment.SegmentError as exc:
        raise GenerationError(str(exc), 422, "text") from exc
    rules = [r for r in data.get("pronunciations") or [] if isinstance(r, dict)][:200]
    for s in segs:
        s["spoken"] = segment.apply_pronunciations(s["text"], rules)
    project_id = data.get("project_id")
    if project_id is not None and db.get(Project, int(project_id)) is None:
        raise GenerationError("Project not found.", 404)
    settings = {"device": "cpu", "gap_s": min(2.0, max(0.0, float(data.get("gap_s", 0.3)))),
                "paragraph_gap_s": min(4.0, max(0.0, float(data.get("paragraph_gap_s", 0.7)))),
                "pronunciations": rules, "piper_voice": key, "piper_settings": piper.clean_settings(v, settings_in),
                "speaker": settings_in.get("speaker"), "voice_name": v.get("name"), "quality": v.get("quality"),
                "language_code": v.get("language_code"), "licence": (v.get("licence") or {}).get("id"),
                "licence_status": (v.get("licence") or {}).get("status"), "use": data.get("use")}
    a = VoiceStudioAsset(project_id=int(project_id) if project_id is not None else None, profile_id=None,
                         profile_version=0, title=(data.get("title") or text[:60]).strip()[:200], text=text,
                         language=family[:16], engine_id="piper", model_revision=key[:64], settings=settings,
                         segments=segs, status="queued", checks={})
    db.add(a)
    db.flush()
    sub = f"GeneratedAudio/Projects/project_{a.project_id}/{a.id:06d}" if a.project_id else f"GeneratedAudio/Standalone/{a.id:06d}"
    a.folder = sub
    (storage.ensure_layout() / sub).mkdir(parents=True, exist_ok=True)
    job = GenerationJob(id=str(uuid.uuid4()), project_id=a.project_id, task=TASK, provider_id="piper", model_id=key[:64],
                        status="queued", request={"asset_id": a.id, "engine": "piper", "voice": key,
                                                  "segments": len(segs), "characters": len(text), "device": "cpu"})
    db.add(job)
    a.job_id = job.id
    db.commit()
    return a


def _run_piper(asset_id: int, session_factory) -> None:
    """Piper generation: CPU, no GPU coordinator. Segments are synthesised in order, in batches (one process per
    batch, the voice loaded once), measured, then stitched exactly like the other engines."""
    with session_factory() as db:
        a = db.get(VoiceStudioAsset, asset_id)
        job = db.get(GenerationJob, a.job_id)
        a.status, job.status, job.started_at = "generating", "running", utc_now()
        db.commit()
        metrics = {"wall_s": 0.0, "load_s": 0.0, "cpu_s": 0.0, "peak_ram_mb": None, "processes": 0}
        try:
            key = a.settings["piper_voice"]
            v = piper.voice(key)
            if not v["selectable"]:
                raise GenerationError("The Piper voice is no longer validated.", 409, "piper_voice")
            folder = storage.resolve(a.folder)
            segs = [dict(s) for s in a.segments]
            todo = [s for s in segs if s["status"] != "done"]
            for b in range(0, len(todo), PIPER_BATCH):
                batch = todo[b:b + PIPER_BATCH]
                if a.id in CANCEL:
                    for s in batch:
                        s["status"] = "cancelled"
                    continue
                items = []
                for s in batch:
                    take = len(s.get("takes", [])) + 1
                    s["_take"] = take
                    items.append({"text": s.get("spoken") or s["text"], "out": str(folder / f"seg_{s['i']:04d}_t{take:02d}.wav")})
                try:
                    res = piper.synthesize_items(key, items, a.settings.get("piper_settings") or {})
                except piper.PiperError as exc:
                    for s in batch:
                        s["status"], s["error"] = "failed", exc.message[:500]
                        s.pop("_take", None)
                    a.segments = list(segs)
                    db.commit()
                    continue
                metrics["processes"] += 1
                metrics["load_s"] += res.get("load_s") or 0
                metrics["cpu_s"] += res.get("cpu_s") or 0
                if res.get("peak_ram_mb"):
                    metrics["peak_ram_mb"] = max(metrics["peak_ram_mb"] or 0, res["peak_ram_mb"])
                for s, r in zip(batch, res["results"]):
                    out = Path(r["out"])
                    m = audio_io.measure(out)
                    flags = [f for f in (_rate_check(a.language, len(s["text"]), m["duration_s"]),
                                         "clipping" if m.get("clipped_fraction", 0) > 0.001 else None) if f]
                    take = s.pop("_take")
                    s["takes"] = s.get("takes", []) + [{"take": take, "file": storage.relative(out),
                                                        "seconds": m["duration_s"], "wall_s": r.get("wall_s"),
                                                        "flags": flags, "at": utc_now().isoformat()}]
                    s["seconds"], s["status"], s["flags"], s["current_take"] = m["duration_s"], "done", flags, take
                    metrics["wall_s"] += r.get("wall_s") or 0
                a.segments = list(segs)
                db.commit()
            failed = [s["i"] for s in segs if s["status"] == "failed"]
            cancelled = a.id in CANCEL or any(s["status"] == "cancelled" for s in segs)
            if failed or cancelled:
                a.status = "cancelled" if cancelled and not failed else "failed"
                a.error = (f"Segments {', '.join(str(i + 1) for i in failed[:20])} failed: "
                           f"{next((s.get('error') for s in segs if s['status'] == 'failed'), '')}" if failed else "Cancelled.")[:1000]
                job.status, job.error_code, job.error_message = "failed", "cancelled" if cancelled else "segments_failed", a.error
            else:
                _stitch(db, a, segs)
                a.status, job.status = "ready", "succeeded"
                rtf = round(metrics["wall_s"] / a.duration_s, 3) if a.duration_s else None
                a.checks = {**(a.checks or {}), "performance": {**{k: (round(x, 3) if isinstance(x, float) else x)
                                                                    for k, x in metrics.items()},
                                                                 "real_time_factor": rtf, "device": "cpu"}}
                job.result_json = {"asset_id": a.id, "seconds": a.duration_s, **a.checks["performance"]}
            job.finished_at = utc_now()
            job.duration_ms = int((job.finished_at - job.started_at).total_seconds() * 1000) if job.started_at else None
            db.commit()
        except (GenerationError, piper.PiperError, audio_io.AudioError, storage.StorageError, OSError) as exc:
            db.rollback()
            a = db.get(VoiceStudioAsset, asset_id)
            job = db.get(GenerationJob, a.job_id)
            a.status, a.error = "failed", getattr(exc, "message", str(exc))[:1000]
            job.status, job.finished_at = "failed", utc_now()
            job.error_code, job.error_message = getattr(exc, "code", "piper_error"), a.error
            db.commit()
        finally:
            CANCEL.discard(asset_id)


def _job_for(db: Session, a: VoiceStudioAsset) -> GenerationJob:
    job = GenerationJob(id=str(uuid.uuid4()), project_id=a.project_id, task=TASK,
                        provider_id="piper" if a.engine_id == "piper" else "voice_studio",
                        model_id=a.engine_id, status="queued",
                        request={"asset_id": a.id, "profile_id": a.profile_id, "language": a.language,
                                 "segments": sum(1 for s in a.segments if s["status"] != "done"),
                                 "characters": len(a.text), "device": a.settings.get("device")})
    db.add(job)
    a.job_id, a.status, a.error = job.id, "queued", ""
    db.commit()
    return job


def regenerate_segment(db: Session, a: VoiceStudioAsset, index: int, text: str | None = None) -> VoiceStudioAsset:
    if a.status in ("queued", "generating"):
        raise GenerationError("Wait for the current generation to finish.", 409)
    segs = [dict(s) for s in a.segments]
    if not 0 <= index < len(segs):
        raise GenerationError("Segment not found.", 404)
    if a.engine_id != "piper":
        p = profiles.get(db, a.profile_id) if a.profile_id else None
        if p is None:
            raise GenerationError("The voice profile of this audio was deleted.", 409)
        consent.require(db, p, "generate", a.language, a.settings.get("use"))
    if text is not None:
        t = segment.normalise(text)
        if not t:
            raise GenerationError("Segment text is empty.", 422)
        segs[index]["text"] = t
        segs[index]["spoken"] = segment.apply_pronunciations(t, a.settings.get("pronunciations"))
        segs[index]["edited"] = True
    segs[index]["status"] = "pending"
    a.segments = segs
    _job_for(db, a)
    if a.engine_id != "piper":
        audit(db, "segment_regenerate", a.profile_id, asset_id=a.id, segment=index)
    db.commit()
    return a


def retry(db: Session, a: VoiceStudioAsset) -> VoiceStudioAsset:
    if a.status in ("queued", "generating"):
        raise GenerationError("Already running.", 409)
    a.segments = [dict(s, status="pending") if s["status"] in ("failed", "pending", "cancelled") else s for s in a.segments]
    _job_for(db, a)
    return a


def cancel(db: Session, a: VoiceStudioAsset) -> VoiceStudioAsset:
    if a.status in ("queued", "generating"):
        CANCEL.add(a.id)
        if a.status == "queued":
            a.status = "cancelled"
            job = db.get(GenerationJob, a.job_id) if a.job_id else None
            if job and job.status == "queued":
                job.status, job.finished_at, job.error_code = "failed", utc_now(), "cancelled"
            db.commit()
    return a


def _rate_check(language: str, chars: int, seconds: float) -> str | None:
    lo, hi = CHARS_PER_S.get(language, CHARS_PER_S["default"])
    if seconds <= 0:
        return "empty audio"
    rate = chars / seconds
    if rate > hi:
        return f"very fast or cut short ({rate:.0f} characters/s)"
    if rate < lo:
        return f"very slow or with long pauses ({rate:.0f} characters/s)"
    return None


def _schedule_idle_release():
    t = _IDLE_TIMER[0]
    if t:
        t.cancel()

    def release():
        if not GPU_LOCK.acquire(blocking=False):
            return
        try:
            if runtime.running():
                with SessionLocal() as db:
                    gpu.release(db)
        except Exception:  # never crash a timer; the next GPU user releases it anyway
            _log.warning("idle release of the voice engine failed", exc_info=True)
        finally:
            GPU_LOCK.release()

    t = threading.Timer(IDLE_RELEASE_S, release)
    t.daemon = True
    t.start()
    _IDLE_TIMER[0] = t


def run(asset_id: int, session_factory=SessionLocal, sleep=None) -> None:
    with session_factory() as db:
        a = db.get(VoiceStudioAsset, asset_id)
        if a is None or a.status != "queued":
            return
        if a.engine_id == "piper":
            db.close()
            _run_piper(asset_id, session_factory)
            return
        job = db.get(GenerationJob, a.job_id)
        eng = registry.engine(a.engine_id)
        device = a.settings.get("device", "cuda")
        uses_gpu = device == "cuda" and eng.get("gpu", True)
        lock = GPU_LOCK if uses_gpu else threading.Lock()
        with lock:
            a.status, job.status, job.started_at = "generating", "running", utc_now()
            db.commit()
            try:
                p = db.get(VoiceStudioProfile, a.profile_id) if a.profile_id else None
                if p is None:
                    raise GenerationError("The voice profile was deleted.", 409)
                consent.require(db, p, "generate", a.language, a.settings.get("use"))
                ref = next((r for r in profiles.active_references(db, p.id).values() if r.id == a.settings["reference_id"]), None)
                if ref is None:
                    ref, _ = _reference_for(db, p, a.language)
                if uses_gpu:
                    kw = {"sleep": sleep} if sleep else {}
                    gpu.acquire(db, "voice", required_bytes=int(eng.get("vram_mib", 0)) * 1024 * 1024, **kw)
                runtime.ensure_worker(a.engine_id, device)
                runtime.load()
                key = f"p{p.id}_r{ref.id}"
                runtime.prepare(key, storage.resolve(ref.path), ref.transcript, ref.language, ref.sha256)
                folder = storage.resolve(a.folder)
                segs = [dict(s) for s in a.segments]
                for s in segs:
                    if s["status"] == "done":
                        continue
                    if a.id in CANCEL:
                        s["status"] = "cancelled"
                        continue
                    take = len(s.get("takes", [])) + 1
                    out = folder / f"seg_{s['i']:04d}_t{take:02d}.wav"
                    try:
                        info = runtime.generate(s.get("spoken") or s["text"], a.language, key,
                                                a.settings.get("controls") or {}, out)
                        m = audio_io.measure(out)
                        flags = [f for f in (_rate_check(a.language, len(s["text"]), m["duration_s"]),
                                             "clipping" if m.get("clipped_fraction", 0) > 0.001 else None) if f]
                        s["takes"] = s.get("takes", []) + [{"take": take, "file": storage.relative(out),
                                                            "seconds": m["duration_s"], "wall_s": info.get("wall_s"),
                                                            "flags": flags, "at": utc_now().isoformat()}]
                        s["seconds"], s["status"], s["flags"], s["current_take"] = m["duration_s"], "done", flags, take
                    except (runtime.RuntimeUnavailable, audio_io.AudioError, OSError) as exc:
                        s["status"], s["error"] = "failed", getattr(exc, "message", str(exc))[:500]
                    a.segments = list(segs)
                    db.commit()
                failed = [s["i"] for s in segs if s["status"] == "failed"]
                cancelled = a.id in CANCEL or any(s["status"] == "cancelled" for s in segs)
                if failed or cancelled:
                    a.status = "cancelled" if cancelled and not failed else "failed"
                    a.error = (f"Segments {', '.join(str(i + 1) for i in failed[:20])} failed." if failed else "Cancelled.")
                    job.status, job.error_code, job.error_message = "failed", "cancelled" if cancelled else "segments_failed", a.error
                else:
                    _stitch(db, a, segs)
                    a.status, job.status = "ready", "succeeded"
                    job.result_json = {"asset_id": a.id, "seconds": a.duration_s}
                job.finished_at = utc_now()
                job.duration_ms = int((job.finished_at - job.started_at).total_seconds() * 1000) if job.started_at else None
                audit(db, "generated" if a.status == "ready" else "generate_" + a.status, a.profile_id, asset_id=a.id,
                      seconds=a.duration_s, segments=len(segs))
                db.commit()
            except (GenerationError, consent.ConsentError, runtime.RuntimeUnavailable, gpu.GpuUnavailable,
                    registry.RoutingError, audio_io.AudioError, storage.StorageError) as exc:
                db.rollback()
                a = db.get(VoiceStudioAsset, asset_id)
                job = db.get(GenerationJob, a.job_id)
                a.status, a.error = "failed", getattr(exc, "message", str(exc))[:1000]
                job.status, job.finished_at = "failed", utc_now()
                job.error_code, job.error_message = getattr(exc, "code", "voice_error"), a.error
                db.commit()
            finally:
                CANCEL.discard(asset_id)
        if uses_gpu:
            _schedule_idle_release()


def _stitch(db: Session, a: VoiceStudioAsset, segs: list[dict]) -> None:
    folder = storage.resolve(a.folder)
    parts, gaps = [], []
    for s in sorted(segs, key=lambda x: x["i"]):
        cur = next(t for t in s["takes"] if t["take"] == s.get("current_take", len(s["takes"])))
        parts.append(storage.resolve(cur["file"]))
        gaps.append(a.settings.get("paragraph_gap_s", 0.7) if s.get("paragraph_end") else a.settings.get("gap_s", 0.3))
    n = len(list(folder.glob("take_*.wav"))) + 1
    dst = folder / f"take_{n:02d}.wav"
    # silence between segments: one gap length per boundary (paragraph ends get the longer gap)
    from array import array
    out, rate = array("h"), audio_io.WORK_RATE
    for i, p in enumerate(parts):
        s, r = audio_io.read_pcm(p)
        if r != rate:
            tmp = p.with_suffix(".rs.wav")
            audio_io.to_working_wav(p, tmp, rate)
            s, r = audio_io.read_pcm(tmp)
            tmp.unlink(missing_ok=True)
        if i:
            out.extend(array("h", [0]) * int(gaps[i - 1] * rate))
        s_start = len(out)
        out.extend(s)
        segs[i]["offset_s"] = round(s_start / rate, 3)
    audio_io.write_pcm(dst, out, rate)
    m = audio_io.measure(dst)
    a.segments = segs
    a.final_path, a.duration_s = storage.relative(dst), m["duration_s"]
    flags = [f"segment {s['i'] + 1}: {f}" for s in segs for f in s.get("flags", [])]
    a.checks = {"measures": m, "flags": flags, "segments": len(segs), "take": n,
                "order_ok": [s["i"] for s in segs] == list(range(len(segs)))}


def outdated(db: Session, a: VoiceStudioAsset) -> bool:
    if not a.profile_id:
        return False
    p = db.get(VoiceStudioProfile, a.profile_id)
    return bool(p) and p.version != a.profile_version


def serialize(db: Session, a: VoiceStudioAsset) -> dict:
    p = db.get(VoiceStudioProfile, a.profile_id) if a.profile_id else None
    job = db.get(GenerationJob, a.job_id) if a.job_id else None
    done = sum(1 for s in a.segments if s["status"] == "done")
    return {"id": a.id, "title": a.title, "text": a.text, "language": a.language,
            "language_name": registry.NAMES.get(a.language, a.language), "engine_id": a.engine_id,
            "model_revision": a.model_revision, "settings": a.settings, "segments": a.segments, "status": a.status,
            "error": a.error, "progress": {"done": done, "total": len(a.segments)}, "duration_s": a.duration_s,
            "checks": a.checks, "profile": {"id": p.id, "name": p.name, "speaker_name": p.speaker_name} if p else None,
            "profile_deleted": a.profile_id is None and a.engine_id != "piper", "profile_version": a.profile_version,
            "engine_label": "Piper (standard voice)" if a.engine_id == "piper" else registry.engine(a.engine_id).get("label", a.engine_id)
            if _known_engine(a.engine_id) else a.engine_id,
            "outdated": outdated(db, a), "project_id": a.project_id, "project_asset_id": a.project_asset_id,
            "has_audio": bool(a.final_path), "job": {"id": job.id, "status": job.status, "error": job.error_message} if job else None,
            "created_at": a.created_at, "updated_at": a.updated_at}


def _known_engine(engine_id: str) -> bool:
    try:
        registry.engine(engine_id)
        return True
    except Exception:
        return False


def get(db: Session, asset_id: int) -> VoiceStudioAsset:
    a = db.get(VoiceStudioAsset, asset_id)
    if a is None:
        raise GenerationError("Generated audio not found.", 404)
    return a


def recover_interrupted(db: Session) -> int:
    n = 0
    for a in db.scalars(select(VoiceStudioAsset).where(VoiceStudioAsset.status.in_(["queued", "generating"]))):
        a.status, a.error = "failed", "Interrupted (Cinesaturn was closed). Use Retry; finished segments are kept."
        a.segments = [dict(s, status="failed") if s["status"] == "pending" else s for s in a.segments]
        n += 1
    db.commit()
    return n


def audio_path(a: VoiceStudioAsset) -> Path:
    if not a.final_path:
        raise GenerationError("This audio has no finished file yet.", 409)
    return storage.resolve(a.final_path)
