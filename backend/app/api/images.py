from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai import gpu
from app.core.database import get_db
from app.images import service
from app.images.service import ImageError
from app.models import Project

router = APIRouter(tags=["Images & GPU"])


class GenerateRequest(BaseModel):
    mode: str = Field(default="missing", pattern="^(missing|selected)$")
    shot_ids: list[str] | None = Field(default=None, max_length=100)
    profile: str | None = Field(default=None, pattern="^(standard|gpu_production|high_quality)$")


class ReviewRequest(BaseModel):
    note: str = Field(default="", max_length=1000)
    acknowledge_flags: bool = False     # Phase 11: "I watched this clip" when its automatic check flagged it


def _project(db: Session, project_id: int, writable: bool = False) -> Project:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if writable and project.archived_at is not None:
        raise HTTPException(status_code=409, detail="Archived projects are read-only")
    return project


def _call(fn, *args):
    try:
        return fn(*args)
    except ImageError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except gpu.GpuUnavailable as exc:
        raise HTTPException(status_code=409, detail=exc.message) from exc


@router.get("/api/projects/{project_id}/images")
def get_state(project_id: int, db: Session = Depends(get_db)):
    return service.state(db, _project(db, project_id))


@router.get("/api/assets")
def list_assets(project_id: int | None = None, status: str | None = Query(default=None, pattern="^(candidate|approved|rejected)$"),
                kind: str | None = None, search: str = Query(default="", max_length=60),
                limit: int = Query(default=60, ge=1, le=200), offset: int = Query(default=0, ge=0),
                db: Session = Depends(get_db)):
    return service.library(db, project_id=project_id, status=status, kind=kind, search=search, limit=limit, offset=offset)


@router.get("/api/assets/{asset_id}")
def get_asset(asset_id: int, verify: bool = False, db: Session = Depends(get_db)):
    return _call(service.asset_detail, db, asset_id, verify)


@router.post("/api/projects/{project_id}/images/generate", status_code=202)
def generate(project_id: int, body: GenerateRequest, background: BackgroundTasks, db: Session = Depends(get_db)):
    from app.core import config

    if config.OPERATING_MODE == "standard":
        raise HTTPException(status_code=409, detail="Image generation needs GPU Production Mode. Standard Mode is "
                                                    "selected; text cards, editing and rendering still work.")
    project = _project(db, project_id, True)
    job_ids = _call(service.start_images, db, project, body.shot_ids, body.mode, None, body.profile)
    background.add_task(service.run_image_batch, job_ids)
    return {"queued": len(job_ids), "job_ids": job_ids}


class RegenerateRequest(BaseModel):
    reason: str = Field(pattern="^(corrupted|anatomy|identity|composition|lighting|other)$")
    identity: str | None = Field(default=None, max_length=200)
    model: str | None = Field(default=None, max_length=300)        # switch model (None = keep the image's model)
    profile: str | None = Field(default=None, pattern="^(standard|gpu_production|high_quality)$")


class ShotSettingsRequest(BaseModel):
    model: str | None = Field(default=None, max_length=300)
    profile: str | None = Field(default=None, pattern="^(standard|gpu_production|high_quality)$")
    use_default_model: bool = False


class ModelKeyRequest(BaseModel):
    key: str = Field(max_length=300)


@router.post("/api/assets/{asset_id}/regenerate", status_code=202)
def regenerate(asset_id: int, body: RegenerateRequest, background: BackgroundTasks, db: Session = Depends(get_db)):
    """Failure-aware regeneration of one shot: only the parameters related to the stated failure change."""
    from app.core import config

    if config.OPERATING_MODE == "standard":
        raise HTTPException(status_code=409, detail="Image generation needs GPU Production Mode.")
    job_ids = _call(service.regenerate_asset, db, asset_id, body.reason, body.identity, body.model, body.profile)
    background.add_task(service.run_image_batch, job_ids)
    return {"queued": len(job_ids), "job_ids": job_ids}


@router.put("/api/projects/{project_id}/images/shots/{shot_id}/settings")
def shot_settings(project_id: int, shot_id: str, body: ShotSettingsRequest, db: Session = Depends(get_db)):
    """Image model / quality profile for one shot only."""
    project = _project(db, project_id, True)
    return _call(service.set_shot_settings, db, project, shot_id, body.model, body.profile, body.use_default_model)


def _registry_call(fn, *args):
    from app.images.model_registry import RegistryError
    try:
        return fn(*args)
    except RegistryError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/api/images/models")
def image_models(refresh: bool = False, auto_validate: bool = False):
    """Discovered image models. refresh=true rescans the model folders (cheap: cached by size and date).
    auto_validate=true starts the GPU test of compatible models that have never been validated."""
    from app.images import model_registry as reg

    items = reg.models(refresh=refresh)
    started = []
    if auto_validate:
        from app.ai.comfyui_runtime import status as comfy_status
        online = (comfy_status() or {}).get("state") == "online"
        for m in items:
            if online and m["status"] == reg.AVAILABLE and not m.get("validation"):
                reg.validate_async(m["key"])
                started.append(m["key"])
        if started:
            items = reg.models(refresh=True)
            for m in items:
                if m["key"] in started and m["status"] == reg.AVAILABLE:
                    m["status"], m["status_label"] = reg.VALIDATING, reg.STATUS_LABELS[reg.VALIDATING]
    return {"models": items, "default": reg.default_model(), "validation_started": started,
            "folders": [str(p) for p in reg.folders("checkpoints")]}


