from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.base import ProviderError
from app.ai.jobs import JobRequestError, create_text_job, list_jobs, run_job, serialize_job
from app.ai.registry import get_config, get_provider
from app.ai.runtime import gpu_status
from app.core.database import get_db
from app.models import GenerationJob, Project

router = APIRouter(prefix="/api/ai", tags=["AI Runtime"])


# ------------------------------------------------------------------ ComfyUI lifecycle

class ComfyUISettingsIn(BaseModel):
    auto_start: bool | None = None
    comfyui_dir: str | None = Field(default=None, max_length=400)
    python: str | None = Field(default=None, max_length=400)
    conda_env: str | None = Field(default=None, max_length=64)
    startup_timeout_seconds: int | None = Field(default=None, ge=20, le=1800)


@router.get("/comfyui")
def comfyui_status():
    """Starting / online / offline / failed, whether Cinesaturn started it, and how it would be started."""
    from app.ai import comfyui_runtime
    return comfyui_runtime.status()


@router.post("/comfyui/start", status_code=202)
def comfyui_start():
    from app.ai import comfyui_runtime
    return comfyui_runtime.start()


@router.post("/comfyui/stop")
def comfyui_stop():
    """Stops ComfyUI only when Cinesaturn started it; an external ComfyUI is never stopped."""
    from app.ai import comfyui_runtime
    return {**comfyui_runtime.stop(), "status": comfyui_runtime.status()}


@router.put("/comfyui/settings")
def comfyui_settings(body: ComfyUISettingsIn):
    from app.ai import comfyui_runtime
    data = {k: v for k, v in body.model_dump().items() if v is not None or k in body.model_fields_set}
    try:
        comfyui_runtime.save_settings(data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail={"message": str(exc)}) from exc
    return comfyui_runtime.status()


@router.get("/providers")
def providers(check: bool = True):
    result = []
    for provider in get_config().providers:
        entry = {
            "id": provider.id,
            "kind": provider.kind,
            "base_url": provider.base_url,
            "enabled": provider.enabled,
            "locality": provider.locality,
            "description": provider.description,
            "health": None,
        }
        if check and provider.enabled:
            entry["health"] = get_provider(provider.id).health()
        result.append(entry)
    return result


@router.get("/models")
def models(check: bool = True):
    config = get_config()
    installed: dict[str, set[str] | None] = {}
    if check:
        for provider in config.providers:
            if not provider.enabled or provider.kind == "comfyui":
                continue
            try:
                installed[provider.id] = set(get_provider(provider.id).list_models())
            except ProviderError:
                installed[provider.id] = None  # provider offline: unknown

    result = []
    for model in config.models:
        names = installed.get(model.provider)
        result.append({
            **model.model_dump(mode="json"),
            "installed": None if names is None else model.model_name in names,
        })
    return result


@router.get("/tasks")
def tasks():
    return {name: task.model_dump(mode="json") for name, task in get_config().tasks.items()}


@router.get("/runtime")
def runtime():
    loaded = []
    for provider in get_config().providers:
        if not provider.enabled or provider.kind != "ollama":
            continue
        try:
            loaded += [{**m, "provider": provider.id} for m in get_provider(provider.id).loaded_models()]
        except ProviderError:
            pass
    return {
        "gpu_exclusive": get_config().gpu_exclusive,
        "gpus": gpu_status(),
        "loaded_models": loaded,
    }


@router.post("/providers/{provider_id}/unload")
def unload(provider_id: str):
    """Free GPU memory held by a provider's loaded models (e.g. before image generation)."""
    if provider_id not in {p.id for p in get_config().providers}:
        raise HTTPException(status_code=404, detail="Unknown provider")
    try:
        names = get_provider(provider_id).unload()
    except ProviderError as exc:
        raise HTTPException(status_code=503, detail=exc.message) from exc
    return {"provider": provider_id, "unloaded": names}


class TextJobRequest(BaseModel):
    task: str = Field(max_length=64)
    prompt: str = Field(min_length=1, max_length=40_000)
    system: str | None = Field(default=None, max_length=8_000)
    json_schema: dict | None = None
    project_id: int | None = None
    options: dict | None = None


@router.post("/jobs", status_code=202)
def submit_job(body: TextJobRequest, background: BackgroundTasks, db: Session = Depends(get_db)):
    if body.project_id is not None and not db.get(Project, body.project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    try:
        job = create_text_job(
            db,
            task=body.task,
            prompt=body.prompt,
            system=body.system,
            json_schema=body.json_schema,
            project_id=body.project_id,
            options=body.options,
        )
    except JobRequestError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    background.add_task(run_job, job.id)
    return serialize_job(job)


@router.get("/jobs")
def get_jobs(project_id: int | None = None, limit: int = 20, db: Session = Depends(get_db)):
    return [serialize_job(job) for job in list_jobs(db, project_id, min(max(limit, 1), 100))]


@router.get("/jobs/{job_id}")
def get_job(job_id: str, db: Session = Depends(get_db)):
    job = db.get(GenerationJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return serialize_job(job)
