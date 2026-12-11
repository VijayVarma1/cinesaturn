"""Voice Studio REST API (/api/voice). Consent, path and GPU rules are enforced in app.voice, not here."""
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.voice_studio import VoiceStudioAudit, VoiceStudioProfile
from app.voice import (audio_io, consent, generation, library, profiles, registry, runtime, segment, storage,
                       trainer, transcripts)

router = APIRouter(prefix="/api/voice", tags=["Voice Studio"])
ERRORS = (profiles.ProfileError, consent.ConsentError, generation.GenerationError, library.LibraryError,
          storage.StorageError, audio_io.AudioError, registry.RoutingError, runtime.RuntimeUnavailable)


def _call(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except ERRORS as exc:
        raise HTTPException(status_code=getattr(exc, "status", 400),
                            detail={"message": exc.message, "code": getattr(exc, "code", None)}) from exc


# ----------------------------------------------------------------- runtime / languages

class SettingsIn(BaseModel):
    data_dir: str | None = Field(default=None, max_length=400)
    runtime_dir: str | None = Field(default=None, max_length=400)


@router.get("/status")
def status():
    st = runtime.status()
    st.update({"limits": audio_io.LIMITS, "transcription": transcripts.available(),
               "ffmpeg": bool(audio_io.discover().get("path")), "settings": storage.settings()})
    return st


@router.put("/settings")
def put_settings(body: SettingsIn, db: Session = Depends(get_db)):
    data = {}
    if body.data_dir is not None:
        if db.scalar(select(func.count()).select_from(VoiceStudioProfile)):
            raise HTTPException(409, detail={"message": "The voice data folder can only change while no profile exists "
                                                        "(move it with a backup and restore)."})
        p = Path(body.data_dir).expanduser()
        if not p.is_absolute():
            raise HTTPException(422, detail={"message": "Give the full path of the folder."})
        p.mkdir(parents=True, exist_ok=True)
        data["data_dir"] = str(p)
    if body.runtime_dir is not None:
        p = Path(body.runtime_dir).expanduser()
        if not p.is_absolute() or not p.is_dir():
            raise HTTPException(422, detail={"message": "The runtime folder must exist."})
        data["runtime_dir"] = str(p)
    storage.save_settings(data)
    registry.reload()
    return runtime.status()


@router.get("/languages")
def languages():
    return {"offered": registry.offered_languages(), "matrix": registry.language_matrix()}


class TextIn(BaseModel):
    text: str = Field(max_length=segment.MAX_TEXT)
    language: str = "en"


@router.post("/detect-language")
def detect(body: TextIn):
    return registry.detect_language(body.text)


@router.post("/segments/preview")
def preview_segments(body: TextIn):
    try:
        segs = segment.segment(body.text, body.language)
    except segment.SegmentError as exc:
        raise HTTPException(422, detail={"message": str(exc)}) from exc
    return {"segments": [{k: s[k] for k in ("i", "text", "start", "end", "paragraph_end")} for s in segs],
            "counts": segment.counts(body.text)}


@router.post("/runtime/stop")
def stop_runtime(db: Session = Depends(get_db)):
    from app.ai import gpu
    from app.ai.jobs import GPU_LOCK
    if not GPU_LOCK.acquire(timeout=5):
        raise HTTPException(409, detail={"message": "A GPU job is running; try again when it finishes."})
    try:
        if runtime.running():
            gpu.release(db)
        return runtime.status()
    except gpu.GpuUnavailable as exc:
        raise HTTPException(503, detail={"message": exc.message}) from exc
    finally:
        GPU_LOCK.release()


# ----------------------------------------------------------------- profiles

class ProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    speaker_name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=4000)
    default_language: str = Field(default="en", max_length=16)


class ProfilePatch(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    speaker_name: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=4000)
    default_language: str | None = Field(default=None, max_length=16)
    status: str | None = Field(default=None, pattern="^(draft|archived)$")


class DeleteIn(BaseModel):
    confirm_name: str = Field(max_length=200)


@router.get("/profiles")
def list_profiles(db: Session = Depends(get_db)):
    return [profiles.serialize(db, p) for p in db.scalars(select(VoiceStudioProfile).order_by(VoiceStudioProfile.name))]


