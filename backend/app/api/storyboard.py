import json

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Project
from app.storyboard import service
from app.storyboard.service import StoryboardError

router = APIRouter(prefix="/api/projects/{project_id}/storyboard", tags=["Storyboard"])


class IdentityEdit(BaseModel):
    prompt_fragment: str = Field(max_length=600)
    appearance: str = Field(default="", max_length=500)
    details: str = Field(default="", max_length=500)
    palette: str = Field(default="", max_length=200)
    distinguishing_features: str = Field(default="", max_length=300)
    presentation: str | None = Field(default=None, max_length=16)   # Phase 11: man, woman, boy, girl, non_human, other
    age: str | None = Field(default=None, max_length=40)


class IdentityCreate(BaseModel):
    kind: str
    name: str = Field(max_length=80)
    prompt_fragment: str = Field(max_length=600)


class Notes(BaseModel):
    notes: str = Field(min_length=1, max_length=2000)


class Approve(BaseModel):
    acknowledge_warnings: bool = False


class ReferenceFromAsset(BaseModel):
    asset_id: int
    crop: list[int] | None = Field(default=None, min_length=4, max_length=4)


class ReferenceGenerate(BaseModel):
    count: int = Field(default=2, ge=1, le=4)


def _project(db: Session, project_id: int, writable: bool = False) -> Project:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if writable and project.archived_at is not None:
        raise HTTPException(status_code=409, detail="Archived projects are read-only")
    return project


def _call(fn, *args):
    from app.images.references import ReferenceError

    try:
        return fn(*args)
    except (StoryboardError, ReferenceError) as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("")
def get_state(project_id: int, db: Session = Depends(get_db)):
    return service.state(db, _project(db, project_id))


# ---- identities
@router.post("/identities/propose", status_code=202)
def propose_identities(project_id: int, background: BackgroundTasks, db: Session = Depends(get_db)):
    project = _project(db, project_id, True)
    job = _call(service.start_identities, db, project)
    background.add_task(service.run_identity_job, job.id)
    return service.state(db, project)


@router.post("/identities", status_code=201)
def create_identity(project_id: int, body: IdentityCreate, db: Session = Depends(get_db)):
    project = _project(db, project_id, True)
    _call(service.create_identity, db, project, body.kind, body.name, body.prompt_fragment)
    return service.state(db, project)


@router.put("/identities/{identity_id}")
def edit_identity(project_id: int, identity_id: int, body: IdentityEdit, db: Session = Depends(get_db)):
    project = _project(db, project_id, True)
    _call(service.update_identity, db, project, identity_id, body.model_dump(exclude_none=True))
    return service.state(db, project)


@router.post("/identities/{identity_id}/lock")
def lock_identity(project_id: int, identity_id: int, db: Session = Depends(get_db)):
    project = _project(db, project_id, True)
    _call(service.set_locked, db, project, identity_id, True)
    return service.state(db, project)


# ---- reference images (Phase 7.1, B-26): always a person's choice
@router.post("/identities/{identity_id}/reference")
def set_reference(project_id: int, identity_id: int, body: ReferenceFromAsset, db: Session = Depends(get_db)):
    from app.images import references

    project = _project(db, project_id, True)
    _call(references.set_from_asset, db, project, identity_id, body.asset_id, body.crop)
    return service.state(db, project)


@router.post("/identities/{identity_id}/reference/upload")
async def upload_reference(project_id: int, identity_id: int, file: UploadFile = File(...),
                           db: Session = Depends(get_db)):
    from app.images import references

    project = _project(db, project_id, True)
    data = await file.read(references.MAX_UPLOAD_BYTES + 1)
    _call(references.set_from_upload, db, project, identity_id, data, file.filename or "upload")
    return service.state(db, project)


@router.post("/identities/{identity_id}/reference/generate", status_code=202)
def generate_reference(project_id: int, identity_id: int, background: BackgroundTasks,
                       body: ReferenceGenerate | None = None, db: Session = Depends(get_db)):
    from app.images import references
    from app.images.service import run_image_batch

    project = _project(db, project_id, True)
    job_ids = _call(references.start_reference_generation, db, project, identity_id, (body.count if body else 2))
    background.add_task(run_image_batch, job_ids)
    return {"queued": len(job_ids), "job_ids": job_ids}


@router.delete("/identities/{identity_id}/reference")
def clear_reference(project_id: int, identity_id: int, db: Session = Depends(get_db)):
    from app.images import references

    project = _project(db, project_id, True)
    _call(references.clear, db, project, identity_id)
    return service.state(db, project)


@router.post("/identities/{identity_id}/unlock")
def unlock_identity(project_id: int, identity_id: int, db: Session = Depends(get_db)):
    project = _project(db, project_id, True)
    _call(service.set_locked, db, project, identity_id, False)
    return service.state(db, project)


# ---- storyboard
@router.post("/generate", status_code=202)
def generate(project_id: int, background: BackgroundTasks, db: Session = Depends(get_db)):
    project = _project(db, project_id, True)
    sb = _call(service.start_storyboard, db, project)
    background.add_task(service.run_storyboard_writing, sb.id)
    return service.state(db, project)


@router.post("/{storyboard_id}/scenes/{number}/revise", status_code=202)
def revise(project_id: int, storyboard_id: int, number: int, body: Notes,
           background: BackgroundTasks, db: Session = Depends(get_db)):
    project = _project(db, project_id, True)
    _call(service.revise_scene, db, project, storyboard_id, number, body.notes)
    background.add_task(service.run_storyboard_writing, storyboard_id)
    return service.state(db, project)


@router.post("/{storyboard_id}/regenerate-failed", status_code=202)
def regenerate_failed(project_id: int, storyboard_id: int, background: BackgroundTasks, db: Session = Depends(get_db)):
    project = _project(db, project_id, True)
    _call(service.regenerate_failed, db, project, storyboard_id)
    background.add_task(service.run_storyboard_writing, storyboard_id)
    return service.state(db, project)


@router.post("/{storyboard_id}/approve")
def approve(project_id: int, storyboard_id: int, body: Approve | None = None, db: Session = Depends(get_db)):
    project = _project(db, project_id, True)
    _call(service.approve, db, project, storyboard_id, bool(body and body.acknowledge_warnings))
    return service.state(db, project)


@router.get("/{storyboard_id}/image-specs.json")
def image_specs(project_id: int, storyboard_id: int, db: Session = Depends(get_db)):
    data = _call(service.export_specs, db, _project(db, project_id), storyboard_id)
    return Response(json.dumps(data, indent=2, ensure_ascii=False), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="storyboard_v{data["storyboard_version"]}_image_specs.json"'})


@router.get("/{storyboard_id}/shot-list.csv", response_class=PlainTextResponse)
def shot_list(project_id: int, storyboard_id: int, db: Session = Depends(get_db)):
    text = _call(service.export_csv, db, _project(db, project_id), storyboard_id)
    return PlainTextResponse(text, media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": 'attachment; filename="shot_list.csv"'})
