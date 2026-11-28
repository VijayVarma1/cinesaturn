from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.audio import mix as mixes
from app.audio import service
from app.audio.service import AudioError
from app.core.database import get_db
from app.models import Project

router = APIRouter(tags=["Audio"])


class SpeechRequest(BaseModel):
    mode: str = Field(default="missing", pattern="^(missing|selected)$")
    line_keys: list[str] | None = Field(default=None, max_length=500)


class ProfileUpdate(BaseModel):
    model_id: str | None = None
    voice: str | None = Field(default=None, max_length=200)
    speed: float | None = Field(default=None, ge=0.5, le=2.0)
    pitch: float | None = Field(default=None, ge=-12, le=12)
    volume: float | None = Field(default=None, ge=0, le=1.5)
    locked: bool | None = None
    unlock: bool = False
    language: str | None = Field(default=None, max_length=32)     # Phase 11: what the voice is
    accent: str | None = Field(default=None, max_length=64)
    style: str | None = Field(default=None, max_length=200)


class MixEdit(BaseModel):
    content: dict
    note: str = Field(default="", max_length=1000)


class Approve(BaseModel):
    acknowledge_warnings: bool = False


class SrtImport(BaseModel):
    text: str = Field(min_length=1, max_length=2_000_000)


def _project(db: Session, project_id: int, writable: bool = False) -> Project:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if writable and project.archived_at is not None:
        raise HTTPException(status_code=409, detail="Archived projects are read-only")
    return project


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except AudioError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/api/projects/{project_id}/audio")
def audio_state(project_id: int, db: Session = Depends(get_db)):
    project = _project(db, project_id)
    return {**service.state(db, project), "mix": mixes.mix_state(db, project), "models": service.speech_models()}


@router.get("/api/audio/models/{model_id}/voices")
def voices(model_id: str):
    return _call(service.model_voices, model_id)


@router.put("/api/projects/{project_id}/audio/voices/{profile_id}")
def update_voice(project_id: int, profile_id: int, body: ProfileUpdate, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    p = _call(service.update_profile, db, project, profile_id, body.model_dump(exclude_unset=True))
    return {"id": p.id, "speaker": p.speaker, "model_id": p.model_id, "voice": p.voice, "speed": p.speed,
            "pitch": p.pitch, "volume": p.volume, "locked": p.locked}


@router.post("/api/projects/{project_id}/audio/voices/init")
def init_voices(project_id: int, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    _, line_list = _call(service.lines, db, project)
    _call(service.ensure_profiles, db, project, sorted({ln["speaker"] for ln in line_list}))
    _call(service.assign_voices, db, project)          # Phase 11: each character gets a voice that fits them
    return service.state(db, project)["profiles"]


@router.post("/api/projects/{project_id}/audio/speech", status_code=202)
def generate_speech(project_id: int, body: SpeechRequest, background: BackgroundTasks, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    ids = _call(service.start_speech, db, project, body.line_keys, body.mode)
    background.add_task(service.run_speech_batch, ids)
    return {"queued": len(ids), "job_ids": ids}


@router.post("/api/projects/{project_id}/audio/import", status_code=201)
async def import_audio(project_id: int, file: UploadFile = File(...), category: str = Form(...),
                       licence: str = Form(...), source_note: str = Form(default=""), db: Session = Depends(get_db)):
    from app.core.uploads import UploadTooLarge, save_upload

    project = _project(db, project_id, writable=True)
    name = file.filename or "audio"
    _call(service.validate_import, db, project, name, category, licence, source_note)   # before any bytes are stored
    out = service.staging_path(project, name)
    try:
        _, sha = await save_upload(file, out, service.MAX_IMPORT_BYTES)
    except UploadTooLarge as exc:
        raise HTTPException(status_code=413, detail=f"Maximum audio import size is 200 MB. {exc}") from exc
    finally:
        await file.close()
    asset = _call(service.import_audio_file, db, project, name, out, sha, category, licence, source_note)
    return service.serialize_audio(asset)


@router.post("/api/projects/{project_id}/audio/mix/generate", status_code=201)
def generate_mix(project_id: int, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    return mixes.serialize(db, project, _call(mixes.generate, db, project))


@router.put("/api/projects/{project_id}/audio/mix/{mix_id}")
def edit_mix(project_id: int, mix_id: int, body: MixEdit, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    return mixes.serialize(db, project, _call(mixes.edit, db, project, mix_id, body.content, body.note))


@router.post("/api/projects/{project_id}/audio/mix/{mix_id}/refresh-speech")
def refresh_speech(project_id: int, mix_id: int, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    return mixes.serialize(db, project, _call(mixes.refresh_speech, db, project, mix_id))


@router.post("/api/projects/{project_id}/audio/mix/{mix_id}/render")
def render_mix(project_id: int, mix_id: int, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    return mixes.serialize(db, project, _call(mixes.render, db, project, mix_id))


@router.post("/api/projects/{project_id}/audio/mix/{mix_id}/approve")
def approve_mix(project_id: int, mix_id: int, body: Approve, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    return mixes.serialize(db, project, _call(mixes.approve, db, project, mix_id, body.acknowledge_warnings))


@router.post("/api/projects/{project_id}/audio/mix/{mix_id}/subtitles")
def import_subtitles(project_id: int, mix_id: int, body: SrtImport, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    return mixes.serialize(db, project, _call(mixes.import_srt, db, project, mix_id, body.text))


@router.get("/api/projects/{project_id}/audio/mix/{mix_id}/subtitles.{fmt}")
def export_subtitles(project_id: int, mix_id: int, fmt: str, db: Session = Depends(get_db)):
    if fmt not in ("srt", "vtt"):
        raise HTTPException(status_code=404, detail="Use .srt or .vtt")
    project = _project(db, project_id)
    m = _call(mixes._mix, db, project, mix_id)
    media = "application/x-subrip" if fmt == "srt" else "text/vtt"
    return PlainTextResponse(mixes.subtitles(m, fmt), media_type=media, headers={
        "Content-Disposition": f'attachment; filename="project{project_id}_mix_v{m.version}.{fmt}"'})


@router.get("/api/audio/mix/{mix_id}/file")
def mix_file(mix_id: int, db: Session = Depends(get_db)):
    return FileResponse(_call(mixes.mix_file, db, mix_id), media_type="audio/wav")


@router.post("/api/projects/{project_id}/audio/mix/{mix_id}/preview", status_code=201)
def preview_with_video(project_id: int, mix_id: int, db: Session = Depends(get_db)):
    from app.editing import render

    project = _project(db, project_id, writable=True)
    m = _call(mixes._mix, db, project, mix_id)
    try:
        job = render.mux_preview(db, project, m, mixes.subtitles(m, "srt"))
    except render.TimelineError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return render.serialize(job)
