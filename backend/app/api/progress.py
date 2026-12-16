"""Shared processing progress (read-only view over existing job records) and cancellation."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.progress import service
from app.storage.safety import StorageError

router = APIRouter(prefix="/api/jobs", tags=["progress"])


@router.get("")
def list_jobs(recent_minutes: int = service.RECENT_MINUTES, db: Session = Depends(get_db)):
    return service.jobs(db, recent_minutes)


@router.post("/{job_id}/cancel")
def cancel_job(job_id: str, db: Session = Depends(get_db)):
    try:
        return service.cancel(db, job_id)
    except StorageError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
