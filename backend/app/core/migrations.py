"""
Automatic, backed-up schema migrations.

Runs at application start-up:

1. A legacy v0.2 database (has `projects`, no `alembic_version`) is
   stamped at the baseline revision - its schema is not touched.
2. If the database is behind the latest revision, an online SQLite
   backup is written to BACKUP_DIR before anything changes.
3. Alembic upgrades to head.

Migrations are additive only. Existing rows are never deleted.
"""

import sqlite3
from datetime import datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect
from sqlalchemy.engine import Engine

from app.core.config import BACKUP_DIR, MIGRATIONS_DIR

BASELINE_REVISION = "0001_baseline"


def _alembic_config(engine: Engine) -> Config:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.set_main_option(
        "sqlalchemy.url",
        engine.url.render_as_string(hide_password=False).replace("%", "%%"),
    )
    return config


def _sqlite_path(engine: Engine) -> Path | None:
    if engine.url.get_backend_name() != "sqlite":
        return None
    database = engine.url.database
    if not database or database == ":memory:":
        return None
    return Path(database)


def backup_sqlite_database(engine: Engine, label: str, backup_dir: Path | None = None) -> Path | None:
    """Consistent copy using SQLite's online backup API."""
    source_path = _sqlite_path(engine)
    if source_path is None or not source_path.exists() or source_path.stat().st_size == 0:
        return None

    target_dir = backup_dir or BACKUP_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = target_dir / f"{source_path.stem}_{label}_{stamp}.db"

    source = sqlite3.connect(source_path)
    destination = sqlite3.connect(target)
    try:
        source.backup(destination)
    finally:
        destination.close()
        source.close()
    return target


def current_revision(engine: Engine) -> str | None:
    with engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


def head_revision(engine: Engine) -> str:
    return ScriptDirectory.from_config(_alembic_config(engine)).get_current_head()


def run_migrations(engine: Engine, backup_dir: Path | None = None) -> dict:
    config = _alembic_config(engine)
    tables = set(inspect(engine).get_table_names())
    stamped_legacy = False

    if "projects" in tables and "alembic_version" not in tables:
        command.stamp(config, BASELINE_REVISION)
        stamped_legacy = True

    before = current_revision(engine)
    head = head_revision(engine)
    backup_path = None

    if before != head:
        if before is not None:
            backup_path = backup_sqlite_database(
                engine, f"pre_{head}", backup_dir
            )
        command.upgrade(config, "head")

    return {
        "stamped_legacy_database": stamped_legacy,
        "revision_before": before,
        "revision_after": current_revision(engine),
        "backup": str(backup_path) if backup_path else None,
    }
