"""Storage recommendation and setup choice (Part 9.5).

What this module does, and what it never does:

- It detects whether this is an existing installation (projects in the database, a storage root chosen earlier,
  portable mode, CINEFORGE_HOME, or a decision recorded before). Existing installations are never prompted and
  their locations are never changed.
- It recommends a storage root for a new installation from the drives that are actually present, with the reason,
  and the measured size of what would move.
- It records the user's choice (accept / custom / keep / skip) in <settings folder>/storage_setup.json.
- It **never moves, copies or deletes a file**. Moving the studio to another drive is a separate, explicit step:
  the migration plan lists source, destination, files, size, free space, an estimate, the backup recommendation,
  the validation (SHA-256 of every copied file) and the rollback, and the move itself is done by
  `cineforge-backend relocate --to <folder>` while Cinesaturn is closed. That command keeps the old folder, so
  rolling back is `cineforge-backend rollback-location`.
"""

from __future__ import annotations

import json
import os
import shutil
import string
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import config
from app.core.config import CONFIG_DIR, DATA_DIR
from app.models.project import Project

GB = 1024 ** 3
DECISIONS = ("accept", "custom", "keep", "skip")
# Never copied by `relocate` (cineforge_desktop.LAYOUT_SKIP): process state and short-lived files.
SKIP_TOP = {"runtime", "temp"}
MIN_RECOMMENDED_FREE_GB = 100      # below this a drive is not recommended for a film studio
ASSUMED_COPY_MB_S = 100            # used only for the labelled duration estimate
ROOT_NAME = "CineForgeData"


class StorageSetupError(Exception):
    def __init__(self, message: str, status_code: int = 422):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _state_file() -> Path:
    return CONFIG_DIR / "storage_setup.json"


def _read_decision() -> dict | None:
    try:
        data = json.loads(_state_file().read_text(encoding="utf-8"))
        return data if data.get("decision") in DECISIONS else None
    except (OSError, ValueError, AttributeError):
        return None


def current_root() -> Path:
    """The storage root in use: CINEFORGE_HOME in the desktop build, else the parent of the data folder."""
    return Path(config.STORAGE_ROOT) if config.STORAGE_ROOT else DATA_DIR.parent


def root_source() -> str:
    """How the root was chosen (set by the desktop launcher); 'development' when run from source."""
    return os.environ.get("CINEFORGE_HOME_SOURCE") or ("default" if config.FROZEN else "development")


def _drives() -> list[dict]:
    """Fixed drives that exist, with free space. On Windows every letter is probed; elsewhere only the root."""
    out = []
    candidates = [Path(f"{c}:\\") for c in string.ascii_uppercase] if os.name == "nt" else [Path("/")]
    system = (os.environ.get("SystemDrive", "") or "").upper()
    for d in candidates:
        try:
            if not d.exists():
                continue
            u = shutil.disk_usage(d)
        except OSError:
            continue
        name = str(d)[:2].upper() if os.name == "nt" else "/"
        out.append({"drive": name, "path": str(d), "free_gb": round(u.free / GB, 1), "total_gb": round(u.total / GB, 1),
                    "system": bool(system) and name == system})
    return out


def _measure(root: Path) -> tuple[int, int]:
    files = size = 0
    if not root.exists():
        return 0, 0
    for f in root.rglob("*"):
        try:
            rel = f.relative_to(root)
            if rel.parts and rel.parts[0] in SKIP_TOP:
                continue
            if f.is_file():
                files += 1
                size += f.stat().st_size
        except (OSError, ValueError):
            continue
    return files, size


def detect_existing(db: Session) -> dict:
    projects = db.scalar(select(func.count()).select_from(Project)) or 0
    source = root_source()
    reasons = []
    if projects:
        reasons.append(f"{projects} project(s) in the database")
    if source in ("saved location", "portable", "CINEFORGE_HOME", "command line"):
        reasons.append(f"storage root chosen earlier ({source})")
    if source == "development":
        reasons.append("running from source (development)")
    if _read_decision():
        reasons.append("a storage choice was recorded earlier")
    return {"existing": bool(reasons), "reasons": reasons, "projects": projects}


def recommendation() -> dict:
    """Recommend the drive with the most free space that is not the system drive, if it has room; otherwise keep."""
    root = current_root()
    drives = _drives()
    data_drives = [d for d in drives if not d["system"] and d["free_gb"] >= MIN_RECOMMENDED_FREE_GB]
    best = max(data_drives, key=lambda d: d["free_gb"], default=None)
    if best is None or (os.name == "nt" and str(root)[:2].upper() == best["drive"]):
        target, why = root, ("The current location is already on the best available drive." if best else
                             f"No second drive with at least {MIN_RECOMMENDED_FREE_GB} GB free was found; "
                             "keeping the current location is recommended.")
    else:
        target = Path(best["path"]) / ROOT_NAME
        why = (f"Drive {best['drive']} has {best['free_gb']} GB free and is not the Windows system drive. Keeping "
               "projects, renders and backups off the system drive stops a large project from filling it.")
    return {"root": str(target), "same_as_current": target == root, "reason": why, "drives": drives,
            "categories": CATEGORIES}


