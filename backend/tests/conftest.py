"""
Test configuration.

The real backend/cineforge.db is never touched: before the application
is imported, the database, backups and data directories are pointed
at a temporary folder.
"""

import os
import sqlite3
import sys
import tempfile
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="cineforge_tests_"))
os.environ["CINEFORGE_DATABASE_URL"] = f"sqlite:///{(_TMP / 'test.db').as_posix()}"
os.environ["CINEFORGE_BACKUP_DIR"] = str(_TMP / "backups")
os.environ["CINEFORGE_DATA_DIR"] = str(_TMP / "data")

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402

# Exact DDL that v0.2 main.py produced (from the live cineforge.db).
LEGACY_V02_SCHEMA = """
CREATE TABLE projects (
    id INTEGER NOT NULL,
    title VARCHAR(200) NOT NULL,
    genre VARCHAR(100) NOT NULL,
    description VARCHAR(2000) NOT NULL,
    status VARCHAR(50) NOT NULL,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id)
);
CREATE INDEX ix_projects_id ON projects (id);
"""

LEGACY_ROWS = [
    (1, "The Last Horizon", "Science Fiction", "A cinematic science fiction short film.", "Draft", "2026-11-19 20:14:26.681953"),
    (2, "The Lost Civilization", "Other", "An expedition discovers an ancient lost civilization.", "Draft", "2026-11-19 20:23:17.776512"),
]


@pytest.fixture(scope="session")
def client():
    with TestClient(main.app) as test_client:  # runs lifespan -> migrations
        yield test_client


@pytest.fixture(autouse=True)
def reset_gpu_state(client):
    """Each test starts with an idle GPU record (tests share one database)."""
    from app.ai import gpu
    from app.core.database import SessionLocal

    with SessionLocal() as db:
        gpu._set(db, gpu.GPU_IDLE, "test reset", {})
    yield


@pytest.fixture
def legacy_db(tmp_path) -> Path:
    """A database file identical in shape and content to v0.2."""
    path = tmp_path / "legacy.db"
    connection = sqlite3.connect(path)
    connection.executescript(LEGACY_V02_SCHEMA)
    connection.executemany("INSERT INTO projects VALUES (?,?,?,?,?,?)", LEGACY_ROWS)
    connection.commit()
    connection.close()
    return path


@pytest.fixture
def make_project(client):
    def _make(title="Test Film", workflow_id=None, **extra):
        body = {"title": title, **extra}
        if workflow_id:
            body["workflow_id"] = workflow_id
        response = client.post("/api/projects", json=body)
        assert response.status_code == 201, response.text
        return response.json()

    return _make
