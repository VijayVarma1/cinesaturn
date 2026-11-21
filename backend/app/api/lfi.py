"""Industrial Safety LFI workspace API. Only for projects whose workflow domain is industrial_safety."""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, get_db
from app.lfi import discrepancies, documents, extraction
from app.lfi import service as lfi
from app.lfi.service import LfiError
from app.models import GenerationJob, Project, ProjectDocument

router = APIRouter(prefix="/api/projects/{project_id}/lfi", tags=["Industrial Safety LFI"])


class ReviewBody(BaseModel):
    action: str = Field(pattern="^(verify|reject|reset|edit|comment)$")
    comment: str = Field(default="", max_length=4000)
    statement: str | None = Field(default=None, max_length=2000)
    evidence_type: str | None = None


class BulkReview(BaseModel):
    evidence_ids: list[str] = Field(min_length=1, max_length=500)
    action: str = Field(pattern="^(verify|reject|reset)$")
    comment: str = Field(default="", max_length=4000)


class ManualEvidence(BaseModel):
    document_id: str
    page: int = Field(ge=1)
    excerpt: str = Field(min_length=12, max_length=4000)
    statement: str = Field(default="", max_length=2000)
    evidence_type: str
    category: str
    comment: str = Field(default="", max_length=2000)


class Resolve(BaseModel):
    status: str = Field(pattern="^(resolved|dismissed|open)$")
    note: str = Field(default="", max_length=4000)


class Approve(BaseModel):
    acknowledge_warnings: bool = False
    note: str = Field(default="", max_length=2000)


class RecordEdit(BaseModel):
    reviewer_summary: str = Field(default="", max_length=6000)
    reviewer_notes: str = Field(default="", max_length=6000)


class NarrativeEdit(BaseModel):
    content: dict
    note: str = Field(default="", max_length=1000)


class AiSuggest(BaseModel):
    document_id: str
    pages: list[int] = Field(min_length=1, max_length=40)


def _project(db: Session, project_id: int, writable: bool = False) -> Project:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if writable and project.archived_at is not None:
        raise HTTPException(status_code=409, detail="Archived projects are read-only")
    try:
        lfi.require_lfi(project)
    except LfiError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return project


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except LfiError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except (LookupError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("")
def workspace(project_id: int, db: Session = Depends(get_db)):
    return lfi.state(db, _project(db, project_id))


@router.get("/documents/{document_id}/pages/{page}")
def page(project_id: int, document_id: str, page: int, db: Session = Depends(get_db)):
    data = documents.page_text(db, _project(db, project_id), document_id, page)
    if not data:
        raise HTTPException(status_code=404, detail="Document not found")
    return data


@router.get("/documents/{document_id}/file")
def original(project_id: int, document_id: str, db: Session = Depends(get_db)):
    project = _project(db, project_id)
    doc = db.scalars(select(ProjectDocument).where(ProjectDocument.project_id == project.id,
                                                   ProjectDocument.document_id == document_id)).first()
    if doc is None or not documents.stored_path(doc).exists():
        raise HTTPException(status_code=404, detail="Original document not found")
    media = "application/pdf" if doc.format == "pdf" else \
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return FileResponse(documents.stored_path(doc), media_type=media, filename=doc.original_filename,
                        content_disposition_type="inline")


@router.post("/extract")
def extract(project_id: int, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    report = extraction.extract_project(db, project)
    return {"extraction": report, "discrepancies": discrepancies.analyse(db, project)}


@router.post("/discrepancies/analyse")
def analyse(project_id: int, db: Session = Depends(get_db)):
    return discrepancies.analyse(db, _project(db, project_id, writable=True))


@router.post("/discrepancies/{discrepancy_id}")
def resolve(project_id: int, discrepancy_id: int, body: Resolve, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    _call(discrepancies.resolve, db, project, discrepancy_id, body.status, body.note)
    return discrepancies.summary(db, project)


@router.post("/evidence/bulk")
def bulk(project_id: int, body: BulkReview, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    done = [_call(lfi.review, db, project, eid, body.action, body.comment).evidence_id for eid in body.evidence_ids]
    return {"updated": done}


@router.post("/evidence/{evidence_id}")
def review(project_id: int, evidence_id: str, body: ReviewBody, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    e = _call(lfi.review, db, project, evidence_id, body.action, body.comment, body.statement, body.evidence_type)
    return lfi.serialize_evidence(e, {})


@router.post("/evidence", status_code=201)
def add_evidence(project_id: int, body: ManualEvidence, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    return lfi.serialize_evidence(_call(lfi.add_manual, db, project, body.model_dump()), {})


def _run_jobs_then(project_id: int, job_ids: list[str], store) -> None:
    from app.ai.jobs import run_job

    for job_id in job_ids:
        run_job(job_id)
        with SessionLocal() as db:
            store(db, db.get(Project, project_id), db.get(GenerationJob, job_id))


@router.post("/ai-suggestions", status_code=202)
def ai_suggestions(project_id: int, body: AiSuggest, background: BackgroundTasks, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    ids = _call(extraction.start_ai_suggestions, db, project, body.document_id, body.pages)
    background.add_task(_run_jobs_then, project.id, ids, extraction.store_ai_suggestions)
    return {"queued": len(ids), "job_ids": ids}


@router.post("/record/build", status_code=201)
def build_record(project_id: int, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    _call(lfi.build_record, db, project)
    return lfi.state(db, project)["record"]


@router.put("/record/{record_id}")
def edit_record(project_id: int, record_id: int, body: RecordEdit, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    _call(lfi.edit_record, db, project, record_id, body.reviewer_summary, body.reviewer_notes)
    return lfi.state(db, project)["record"]


@router.post("/record/{record_id}/approve")
def approve_record(project_id: int, record_id: int, body: Approve, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    _call(lfi.approve_record, db, project, record_id, body.acknowledge_warnings, body.note)
    return lfi.state(db, project)["record"]


@router.post("/narrative/draft", status_code=201)
def draft(project_id: int, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    _call(lfi.draft_narrative, db, project)
    return lfi.state(db, project)["narrative"]


@router.post("/narrative/ai", status_code=202)
def ai_narrative(project_id: int, background: BackgroundTasks, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    job_id = _call(lfi.start_ai_narrative, db, project)
    background.add_task(_run_jobs_then, project.id, [job_id], lfi.store_ai_narrative)
    return {"job_id": job_id}


@router.put("/narrative/{narrative_id}")
def edit_narrative(project_id: int, narrative_id: int, body: NarrativeEdit, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    _call(lfi.edit_narrative, db, project, narrative_id, body.content, body.note)
    return lfi.state(db, project)["narrative"]


@router.post("/narrative/{narrative_id}/approve")
def approve_narrative(project_id: int, narrative_id: int, body: Approve, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    _call(lfi.approve_narrative, db, project, narrative_id, body.acknowledge_warnings, body.note)
    return lfi.state(db, project)


@router.post("/plan/rebuild")
def rebuild_plan(project_id: int, db: Session = Depends(get_db)):
    project = _project(db, project_id, writable=True)
    plan = lfi.derive_plan(db, project)
    if plan is None:
        raise HTTPException(status_code=409, detail="Needs an approved learning narrative on the current record and an approved brief.")
    return {"id": plan.id, "version": plan.version}


@router.get("/audit")
def audit(project_id: int, db: Session = Depends(get_db)):
    return lfi.audit_trail(db, _project(db, project_id))