# What lives where. Sizes are measured on the reference installation (see README "Storage locations"); every entry
# says whether Cinesaturn can change the location itself.
CATEGORIES = [
    {"key": "studio", "label": "Studio data (projects, media, database, settings, backups)", "media": "SSD preferred",
     "movable": "yes - relocate", "note": "Everything Cinesaturn itself writes. Grows with every project."},
    {"key": "models_comfyui", "label": "Image and video models (ComfyUI models folder)", "media": "SSD (load speed)",
     "movable": "set in ComfyUI", "note": "About 60 GB for the full image + video set; Cinesaturn only reads it."},
    {"key": "models_ollama", "label": "Text and vision models (Ollama)", "media": "SSD (load speed)",
     "movable": "OLLAMA_MODELS in Windows", "note": "About 15 GB for qwen3:14b + qwen2.5vl:7b + nomic-embed-text."},
    {"key": "piper", "label": "Piper runtime and voices", "media": "SSD or HDD",
     "movable": "with studio data", "note": "Kept in the studio data folder; each voice is about 20-120 MB."},
    {"key": "backups", "label": "Backups", "media": "HDD is fine",
     "movable": "with studio data", "note": "Copy studio backups to another disk for real protection."},
]


def migration_plan(target: str) -> dict:
    """Everything a person needs to decide on a move. Reads only; changes nothing."""
    if not target or not target.strip():
        raise StorageSetupError("Choose a folder.")
    dest = Path(target.strip()).expanduser()
    if not dest.is_absolute():
        raise StorageSetupError("Use a full path, for example E:\\CineForgeData.")
    src = current_root()
    files, size = _measure(src)
    anchor = dest if dest.exists() else next((p for p in dest.parents if p.exists()), None)
    checks = []
    free = None
    if anchor is None:
        checks.append({"ok": False, "text": "The drive is not available (not connected or not mounted)."})
    else:
        free = shutil.disk_usage(anchor).free
        need = int(size * 1.1 + 500 * 1024 ** 2)
        checks.append({"ok": free >= need, "text": f"{round(free / GB, 1)} GB free; {round(need / GB, 1)} GB needed "
                                                    "(data + 10% + 500 MB margin, the rule relocate applies)."})
    same = dest.resolve() == src.resolve() if anchor else False
    inside = anchor is not None and src.resolve() in dest.resolve().parents
    checks.append({"ok": not same and not inside, "text": "Destination is not the current folder or inside it."})
    empty = not dest.exists() or not any(dest.iterdir())
    checks.append({"ok": empty, "text": "Destination is new or empty (relocate refuses a folder with files in it)."})
    seconds = int(size / (ASSUMED_COPY_MB_S * 1024 ** 2)) * 2   # copy + verify read
    return {
        "source": str(src), "destination": str(dest), "files": files, "bytes": size, "gb": round(size / GB, 2),
        "free_gb": round(free / GB, 1) if free is not None else None,
        "estimate_seconds": seconds,
        "estimate_note": f"Estimate only, assuming about {ASSUMED_COPY_MB_S} MB/s for the copy and the same again "
                         "for verification; USB and network drives are slower.",
        "excluded": sorted(SKIP_TOP),
        "checks": checks, "ready": all(c["ok"] for c in checks),
        "backup": "Create a studio backup first (Settings - Backups) and keep it on a different disk.",
        "validation": "Every copied file is compared with the original by SHA-256. If any differs, nothing switches.",
        "rollback": "The old folder is never deleted. To go back, run: cineforge-backend rollback-location "
                    "(it restores the previous location recorded by relocate).",
        "command": f'cineforge-backend relocate --to "{dest}"',
        "how": "Close Cinesaturn, open a Command Prompt in the Cinesaturn installation folder and run the command. "
               "Start Cinesaturn again when it reports Done.",
    }


def state(db: Session) -> dict:
    existing = detect_existing(db)
    decision = _read_decision()
    return {"root": str(current_root()), "source": root_source(), "existing": existing, "decision": decision,
            "show_prompt": not existing["existing"] and decision is None, "recommendation": recommendation()}


def decide(db: Session, decision: str, target: str | None = None) -> dict:
    """Record the choice. Never moves files: accept/custom with a different folder return the migration plan."""
    if decision not in DECISIONS:
        raise StorageSetupError(f"Unknown choice {decision!r}.")
    plan = None
    if decision == "accept":
        target = recommendation()["root"]
    if decision == "custom" and not (target or "").strip():
        raise StorageSetupError("Choose a folder for the custom location.")
    if decision in ("keep", "skip"):
        target = None
    if target and Path(target).expanduser() != current_root():
        plan = migration_plan(target)
    record = {"decision": decision, "target": target, "at": datetime.now(timezone.utc).isoformat(),
              "root_at_decision": str(current_root()), "moved": False}
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    _state_file().write_text(json.dumps(record, indent=2), encoding="utf-8")
    return {"decision": record, "plan": plan, "state": state(db)}
