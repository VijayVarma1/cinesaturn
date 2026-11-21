"""
Automatic, backed-up schema migrations.

Runs at application start-up:

1. A legacy v0.2 database (has `projects`, no `alembic_version`) is
   stamped at the baseline revision - its schema is not touched.
2. If the database is behind the latest revision (Phase 9 upgrade procedure):
   a. free space is checked (the backup and the upgrade must fit);
   b. an online SQLite backup is written to BACKUP_DIR and verified (integrity check, same row counts);
   c. a marker file records the upgrade; if the process dies mid-upgrade, the next start restores the
      verified backup first (the interrupted database is kept, renamed, never deleted);
   d. Alembic upgrades to head;
   e. the result is validated (revision is head, integrity ok, no table lost rows);
   f. on failure the verified backup is restored automatically and the error is raised;
   g. a JSON upgrade report is written next to the backups.
3. Otherwise nothing changes.

Migrations are additive only. Existing rows are never deleted.
"""

import json
import shutil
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
MARKER_NAME = "upgrade_in_progress.json"
SPACE_MARGIN_BYTES = 200 * 1024 * 1024


class UpgradeError(RuntimeError):
    """A schema upgrade could not run or did not validate; the database was returned to its previous state."""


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


def _table_counts(path: Path) -> dict[str, int]:
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        return {n: con.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0] for n in names}
    finally:
        con.close()


def _integrity(path: Path) -> str:
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        return con.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        con.close()


def verify_backup(original: Path, backup: Path) -> dict:
    """The backup must be intact and hold exactly the rows of the original."""
    integrity = _integrity(backup)
    a, b = _table_counts(original), _table_counts(backup)
    return {"ok": integrity == "ok" and a == b, "integrity": integrity, "tables": len(b), "rows": sum(b.values()),
            "mismatched_tables": sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))}


def _restore(backup: Path, target: Path, engine: Engine, label: str) -> Path:
    """Put the verified backup back. The database being replaced is kept beside it, renamed (never deleted)."""
    engine.dispose()
    kept = target.with_name(f"{target.stem}.{label}_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}{target.suffix}")
    if target.exists():
        shutil.move(str(target), str(kept))
    for suffix in ("-wal", "-shm", "-journal"):
        side = target.with_name(target.name + suffix)
        if side.exists():
            shutil.move(str(side), str(kept.with_name(kept.name + suffix)))
    src, dst = sqlite3.connect(backup), sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return kept


def recover_interrupted_upgrade(engine: Engine, backup_dir: Path | None = None) -> dict | None:
    """If a previous start died during an upgrade, return the database to its verified pre-upgrade backup."""
    target_dir = backup_dir or BACKUP_DIR
    marker = target_dir / MARKER_NAME
    db = _sqlite_path(engine)
    if not marker.exists() or db is None:
        return None
    info = json.loads(marker.read_text(encoding="utf-8"))
    backup = Path(info.get("backup", ""))
    if Path(info.get("database", "")).resolve() != db.resolve() or not backup.is_file():
        marker.rename(marker.with_name("upgrade_unresolved.json"))   # kept for the operator; nothing guessed
        return {"recovered": False, "reason": "marker does not match this database, or its backup is missing"}
    kept = _restore(backup, db, engine, "interrupted_upgrade")
    marker.unlink()
    return {"recovered": True, "restored_from": str(backup), "interrupted_database_kept_as": str(kept)}


def _write_report(target_dir: Path, report: dict) -> Path:
    folder = target_dir / "upgrade_reports"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"upgrade_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return out


def current_revision(engine: Engine) -> str | None:
    with engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


def head_revision(engine: Engine) -> str:
    return ScriptDirectory.from_config(_alembic_config(engine)).get_current_head()


