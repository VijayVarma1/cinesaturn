"""
Central configuration for the Cinesaturn backend.

All paths can be overridden with environment variables so that the
desktop build (Sprint 12) can place data and media on any drive.
"""

import os
import sys
from pathlib import Path

# In a packaged build (PyInstaller) the read-only program files live in sys._MEIPASS;
# in development they live in the backend folder. Writable data is configured separately below.
BACKEND_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
FROZEN = bool(getattr(sys, "frozen", False))


def _path_from_env(name: str, default: Path) -> Path:
    value = os.environ.get(name)
    return Path(value).expanduser() if value else default


DATA_DIR = _path_from_env("CINEFORGE_DATA_DIR", BACKEND_DIR / "data")

BACKUP_DIR = _path_from_env("CINEFORGE_BACKUP_DIR", BACKEND_DIR / "backups")

DATABASE_URL = os.environ.get(
    "CINEFORGE_DATABASE_URL",
    f"sqlite:///{BACKEND_DIR / 'cineforge.db'}",
)

WORKFLOW_DEFINITIONS_DIR = _path_from_env(
    "CINEFORGE_WORKFLOW_DIR",
    BACKEND_DIR / "app" / "workflows" / "definitions",
)

MIGRATIONS_DIR = BACKEND_DIR / "migrations"

# Editable configuration (ai_providers.json, render.json, audio.json). The desktop build points this at the
# user's settings folder; defaults are copied there on first run, never overwritten.
CONFIG_DIR = _path_from_env("CINEFORGE_CONFIG_DIR", BACKEND_DIR / "config")

# Desktop / production hardening (Phase 9). Empty means "not enforced" (development and tests).
ALLOWED_HOSTS = [h.strip() for h in os.environ.get("CINEFORGE_ALLOWED_HOSTS", "").split(",") if h.strip()]
OFFLINE = os.environ.get("CINEFORGE_OFFLINE", "").lower() in ("1", "true", "yes")
OPERATING_MODE = os.environ.get("CINEFORGE_MODE", "auto").lower()   # auto | standard | gpu
STORAGE_ROOT = os.environ.get("CINEFORGE_HOME", "")                    # set by the desktop launcher

CORS_ORIGINS = [
    origin.strip()
    for origin in os.environ.get(
        "CINEFORGE_CORS_ORIGINS",
        "http://localhost:5173,http://localhost:5174",
    ).split(",")
    if origin.strip()
]
