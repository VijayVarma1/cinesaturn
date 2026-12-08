"""
Audio engine: voice profiles, speech lines from the APPROVED screenplay (exact text), speech generation jobs,
and audio import (music / ambience / sfx) with a recorded licence basis.

Generated and imported audio are assets (kind="audio") so they share review, provenance and integrity checks
with images. Approval of every audio asset is a human decision.
"""

import hashlib
import re
import threading
import uuid
import wave
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.base import ProviderError
from app.ai.registry import AIRegistryError, get_config, get_provider, resolve_task
from app.core.config import DATA_DIR
from app.core.database import SessionLocal
from app.core.logging import logged_jobs
from app.director.service import _stage
from app.models import GenerationJob, Project
from app.models.audio import VoiceProfile
from app.models.gpu_asset import Asset
from app.models.project import utc_now
from app.models.screenplay import ScreenplayScene

SPEECH_TASK = "speech"
AUDIO_STAGE = "audio_production"
LOCKED = {"in_review", "approved", "completed"}
CATEGORIES = ["music", "ambience", "sfx"]
LICENCES = {"original": "Created by the user/organisation",
            "user_provided": "Provided by the user, who confirms they hold the rights",
            "licensed": "Licensed from a third party (source and licence recorded)",
            "public_domain": "Public domain (source recorded)"}
IMPORT_EXTENSIONS = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac"}
MAX_IMPORT_BYTES = 200 * 1024 * 1024
MAX_VARIANTS = 6
SPEECH_LOCK = threading.Lock()
AUDIO_ROOT = DATA_DIR / "audio"


class AudioError(Exception):
    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _locked(db: Session, project: Project) -> bool:
    stage = _stage(db, project.id, AUDIO_STAGE)
    return bool(stage and stage.status in LOCKED)


def _require_unlocked(db: Session, project: Project) -> None:
    if _locked(db, project):
        raise AudioError("The Audio stage is in review or approved. Reopen it to change audio.")


# ---------------------------------------------------------------- lines from the approved screenplay

def lines(db: Session, project: Project) -> tuple[int, list[dict]]:
    """Every narration/dialogue element of the approved screenplay, in order, with its exact text."""
    from app.screenplay.service import approved_screenplay

    sp = approved_screenplay(db, project)
    if sp is None:
        raise AudioError("Speech is generated from an approved, current screenplay. Approve one in Screenplay Studio.")
    out = []
    for scene in db.scalars(select(ScreenplayScene).where(ScreenplayScene.screenplay_id == sp.id)
                            .order_by(ScreenplayScene.number)):
        for i, e in enumerate((scene.content or {}).get("elements", [])):
            if e.get("type") in ("narration", "dialogue") and (e.get("text") or "").strip():
                out.append({"key": f"L{sp.id}-{scene.number:02d}-{i:02d}", "screenplay_id": sp.id,
                            "scene": scene.number, "element": i, "kind": e["type"],
                            "speaker": e.get("character") or "NARRATOR", "parenthetical": e.get("parenthetical"),
                            "text": e["text"].strip()})
    return sp.id, out


def _speech_assets(db: Session, project_id: int) -> list[Asset]:
    return list(db.scalars(select(Asset).where(Asset.project_id == project_id, Asset.kind == "audio",
                                               Asset.shot_id.is_not(None)).order_by(Asset.shot_id, Asset.variant)))


def approved_speech(db: Session, project_id: int, line_list: list[dict]) -> dict[str, Asset]:
    """Approved audio per line whose recorded text is exactly the current approved text."""
    texts = {ln["key"]: ln["text"] for ln in line_list}
    return {a.shot_id: a for a in _speech_assets(db, project_id)
            if a.status == "approved" and a.shot_id in texts and a.spec.get("text") == texts[a.shot_id]}


# ---------------------------------------------------------------- voices

