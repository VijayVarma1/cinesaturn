"""Storage Manager, Trash and clean-up review (local only)."""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.trash import TrashItem
from app.storage import inventory, review, trash, usage
from app.storage.safety import StorageError

router = APIRouter(prefix="/api/storage", tags=["storage"])


def _call(fn, *args, **kw):
    try:
        return fn(*args, **kw)
    except StorageError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


class ItemRef(BaseModel):
    kind: str = Field(max_length=24)
    id: str | int


class ItemsIn(BaseModel):
    items: list[ItemRef] = Field(min_length=1, max_length=500)


class DeleteIn(ItemsIn):
    confirm: bool = False


class IdsIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=500)


class PurgeIn(IdsIn):
    confirm: bool = False
    confirm_backups: bool = False           # a second, separate confirmation when backups are included


class EmptyIn(BaseModel):
    confirm: str = ""
    confirm_backups: bool = False


class TempIn(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=500)
    confirm: bool = False


@router.get("/report")
def storage_report(models: bool = True, db: Session = Depends(get_db)):
    return usage.report(db, include_models=models)


@router.post("/preview")
def preview(body: ItemsIn, db: Session = Depends(get_db)):
    """What deleting these items would do: eligibility, reasons, warnings and the space reclaimed."""
    return _call(trash.preview, db, [i.model_dump() for i in body.items])


@router.post("/trash")
def move_to_trash(body: DeleteIn, db: Session = Depends(get_db)):
    if not body.confirm:
        raise HTTPException(status_code=422, detail="Confirm the deletion first.")
    return _call(trash.to_trash, db, [i.model_dump() for i in body.items])


@router.get("/trash")
def list_trash(db: Session = Depends(get_db)):
    return trash.list_trash(db)


@router.post("/trash/restore")
def restore(body: IdsIn, db: Session = Depends(get_db)):
    return _call(trash.restore, db, body.ids)


def _backups_need_confirmation(db: Session, ids: list[int] | None, confirmed: bool) -> None:
    q = select(TrashItem.id).where(TrashItem.kind == "backup", TrashItem.status == "trashed")
    if ids is not None:
        q = q.where(TrashItem.id.in_(ids))
    n = len(list(db.scalars(q)))
    if n and not confirmed:
        raise HTTPException(status_code=409, detail=f"{n} backup(s) are included. Deleting a backup for good cannot be "
                                                    "undone; confirm deleting backups separately.")


@router.post("/trash/purge")
def purge(body: PurgeIn, db: Session = Depends(get_db)):
    if not body.confirm:
        raise HTTPException(status_code=422, detail="Permanent deletion must be confirmed.")
    _backups_need_confirmation(db, body.ids, body.confirm_backups)
    return _call(trash.purge, db, body.ids)


@router.post("/trash/empty")
def empty_trash(body: EmptyIn, db: Session = Depends(get_db)):
    if body.confirm != "EMPTY":
        raise HTTPException(status_code=422, detail='Type EMPTY to confirm emptying the Trash.')
    _backups_need_confirmation(db, None, body.confirm_backups)
    return _call(trash.empty, db)


@router.get("/inventory/{category}")
def category_inventory(category: str, db: Session = Depends(get_db)):
    """Every file of one category with its size, dates, project, workflow, status and whether it may be deleted."""
    return _call(inventory.inventory, db, category)


@router.get("/file")
def storage_file(id: str, download: bool = False):
    """Preview (images, video, audio, PDF) or download one listed file. Only studio data, backups and voice data."""
    path = _call(inventory.file_path, id)
    inline = not download and inventory.media_of(path.suffix) in ("image", "video", "audio", "pdf")
    return FileResponse(path, media_type=inventory.content_type(path), filename=path.name,
                        content_disposition_type="inline" if inline else "attachment")


@router.get("/unused")
def unused_assets(db: Session = Depends(get_db)):
    return review.unused(db)


@router.get("/temporary")
def temporary_files(db: Session = Depends(get_db)):
    return review.temporary(db)


@router.post("/temporary/clean")
def clean_temporary(body: TempIn, db: Session = Depends(get_db)):
    if not body.confirm:
        raise HTTPException(status_code=422, detail="Confirm the clean-up first.")
    return _call(review.clean_temporary, db, body.ids)
