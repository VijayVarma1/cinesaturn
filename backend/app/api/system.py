"""Phase 9: operating mode, storage locations and network policy (read-only)."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.production import environment, storage_setup
from app.production.storage_setup import StorageSetupError

router = APIRouter(tags=["system"])


@router.get("/api/system/mode")
def mode():
    return environment.operating_mode()


@router.get("/api/system/paths")
def paths():
    return environment.storage_paths()


@router.get("/api/system/network")
def network():
    return environment.network_policy()


class StorageDecision(BaseModel):
    decision: str = Field(pattern="^(accept|custom|keep|skip)$")
    target: str | None = Field(default=None, max_length=400)


class StoragePlanRequest(BaseModel):
    target: str = Field(max_length=400)


def _setup(fn, *args):
    try:
        return fn(*args)
    except StorageSetupError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/api/system/storage-setup")
def storage_setup_state(db: Session = Depends(get_db)):
    """Recommended locations, the current ones, and whether this installation should be asked at all."""
    return storage_setup.state(db)


@router.post("/api/system/storage-setup/plan")
def storage_setup_plan(body: StoragePlanRequest):
    """Migration plan for a folder (reads only)."""
    return _setup(storage_setup.migration_plan, body.target)


@router.post("/api/system/storage-setup/decision")
def storage_setup_decision(body: StorageDecision, db: Session = Depends(get_db)):
    """Record accept / custom / keep / skip. Never moves a file."""
    return _setup(storage_setup.decide, db, body.decision, body.target)
