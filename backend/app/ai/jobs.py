"""
Generation jobs.

Every AI call is recorded as a job: what was asked, which model the
registry chose, how long it took, and what came back (or why it
failed). Jobs run in the background; clients poll GET /api/ai/jobs/{id}.

GPU policy: the RTX 3060 has 12 GB. Qwen3 14B uses ~9.4 GB, SDXL
~7-8 GB, so they cannot co-reside. With gpu_exclusive=true (default)
only one GPU job runs at a time across all providers.
"""

import threading
import uuid

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.ai.base import Capability, ChatMessage, ProviderError, TEXT_CAPABILITIES
from app.ai.registry import AIRegistryError, get_config, get_provider, resolve_task
from app.core.database import SessionLocal
from app.core.logging import logged_jobs
from app.models import GenerationJob
from app.models.ai_job import JOB_FAILED, JOB_QUEUED, JOB_RUNNING, JOB_SUCCEEDED
from app.models.project import utc_now
from app.core.logging import get_logger

_log = get_logger("ai.jobs")

GPU_LOCK = threading.Lock()
MAX_PROMPT_CHARS = 40_000


class JobRequestError(Exception):
    pass


def create_text_job(
    db: Session,
    *,
    task: str,
    prompt: str,
    system: str | None = None,
    json_schema: dict | None = None,
    project_id: int | None = None,
    options: dict | None = None,
    metadata: dict | None = None,
    images: list[dict] | None = None,
) -> GenerationJob:
    """`images`: [{"relative_path", "sha256"}] under DATA_DIR, attached to the user message (vision tasks only).
    They are read, verified and downscaled when the job runs; the job record stores only paths and hashes."""
    if not prompt or not prompt.strip():
        raise JobRequestError("prompt is required")
    if len(prompt) + len(system or "") > MAX_PROMPT_CHARS:
        raise JobRequestError(f"prompt is longer than {MAX_PROMPT_CHARS} characters")

    try:
        task_config, candidates = resolve_task(task)
    except AIRegistryError as exc:
        raise JobRequestError(str(exc)) from exc
    if task_config.capability not in TEXT_CAPABILITIES:
        raise JobRequestError(f"task '{task}' is not a text task")
    if json_schema is not None and task_config.capability not in (Capability.STRUCTURED_OUTPUT, Capability.VISION):
        raise JobRequestError(f"task '{task}' does not support structured output")
    if images and task_config.capability != Capability.VISION:
        raise JobRequestError(f"task '{task}' does not accept images")

    primary = candidates[0]
    job = GenerationJob(
        id=str(uuid.uuid4()),
        project_id=project_id,
        task=task,
        provider_id=primary.provider,
        model_id=primary.id,
        status=JOB_QUEUED,
        request={
            "system": system,
            "prompt": prompt,
            "json_schema": json_schema,
            "options": options or {},
            "metadata": metadata or {},
            **({"images": images} if images else {}),
        },
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


@logged_jobs("ai job", "generation")
def run_job(job_id: str, session_factory=SessionLocal) -> None:
    """Execute a queued job. Safe to call from a background thread."""
    with session_factory() as db:
        job = db.get(GenerationJob, job_id)
        if job is None or job.status != JOB_QUEUED:
            return

        lock = GPU_LOCK if get_config().gpu_exclusive else None
        if lock:
            lock.acquire()
        try:
            job.status = JOB_RUNNING
            job.started_at = utc_now()
            db.commit()
            _execute(db, job)
        finally:
            if lock:
                lock.release()


def _execute(db: Session, job: GenerationJob) -> None:
    request = job.request or {}
    messages = []
    if request.get("system"):
        messages.append(ChatMessage("system", request["system"]))
    try:
        attached = _load_images(request.get("images") or [])
    except ValueError as exc:
        _fail(db, job, "image_changed", str(exc))
        return
    messages.append(ChatMessage("user", request["prompt"], images=attached))

    try:
        task_config, candidates = resolve_task(job.task)
    except AIRegistryError as exc:
        _fail(db, job, "configuration_error", str(exc))
        return

    from app.ai import gpu

    providers = {p.id: p for p in get_config().providers}
    last_error: ProviderError | None = None
    for model in candidates:
        # Local text models share the GPU with image generation: make the text engine the verified owner first.
        if get_config().gpu_exclusive and providers[model.provider].kind in ("ollama", "openai_compatible"):
            try:
                gpu.acquire(db, "text")
            except gpu.GpuUnavailable as exc:
                last_error = ProviderError(exc.message, code="gpu_unavailable")
                break
        options = {**model.default_options, **task_config.options, **(request.get("options") or {})}
        think = task_config.think if task_config.think is not None else model.think
        job.provider_id, job.model_id = model.provider, model.id
        try:
            result = get_provider(model.provider).generate_text(
                model.model_name,
                messages,
                json_schema=request.get("json_schema"),
                options=options,
                think=think,
                keep_alive=model.keep_alive,
            )
        except ProviderError as exc:
            last_error = exc
            # Only fall back when the primary is unavailable, not when the
            # model produced bad output.
            if exc.code in ("provider_unavailable", "model_not_found", "provider_timeout"):
                continue
            break
        except Exception as exc:  # unexpected - record, never crash the worker
            _log.exception("Unexpected error in AI job %s (%s)", job.id, type(exc).__name__)
            last_error = ProviderError(f"Unexpected error: {exc}", code="internal_error")
            break
        else:
            job.status = JOB_SUCCEEDED
            job.result_text = result.text
            job.result_json = result.data
            job.prompt_tokens = result.prompt_tokens
            job.completion_tokens = result.completion_tokens
            job.duration_ms = result.duration_ms
            job.load_ms = result.load_ms
            job.generation_ms = result.generation_ms
            job.finished_at = utc_now()
            db.commit()
            return

    _fail(db, job, last_error.code, last_error.message)


def _load_images(items: list[dict], max_side: int = 768) -> list[str]:
    """Read images under DATA_DIR, verify SHA-256, downscale, return base64 JPEG."""
    import base64
    import hashlib
    import io

    from PIL import Image

    from app.core.config import DATA_DIR

    out = []
    for item in items:
        path = DATA_DIR / item["relative_path"]
        data = path.read_bytes() if path.exists() else b""
        if hashlib.sha256(data).hexdigest() != item["sha256"]:
            raise ValueError(f"Image {item['relative_path']} is missing or changed since the job was queued.")
        image = Image.open(io.BytesIO(data)).convert("RGB")
        image.thumbnail((max_side, max_side))
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=88)
        out.append(base64.b64encode(buffer.getvalue()).decode())
    return out


