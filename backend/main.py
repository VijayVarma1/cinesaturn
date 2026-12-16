import os
import re
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.ai.jobs import recover_interrupted_jobs
from app.screenplay.service import recover_interrupted as recover_interrupted_screenplays
from app.storyboard.service import recover_interrupted as recover_interrupted_storyboards
from app.ai.registry import get_config as get_ai_config
from app.api.ai import router as ai_router
from app.api.briefs import router as briefs_router
from app.api.director import router as director_router
from app.api.screenplay import router as screenplay_router
from app.api.storyboard import router as storyboard_router
from app.api.images import router as images_router
from app.api.editing import router as editing_router
from app.api.audio import router as audio_router
from app.api.production import router as production_router
from app.api.system import router as system_router
from app.api.lfi import router as lfi_router
from app.api.video import router as video_router
from app.api.quality import router as quality_router
from app.api.incident_documents import router as incident_documents_router
from app.api.project_documents import router as project_documents_router
from app.api.projects import router as projects_router
from app.api.workflows import router as workflows_router
from app.api.voice import router as voice_router
from app.api.piper import router as piper_router
from app.api.design import router as design_router
from app.api.docs import router as docs_router
from app.api.workspace import router as workspace_router
from app.api.storage import router as storage_router
from app.api.progress import router as progress_router
from app.core.config import ALLOWED_HOSTS, CORS_ORIGINS, DATABASE_URL  # noqa: F401  (re-export)
from app.core.database import Base, SessionLocal, engine, get_db  # noqa: F401  (re-export)
from app.core.logging import configure_logging, get_logger, request_id
from app.core.migrations import current_revision, run_migrations
from app.core.version import APP_NAME, APP_VERSION
from app.models import Project, ProjectStage  # noqa: F401  (re-export)
from app.schemas.project import ProjectCreate, ProjectResponse  # noqa: F401  (re-export)
from app.services.project_service import serialize_project
from app.workflows.registry import get_workflow, list_workflows


# APPLICATION LIFECYCLE
@asynccontextmanager
def _safe(fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001 - discovery must never stop the app from starting
        log.warning("startup task %s failed: %s", getattr(fn, "__name__", fn), exc)


async def lifespan(_app: FastAPI):
    configure_logging()
    log.info("starting %s %s", APP_NAME, APP_VERSION)
    # Replaces Base.metadata.create_all(): schema changes are versioned,
    # and the database is backed up before any upgrade.
    run_migrations(engine)
    list_workflows()  # fail fast on an invalid workflow definition
    get_ai_config()  # fail fast on an invalid AI provider configuration
    with SessionLocal() as db:
        recover_interrupted_jobs(db)
        recover_interrupted_screenplays(db)
        recover_interrupted_storyboards(db)
        from app.editing.render import recover_interrupted as recover_interrupted_renders
        recover_interrupted_renders(db)
        from app.workflows.service import refresh_all_project_statuses
        refresh_all_project_statuses(db)
        from app.voice.generation import recover_interrupted as recover_interrupted_voice
        recover_interrupted_voice(db)
        try:  # never trust the stored GPU owner after a restart
            from app.ai.gpu import reconcile
            reconcile(db)
        except Exception:  # pragma: no cover - reported in Settings, never blocks startup
            log.warning("GPU reconcile at startup failed", exc_info=True)
    from app.ai import comfyui_runtime
    comfyui_runtime.autostart()  # in the background: the app is usable while ComfyUI starts
    # image models: discover once at startup (headers only, cached) and keep watching the model folders
    import threading

    from app.images import model_registry
    threading.Thread(target=lambda: _safe(model_registry.scan), daemon=True, name="image-model-scan").start()
    if os.environ.get("CINEFORGE_IMAGE_MODEL_WATCH", "1") != "0":
        model_registry.start_watcher()
    log.info("ready (schema %s)", current_revision(engine))
    yield
    try:  # Voice Studio: never leave the voice engine process holding the GPU after the backend stops
        from app.voice.runtime import stop_worker
        stop_worker()
    except Exception:  # pragma: no cover
        log.warning("stopping the voice engine failed", exc_info=True)
    comfyui_runtime.shutdown()  # only a ComfyUI that Cinesaturn started; an external one keeps running
    log.info("stopping")


log = get_logger("app")
_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


# APPLICATION
app = FastAPI(
    title=APP_NAME,
    description="AI-powered cinematic production platform",
    version=APP_VERSION,
    lifespan=lifespan,
)

app.include_router(incident_documents_router)
app.include_router(projects_router)
app.include_router(workflows_router)
app.include_router(briefs_router)
app.include_router(project_documents_router)
app.include_router(ai_router)
app.include_router(director_router)
app.include_router(screenplay_router)
app.include_router(storyboard_router)
app.include_router(images_router)
app.include_router(editing_router)
app.include_router(audio_router)
app.include_router(production_router)
app.include_router(system_router)
app.include_router(lfi_router)
app.include_router(video_router)
app.include_router(quality_router)
app.include_router(voice_router)
app.include_router(piper_router)
app.include_router(design_router)
app.include_router(docs_router)
app.include_router(workspace_router)
app.include_router(storage_router)
app.include_router(progress_router)

_PROJECT_PATH = re.compile(r"^/api/projects/(\d+)(?:/|$)")


@app.middleware("http")
async def trashed_projects_are_hidden(request: Request, call_next):
    """A project in Trash is hidden everywhere (its studios, stages, files) until it is restored from Storage
    Manager; only the Storage Manager's Trash endpoints can reach it."""
    m = _PROJECT_PATH.match(request.url.path)
    if m:
        with SessionLocal() as db:
            deleted = db.scalar(select(Project.deleted_at).where(Project.id == int(m.group(1))))
        if deleted is not None:
            return JSONResponse(status_code=404, content={"detail": "Project not found (it is in Trash)."})
    return await call_next(request)


@app.middleware("http")
async def request_logging(request: Request, call_next):
    """Request id + one log line per request: method, path (never the query string), status, duration."""
    incoming = request.headers.get("x-request-id", "")
    rid = incoming if _REQUEST_ID.match(incoming) else uuid.uuid4().hex[:12]
    token = request_id.set(rid)
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        log.exception("unhandled error %s %s", request.method, request.url.path)
        response = JSONResponse(status_code=500, content={"detail": "Internal error. See the backend log.",
                                                          "request_id": rid})
    finally:
        request_id.reset(token)
    ms = int((time.perf_counter() - started) * 1000)
    line = ("%s %s -> %s (%d ms)", request.method, request.url.path, response.status_code, ms)
    token = request_id.set(rid)
    if response.status_code >= 500:
        log.error(*line)
    elif request.method == "GET" and response.status_code < 400:
        log.debug(*line)          # the UI polls; keep the file readable
    else:
        log.info(*line)
    request_id.reset(token)
    response.headers["X-Request-ID"] = rid
    return response


if ALLOWED_HOSTS:  # desktop build: refuse requests whose Host is not this computer (DNS-rebinding protection)
    from starlette.middleware.trustedhost import TrustedHostMiddleware

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)


