"""
Storage clean-up (Phase 8, H-05). Nothing is ever deleted and nothing runs automatically.

Candidates are limited to files that are provably redundant:
- superseded_render: a final render that was never approved, in a project that has a later approved final render;
- comfyui_duplicate: a file in ComfyUI's output/cineforge folder that is byte-identical (SHA-256) to a stored asset;
- render_work: a leftover render work folder (work_*) of a render that is no longer running.

A person selects candidates and confirms; the server recomputes the candidate list and **moves** only the selected
ones that still qualify into DATA_DIR/recycle/<timestamp>/, writing manifest.json (original path, size, SHA-256,
reason). Moving them back restores them. The database is not changed.
"""

import hashlib
import json
import os
import shutil
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import BACKEND_DIR, DATA_DIR
from app.core.logging import get_logger
from app.models.editing import RenderJob
from app.models.gpu_asset import Asset
from app.models.project import utc_now

RECYCLE = DATA_DIR / "recycle"
log = get_logger("cleanup")


class CleanupError(Exception):
    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def comfy_output() -> Path:
    return Path(os.environ.get("CINEFORGE_COMFYUI_OUTPUT", BACKEND_DIR.parent / "ai-engine" / "ComfyUI" / "output" / "cineforge"))


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def _cid(path: Path) -> str:
    return hashlib.sha1(str(path.resolve()).encode()).hexdigest()[:16]


def candidates(db: Session) -> list[dict]:
    out = []
    finals = list(db.scalars(select(RenderJob).where(RenderJob.kind == "final").order_by(RenderJob.created_at)))
    approved_at = {}
    for j in finals:
        if (j.output or {}).get("approved_at"):
            approved_at[j.project_id] = max(approved_at.get(j.project_id, j.created_at), j.created_at)
    for j in finals:
        if (j.status == "succeeded" and j.relative_path and not (j.output or {}).get("approved_at")
                and j.project_id in approved_at and j.created_at < approved_at[j.project_id]):
            path = DATA_DIR / j.relative_path
            if path.exists():
                out.append({"id": _cid(path), "kind": "superseded_render", "path": str(path), "bytes": _size(path),
                            "project_id": j.project_id, "reason": f"final render {j.id[:8]} was never approved; a later "
                                                                  "render of this project is approved"})
    out_dir = comfy_output()
    if out_dir.exists():
        known = set(db.scalars(select(Asset.sha256)))
        for f in sorted(out_dir.glob("*.png")):
            if _sha(f) in known:
                out.append({"id": _cid(f), "kind": "comfyui_duplicate", "path": str(f), "bytes": f.stat().st_size,
                            "project_id": None, "reason": "byte-identical copy of an image stored in the asset library"})
    running = {j.id[:8] for j in db.scalars(select(RenderJob).where(RenderJob.status.in_(["queued", "running"])))}
    for work in sorted((DATA_DIR / "renders").glob("project_*/work_*")):
        if work.is_dir() and work.name.removeprefix("work_") not in running:
            out.append({"id": _cid(work), "kind": "render_work", "path": str(work), "bytes": _size(work),
                        "project_id": int(work.parent.name.removeprefix("project_")),
                        "reason": "temporary folder of a finished or failed render"})
    return out


def report(db: Session) -> dict:
    items = candidates(db)
    batches = []
    for b in sorted(RECYCLE.glob("*/manifest.json"), reverse=True):
        try:
            m = json.loads(b.read_text(encoding="utf-8"))
            batches.append({"name": b.parent.name, "items": len(m["items"]), "bytes": sum(i["bytes"] for i in m["items"])})
        except (OSError, ValueError, KeyError):
            batches.append({"name": b.parent.name, "items": None, "bytes": None})
    by_kind: dict[str, dict] = {}
    for c in items:
        k = by_kind.setdefault(c["kind"], {"count": 0, "bytes": 0})
        k["count"] += 1
        k["bytes"] += c["bytes"]
    return {"candidates": items, "by_kind": by_kind, "total_bytes": sum(c["bytes"] for c in items),
            "comfyui_output": str(comfy_output()), "recycle_dir": str(RECYCLE), "recycle_batches": batches}


def _relative_for_recycle(path: Path) -> Path:
    for root, prefix in ((DATA_DIR, "data"), (comfy_output(), "comfyui_output")):
        try:
            return Path(prefix) / path.resolve().relative_to(root.resolve())
        except ValueError:
            continue
    raise CleanupError(f"Refusing to move a path outside the studio folders: {path}")


def move_to_recycle(db: Session, ids: list[str], confirm: str) -> dict:
    if confirm != "MOVE":
        raise CleanupError('Clean-up needs explicit confirmation (confirm: "MOVE").', 422)
    current = {c["id"]: c for c in candidates(db)}
    chosen = [current[i] for i in dict.fromkeys(ids) if i in current]
    skipped = [i for i in ids if i not in current]
    if not chosen:
        raise CleanupError("None of the selected items is (still) a clean-up candidate.", 409)
    batch = RECYCLE / utc_now().strftime("%Y%m%d-%H%M%S")
    batch.mkdir(parents=True, exist_ok=False)
    manifest = {"created_at": utc_now().isoformat(), "items": []}
    for c in chosen:
        src = Path(c["path"])
        dest = batch / _relative_for_recycle(src)
        dest.parent.mkdir(parents=True, exist_ok=True)
        entry = {"original_path": str(src), "recycle_path": str(dest), "kind": c["kind"], "bytes": c["bytes"],
                 "sha256": _sha(src) if src.is_file() else None, "reason": c["reason"]}
        shutil.move(str(src), str(dest))
        manifest["items"].append(entry)
    (batch / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    log.info("moved %d item(s), %d bytes, to recycle batch %s", len(chosen), sum(c["bytes"] for c in chosen), batch.name)
    return {"batch": batch.name, "moved": len(chosen), "bytes": sum(c["bytes"] for c in chosen), "skipped": skipped,
            "manifest": str(batch / "manifest.json")}
