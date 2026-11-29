"""Phase 11.8: quality checks on what the AI wrote, and search across a project's documents."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Project

router = APIRouter(tags=["Quality & search"])


def _project(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@router.get("/api/projects/{project_id}/quality-checks")
def quality_checks(project_id: int, db: Session = Depends(get_db)):
    """Yes/no checks on the latest storyboard: presentation and age per character, shots that are pictures,
    every spoken line on a shot of its speaker (animated films). Advisory; nothing is changed."""
    from app.quality.checks import project_report

    return project_report(db, _project(db, project_id))


@router.get("/api/projects/{project_id}/search")
def search_documents(project_id: int, q: str = Query(..., max_length=300), limit: int = Query(10, ge=1, le=30),
                     rerank: bool = False, db: Session = Depends(get_db)):
    """Search the project's documents by keyword and (with a local embedding model) by meaning. Each result names
    its document and page. rerank=true lets the local text model order the best passages (slower, uses the GPU)."""
    from app.search.service import SearchError, search

    try:
        return search(db, _project(db, project_id), q, limit=limit, use_rerank=rerank)
    except SearchError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/api/ai/embeddings")
def embedding_status():
    """Phase 11.8: whether the optional second reviewer (local image encoder) and meaning search are available."""
    from app.ai.embeddings import status, text_embeddings

    return {**status(), "text_embedding": text_embeddings(["status check"], "query") is not None}
