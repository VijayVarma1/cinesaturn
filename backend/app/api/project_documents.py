"""
Source documents attached to a project.

Reuses the existing, validated ingestion path (signature checks,
size limits, PDF/DOCX extraction) from app/api/incident_documents.py
and app/services/document_ingestion.py without modifying them.
The standalone POST /api/incidents/upload endpoint keeps working.
"""

import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.incident_documents import CHUNK_SIZE, UPLOAD_DIR, validate_file_signature
from app.core.database import get_db
from app.models import Project, ProjectDocument
from app.services.document_ingestion import MAX_FILE_SIZE, DocumentIngestionError, ingest_document
from app.core.logging import get_logger

_log = get_logger("api.project_documents")

router = APIRouter(prefix="/api/projects/{project_id}/documents", tags=["Project Documents"])

ALLOWED_ROLES = {"source_document", "incident_investigation_report", "reference"}


def _serialize(doc: ProjectDocument) -> dict:
    return {
        "id": doc.id,
        "document_id": doc.document_id,
        "role": doc.role,
        "original_filename": doc.original_filename,
        "format": doc.format,
        "status": doc.status,
        "page_count": doc.page_count,
        "size_bytes": doc.size_bytes,
        "message": doc.message,
        "uploaded_at": doc.uploaded_at,
    }


@router.get("")
def list_documents(project_id: int, db: Session = Depends(get_db)):
    if not db.get(Project, project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    docs = db.scalars(
        select(ProjectDocument)
        .where(ProjectDocument.project_id == project_id)
        .order_by(ProjectDocument.id.desc())
    )
    return [_serialize(doc) for doc in docs]


@router.post("", status_code=201)
async def upload_document(
    project_id: int,
    background: BackgroundTasks,
    file: UploadFile = File(...),
    role: str = Form("source_document"),
    db: Session = Depends(get_db),
):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.archived_at is not None:
        raise HTTPException(status_code=409, detail="Archived projects are read-only")
    if role not in ALLOWED_ROLES:
        raise HTTPException(status_code=422, detail=f"role must be one of: {', '.join(sorted(ALLOWED_ROLES))}")

    original_filename = (file.filename or "document").replace("\\", "/").split("/")[-1][:255]
    extension = Path(original_filename).suffix.lower()
    if extension not in {".pdf", ".docx"}:
        raise HTTPException(status_code=400, detail="Only PDF and DOCX files are supported.")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    document_id = str(uuid.uuid4())
    stored_filename = f"{document_id}{extension}"
    destination = UPLOAD_DIR / stored_filename
    total = 0

    try:
        with destination.open("wb") as output:
            while chunk := await file.read(CHUNK_SIZE):
                total += len(chunk)
                if total > MAX_FILE_SIZE:
                    raise HTTPException(status_code=413, detail="Maximum upload size is 50 MB.")
                output.write(chunk)

        if total == 0:
            raise HTTPException(status_code=400, detail="The uploaded file is empty.")

        validate_file_signature(destination, extension)
        result = ingest_document(destination)
    except DocumentIngestionError as exc:
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    finally:
        await file.close()

    doc = ProjectDocument(
        project_id=project.id,
        document_id=document_id,
        role=role,
        original_filename=original_filename,
        stored_filename=stored_filename,
        format=result["format"],
        status=result["status"],
        page_count=result.get("page_count"),
        size_bytes=total,
        message=(result.get("message") or "")[:1000],
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    try:  # fingerprint, page-level status (OCR detection) and version chain; never fails the upload
        from app.lfi.documents import register

        register(db, doc)
    except Exception as exc:  # noqa: BLE001 - recorded later by the LFI register on demand
        _log.warning("Document analysis deferred (%s)", type(exc).__name__)
        db.rollback()
    try:  # Phase 11.8: passages for document search (keyword now, embeddings in the background)
        from app.search.service import embed_missing, index_document

        index_document(db, doc)
        background.add_task(embed_missing, project.id)
    except Exception as exc:  # noqa: BLE001 - search indexes it on first use instead
        _log.warning("Search indexing deferred (%s)", type(exc).__name__)
        db.rollback()
    return _serialize(doc)
