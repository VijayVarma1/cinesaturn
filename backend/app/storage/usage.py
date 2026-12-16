"""Storage Manager figures: actual bytes on disk per category (files are measured, nothing is estimated).

User media (deletable) and models/runtimes (installed software, never offered for deletion here) are reported in
separate sections.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import BACKUP_DIR, DATA_DIR
from app.models import DesignDocument, Project, ProjectDocument, RenderJob
from app.models.gpu_asset import Asset
from app.models.trash import TrashItem
from app.storage.safety import size_of, trash_root


def _dir(path: Path) -> tuple[int, int]:
    """(bytes, files) of a folder; (0, 0) when missing or unreadable."""
    total = files = 0
    if not path.exists():
        return 0, 0
    for root, _dirs, names in os.walk(path):
        for n in names:
            try:
                total += os.stat(os.path.join(root, n)).st_size
                files += 1
            except OSError:
                pass
    return total, files


def _asset_bytes(db: Session, kind: str) -> tuple[int, int, int]:
    """(rows, bytes on disk, missing files) for one asset kind, projects in Trash excluded."""
    deleted = set(db.scalars(select(Project.id).where(Project.deleted_at.is_not(None))))
    rows = total = missing = 0
    seen: set[str] = set()
    for pid, rel in db.execute(select(Asset.project_id, Asset.relative_path).where(Asset.kind == kind)):
        if pid in deleted:
            continue
        rows += 1
        if rel in seen:
            continue
        seen.add(rel)
        try:
            total += (Path(DATA_DIR) / rel).stat().st_size
        except OSError:
            missing += 1
    return rows, total, missing


def models_and_runtimes() -> list[dict]:
    out: list[dict] = []
    try:
        from app.images import model_registry
        seen: set[Path] = set()
        size = files = 0
        for kind in ("checkpoints", "loras", "vae", "clip_vision", "ipadapter", "upscale_models", "diffusion_models",
                     "text_encoders", "clip", "unet", "audio_encoders"):
            for f in model_registry.folders(kind):
                rf = f.resolve()
                if rf in seen or not f.exists():
                    continue
                seen.add(rf)
                b, n = _dir(f)
                size, files = size + b, files + n
        if seen:
            out.append({"key": "comfyui_models", "label": "Image and video models (ComfyUI)", "bytes": size,
                        "count": files, "paths": sorted(str(p) for p in seen)})
    except Exception:  # noqa: BLE001 - a missing engine is simply not listed
        pass
    try:
        from app.ai import comfyui_runtime
        d = comfyui_runtime.comfyui_dir()
        if d and d.exists():
            b, n = _dir(d / "custom_nodes")
            out.append({"key": "comfyui_nodes", "label": "ComfyUI custom nodes", "bytes": b, "count": n,
                        "paths": [str(d / "custom_nodes")]})
    except Exception:  # noqa: BLE001
        pass
    try:
        from app.voice import piper
        d = piper.root()
        b, n = _dir(d)
        if n:
            out.append({"key": "piper", "label": "Piper speech engine and voices", "bytes": b, "count": n,
                        "paths": [str(d)]})
    except Exception:  # noqa: BLE001
        pass
    try:
        from app.voice import storage as voice_storage
        d = voice_storage.runtime_dir()
        if d and d.exists():
            b, n = _dir(d)
            out.append({"key": "voice_runtime", "label": "Voice Studio runtime and models", "bytes": b, "count": n,
                        "paths": [str(d)]})
    except Exception:  # noqa: BLE001
        pass
    ollama = Path(os.environ.get("OLLAMA_MODELS") or Path.home() / ".ollama" / "models")
    if ollama.exists():
        b, n = _dir(ollama)
        out.append({"key": "ollama", "label": "Ollama text and vision models", "bytes": b, "count": n,
                    "paths": [str(ollama)]})
    return out


def report(db: Session, include_models: bool = True) -> dict:
    from app.storage import review
    from app.voice import storage as voice_storage

    data = Path(DATA_DIR)
    usage = shutil.disk_usage(data if data.exists() else data.parent)
    projects = db.scalar(select(func.count()).select_from(Project).where(Project.deleted_at.is_(None)))
    cats: list[dict] = []

    proj_bytes = 0
    for sub in ("assets", "audio", "renders"):
        for f in (data / sub).glob("project_*"):
            proj_bytes += _dir(f)[0]
    cats.append({"key": "projects", "label": "Projects (all project folders)", "count": projects, "bytes": proj_bytes,
                 "note": "Images, video, audio and renders of all projects together", "path": str(data)})
    for kind, label in (("image", "Images"), ("video", "Video clips"), ("audio", "Audio")):
        rows, b, missing = _asset_bytes(db, kind)
        cats.append({"key": kind, "label": label, "count": rows, "bytes": b,
                     "note": f"{missing} file(s) missing on disk" if missing else "", "path": str(data / "assets")})
    renders = db.scalar(select(func.count()).select_from(RenderJob).where(RenderJob.status == "succeeded"))
    cats.append({"key": "renders", "label": "Renders (previews and films)", "count": renders,
                 "bytes": _dir(data / "renders")[0], "note": "", "path": str(data / "renders")})
    designs = db.scalar(select(func.count()).select_from(DesignDocument))
    cats.append({"key": "designs", "label": "Posters and banners", "count": designs, "bytes": _dir(data / "design")[0],
                 "note": "", "path": str(data / "design")})
    vroot = voice_storage.data_dir()
    vprof, vgen = _dir(vroot / "Profiles"), _dir(vroot / "GeneratedAudio")
    cats.append({"key": "voice", "label": "Voice data", "count": vprof[1] + vgen[1], "bytes": _dir(vroot)[0],
                 "note": f"Recordings and reference samples {vprof[0]} B in {vprof[1]} file(s); generated speech "
                         f"{vgen[0]} B in {vgen[1]} file(s). Delete voice data in Voice Studio (consent rules apply).",
                 "path": str(vroot), "parts": {"recordings_bytes": vprof[0], "generated_bytes": vgen[0]}})
    docs = db.scalar(select(func.count()).select_from(ProjectDocument))
    cats.append({"key": "documents", "label": "Documents", "count": docs, "bytes": _dir(data / "incident_documents")[0],
                 "note": "Uploaded source documents", "path": str(data / "incident_documents")})
    bk_bytes, bk_files = _dir(Path(BACKUP_DIR))
    backups = len(list(Path(BACKUP_DIR).rglob("*.zip"))) if Path(BACKUP_DIR).exists() else 0
    cats.append({"key": "backups", "label": "Backups", "count": backups, "bytes": bk_bytes,
                 "note": f"{bk_files} file(s); manage backups in Settings", "path": str(BACKUP_DIR)})
    trash_n = db.scalar(select(func.count()).select_from(TrashItem).where(TrashItem.status == "trashed"))
    cats.append({"key": "trash", "label": "Trash", "count": trash_n, "bytes": size_of(trash_root()),
                 "note": "Deleted items awaiting permanent removal", "path": str(trash_root())})
    temp = review.temporary(db)
    cats.append({"key": "temporary", "label": "Temporary files", "count": len(temp["items"]), "bytes": temp["bytes"],
                 "note": "Safe to remove (not used by any running job)", "path": str(data.parent / "temp")})
    managed = _dir(data)[0] + bk_bytes
    return {
        "drive": {"total": usage.total, "used": usage.total - usage.free, "free": usage.free,
                  "path": str(data.resolve() if data.exists() else data)},
        "managed_bytes": managed, "data_dir": str(data), "backup_dir": str(BACKUP_DIR),
        "categories": cats,
        "models": models_and_runtimes() if include_models else [],
    }
