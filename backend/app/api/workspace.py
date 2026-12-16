"""Top-bar workspace features: global search and the notification centre."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.workspace import notifications, search as search_service

router = APIRouter(tags=["workspace"])


@router.get("/api/search")
def global_search(q: str = "", db: Session = Depends(get_db)):
    return search_service.search(db, q[:200])


@router.get("/api/notifications")
def list_notifications(db: Session = Depends(get_db)):
    return notifications.listing(db)


class ReadRequest(BaseModel):
    ids: list[str] = Field(default_factory=list, max_length=500)


@router.post("/api/notifications/read")
def mark_read(body: ReadRequest):
    return {"marked": notifications.mark_read(body.ids)}


@router.post("/api/notifications/read-all")
def mark_all_read(db: Session = Depends(get_db)):
    ids = [n["id"] for n in notifications.collect(db)]
    return {"marked": notifications.mark_read(ids)}
