"""Path safety: every file the storage manager touches must resolve inside the Cinesaturn data folder."""
from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path

from app.core.config import DATA_DIR

TRASH_DIRNAME = "trash"


class StorageError(Exception):
    def __init__(self, message: str, status_code: int = 422, details: dict | None = None):
        super().__init__(message)
        self.message, self.status_code, self.details = message, status_code, details or {}


def data_root() -> Path:
    return Path(DATA_DIR).resolve()


def trash_root() -> Path:
    return data_root() / TRASH_DIRNAME


BACKUP_TRASH_DIRNAME = ".trash"


def backup_root() -> Path:
    from app.core.config import BACKUP_DIR
    return Path(BACKUP_DIR).resolve()


def voice_root() -> Path:
    from app.voice import storage as voice_storage
    return voice_storage.data_dir().resolve()


def root_for(key: str) -> Path:
    """The storage roots the Storage Manager may list: studio data, backups and Voice Studio data."""
    if key == "data":
        return data_root()
    if key == "backups":
        return backup_root()
    if key == "voice":
        return voice_root()
    raise StorageError(f"Unknown storage location '{key}'.", 400)


def trash_root_for(key: str) -> Path:
    """Where trashed files of a root wait: data files in DATA_DIR/trash, backups in BACKUP_DIR/.trash (same drive,
    so moving a large backup to Trash is a rename, not a copy)."""
    return backup_root() / BACKUP_TRASH_DIRNAME if key == "backups" else trash_root()


def inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def resolve_managed(relative: str | Path, root: Path | None = None) -> Path:
    """Resolve a stored relative path; refuse anything (.., absolute, links) that lands outside the root."""
    root = (root or data_root()).resolve()
    candidate = Path(relative)
    full = (candidate if candidate.is_absolute() else root / candidate).resolve()
    if not inside(full, root) or full == root:
        raise StorageError(f"Refusing to touch a path outside the Cinesaturn data folder: {relative}", 400)
    for t in (trash_root(), backup_root() / BACKUP_TRASH_DIRNAME):
        if inside(full, t) and root != t.resolve():
            raise StorageError("Refusing to treat a file already in Trash as an original.", 400)
    return full


def size_of(path: Path) -> int:
    try:
        if path.is_file():
            return path.stat().st_size
        if path.is_dir():
            return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
    except OSError:
        return 0
    return 0


def sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def move(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.replace(src, dst)
    except OSError:
        shutil.move(str(src), str(dst))


def free_target(dst: Path) -> Path:
    """A path that does not exist yet: dst, else 'name (restored 2).ext', 'name (restored 3).ext', ..."""
    if not dst.exists():
        return dst
    n = 2
    while True:
        alt = dst.with_name(f"{dst.stem} (restored {n}){dst.suffix}")
        if not alt.exists():
            return alt
        n += 1


def remove_empty_dirs(start: Path, stop: Path) -> None:
    """Remove now-empty folders from start up to (not including) stop."""
    d = start
    while inside(d, stop) and d != stop.resolve():
        try:
            d.rmdir()
        except OSError:
            return
        d = d.parent