@router.post("/profiles", status_code=201)
def create_profile(body: ProfileIn, db: Session = Depends(get_db)):
    p = _call(profiles.create, db, body.model_dump())
    return profiles.serialize(db, p, detail=True)


@router.get("/profiles/{pid}")
def get_profile(pid: int, db: Session = Depends(get_db)):
    p = _call(profiles.get, db, pid)
    out = profiles.serialize(db, p, detail=True)
    out["trainer"] = trainer.progress(db, p)
    return out


@router.patch("/profiles/{pid}")
def patch_profile(pid: int, body: ProfilePatch, db: Session = Depends(get_db)):
    p = _call(profiles.get, db, pid)
    _call(profiles.update, db, p, body.model_dump(exclude_none=True))
    return profiles.serialize(db, p, detail=True)


@router.post("/profiles/{pid}/delete")
def delete_profile(pid: int, body: DeleteIn, db: Session = Depends(get_db)):
    p = _call(profiles.get, db, pid)
    return _call(profiles.delete, db, p, body.confirm_name)


class ConsentIn(BaseModel):
    speaker_name: str = Field(max_length=120)
    relationship: str = Field(pattern="^(self|authorised)$")
    recorded_by: str = Field(max_length=120)
    statement: str = Field(max_length=4000)
    method: str = Field(default="typed_attestation", max_length=32)
    scope: dict
    expires_at: str | None = Field(default=None, max_length=40)
    confirm: bool = False


class RevokeIn(BaseModel):
    reason: str = Field(default="", max_length=500)


@router.post("/profiles/{pid}/consents", status_code=201)
def add_consent(pid: int, body: ConsentIn, db: Session = Depends(get_db)):
    p = _call(profiles.get, db, pid)
    c = _call(consent.record, db, p, body.model_dump())
    profiles.refresh_status(db, p)
    return consent.serialize(c)


@router.post("/profiles/{pid}/consents/{cid}/revoke")
def revoke_consent(pid: int, cid: int, body: RevokeIn, db: Session = Depends(get_db)):
    p = _call(profiles.get, db, pid)
    c = _call(consent.revoke, db, p, cid, body.reason)
    profiles.refresh_status(db, p)
    return consent.serialize(c)


@router.post("/profiles/{pid}/recordings", status_code=201)
async def upload_recording(pid: int, file: UploadFile = File(...), language: str = Form(...),
                           transcript: str = Form(""), style: str = Form("neutral"), source: str = Form("upload"),
                           prompt_id: str | None = Form(None), db: Session = Depends(get_db)):
    p = _call(profiles.get, db, pid)
    data = await file.read(audio_io.LIMITS["max_upload_bytes"] + 1)
    if prompt_id and not transcript:
        pr = trainer.prompt(prompt_id)
        transcript = pr["text"] if pr else ""
    rec = _call(profiles.add_recording, db, p, file.filename or "recording", data, language=language,
                transcript=transcript, style=style, source=source, prompt_id=prompt_id)
    return profiles.serialize_recording(rec)


class TranscriptIn(BaseModel):
    transcript: str = Field(max_length=5000)


def _rec(db, pid, rid):
    p = _call(profiles.get, db, pid)
    return p, _call(profiles.recording, db, p, rid)


@router.patch("/profiles/{pid}/recordings/{rid}")
def set_transcript(pid: int, rid: int, body: TranscriptIn, db: Session = Depends(get_db)):
    p, r = _rec(db, pid, rid)
    return profiles.serialize_recording(_call(profiles.set_transcript, db, p, r, body.transcript))


@router.post("/profiles/{pid}/recordings/{rid}/remove")
def remove_recording(pid: int, rid: int, db: Session = Depends(get_db)):
    p, r = _rec(db, pid, rid)
    _call(profiles.remove_recording, db, p, r)
    return {"removed": rid}


@router.post("/profiles/{pid}/recordings/{rid}/reprocess")
def reprocess(pid: int, rid: int, db: Session = Depends(get_db)):
    p, r = _rec(db, pid, rid)
    return profiles.serialize_recording(_call(profiles.reprocess, db, p, r))


@router.post("/profiles/{pid}/recordings/{rid}/transcribe")
def transcribe(pid: int, rid: int, db: Session = Depends(get_db)):
    p, r = _rec(db, pid, rid)
    return _call(transcripts.transcribe, storage.resolve(r.working_path), r.language)


