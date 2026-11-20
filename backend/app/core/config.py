"""
Central configuration for the CineForge backend.

All paths can be overridden with environment variables so that the
desktop build (Sprint 12) can place data and media on any drive.
"""

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]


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

CORS_ORIGINS = [
    origin.strip()
    for origin in os.environ.get(
        "CINEFORGE_CORS_ORIGINS",
        "http://localhost:5173,http://localhost:5174",
    ).split(",")
    if origin.strip()
]
