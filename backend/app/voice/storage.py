"""
Voice data folder, settings and safe paths.

Settings (config/voice_studio.json in the settings folder, editable in Voice Studio -> Runtime):
    data_dir     where recordings, references and generated speech are stored (default <data dir>/voice_studio)
    runtime_dir  where the optional voice runtime (environments + models) is installed
                 (default <Cinesaturn>/ai-engine/voice in development; must be chosen in the desktop build)
Environment variables CINEFORGE_VOICE_DATA_DIR / CINEFORGE_VOICE_RUNTIME_DIR override both.
Every path stored in the database is relative to data_dir; resolve() refuses anything that escapes it.
"""
import hashlib
import json
import os
import re
from pathlib import Path

from app.core.config import BACKEND_DIR, CONFIG_DIR, DATA_DIR, FROZEN

SETTINGS_FILE = CONFIG_DIR / "voice_studio.json"
LAYOUT = ("OriginalRecordings", "WorkingCopies", "PreparedReferences", "Transcripts", "Metadata", "Versions")
_SAFE = re.compile(r"[^A-Za-z0-9._ -]+")


class StorageError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message, self.status = message, status


def settings() -> dict:
    if SETTINGS_FILE.exists():
        try:
            return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    return {}


def save_settings(data: dict) -> dict:
    cur = settings()
    cur.update({k: v for k, v in data.items() if k in ("data_dir", "runtime_dir", "allow_fallback")})
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = SETTINGS_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(cur, indent=2), encoding="utf-8")
    tmp.replace(SETTINGS_FILE)
    return cur


def data_dir() -> Path:
    v = os.environ.get("CINEFORGE_VOICE_DATA_DIR") or settings().get("data_dir")
    return Path(v).expanduser() if v else DATA_DIR / "voice_studio"


def runtime_dir() -> Path | None:
    v = os.environ.get("CINEFORGE_VOICE_RUNTIME_DIR") or settings().get("runtime_dir")
    if v:
        return Path(v).expanduser()
    if FROZEN:
        return None
    return BACKEND_DIR.parent / "ai-engine" / "voice"


def on_system_drive(p: Path) -> bool:
    if os.name != "nt":
        return False
    sysdrive = os.environ.get("SystemDrive", "C:").upper()
    return str(p.resolve()).upper().startswith(sysdrive)


def ensure_layout() -> Path:
    root = data_dir()
    for sub in ("Profiles", "GeneratedAudio/Standalone", "GeneratedAudio/Projects", "Temporary", "Backups"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    return root


def profile_folder(profile_id: int) -> str:
    return f"Profiles/Profile_{profile_id}"


def make_profile_dirs(profile_id: int) -> Path:
    base = ensure_layout() / profile_folder(profile_id)
    for sub in LAYOUT:
        (base / sub).mkdir(parents=True, exist_ok=True)
    return base


def resolve(rel: str) -> Path:
    """A stored relative path -> absolute path inside the voice data folder (raises on traversal)."""
    root = data_dir().resolve()
    p = (root / rel).resolve()
    if p != root and root not in p.parents:
        raise StorageError("Path is outside the voice data folder.", 403)
    return p


def relative(p: Path) -> str:
    root = data_dir().resolve()
    p = p.resolve()
    if root not in p.parents:
        raise StorageError("Path is outside the voice data folder.", 403)
    return p.relative_to(root).as_posix()


def safe_name(name: str, default: str = "audio") -> str:
    base = _SAFE.sub("_", Path(name or "").name).strip(" ._")[:80]
    return base or default


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def export_target(folder: str) -> Path:
    """A destination the user chose for an export: must be an existing, writable directory given as an absolute
    path. Never inside the program folder; never a file."""
    if not folder or not folder.strip():
        raise StorageError("Choose a folder to export to.")
    p = Path(folder.strip().strip('"')).expanduser()
    if not p.is_absolute():
        raise StorageError("Give the full path of the export folder.")
    p = p.resolve()
    if not p.is_dir():
        raise StorageError(f"Folder not found: {p}", 404)
    if p == BACKEND_DIR.resolve() or BACKEND_DIR.resolve() in p.parents:
        raise StorageError("Choose a folder outside the Cinesaturn program folder.", 403)
    if not os.access(p, os.W_OK):
        raise StorageError("Cinesaturn cannot write to that folder.", 403)
    return p


def unique_path(folder: Path, name: str) -> Path:
    stem, suffix = Path(name).stem, Path(name).suffix
    p = folder / name
    n = 2
    while p.exists():
        p = folder / f"{stem} ({n}){suffix}"
        n += 1
    return p