@router.get("/profiles/{pid}/recordings/{rid}/audio")
def recording_audio(pid: int, rid: int, kind: str = Query("working", pattern="^(working|original)$"),
                    db: Session = Depends(get_db)):
    p, r = _rec(db, pid, rid)
    path = _call(storage.resolve, r.working_path if kind == "working" else r.original_path)
    return FileResponse(path, filename=r.original_name if kind == "original" else f"recording_{r.id}.wav")


class ReferenceIn(BaseModel):
    language: str = Field(max_length=16)
    recording_id: int | None = None


@router.post("/profiles/{pid}/references", status_code=201)
def prepare_reference(pid: int, body: ReferenceIn, db: Session = Depends(get_db)):
    p = _call(profiles.get, db, pid)
    ref = _call(profiles.prepare_references, db, p, body.language, body.recording_id)
    return {"id": ref.id, "language": ref.language, "seconds": ref.duration_s, "version": ref.profile_version}


@router.get("/profiles/{pid}/references/{lang}/audio")
def reference_audio(pid: int, lang: str, db: Session = Depends(get_db)):
    p = _call(profiles.get, db, pid)
    ref = profiles.active_references(db, p.id).get(lang)
    if ref is None:
        raise HTTPException(404, detail={"message": "No reference for that language."})
    return FileResponse(_call(storage.resolve, ref.path), filename=f"reference_{lang}.wav")


@router.get("/profiles/{pid}/versions")
def versions(pid: int, db: Session = Depends(get_db)):
    return profiles.versions(db, _call(profiles.get, db, pid))


@router.get("/profiles/{pid}/compare")
def compare(pid: int, a: int, b: int, db: Session = Depends(get_db)):
    return _call(profiles.compare, db, _call(profiles.get, db, pid), a, b)


class FolderIn(BaseModel):
    folder: str = Field(max_length=400)


@router.post("/profiles/{pid}/export")
def export_profile(pid: int, body: FolderIn, db: Session = Depends(get_db)):
    p = _call(profiles.get, db, pid)
    out = _call(profiles.export, db, p, body.folder)
    return {"path": str(out), "bytes": out.stat().st_size}


class RestoreIn(BaseModel):
    path: str = Field(max_length=400)


@router.post("/profiles/restore", status_code=201)
def restore_profile(body: RestoreIn, db: Session = Depends(get_db)):
    pkg = Path(body.path.strip().strip('"')).expanduser()
    if not pkg.is_absolute() or not pkg.is_file() or not pkg.name.lower().endswith(".zip"):
        raise HTTPException(422, detail={"message": "Choose a voice profile package (.cfvoice.zip)."})
    p = _call(profiles.restore, db, pkg)
    return profiles.serialize(db, p, detail=True)


@router.get("/trainer/scripts")
def trainer_scripts(language: str | None = None):
    return trainer.scripts(language)


@router.get("/audit")
def audit_log(profile_id: int | None = None, limit: int = Query(100, ge=1, le=1000), db: Session = Depends(get_db)):
    stmt = select(VoiceStudioAudit).order_by(VoiceStudioAudit.id.desc()).limit(limit)
    if profile_id:
        stmt = stmt.where(VoiceStudioAudit.profile_id == profile_id)
    return [{"id": e.id, "at": e.at, "action": e.action, "profile_id": e.profile_id, "detail": e.detail}
            for e in db.scalars(stmt)]


# ----------------------------------------------------------------- generation

class GenerateIn(BaseModel):
    profile_id: int | None = None          # required for Voice Studio profiles; not used with engine_id "piper"
    text: str = Field(min_length=1, max_length=segment.MAX_TEXT)
    language: str = Field(max_length=16)
    title: str = Field(default="", max_length=200)
    engine_id: str | None = Field(default=None, max_length=64)
    allow_fallback: bool = False
    device: str | None = Field(default=None, pattern="^(cuda|cpu)$")
    project_id: int | None = None
    pronunciations: list[dict] = Field(default_factory=list, max_length=200)
    settings: dict = Field(default_factory=dict)
    gap_s: float = Field(default=0.3, ge=0, le=2)
    paragraph_gap_s: float = Field(default=0.7, ge=0, le=4)
    use: str | None = Field(default=None, max_length=40)
    max_chars: int | None = Field(default=None, ge=40, le=600)


