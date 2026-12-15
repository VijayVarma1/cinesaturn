"""Storage recommendation and setup choice (Part 9.5). Uses only the test's temporary folders."""

import json
import sys
from pathlib import Path

import pytest

from app.core.config import CONFIG_DIR
from app.production import storage_setup


@pytest.fixture()
def fresh(monkeypatch, tmp_path):
    """A new installation: no projects, default root source, no decision recorded."""
    monkeypatch.setenv("CINEFORGE_HOME_SOURCE", "default")
    state = CONFIG_DIR / "storage_setup.json"
    if state.exists():
        state.unlink()
    root = tmp_path / "root"
    (root / "data" / "p").mkdir(parents=True)
    (root / "data" / "p" / "a.bin").write_bytes(b"x" * 2048)
    (root / "runtime").mkdir()
    (root / "runtime" / "backend.lock").write_bytes(b"lock")
    monkeypatch.setattr(storage_setup, "current_root", lambda: root)
    yield root
    if state.exists():
        state.unlink()


def test_new_installation_is_offered_recommendations(client, fresh, monkeypatch):
    monkeypatch.setattr(storage_setup, "detect_existing", lambda db: {"existing": False, "reasons": [], "projects": 0})
    body = client.get("/api/system/storage-setup").json()
    assert body["show_prompt"] is True
    assert body["decision"] is None
    rec = body["recommendation"]
    assert rec["reason"] and rec["root"] and rec["categories"]


def test_existing_installation_is_never_prompted(client, fresh):
    client.post("/api/projects", json={"title": "Existing work", "genre": "Drama", "description": "kept"})
    body = client.get("/api/system/storage-setup").json()
    assert body["existing"]["existing"] is True
    assert any("project" in r for r in body["existing"]["reasons"])
    assert body["show_prompt"] is False


def test_saved_location_counts_as_existing(client, fresh, monkeypatch):
    monkeypatch.setenv("CINEFORGE_HOME_SOURCE", "saved location")
    monkeypatch.setattr(storage_setup, "_read_decision", lambda: None)
    reasons = client.get("/api/system/storage-setup").json()["existing"]["reasons"]
    assert any("saved location" in r for r in reasons)


@pytest.mark.parametrize("choice", ["keep", "skip"])
def test_keep_and_skip_record_choice_and_move_nothing(client, fresh, choice):
    before = sorted(str(p) for p in fresh.rglob("*"))
    r = client.post("/api/system/storage-setup/decision", json={"decision": choice})
    assert r.status_code == 200
    assert r.json()["plan"] is None
    saved = json.loads((CONFIG_DIR / "storage_setup.json").read_text(encoding="utf-8"))
    assert saved["decision"] == choice and saved["moved"] is False and saved["target"] is None
    assert sorted(str(p) for p in fresh.rglob("*")) == before
    assert client.get("/api/system/storage-setup").json()["show_prompt"] is False


def test_custom_location_returns_plan_and_moves_nothing(client, fresh, tmp_path):
    dest = tmp_path / "elsewhere" / "CineForgeData"
    r = client.post("/api/system/storage-setup/decision", json={"decision": "custom", "target": str(dest)})
    assert r.status_code == 200
    plan = r.json()["plan"]
    assert plan["source"] == str(fresh) and plan["destination"] == str(dest)
    assert plan["files"] == 1 and plan["bytes"] == 2048          # runtime/ is excluded, as relocate excludes it
    assert "runtime" in plan["excluded"]
    for key in ("backup", "validation", "rollback", "command", "estimate_note"):
        assert plan[key]
    assert "relocate" in plan["command"] and "rollback-location" in plan["rollback"]
    assert not dest.exists()                                     # nothing was created or copied
    assert (fresh / "data" / "p" / "a.bin").exists()


def test_custom_requires_folder(client, fresh):
    r = client.post("/api/system/storage-setup/decision", json={"decision": "custom", "target": " "})
    assert r.status_code == 422


def test_plan_refuses_unsafe_destinations(client, fresh, tmp_path):
    inside = client.post("/api/system/storage-setup/plan", json={"target": str(fresh / "data" / "new")}).json()
    assert inside["ready"] is False
    full = tmp_path / "full"
    full.mkdir()
    (full / "x.txt").write_text("already here")
    not_empty = client.post("/api/system/storage-setup/plan", json={"target": str(full)}).json()
    assert not_empty["ready"] is False
    ok = client.post("/api/system/storage-setup/plan", json={"target": str(tmp_path / "new_root")}).json()
    assert ok["ready"] is True


def test_plan_reports_insufficient_space(client, fresh, tmp_path, monkeypatch):
    class Usage:
        free = 10
    monkeypatch.setattr(storage_setup.shutil, "disk_usage", lambda p: Usage())
    plan = client.post("/api/system/storage-setup/plan", json={"target": str(tmp_path / "new_root")}).json()
    assert plan["ready"] is False
    assert any(not c["ok"] and "needed" in c["text"] for c in plan["checks"])


def test_plan_reports_unavailable_drive(fresh, monkeypatch):
    monkeypatch.setattr(storage_setup.Path, "exists", lambda self: False)
    plan = storage_setup.migration_plan(str(Path("/no_such_drive/CineForgeData").resolve()))
    assert plan["ready"] is False
    assert any("not available" in c["text"] for c in plan["checks"])


def test_relative_path_refused(client, fresh):
    r = client.post("/api/system/storage-setup/plan", json={"target": "relative/folder"})
    assert r.status_code == 422


def test_rollback_location_restores_previous_root(tmp_path, monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import cineforge_desktop as desk

    old, new = tmp_path / "old", tmp_path / "new"
    (old / "database").mkdir(parents=True)
    (new / "database").mkdir(parents=True)
    pointer = tmp_path / "pointer" / "location.json"
    pointer.parent.mkdir()
    pointer.write_text(json.dumps({"root": str(new), "previous_root": str(old)}), encoding="utf-8")
    monkeypatch.setattr(desk, "pointer_file", lambda: pointer)
    monkeypatch.delenv("CINEFORGE_HOME", raising=False)
    monkeypatch.setattr(desk, "held_by_another", lambda root: False)
    assert desk.main(["rollback-location"]) == 0
    assert json.loads(pointer.read_text(encoding="utf-8"))["root"] == str(old)
    assert (new / "database").exists()                           # nothing deleted


def test_rollback_without_saved_location_refuses(tmp_path, monkeypatch):
    import cineforge_desktop as desk

    monkeypatch.setattr(desk, "pointer_file", lambda: tmp_path / "missing.json")
    monkeypatch.delenv("CINEFORGE_HOME", raising=False)
    assert desk.main(["rollback-location"]) == desk.EXIT_FAILED
