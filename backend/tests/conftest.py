"""
Test configuration.

The real backend/cineforge.db is never touched: before the application
is imported, the database, backups and data directories are pointed
at a temporary folder.
"""

import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="cineforge_tests_"))
os.environ["CINEFORGE_DATABASE_URL"] = f"sqlite:///{(_TMP / 'test.db').as_posix()}"
os.environ["CINEFORGE_BACKUP_DIR"] = str(_TMP / "backups")
os.environ["CINEFORGE_DATA_DIR"] = str(_TMP / "data")
# Never pick up an image encoder installed on this workstation (found in Windows validation): tests that need one install a fake.
os.environ["CINEFORGE_EMBEDDING_DIR"] = str(_TMP / "no_image_encoder")
# Settings files live in the temporary folder too, so no test ever writes into backend/config.
(_TMP / "config").mkdir()
shutil.copy2(Path(__file__).resolve().parents[1] / "config" / "ai_providers.json", _TMP / "config" / "ai_providers.json")
os.environ["CINEFORGE_CONFIG_DIR"] = str(_TMP / "config")
# Image-model discovery never reads this workstation's real model folders: tests build their own.
(_TMP / "image_models").mkdir()
os.environ["CINEFORGE_IMAGE_MODEL_ROOT"] = str(_TMP / "image_models")
# Never launch the real ComfyUI from the test suite; lifecycle tests drive the runtime explicitly.
os.environ["CINEFORGE_COMFYUI_AUTOSTART"] = "0"
os.environ["CINEFORGE_IMAGE_MODEL_WATCH"] = "0"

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


def pytest_sessionfinish(session, exitstatus):
    """Remove the temporary test folder (Phase 8: each run used to leave up to ~900 MB behind).
    Set CINEFORGE_KEEP_TEST_DATA=1 to keep it for debugging."""
    import logging
    import shutil

    if os.environ.get("CINEFORGE_KEEP_TEST_DATA"):
        print(f"\nTest data kept in {_TMP}")
        return
    for handler in list(logging.getLogger("cineforge").handlers):   # Windows cannot delete an open log file
        handler.close()
        logging.getLogger("cineforge").removeHandler(handler)
    try:
        from app.core.database import engine
        engine.dispose()
    except Exception:  # noqa: BLE001 - cleanup must not change the test result
        pass
    shutil.rmtree(_TMP, ignore_errors=True)
