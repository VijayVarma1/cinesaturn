"""Review lists for clean-up: unused assets (never deleted automatically) and temporary files.

An asset is 'unused' only when it is not approved, is not referenced anywhere (timelines of every version, audio
mixes, identity references, renders, storyboards, other assets), has no running job and its project is not in Trash.
Archived projects count as projects: their assets are checked exactly like active ones.

* safe      - rejected by the reviewer, or a candidate variant of a shot that already has an approved one;
* uncertain - a candidate that has not been reviewed yet, or a file on disk with no database record; Cinesaturn
              cannot tell whether you still want it, so it is never recommended for deletion.
"""
from __future__ import annotations

import time
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import DATA_DIR
from app.models import GenerationJob, Project, RenderJob
from app.models.gpu_asset import Asset
from app.storage import references
from app.storage.safety import StorageError, inside, size_of, trash_root

TEMP_MIN_AGE_S = 3600          # a temporary file younger than this may still be in use


def _iso(ts: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(ts))


def unused(db: Session) -> dict:
    refs = references.asset_references(db)
    projects = {p.id: p for p in db.scalars(select(Project))}
    active_jobs = set(db.scalars(select(GenerationJob.id).where(GenerationJob.status.in_(("queued", "running")))))
    rows = list(db.scalars(select(Asset)))
    approved_shots = {(a.project_id, a.kind, a.shot_id) for a in rows if a.status == "approved" and a.shot_id}
    known = {a.relative_path for a in rows}
    items = []
    for a in rows:
        p = projects.get(a.project_id)
        if p is None or p.deleted_at is not None or a.status == "approved" or refs.get(a.id) or a.job_id in active_jobs:
            continue
        path = Path(DATA_DIR) / a.relative_path
        try:
            st = path.stat()
            size, modified = st.st_size, _iso(st.st_mtime)
        except OSError:
            size, modified = 0, None
        if a.status == "rejected":
            safe, reason = True, "Rejected by the reviewer and not used anywhere"
        elif a.shot_id and (a.project_id, a.kind, a.shot_id) in approved_shots:
            safe, reason = True, "Alternative variant: this shot already has an approved one, and this is not used"
        else:
            safe, reason = False, "Not reviewed yet: it may still be chosen. Review it in its studio first"
        items.append({"kind": "asset", "id": a.id, "name": path.name, "type": a.kind, "path": str(path),
                      "bytes": size, "modified": modified, "project": p.title + (" (archived)" if p.archived_at else ""),
                      "status": a.status, "reason": reason, "safe": safe, "missing": modified is None})
    # files with no database record at all: reported, never recommended
    orphans = []
    for sub in ("assets", "audio"):
        base = Path(DATA_DIR) / sub
        if not base.exists():
            continue
        for f in base.rglob("*"):
            if f.is_file() and f.relative_to(DATA_DIR).as_posix() not in known and "references" not in f.parts:
                st = f.stat()
                orphans.append({"kind": "file", "id": None, "name": f.name, "type": f.suffix.lstrip(".") or "file",
                                "path": str(f), "bytes": st.st_size, "modified": _iso(st.st_mtime), "project": "",
                                "status": "no record", "safe": False,
                                "reason": "No database record points to this file; its origin cannot be established"})
    safe = [i for i in items if i["safe"]]
    return {"items": items + orphans[:200], "safe_count": len(safe), "safe_bytes": sum(i["bytes"] for i in safe),
            "uncertain_count": len(items) - len(safe) + len(orphans), "orphans_listed": min(len(orphans), 200)}


def _busy(db: Session) -> dict:
    return {"renders": {j.id[:8] for j in db.scalars(select(RenderJob).where(RenderJob.status.in_(("queued", "running"))))},
            "voice": _voice_busy(), "piper": _piper_busy(), "engine": _engine_busy(db)}


def _engine_busy(db: Session) -> str:
    """Why the shared temp folder may be in use right now ('' when it is not): any generation job queued or running,
    or ComfyUI running (its PyTorch compile cache lives there)."""
    return _generation_busy(db) or _comfyui_busy()


def _generation_busy(db: Session) -> str:
    if db.scalar(select(GenerationJob.id).where(GenerationJob.status.in_(("queued", "running"))).limit(1)):
        return "A generation job is running and may be using it."
    return ""