def speech_models() -> list[dict]:
    out = []
    for m in get_config().models:
        if "speech_synthesis" in [c.value if hasattr(c, "value") else c for c in m.capabilities]:
            provider = get_provider(m.provider)
            out.append({"model_id": m.id, "provider": m.provider, "notes": m.notes,
                        "supports": getattr(provider, "supports", {}), "health": provider.health()})
    return out


def model_voices(model_id: str) -> list[dict]:
    model = next((m for m in get_config().models if m.id == model_id), None)
    if model is None:
        raise AudioError("Unknown speech model.", 404)
    try:
        return get_provider(model.provider).voices()
    except ProviderError as exc:
        raise AudioError(str(exc.args[0] if exc.args else exc), 503) from exc


def _default_model() -> str:
    try:
        _, candidates = resolve_task(SPEECH_TASK)
    except AIRegistryError as exc:
        raise AudioError(f"No speech model is configured: {exc}") from exc
    return candidates[0].id


def ensure_profiles(db: Session, project: Project, speakers: list[str]) -> dict[str, VoiceProfile]:
    have = {p.speaker: p for p in db.scalars(select(VoiceProfile).where(VoiceProfile.project_id == project.id))}
    for s in speakers:
        if s not in have:
            have[s] = VoiceProfile(project_id=project.id, speaker=s, model_id=_default_model(), voice="")
            db.add(have[s])
    db.commit()
    return have


# ---------------------------------------------------------------- character-linked voices (Phase 11 rework)

VOICE_GENDER = {"man": "male", "boy": "male", "woman": "female", "girl": "female"}
NARRATOR = "NARRATOR"


def speaker_key(name: str) -> str:
    """'THE KEEPER' and 'Keeper (V.O.)' -> 'keeper'."""
    key = re.sub(r"\(.*?\)", " ", (name or "").lower())
    return " ".join(w for w in re.findall(r"[a-z0-9']+", key) if w not in ("the", "a", "an"))


def character_for(db: Session, project_id: int, speaker: str):
    """The locked character identity a screenplay speaker is (exact name first, then a forgiving match)."""
    from app.models.storyboard import VisualIdentity

    chars = list(db.scalars(select(VisualIdentity).where(VisualIdentity.project_id == project_id,
                                                         VisualIdentity.kind == "character")))
    key = speaker_key(speaker)
    exact = [c for c in chars if speaker_key(c.name) == key]
    if exact:
        return exact[0]
    loose = [c for c in chars if key and (key in speaker_key(c.name).split() or speaker_key(c.name) in key.split())]
    return loose[0] if len(loose) == 1 else None


def voice_gender(voice: dict | None) -> str:
    g = str((voice or {}).get("gender") or "").strip().lower()
    return "male" if g.startswith("male") else "female" if g.startswith("female") else ""


def _voices_for(model_id: str, cache: dict) -> list[dict]:
    if model_id not in cache:
        try:
            cache[model_id] = model_voices(model_id)
        except AudioError:
            cache[model_id] = []
    return cache[model_id]


def voice_problem(p: VoiceProfile) -> str | None:
    """Why this voice does not fit the character (None = fine). A voice a person chose is reported, not refused."""
    if p.speaker == NARRATOR or (p.presentation or "") in ("", "non_human", "other", "narrator"):
        return None if p.voice or p.speaker == NARRATOR else f"{p.speaker}: no voice chosen."
    if not p.voice:
        want = VOICE_GENDER.get(p.presentation or "")
        return f"{p.speaker} is a {p.presentation}: no {want or 'suitable'} voice is installed for {p.model_id}. " \
               "Install one (Windows: Settings → Time & language → Speech) or choose a voice manually."
    want = VOICE_GENDER.get(p.presentation or "")
    if want and p.voice_gender and p.voice_gender != want:
        return f"{p.speaker} is a {p.presentation} but the voice '{p.voice}' is {p.voice_gender}."
    return None


