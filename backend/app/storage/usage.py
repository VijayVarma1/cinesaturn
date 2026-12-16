"""Storage Manager figures: actual bytes on disk per category (files are measured, nothing is estimated).

User media (deletable) and models/runtimes (installed software, never offered for deletion here) are reported in
separate sections.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import BACKUP_DIR, DATA_DIR
from app.storage.safety import trash_root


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
    """Drive figures plus one row per category. Counts and sizes come from the same file inventory the category
    views list (app.storage.inventory), so the overview always matches what opening a category shows."""
    from app.storage import inventory, review, trash
    from app.voice import storage as voice_storage

    data = Path(DATA_DIR)
    usage = shutil.disk_usage(data if data.exists() else data.parent)
    inv = inventory.summary(db)
    cats: list[dict] = []
    notes = {
        "projects": f"{inv['projects']['projects']} project(s); every file in their folders, documents and posters, "
                    "each counted once",
        "voice": "Shown here; deleted in Voice Studio (consent rules apply)",
        "documents": "Uploaded source documents",
        "backups": "The newest and the only backup of each kind are always kept",
    }
    paths = {"projects": data, "image": data / "assets", "video": data / "assets", "audio": data / "audio",
             "renders": data / "renders", "designs": data / "design", "voice": voice_storage.data_dir(),
             "documents": data / "incident_documents", "backups": Path(BACKUP_DIR)}
    for key, label in inventory.CATEGORIES.items():
        c = inv[key]
        note = notes.get(key, "")
        if key in ("image", "video", "audio", "renders") and c["files"] != c["tracked"]:
            note = (f"{c['tracked']} with a studio record, {c['files'] - c['tracked']} other file(s) "
                    "(QA frames, references, leftovers)")
        cats.append({"key": key, "label": label, "count": c["files"], "bytes": c["bytes"], "note": note,
                     "path": str(paths[key]), "unit": "files"})
    t = trash.list_trash(db)
    cats.append({"key": "trash", "label": "Trash", "count": t["count"], "bytes": t["bytes"],
                 "note": "Deleted items awaiting permanent removal (not counted as studio content)",
                 "path": str(trash_root()), "unit": "items"})
    temp = review.temporary(db)
    busy = sum(1 for i in temp["items"] if i.get("in_use"))
    cats.append({"key": "temporary", "label": "Temporary files", "count": len(temp["items"]), "bytes": temp["bytes"],
                 "note": f"{busy} in use by a running job" if busy else "None in use by a running job",
                 "path": str(data.parent / "temp"), "unit": "items"})
    bk_bytes = inv["backups"]["bytes"]
    managed = _dir(data)[0] + bk_bytes
    return {
        "drive": {"total": usage.total, "used": usage.total - usage.free, "free": usage.free,
                  "path": str(data.resolve() if data.exists() else data)},
        "managed_bytes": managed, "data_dir": str(data), "backup_dir": str(BACKUP_DIR),
        "categories": cats,
        "models": models_and_runtimes() if include_models else [],
    }