def _comfyui_busy() -> str:
    try:
        from app.ai import comfyui_runtime as rt
        if rt.status(check=False).get("state") in (rt.STARTING, rt.ONLINE):
            return "ComfyUI is running and may be using it."
        host, port, _url = rt.address()
        if rt._listening(host, port):
            return "ComfyUI is running and may be using it."
    except Exception:  # noqa: BLE001 - unknown means in use: never clean what might be in use
        return "Cinesaturn cannot tell whether ComfyUI is using it."
    return ""


def _voice_busy() -> bool:
    try:
        from app.voice import runtime
        return bool(runtime.running())
    except Exception:  # noqa: BLE001 - unknown means busy: never clean what might be in use
        return True


def _piper_busy() -> bool:
    try:
        from app.voice import piper
        return piper._TASK.get("state") == "running"
    except Exception:  # noqa: BLE001
        return True


def temporary(db: Session) -> dict:
    """Disposable files: leftover render work folders, the app's temp folder, Voice Studio temporary files and partial
    downloads. Anything a running job could be using - or that changed in the last hour - is listed as in use and
    cannot be removed."""
    now, busy, items = time.time(), _busy(db), []
    data = Path(DATA_DIR)

    def add(path: Path, kind: str, reason: str, busy_reason: str = "") -> None:
        if not inside(path, data.parent) or inside(path, trash_root()):
            return
        try:
            mtime = path.stat().st_mtime
        except OSError:
            return
        in_use = busy_reason or ("Changed in the last hour; it may still be in use." if now - mtime < TEMP_MIN_AGE_S
                                 else "")
        items.append({"id": f"{kind}:{path.relative_to(data.parent).as_posix()}", "kind": kind, "name": path.name, "path": str(path),
                      "bytes": size_of(path), "modified": _iso(mtime), "reason": in_use or reason,
                      "in_use": bool(in_use)})

    for work in sorted((data / "renders").glob("project_*/work_*")):
        if work.is_dir():
            add(work, "render_work", "Working folder of a finished or failed render",
                "A render is running; working folders are kept until it ends." if busy["renders"] else "")
    temp = data.parent / "temp"
    if temp.exists() and temp != data:
        from app.production.environment import PROBE_NAME  # the write probe is kept on purpose; never list it
        for f in temp.iterdir():
            if f.name != PROBE_NAME:
                add(f, "app_temp", "Cinesaturn temporary file", busy["engine"])
    try:
        from app.voice import storage as voice_storage
        vt = voice_storage.data_dir() / "Temporary"
        if vt.exists():
            for f in vt.iterdir():
                add(f, "voice_temp", "Voice Studio temporary file (no voice job running)",
                    "Voice Studio is generating speech and may be using it." if busy["voice"] else "")
    except Exception:  # noqa: BLE001
        pass
    try:
        from app.voice import piper
        for pat in ("*.part", "*.tmp", "*.partial"):
            for f in piper.root().rglob(pat):
                add(f, "partial_download", "Incomplete download (no install running)",
                    "A Piper download is running." if busy["piper"] else "")
    except Exception:  # noqa: BLE001
        pass
    return {"items": items, "bytes": sum(i["bytes"] for i in items),
            "in_use": sum(1 for i in items if i["in_use"])}


def clean_temporary(db: Session, ids: list[str]) -> dict:
    """Permanently remove the selected temporary files that still qualify (the list is recomputed first)."""
    import shutil

    current = {i["id"]: i for i in temporary(db)["items"]}
    removed, skipped, freed = [], [], 0
    for cid in ids:
        item = current.get(cid)
        if item is None:
            skipped.append({"id": cid, "reason": "No longer a temporary file that is safe to remove."})
            continue
        if item["in_use"]:
            skipped.append({"id": cid, "reason": f"{item['name']}: {item['reason']}"})
            continue
        path = Path(item["path"])
        if not inside(path, Path(DATA_DIR).parent):
            raise StorageError("Refusing to remove a path outside the Cinesaturn storage folder.", 400)
        try:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
            removed.append(cid)
            freed += item["bytes"]
        except OSError as exc:
            skipped.append({"id": cid, "reason": f"Could not remove: {exc.strerror or exc}"})
    return {"removed": len(removed), "skipped": skipped, "freed_bytes": freed}