# BASIC ROUTES
@app.get("/")
def root():
    return {
        "name": APP_NAME,
        "status": "online",
        "version": APP_VERSION,
    }


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        database = "connected"
    except Exception:  # pragma: no cover - reported, not raised
        database = "unavailable"

    return {
        "status": "healthy" if database == "connected" else "degraded",
        "service": "Cinesaturn Backend",
        "database": database,
        "version": APP_VERSION,
        "schema_revision": current_revision(engine) if database == "connected" else None,
        "workflows": len(list_workflows()),
    }


# PROJECT ROUTES
@app.post("/api/projects", response_model=ProjectResponse, status_code=201)
def create_project(data: ProjectCreate, db: Session = Depends(get_db)):
    title = data.title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="Project title is required")

    workflow = get_workflow(data.workflow_id)
    if workflow is None:
        raise HTTPException(status_code=422, detail=f"Unknown workflow '{data.workflow_id}'")
    if workflow.status != "active":
        raise HTTPException(
            status_code=422,
            detail=f"Workflow '{workflow.name}' is planned and not yet available",
        )

    project = Project(
        title=title,
        genre=data.genre,
        description=data.description,
        workflow_id=workflow.id,
    )

    db.add(project)
    db.commit()
    db.refresh(project)

    return serialize_project(db, project)


@app.get("/api/projects", response_model=list[ProjectResponse])
def get_projects(
    include_archived: bool = False,
    workflow_id: str | None = None,
    db: Session = Depends(get_db),
):
    query = select(Project).where(Project.deleted_at.is_(None)).order_by(Project.id.desc())   # Trash hides projects
    if not include_archived:
        query = query.where(Project.archived_at.is_(None))
    if workflow_id:
        query = query.where(Project.workflow_id == workflow_id)

    return [serialize_project(db, project) for project in db.scalars(query).all()]


@app.get("/api/projects/{project_id}", response_model=ProjectResponse)
def get_project(project_id: int, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)

    if not project or project.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Project not found")

    return serialize_project(db, project)


@app.delete("/api/projects/{project_id}")
def delete_project(project_id: int, db: Session = Depends(get_db)):
    """Moves the project to Trash through the same safe deletion service as Storage Manager (files and records are
    kept until the Trash is emptied). It never removes only the database row and leaves files behind."""
    from app.storage import trash as storage_trash
    from app.storage.safety import StorageError

    project = db.get(Project, project_id)
    if not project or project.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Project not found")
    try:
        result = storage_trash.to_trash(db, [{"kind": "project", "id": project_id}])
    except StorageError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    if not result["trashed"]:
        raise HTTPException(status_code=409, detail=result["refused"][0]["reason"])
    return {
        "message": "Project moved to Trash",
        "project_id": project_id,
        "trash_id": result["trashed"][0]["trash_id"],
    }