@router.post("/generate", status_code=202)
def generate(body: GenerateIn, background: BackgroundTasks, db: Session = Depends(get_db)):
    a = _call(generation.create, db, body.model_dump())
    background.add_task(generation.run, a.id)
    return generation.serialize(db, a)


@router.get("/generations/{aid}")
def get_generation(aid: int, db: Session = Depends(get_db)):
    return generation.serialize(db, _call(generation.get, db, aid))


@router.post("/generations/{aid}/cancel")
def cancel(aid: int, db: Session = Depends(get_db)):
    return generation.serialize(db, _call(generation.cancel, db, _call(generation.get, db, aid)))


@router.post("/generations/{aid}/retry", status_code=202)
def retry(aid: int, background: BackgroundTasks, db: Session = Depends(get_db)):
    a = _call(generation.retry, db, _call(generation.get, db, aid))
    background.add_task(generation.run, a.id)
    return generation.serialize(db, a)


class SegmentIn(BaseModel):
    text: str | None = Field(default=None, max_length=2000)


@router.post("/generations/{aid}/segments/{index}/regenerate", status_code=202)
def regenerate(aid: int, index: int, body: SegmentIn, background: BackgroundTasks, db: Session = Depends(get_db)):
    a = _call(generation.regenerate_segment, db, _call(generation.get, db, aid), index, body.text)
    background.add_task(generation.run, a.id)
    return generation.serialize(db, a)


@router.get("/generations/{aid}/audio")
def generation_audio(aid: int, db: Session = Depends(get_db)):
    a = _call(generation.get, db, aid)
    return FileResponse(_call(generation.audio_path, a), media_type="audio/wav", filename=f"voice_{a.id}.wav")


@router.get("/generations/{aid}/segments/{index}/audio")
def segment_audio(aid: int, index: int, take: int | None = None, db: Session = Depends(get_db)):
    a = _call(generation.get, db, aid)
    seg = next((s for s in a.segments if s["i"] == index), None)
    takes = (seg or {}).get("takes") or []
    t = next((x for x in takes if x["take"] == (take or seg.get("current_take"))), None) if seg else None
    if t is None:
        raise HTTPException(404, detail={"message": "No audio for that segment yet."})
    return FileResponse(_call(storage.resolve, t["file"]), media_type="audio/wav")


# ----------------------------------------------------------------- library

@router.get("/library")
def browse(q: str = "", profile_id: int | None = None, language: str | None = None, project_id: int | None = None,
           status: str | None = None, sort: str = "newest", db: Session = Depends(get_db)):
    return library.browse(db, q, profile_id, language, project_id, status, sort)


class RenameIn(BaseModel):
    title: str = Field(max_length=200)


@router.patch("/library/{aid}")
def rename(aid: int, body: RenameIn, db: Session = Depends(get_db)):
    a = _call(generation.get, db, aid)
    return generation.serialize(db, _call(library.rename, db, a, body.title))


class ExportIn(BaseModel):
    folder: str = Field(max_length=400)
    format: str = Field(default="wav", pattern="^(wav|mp3)$")
    sample_rate: int = 48000
    channels: int = Field(default=1, ge=1, le=2)
    loudness: float | None = Field(default=-16.0, ge=-30, le=-6)
    filename: str | None = Field(default=None, max_length=120)


@router.post("/library/{aid}/export")
def export_audio(aid: int, body: ExportIn, db: Session = Depends(get_db)):
    a = _call(generation.get, db, aid)
    return _call(library.export, db, a, body.folder, body.format, body.sample_rate, body.channels, body.loudness,
                 body.filename)


class ProjectIn(BaseModel):
    project_id: int


@router.post("/library/{aid}/save-to-project", status_code=201)
def save_to_project(aid: int, body: ProjectIn, db: Session = Depends(get_db)):
    a = _call(generation.get, db, aid)
    asset = _call(library.save_to_project, db, a, body.project_id)
    return {"project_asset_id": asset.id, "project_id": asset.project_id}


class ConfirmIn(BaseModel):
    confirm: bool = False


@router.post("/library/{aid}/delete")
def delete_audio(aid: int, body: ConfirmIn, db: Session = Depends(get_db)):
    a = _call(generation.get, db, aid)
    return _call(library.delete, db, a, body.confirm)