@router.post("/api/images/models/rescan")
def rescan_models():
    from app.images import model_registry as reg
    return {"models": reg.scan(force=True), "default": reg.default_model()}


@router.post("/api/images/models/validate", status_code=202)
def validate_model(body: ModelKeyRequest):
    from app.images import model_registry as reg
    m = _registry_call(lambda: reg.get(body.key, refresh=True))
    if m is None:
        raise HTTPException(status_code=404, detail="That model was not found in the model folders.")
    if m["status"] in (reg.UNSUPPORTED, reg.INCOMPATIBLE, reg.MISSING_DEPENDENCIES, reg.MISSING):
        raise HTTPException(status_code=409, detail=f"{m['display_name']} cannot be validated: {m['detail']}")
    reg.validate_async(body.key)
    return {"started": body.key}


@router.put("/api/images/models/default")
def set_default_model(body: ModelKeyRequest):
    from app.images import model_registry as reg
    return _registry_call(reg.set_default, body.key)


@router.get("/api/images/profiles")
def quality_profiles():
    """Image quality profiles that were tested on the RTX 3060 (untested profiles are never offered)."""
    from app.images.profiles import available
    return available()


@router.get("/api/images/regeneration-reasons")
def regeneration_reasons():
    from app.images.regeneration import REASONS
    return [{"key": k, "label": v} for k, v in REASONS.items()]


class ConsistencyRequest(BaseModel):
    asset_ids: list[int] | None = Field(default=None, max_length=200)


@router.post("/api/projects/{project_id}/images/consistency", status_code=202)
def consistency_check(project_id: int, background: BackgroundTasks, body: ConsistencyRequest | None = None,
                      db: Session = Depends(get_db)):
    from app.images import drift

    project = _project(db, project_id)
    try:
        job_ids = drift.start(db, project, body.asset_ids if body else None)
    except (drift.DriftError, ImageError) as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    background.add_task(drift.run_all, job_ids)
    return {"queued": len(job_ids), "job_ids": job_ids}


class TextCardRequest(BaseModel):
    shot_ids: list[str] | None = Field(default=None, max_length=100)


@router.post("/api/projects/{project_id}/images/text-cards", status_code=201)
def text_cards(project_id: int, body: TextCardRequest | None = None, db: Session = Depends(get_db)):
    from app.images.text_cards import create_text_cards

    project = _project(db, project_id, True)
    assets = _call(create_text_cards, db, project, body.shot_ids if body else None)
    return {"created": [service.serialize_asset(a) for a in assets]}


@router.post("/api/assets/{asset_id}/{decision}")
def review(asset_id: int, decision: str, body: ReviewRequest | None = None, db: Session = Depends(get_db)):
    if decision not in ("approve", "reject", "reset"):
        raise HTTPException(status_code=404, detail="Not found")
    asset = _call(service.review, db, asset_id, decision, body.note if body else "",
                  bool(body and body.acknowledge_flags))
    return service.serialize_asset(asset)


@router.get("/api/assets/{asset_id}/file")
def asset_file(asset_id: int, db: Session = Depends(get_db)):
    import mimetypes

    path = _call(service.asset_file, db, asset_id)
    media = mimetypes.guess_type(path.name)[0] or "application/octet-stream"  # images and audio share this route
    return FileResponse(path, media_type=media)


# ---- GPU coordinator
@router.get("/api/ai/gpu")
def gpu_state(db: Session = Depends(get_db)):
    return {**gpu.current(db), "live": gpu.readings()}


@router.post("/api/ai/gpu/reconcile")
def gpu_reconcile(db: Session = Depends(get_db)):
    from app.ai.jobs import GPU_LOCK

    with GPU_LOCK:
        gpu.reconcile(db)
    return gpu.current(db)


@router.post("/api/ai/gpu/release")
def gpu_release(db: Session = Depends(get_db)):
    from app.ai.jobs import GPU_LOCK

    if not GPU_LOCK.acquire(timeout=1):
        raise HTTPException(status_code=409, detail="A GPU job is running. Wait for it to finish.")
    try:
        _call(gpu.release, db)
    finally:
        GPU_LOCK.release()
    return gpu.current(db)


@router.post("/api/ai/gpu/recover")
def gpu_recover(db: Session = Depends(get_db)):
    from app.ai.jobs import GPU_LOCK

    if not GPU_LOCK.acquire(timeout=1):
        raise HTTPException(status_code=409, detail="A GPU job is running. Wait for it to finish.")
    try:
        _call(gpu.recover, db)
    finally:
        GPU_LOCK.release()
    return gpu.current(db)