def assign_voices(db: Session, project: Project) -> list[str]:
    """Link every voice to its character and pick a matching voice (presentation -> voice gender).

    Never rotates voices: a character gets a voice of its own gender, a different one from other characters when
    the engine has enough. A voice a person chose (source 'user') or a locked voice is kept as it is."""
    cache: dict = {}
    profiles = list(db.scalars(select(VoiceProfile).where(VoiceProfile.project_id == project.id)
                               .order_by(VoiceProfile.id)))
    taken: dict[str, set] = {}
    for p in profiles:
        identity = character_for(db, project.id, p.speaker) if p.speaker != NARRATOR else None
        if identity is not None:
            p.identity_id = identity.id
            p.presentation = (identity.attributes or {}).get("presentation") or p.presentation or ""
        elif p.speaker == NARRATOR:
            p.presentation = "narrator"
        voices = _voices_for(p.model_id, cache)
        current = next((v for v in voices if v.get("id") == p.voice), None)
        if current is not None:
            p.voice_gender = voice_gender(current) or p.voice_gender
            p.language = p.language or current.get("culture") or None
        if p.voice and (p.locked or p.source == "user"):
            taken.setdefault(p.model_id, set()).add(p.voice)
    for p in profiles:
        if p.locked or p.source == "user":
            continue
        voices = _voices_for(p.model_id, cache)
        want = VOICE_GENDER.get(p.presentation or "")
        fitting = [v for v in voices if not want or voice_gender(v) == want]
        if not fitting:
            p.voice, p.voice_gender, p.source = "", None, "auto"
            continue
        used = taken.setdefault(p.model_id, set())
        pick = next((v for v in fitting if v.get("id") not in used), fitting[0])
        p.voice, p.voice_gender, p.source = pick.get("id") or "", voice_gender(pick) or None, "auto"
        p.language = pick.get("culture") or p.language
        if p.speaker != NARRATOR:
            used.add(p.voice)
    db.commit()
    return [m for p in profiles if (m := voice_problem(p))]


def serialize_profile(p: VoiceProfile) -> dict:
    return {"id": p.id, "speaker": p.speaker, "model_id": p.model_id, "voice": p.voice, "speed": p.speed,
            "pitch": p.pitch, "volume": p.volume, "locked": p.locked, "identity_id": p.identity_id,
            "presentation": p.presentation, "language": p.language, "accent": p.accent, "style": p.style,
            "voice_gender": p.voice_gender, "source": p.source or "auto", "problem": voice_problem(p)}


def update_profile(db: Session, project: Project, profile_id: int, data: dict) -> VoiceProfile:
    _require_unlocked(db, project)
    p = db.get(VoiceProfile, profile_id)
    if p is None or p.project_id != project.id:
        raise AudioError("Voice profile not found.", 404)
    if p.locked and not data.get("unlock"):
        raise AudioError("This voice is locked. Unlock it to change it (generated lines keep their recorded voice).")
    if "model_id" in data and data["model_id"] not in {m["model_id"] for m in speech_models()}:
        raise AudioError("Unknown speech model.", 422)
    for key in ("model_id", "voice", "speed", "pitch", "volume", "locked", "language", "accent", "style"):
        if key in data and data[key] is not None:
            setattr(p, key, data[key])
    if data.get("voice") is not None or data.get("model_id") is not None:
        p.source = "user"                       # a person chose this voice: kept as it is, mismatches reported
        match = next((v for v in _voices_for(p.model_id, {}) if v.get("id") == p.voice), None)
        p.voice_gender = voice_gender(match) or None
    if data.get("unlock"):
        p.locked = False
    db.commit()
    db.refresh(p)
    return p


# ---------------------------------------------------------------- speech generation

def _active(db: Session, project_id: int) -> list[GenerationJob]:
    return list(db.scalars(select(GenerationJob).where(GenerationJob.project_id == project_id,
                                                       GenerationJob.task == SPEECH_TASK,
                                                       GenerationJob.status.in_(["queued", "running"]))))