def run_migrations(engine: Engine, backup_dir: Path | None = None, *, _fail_after_upgrade: bool = False) -> dict:
    target_dir = backup_dir or BACKUP_DIR
    recovery = recover_interrupted_upgrade(engine, target_dir)
    config = _alembic_config(engine)
    tables = set(inspect(engine).get_table_names())
    stamped_legacy = False

    if "projects" in tables and "alembic_version" not in tables:
        command.stamp(config, BASELINE_REVISION)
        stamped_legacy = True

    before = current_revision(engine)
    head = head_revision(engine)
    result = {"stamped_legacy_database": stamped_legacy, "revision_before": before, "revision_after": before,
              "backup": None, "recovered_interrupted_upgrade": recovery}
    if before == head:
        return result

    db = _sqlite_path(engine)
    report: dict = {"started_at": datetime.now().isoformat(), "database": str(db) if db else None,
                    "revision_before": before, "revision_target": head, "steps": []}
    backup_path = None
    if before is not None and db is not None and db.exists() and db.stat().st_size > 0:
        target_dir.mkdir(parents=True, exist_ok=True)
        need = db.stat().st_size * 2 + SPACE_MARGIN_BYTES
        free = min(shutil.disk_usage(target_dir).free, shutil.disk_usage(db.parent).free)
        report["steps"].append({"step": "space", "free_bytes": free, "needed_bytes": need})
        if free < need:
            report["outcome"] = "refused: not enough free space"
            _write_report(target_dir, report)
            raise UpgradeError(f"Not enough free disk space to upgrade the database safely "
                               f"({free // 2**20} MB free, {need // 2**20} MB needed). Nothing was changed.")
        engine.dispose()
        backup_path = backup_sqlite_database(engine, f"pre_{head}", target_dir)
        check = verify_backup(db, backup_path)
        report["steps"].append({"step": "backup", "path": str(backup_path), **check})
        if not check["ok"]:
            report["outcome"] = "refused: backup did not verify"
            _write_report(target_dir, report)
            raise UpgradeError(f"The pre-upgrade backup did not verify ({check}). Nothing was changed.")
        before_counts = _table_counts(db)
        (target_dir / MARKER_NAME).write_text(json.dumps({"database": str(db), "backup": str(backup_path),
                                                          "target": head}), encoding="utf-8")
    try:
        command.upgrade(config, "head")
        if _fail_after_upgrade:   # test hook: simulates a failure after the schema changed
            raise RuntimeError("simulated failure after upgrade")
        after = current_revision(engine)
        problems = [] if after == head else [f"revision is {after}, expected {head}"]
        if backup_path is not None:
            engine.dispose()
            integrity = _integrity(db)
            if integrity != "ok":
                problems.append(f"integrity check: {integrity}")
            after_counts = _table_counts(db)
            lost = sorted(t for t, n in before_counts.items() if after_counts.get(t, 0) < n)
            if lost:
                problems.append(f"rows lost in: {', '.join(lost)}")
            report["steps"].append({"step": "validate", "integrity": integrity, "tables": len(after_counts)})
        if problems:
            raise UpgradeError("; ".join(problems))
    except Exception as exc:
        if backup_path is not None:
            kept = _restore(backup_path, db, engine, "failed_upgrade")
            (target_dir / MARKER_NAME).unlink(missing_ok=True)
            report["steps"].append({"step": "restored", "from": str(backup_path), "failed_database_kept_as": str(kept)})
        report["outcome"] = f"failed: {type(exc).__name__}"
        _write_report(target_dir, report)
        raise UpgradeError(f"Database upgrade to {head} failed and the previous database was restored "
                           f"from {backup_path}: {exc}") from exc
    (target_dir / MARKER_NAME).unlink(missing_ok=True)
    report["outcome"] = "upgraded"
    report["revision_after"] = current_revision(engine)
    result.update(revision_after=report["revision_after"], backup=str(backup_path) if backup_path else None,
                  report=str(_write_report(target_dir, report)) if backup_path else None)
    return result
