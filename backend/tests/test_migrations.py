import sqlite3

from sqlalchemy import inspect

from app.core.database import build_engine
from app.core.migrations import BASELINE_REVISION, head_revision, run_migrations
from app.models import Project
from app.workflows.service import ensure_project_stages
from sqlalchemy.orm import Session
from tests.conftest import LEGACY_ROWS


def _engine(path):
    return build_engine(f"sqlite:///{path.as_posix()}")


def test_legacy_database_is_stamped_backed_up_and_upgraded(legacy_db, tmp_path):
    engine = _engine(legacy_db)
    backups = tmp_path / "backups"

    result = run_migrations(engine, backup_dir=backups)

    assert result["stamped_legacy_database"] is True
    assert result["revision_before"] == BASELINE_REVISION
    assert result["revision_after"] == head_revision(engine)

    # Backup taken before the upgrade, containing the original rows
    backup_files = list(backups.glob("*.db"))
    assert len(backup_files) == 1
    rows = sqlite3.connect(backup_files[0]).execute("SELECT * FROM projects ORDER BY id").fetchall()
    assert [r[1] for r in rows] == [r[1] for r in LEGACY_ROWS]

    # Upgraded schema
    inspector = inspect(engine)
    columns = {c["name"] for c in inspector.get_columns("projects")}
    assert {"workflow_id", "updated_at", "archived_at"} <= columns
    assert "project_stages" in inspector.get_table_names()

    # No data lost; legacy projects mapped to the general filmmaking workflow
    connection = sqlite3.connect(legacy_db)
    upgraded = connection.execute(
        "SELECT id, title, genre, description, status, created_at, workflow_id, updated_at FROM projects ORDER BY id"
    ).fetchall()
    assert [row[:6] for row in upgraded] == LEGACY_ROWS
    assert all(row[6] == "ai_filmmaking" for row in upgraded)
    assert all(row[7] == row[5] for row in upgraded)  # updated_at backfilled from created_at
    engine.dispose()


def test_migrations_are_idempotent(legacy_db, tmp_path):
    engine = _engine(legacy_db)
    run_migrations(engine, backup_dir=tmp_path / "b1")
    second = run_migrations(engine, backup_dir=tmp_path / "b2")

    assert second["backup"] is None
    assert second["stamped_legacy_database"] is False
    assert not (tmp_path / "b2").exists()
    engine.dispose()


def test_fresh_database_builds_from_baseline(tmp_path):
    engine = _engine(tmp_path / "fresh.db")
    result = run_migrations(engine, backup_dir=tmp_path / "backups")

    assert result["stamped_legacy_database"] is False
    assert result["backup"] is None
    assert result["revision_after"] == head_revision(engine)
    assert {"projects", "project_stages"} <= set(inspect(engine).get_table_names())
    engine.dispose()


def test_legacy_projects_receive_stages_on_first_access(legacy_db, tmp_path):
    engine = _engine(legacy_db)
    run_migrations(engine, backup_dir=tmp_path / "backups")

    with Session(engine) as db:
        project = db.get(Project, 1)
        stages = ensure_project_stages(db, project)
        assert stages[0].stage_key == "creative_brief"
        assert len(stages) == 11
        assert all(stage.status == "not_started" for stage in stages)
    engine.dispose()