def start_speech(db: Session, project: Project, keys: list[str] | None, mode: str = "missing") -> list[str]:
    _require_unlocked(db, project)
    if _active(db, project.id):
        raise AudioError("Speech generation is already running for this project.")
    _, line_list = lines(db, project)
    by_key = {ln["key"]: ln for ln in line_list}
    if mode == "missing":
        current = {a.shot_id for a in _speech_assets(db, project.id) if a.status != "rejected"
                   and a.spec.get("text") == by_key.get(a.shot_id, {}).get("text")}
        targets = [k for k in by_key if k not in current]
    else:
        unknown = [k for k in keys or [] if k not in by_key]
        if unknown or not keys:
            raise AudioError(f"Unknown line(s): {', '.join(unknown[:5]) or 'none selected'}.", 422)
        targets = list(dict.fromkeys(keys))
    if not targets:
        raise AudioError("Every line already has audio. Select lines to make new takes.")
    profiles = ensure_profiles(db, project, sorted({by_key[k]["speaker"] for k in targets}))
    # Phase 11 rework: a character speaks with a voice that fits them, never a rotated one
    if any(not prof.voice or (prof.identity_id is None and prof.speaker != NARRATOR) for prof in profiles.values()):
        assign_voices(db, project)
    blocked = [m for sp in sorted({by_key[k]["speaker"] for k in targets})
               if (m := voice_problem(profiles[sp])) and profiles[sp].source != "user"]
    if blocked:
        raise AudioError("Fix the voices first: " + " ".join(blocked))
    models = {m.id: m for m in get_config().models}
    ids = []
    for key in targets:
        ln, prof = by_key[key], profiles[by_key[key]["speaker"]]
        model = models.get(prof.model_id)
        if model is None:
            raise AudioError(f"Voice for {ln['speaker']} uses an unknown model '{prof.model_id}'.")
        highest = db.scalar(select(func.max(Asset.variant)).where(Asset.project_id == project.id,
                                                                    Asset.kind == "audio", Asset.shot_id == key))
        variant = 0 if highest is None else highest + 1
        if variant > MAX_VARIANTS:
            raise AudioError(f"{key} already has {MAX_VARIANTS + 1} takes. Approve or reject before making more.")
        job = GenerationJob(id=str(uuid.uuid4()), project_id=project.id, task=SPEECH_TASK, provider_id=model.provider,
                            model_id=model.id, status="queued",
                            request={"line": ln, "variant": variant, "voice": prof.voice,
                                     "voice_gender": prof.voice_gender, "presentation": prof.presentation,
                                     "settings": {"speed": prof.speed, "pitch": prof.pitch, "volume": prof.volume}})
        db.add(job)
        ids.append(job.id)
    db.commit()
    return ids


def wav_info(path: Path) -> dict:
    with wave.open(str(path), "rb") as w:
        frames, rate = w.getnframes(), w.getframerate()
        return {"duration": round(frames / rate, 3) if rate else 0.0, "sample_rate": rate, "channels": w.getnchannels()}


@logged_jobs("speech batch", "generation")
def run_speech_batch(job_ids: list[str], session_factory=SessionLocal) -> None:
    with SPEECH_LOCK:  # CPU engines, one line at a time; never touches the GPU
        for job_id in job_ids:
            with session_factory() as db:
                job = db.get(GenerationJob, job_id)
                if job is None or job.status != "queued":
                    continue
                job.status, job.started_at = "running", utc_now()
                db.commit()
                try:
                    _run_one(db, job)
                except (ProviderError, OSError, wave.Error, EOFError) as exc:
                    db.rollback()
                    job = db.get(GenerationJob, job_id)
                    job.status, job.finished_at = "failed", utc_now()
                    job.error_code = getattr(exc, "code", None) or "speech_error"
                    job.error_message = str(exc.args[0] if exc.args else exc)[:2000]
                    db.commit()