def _fail(db: Session, job: GenerationJob, code: str, message: str) -> None:
    job.status = JOB_FAILED
    job.error_code = code
    job.error_message = message
    job.finished_at = utc_now()
    db.commit()


def recover_interrupted_jobs(db: Session) -> int:
    """Jobs left queued/running by a restart can never finish: mark them failed."""
    result = db.execute(
        update(GenerationJob)
        .where(GenerationJob.status.in_([JOB_QUEUED, JOB_RUNNING]))
        .values(
            status=JOB_FAILED,
            error_code="interrupted",
            error_message="The backend restarted before this job finished. Submit it again.",
            finished_at=utc_now(),
        )
    )
    db.commit()
    return result.rowcount or 0


def serialize_job(job: GenerationJob) -> dict:
    return {
        "id": job.id,
        "project_id": job.project_id,
        "task": job.task,
        "provider_id": job.provider_id,
        "model_id": job.model_id,
        "status": job.status,
        "result_text": job.result_text,
        "result_json": job.result_json,
        "error_code": job.error_code,
        "error_message": job.error_message,
        "prompt_tokens": job.prompt_tokens,
        "completion_tokens": job.completion_tokens,
        "duration_ms": job.duration_ms,
        "load_ms": job.load_ms,
        "generation_ms": job.generation_ms,
        "tokens_per_second": (
            round(job.completion_tokens / (job.generation_ms / 1000), 1)
            if job.completion_tokens and job.generation_ms else None
        ),
        "created_at": job.created_at,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
    }


def list_jobs(db: Session, project_id: int | None = None, limit: int = 20) -> list[GenerationJob]:
    query = select(GenerationJob).order_by(GenerationJob.created_at.desc()).limit(limit)
    if project_id is not None:
        query = query.where(GenerationJob.project_id == project_id)
    return list(db.scalars(query))
