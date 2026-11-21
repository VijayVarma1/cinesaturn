"""Phase 9: operating mode, storage locations and network policy (read-only)."""

from fastapi import APIRouter

from app.production import environment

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