def _run_one(db: Session, job: GenerationJob) -> None:
    req = job.request
    ln = req["line"]
    model = next(m for m in get_config().models if m.id == job.model_id)
    folder = AUDIO_ROOT / f"project_{job.project_id}" / "speech"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"{ln['key']}_v{req['variant']:02d}.wav"
    result = get_provider(model.provider).synthesize(ln["text"], req["voice"] or None, req["settings"], out)
    info = wav_info(out)
    from app.video.review import pitch_hz, voice_range

    info["pitch_hz"] = pitch_hz(out)                 # Phase 11: what the voice actually sounds like
    info["voice_heard"] = voice_range(info["pitch_hz"])
    if info["duration"] <= 0:
        raise ProviderError("The speech engine wrote an empty file.", code="invalid_output")
    data = out.read_bytes()
    db.add(Asset(
        project_id=job.project_id, kind="audio", status="candidate", storyboard_id=None, shot_id=ln["key"],
        variant=req["variant"], relative_path=out.relative_to(DATA_DIR).as_posix(),
        sha256=hashlib.sha256(data).hexdigest(), width=None, height=None, job_id=job.id,
        spec={"category": ln["kind"], "text": ln["text"], "speaker": ln["speaker"], "scene": ln["scene"],
              "screenplay_id": ln["screenplay_id"], "element": ln["element"], "parenthetical": ln["parenthetical"],
              "duration": info["duration"], "voice": req["voice"] or None,
              "voice_gender": req.get("voice_gender"), "presentation": req.get("presentation"),
              "pitch_hz": info["pitch_hz"], "voice_heard": info["voice_heard"]},
        generation={"provider": model.provider, "model": model.id, "voice": req["voice"] or "(engine default)",
                    "settings": req["settings"], "engine": result, **info},
    ))
    job.status, job.finished_at = "succeeded", utc_now()
    job.duration_ms = result.get("elapsed_ms")
    job.result_json = {"relative_path": out.relative_to(DATA_DIR).as_posix(), **info}
    db.commit()


# ---------------------------------------------------------------- import

_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def validate_import(db: Session, project: Project, filename: str, category: str, licence: str, source_note: str) -> str:
    """Checks that need no file content; run before an upload is streamed to disk. Returns the extension."""
    _require_unlocked(db, project)
    if category not in CATEGORIES:
        raise AudioError(f"Category must be one of {', '.join(CATEGORIES)}.", 422)
    if licence not in LICENCES:
        raise AudioError(f"Licence basis must be one of {', '.join(LICENCES)}.", 422)
    if licence in ("licensed", "public_domain") and len(source_note.strip()) < 5:
        raise AudioError("Record where the audio comes from and its licence (source note).", 422)
    ext = Path(filename).suffix.lower()
    if ext not in IMPORT_EXTENSIONS:
        raise AudioError(f"Unsupported audio type '{ext}'. Allowed: {', '.join(sorted(IMPORT_EXTENSIONS))}.", 415)
    return ext


def staging_path(project: Project, filename: str) -> Path:
    folder = AUDIO_ROOT / f"project_{project.id}" / "imported"
    safe = _SAFE.sub("_", Path(filename).stem)[:60] or "audio"
    return folder / f"{uuid.uuid4().hex[:8]}_{safe}{Path(filename).suffix.lower()}"


def import_audio(db: Session, project: Project, filename: str, data: bytes, category: str, licence: str,
                 source_note: str) -> Asset:
    """In-memory variant (kept for callers that already hold the bytes)."""
    validate_import(db, project, filename, category, licence, source_note)
    if len(data) > MAX_IMPORT_BYTES:
        raise AudioError("Maximum audio import size is 200 MB.", 413)
    out = staging_path(project, filename)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    return import_audio_file(db, project, filename, out, hashlib.sha256(data).hexdigest(), category, licence, source_note)


