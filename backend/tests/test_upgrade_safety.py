"""Phase 9: the upgrade procedure never leaves a half-upgraded database and never deletes one."""

import json
import sqlite3
from collections import namedtuple

import pytest

from app.core import migrations
from app.core.database import build_engine
from app.core.migrations import MARKER_NAME, UpgradeError, head_revision, run_migrations
from tests.conftest import LEGACY_ROWS


def _engine(path):
    return build_engine(f"sqlite:///{path.as_posix()}")


def _titles(path):
    return [r[0] for r in sqlite3.connect(path).execute("SELECT title FROM projects ORDER BY id")]


def _revision(path):
    con = sqlite3.connect(path)
    try:
        return con.execute("SELECT version_num FROM alembic_version").fetchone()[0]
    finally:
        con.close()


def test_upgrade_writes_a_verified_backup_and_a_report(legacy_db, tmp_path):
    backups = tmp_path / "backups"
    result = run_migrations(_engine(legacy_db), backup_dir=backups)
    assert result["revision_after"] == head_revision(_engine(legacy_db))
    report = json.loads(open(result["report"], encoding="utf-8").read())
    assert report["outcome"] == "upgraded"
    steps = {s["step"]: s for s in report["steps"]}
    assert steps["backup"]["ok"] and steps["backup"]["integrity"] == "ok"
    assert steps["validate"]["integrity"] == "ok"
    assert not (backups / MARKER_NAME).exists()
    assert _titles(legacy_db) == [r[1] for r in LEGACY_ROWS]


def test_failed_upgrade_restores_the_previous_database_and_keeps_the_failed_one(legacy_db, tmp_path):
    backups = tmp_path / "backups"
    with pytest.raises(UpgradeError, match="previous database was restored"):
        run_migrations(_engine(legacy_db), backup_dir=backups, _fail_after_upgrade=True)
    assert _revision(legacy_db) == migrations.BASELINE_REVISION            # back to the pre-upgrade state
    assert _titles(legacy_db) == [r[1] for r in LEGACY_ROWS]
    kept = list(legacy_db.parent.glob("legacy.failed_upgrade_*.db"))
    assert len(kept) == 1 and _revision(kept[0]) == head_revision(_engine(legacy_db))   # failed copy kept, not deleted
    assert not (backups / MARKER_NAME).exists()
    report = json.loads(next((backups / "upgrade_reports").glob("*.json")).read_text(encoding="utf-8"))
    assert report["outcome"].startswith("failed") and report["steps"][-1]["step"] == "restored"
    # the next normal start upgrades cleanly
    assert run_migrations(_engine(legacy_db), backup_dir=backups)["revision_after"] == head_revision(_engine(legacy_db))


def test_interrupted_upgrade_is_recovered_on_the_next_start(legacy_db, tmp_path):
    backups = tmp_path / "backups"
    engine = _engine(legacy_db)
    run_migrations(engine, backup_dir=backups)                               # stamp + upgrade to head
    # simulate: a later upgrade wrote its backup and marker, then the process was killed mid-way
    backup = migrations.backup_sqlite_database(engine, "pre_next", backups)
    engine.dispose()   # a killed process holds no connection; Windows will not rename an open file (0.19.0 validation)
    con = sqlite3.connect(legacy_db)
    con.execute("UPDATE projects SET title = 'half-written' WHERE id = 1")
    con.commit()
    con.close()
    (backups / MARKER_NAME).write_text(json.dumps({"database": str(legacy_db), "backup": str(backup)}), encoding="utf-8")
    result = run_migrations(_engine(legacy_db), backup_dir=backups)
    assert result["recovered_interrupted_upgrade"]["recovered"] is True
    assert _titles(legacy_db) == [r[1] for r in LEGACY_ROWS]                 # pre-upgrade content back
    assert list(legacy_db.parent.glob("legacy.interrupted_upgrade_*.db"))    # interrupted database kept
    assert not (backups / MARKER_NAME).exists()


def test_marker_for_another_database_is_set_aside_not_acted_on(legacy_db, tmp_path):
    backups = tmp_path / "backups"
    backups.mkdir()
    (backups / MARKER_NAME).write_text(json.dumps({"database": str(tmp_path / "other.db"), "backup": "x"}), encoding="utf-8")
    result = run_migrations(_engine(legacy_db), backup_dir=backups)
    assert result["recovered_interrupted_upgrade"]["recovered"] is False
    assert (backups / "upgrade_unresolved.json").exists()


def test_upgrade_is_refused_when_disk_space_is_short(legacy_db, tmp_path, monkeypatch):
    backups = tmp_path / "backups"
    run_migrations(_engine(legacy_db), backup_dir=backups)
    con = sqlite3.connect(legacy_db)     # pretend the database is one revision behind
    con.execute("UPDATE alembic_version SET version_num = '0010_lfi'")
    con.commit()
    con.close()
    Usage = namedtuple("Usage", "total used free")
    monkeypatch.setattr(migrations.shutil, "disk_usage", lambda _p: Usage(10, 10, 1024))
    with pytest.raises(UpgradeError, match="Not enough free disk space"):
        run_migrations(_engine(legacy_db), backup_dir=backups)
    assert _revision(legacy_db) == "0010_lfi"                                # untouched