def import_audio_file(db: Session, project: Project, filename: str, out: Path, sha256: str, category: str, licence: str,
                      source_note: str) -> Asset:
    """Register an audio file already streamed to `out` (Phase 8: uploads are never held in memory)."""
    from app.editing import ffmpeg

    validate_import(db, project, filename, category, licence, source_note)
    tool = ffmpeg.discover()
    if not tool["available"]:
        out.unlink(missing_ok=True)
        raise AudioError(tool["detail"])
    try:
        info = ffmpeg.probe_audio(tool["ffprobe"], out)
    except ffmpeg.FFmpegError as exc:
        out.unlink(missing_ok=True)
        raise AudioError(f"Not a readable audio file: {exc}", 422) from exc
    asset = Asset(project_id=project.id, kind="audio", status="candidate", storyboard_id=None, shot_id=None, variant=0,
                  relative_path=out.relative_to(DATA_DIR).as_posix(), sha256=sha256,
                  spec={"category": category, "licence": licence, "licence_meaning": LICENCES[licence],
                        "source_note": source_note.strip()[:500], "original_filename": filename[:200],
                        "duration": info["duration"]},
                  generation={"imported": True, **info})
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return asset


# ---------------------------------------------------------------- state

def _voice_studio_state(a: Asset) -> dict | None:
    """Voice Studio takes (0.20.0): which voice version made them, and whether the voice changed since.
    Possibly outdated takes are only flagged; nothing is regenerated automatically."""
    g = a.generation or {}
    eng = g.get("engine") if isinstance(g.get("engine"), dict) else {}
    pid = eng.get("voice_studio_profile_id") or g.get("voice_profile_id")
    if not pid:
        return None
    version = eng.get("voice_profile_version") or g.get("voice_profile_version")
    from sqlalchemy.orm import object_session
    from app.models.voice_studio import VoiceStudioProfile
    db = object_session(a)
    p = db.get(VoiceStudioProfile, int(pid)) if db is not None else None
    return {"profile_id": int(pid), "profile_version": version, "current_version": p.version if p else None,
            "profile_deleted": p is None, "outdated": p is None or (version is not None and p.version != version)}


def serialize_audio(a: Asset) -> dict:
    return {"id": a.id, "line_key": a.shot_id, "variant": a.variant, "status": a.status, "spec": a.spec,
            "generation": a.generation, "review_note": a.review_note, "created_at": a.created_at,
            "reviewed_at": a.reviewed_at, "duration": a.spec.get("duration"), "voice_studio": _voice_studio_state(a)}


def state(db: Session, project: Project) -> dict:
    stage = _stage(db, project.id, AUDIO_STAGE)
    try:
        sp_id, line_list = lines(db, project)
        reason = None
    except AudioError as exc:
        sp_id, line_list, reason = None, [], exc.message
    assets = _speech_assets(db, project.id)
    jobs = {j.request["line"]["key"]: j for j in db.scalars(
        select(GenerationJob).where(GenerationJob.project_id == project.id, GenerationJob.task == SPEECH_TASK)
        .order_by(GenerationJob.created_at))}
    approved = approved_speech(db, project.id, line_list)
    profiles = list(db.scalars(select(VoiceProfile).where(VoiceProfile.project_id == project.id)))
    imported = db.scalars(select(Asset).where(Asset.project_id == project.id, Asset.kind == "audio",
                                              Asset.shot_id.is_(None)).order_by(Asset.created_at.desc()))
    return {
        "project_id": project.id, "screenplay_id": sp_id, "unavailable_reason": reason,
        "stage_status": stage.status if stage else None, "locked": _locked(db, project),
        "lines": [{**ln, "takes": [serialize_audio(a) for a in assets if a.shot_id == ln["key"]],
                   "approved_asset_id": approved[ln["key"]].id if ln["key"] in approved else None,
                   "job": ({"status": jobs[ln["key"]].status, "error": jobs[ln["key"]].error_message}
                           if ln["key"] in jobs else None)} for ln in line_list],
        "approved_lines": len(approved),
        "speakers": sorted({ln["speaker"] for ln in line_list}),
        "profiles": [serialize_profile(p) for p in profiles],
        "imported": [serialize_audio(a) for a in imported],
        "active_jobs": len(_active(db, project.id)),
        "categories": CATEGORIES, "licences": LICENCES,
    }
