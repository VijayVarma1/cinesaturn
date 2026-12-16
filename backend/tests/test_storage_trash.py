"""Delete, Trash and Storage Manager on isolated test data (temporary data folder; never real projects)."""
import os
import uuid
from pathlib import Path

import pytest

from app.core.config import DATA_DIR
from app.core.database import SessionLocal
from app.models import DesignDocument, DesignExport, ProjectDocument, RenderJob, Timeline
from app.models.gpu_asset import Asset
from app.models.trash import TrashItem
from app.storage import safety, trash
from app.storage.safety import trash_root

DATA = Path(DATA_DIR)


def _file(rel: str, size: int = 2048) -> Path:
    p = DATA / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(os.urandom(size))
    return p


def _asset(pid: int, name: str, status: str = "rejected", kind: str = "image", size: int = 2048, rel=None, **kw) -> int:
    rel = rel or f"assets/project_{pid}/storyboard_1/{name}"
    if not (DATA / rel).exists():
        _file(rel, size)
    with SessionLocal() as db:
        a = Asset(project_id=pid, kind=kind, relative_path=rel, sha256="0" * 64, status=status, **kw)
        db.add(a)
        db.commit()
        return a.id


def _delete(client, items, expect_ok=True):
    r = client.post("/api/storage/trash", json={"items": items, "confirm": True})
    assert r.status_code == 200, r.text
    return r.json()


def test_delete_restore_and_purge_one_image_frees_disk(client, make_project):
    pid = make_project(title="Trash test A")["id"]
    aid = _asset(pid, "a.png", size=50_000)
    path = DATA / f"assets/project_{pid}/storyboard_1/a.png"
    pre = client.post("/api/storage/preview", json={"items": [{"kind": "asset", "id": aid}]}).json()
    assert pre["count"] == 1 and pre["bytes"] == 50_000 and pre["items"][0]["type"] == "Image"
    assert client.post("/api/storage/trash", json={"items": [{"kind": "asset", "id": aid}]}).status_code == 422
    out = _delete(client, [{"kind": "asset", "id": aid}])
    assert out["bytes"] == 50_000 and not path.exists()
    with SessionLocal() as db:
        assert db.get(Asset, aid) is None
    t = next(i for i in client.get("/api/storage/trash").json()["items"] if i["ref_id"] == str(aid))
    assert t["label"] == "a.png" and t["project"] == "Trash test A" and t["location"] == "Image Studio"
    assert t["bytes"] == 50_000 and t["deleted_at"]
    # idempotent: deleting again does nothing
    again = _delete(client, [{"kind": "asset", "id": aid}])
    assert again["trashed"] == [] and again["refused"][0]["reason"] == "Already in Trash."
    # restore: same file, same id
    assert client.post("/api/storage/trash/restore", json={"ids": [t["id"]]}).json()["restored"] == 1
    assert path.exists()
    with SessionLocal() as db:
        assert db.get(Asset, aid).relative_path == f"assets/project_{pid}/storyboard_1/a.png"
    # delete again and purge: bytes really leave the disk
    t2 = _delete(client, [{"kind": "asset", "id": aid}])["trashed"][0]["trash_id"]
    before = safety.size_of(trash_root())
    assert client.post("/api/storage/trash/purge", json={"ids": [t2]}).status_code == 422      # needs confirmation
    res = client.post("/api/storage/trash/purge", json={"ids": [t2], "confirm": True}).json()
    assert res["purged"] == 1 and res["freed_bytes"] == 50_000
    assert safety.size_of(trash_root()) == before - 50_000
    with SessionLocal() as db:
        assert db.get(TrashItem, t2).status == "purged"          # audit record kept, files gone


def test_bulk_delete_and_refusals(client, make_project):
    pid = make_project(title="Trash test B")["id"]
    ids = [_asset(pid, f"b{i}.png") for i in range(3)]
    approved = _asset(pid, "ok.png", status="approved")
    used = _asset(pid, "used.png", status="candidate")
    with SessionLocal() as db:
        db.add(Timeline(project_id=pid, version=1, storyboard_id=1, content={"clips": [{"asset_id": used}]}))
        db.commit()
    out = _delete(client, [{"kind": "asset", "id": i} for i in ids + [approved, used]])
    assert len(out["trashed"]) == 3 and out["bytes"] == 3 * 2048
    reasons = {r["id"]: r["reason"] for r in out["refused"]}
    assert "Approved" in reasons[str(approved)] and "editing timeline v1" in reasons[str(used)]
    assert (DATA / f"assets/project_{pid}/storyboard_1/ok.png").exists()
    assert (DATA / f"assets/project_{pid}/storyboard_1/used.png").exists()


def test_shared_file_stays_when_one_row_is_deleted(client, make_project):
    pid = make_project(title="Trash test C")["id"]
    a1 = _asset(pid, "shared.png")
    a2 = _asset(pid, "x", rel=f"assets/project_{pid}/storyboard_1/shared.png")
    out = _delete(client, [{"kind": "asset", "id": a1}])
    assert out["trashed"][0]["bytes"] == 0 and "shared" in out["trashed"][0]["warnings"][0]
    assert (DATA / f"assets/project_{pid}/storyboard_1/shared.png").exists()
    with SessionLocal() as db:
        assert db.get(Asset, a2) is not None


def test_restore_avoids_overwriting_a_new_file_with_the_same_name(client, make_project):
    pid = make_project(title="Trash test D")["id"]
    aid = _asset(pid, "c.png")
    tid = _delete(client, [{"kind": "asset", "id": aid}])["trashed"][0]["trash_id"]
    newer = _file(f"assets/project_{pid}/storyboard_1/c.png", 99)                 # a new file took the name
    res = client.post("/api/storage/trash/restore", json={"ids": [tid]}).json()["results"][0]
    assert res["ok"] and res["renamed"]
    assert newer.stat().st_size == 99                                            # the newer file is untouched
    with SessionLocal() as db:
        rel = db.get(Asset, aid).relative_path
    assert rel.endswith("c (restored 2).png") and (DATA / rel).stat().st_size == 2048


def test_missing_file_and_move_failure_leave_a_consistent_state(client, make_project, monkeypatch):
    pid = make_project(title="Trash test E")["id"]
    gone = _asset(pid, "gone.png")
    (DATA / f"assets/project_{pid}/storyboard_1/gone.png").unlink()
    out = _delete(client, [{"kind": "asset", "id": gone}])
    assert out["trashed"][0]["bytes"] == 0 and "missing" in out["trashed"][0]["warnings"][0]

    ok = _asset(pid, "ok1.png")
    calls = {"n": 0}
    real = trash.move

    def failing(src, dst):
        calls["n"] += 1
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(trash, "move", failing)
    r = client.post("/api/storage/trash", json={"items": [{"kind": "asset", "id": ok}], "confirm": True})
    assert r.status_code == 409 and "Nothing was deleted" in r.json()["detail"]
    monkeypatch.setattr(trash, "move", real)
    with SessionLocal() as db:
        assert db.get(Asset, ok) is not None                                    # row kept
    assert (DATA / f"assets/project_{pid}/storyboard_1/ok1.png").exists()       # file kept

    def commit_fails(self):
        raise RuntimeError("disk full")
    a3 = _asset(pid, "ok2.png")
    monkeypatch.setattr("sqlalchemy.orm.Session.commit", commit_fails)
    with pytest.raises(RuntimeError):
        with SessionLocal() as db:
            trash.to_trash(db, [{"kind": "asset", "id": a3}])
    monkeypatch.undo()
    assert (DATA / f"assets/project_{pid}/storyboard_1/ok2.png").exists()       # moved back after the failed commit
    with SessionLocal() as db:
        assert db.get(Asset, a3) is not None


def test_paths_outside_the_data_folder_are_refused(client, make_project):
    pid = make_project(title="Trash test F")["id"]
    outside = DATA.parent / f"outside_{uuid.uuid4().hex}.png"
    outside.write_bytes(b"x")
    with SessionLocal() as db:
        a = Asset(project_id=pid, kind="image", relative_path=f"../{outside.name}", sha256="0" * 64, status="rejected")
        db.add(a)
        db.commit()
        aid = a.id
    r = client.post("/api/storage/trash", json={"items": [{"kind": "asset", "id": aid}], "confirm": True})
    assert r.status_code == 400 and outside.exists()
    with pytest.raises(safety.StorageError):
        safety.resolve_managed("../../etc/passwd")


def test_project_delete_and_restore_keeps_relationships(client, make_project):
    p = make_project(title="Trash test project")
    pid = p["id"]
    img = _asset(pid, "p.png", status="approved")
    aud = _asset(pid, "line.wav", kind="audio", rel=f"audio/project_{pid}/speech/line.wav")
    _file(f"renders/project_{pid}/film.mp4", 4096)
    doc_name = f"{uuid.uuid4()}.pdf"
    _file(f"incident_documents/{doc_name}", 1000)
    with SessionLocal() as db:
        db.add(ProjectDocument(project_id=pid, document_id=str(uuid.uuid4()), original_filename="brief.pdf",
                               stored_filename=doc_name, format="pdf", status="extracted", size_bytes=1000))
        db.add(RenderJob(id=str(uuid.uuid4()), project_id=pid, timeline_id=1, kind="final", status="succeeded",
                         relative_path=f"renders/project_{pid}/film.mp4"))
        db.commit()
    other = make_project(title="Neighbour")["id"]
    _asset(other, "n.png")
    pre = client.post("/api/storage/preview", json={"items": [{"kind": "project", "id": pid}]}).json()["items"][0]
    assert pre["ok"] and pre["details"]["images"] == 1 and pre["details"]["audio"] == 1
    assert pre["details"]["documents"] == 1 and pre["bytes"] == 2048 + 2048 + 4096 + 1000
    out = _delete(client, [{"kind": "project", "id": pid}])
    assert out["trashed"][0]["bytes"] == pre["bytes"]
    assert client.get(f"/api/projects/{pid}").status_code == 404
    assert pid not in [x["id"] for x in client.get("/api/projects", params={"include_archived": True}).json()]
    assert not (DATA / f"assets/project_{pid}").exists() and (DATA / f"assets/project_{other}/storyboard_1/n.png").exists()
    tid = out["trashed"][0]["trash_id"]
    assert client.post("/api/storage/trash/restore", json={"ids": [tid]}).json()["restored"] == 1
    assert client.get(f"/api/projects/{pid}").status_code == 200
    with SessionLocal() as db:
        assert db.get(Asset, img).status == "approved" and db.get(Asset, aud) is not None
    assert (DATA / f"renders/project_{pid}/film.mp4").exists() and (DATA / f"incident_documents/{doc_name}").exists()
    # purge: rows cascade away, files leave the disk, the neighbour is untouched
    tid = _delete(client, [{"kind": "project", "id": pid}])["trashed"][0]["trash_id"]
    res = client.post("/api/storage/trash/purge", json={"ids": [tid], "confirm": True}).json()
    assert res["purged"] == 1 and res["freed_bytes"] == pre["bytes"]
    with SessionLocal() as db:
        assert db.get(Asset, img) is None and db.get(Asset, aud) is None
    assert (DATA / f"assets/project_{other}/storyboard_1/n.png").exists()


def test_project_with_running_job_is_refused(client, make_project):
    from app.models import GenerationJob
    pid = make_project(title="Busy project")["id"]
    with SessionLocal() as db:
        db.add(GenerationJob(id=str(uuid.uuid4()), project_id=pid, task="storyboard", provider_id="x", model_id="m",
                             status="running"))
        db.commit()
    out = _delete(client, [{"kind": "project", "id": pid}])
    assert out["trashed"] == [] and "still running" in out["refused"][0]["reason"]


def test_timeline_and_render_rules(client, make_project):
    pid = make_project(title="Timeline rules")["id"]
    with SessionLocal() as db:
        t1 = Timeline(project_id=pid, version=1, storyboard_id=1, status="superseded", content={})
        t2 = Timeline(project_id=pid, version=2, storyboard_id=1, status="draft", content={})
        approved = RenderJob(id=str(uuid.uuid4()), project_id=pid, timeline_id=99, kind="final", status="succeeded",
                             output={"approved_at": "2026-12-01"})
        db.add_all([t1, t2, approved])
        db.commit()
        ids = (t1.id, t2.id, approved.id)
    out = _delete(client, [{"kind": "timeline", "id": ids[0]}, {"kind": "timeline", "id": ids[1]},
                           {"kind": "render", "id": ids[2]}])
    assert [t["id"] for t in out["trashed"]] == [str(ids[0])]
    reasons = " ".join(r["reason"] for r in out["refused"])
    assert "current timeline version" in reasons and "approved" in reasons


def test_design_trash_and_restore(client):
    with SessionLocal() as db:
        d = DesignDocument(title="Test poster", brief={}, document={})
        db.add(d)
        db.flush()
        db.add(DesignExport(design_id=d.id, format="png", width=10, height=10, relative_path="exports/x.png",
                            bytes=500, sha256="0" * 64))
        db.commit()
        did = d.id
    _file(f"design/design_{did}/exports/x.png", 500)
    tid = _delete(client, [{"kind": "design", "id": did}])["trashed"][0]["trash_id"]
    assert not (DATA / f"design/design_{did}").exists()
    assert client.post("/api/storage/trash/restore", json={"ids": [tid]}).json()["restored"] == 1
    assert (DATA / f"design/design_{did}/exports/x.png").exists()
    with SessionLocal() as db:
        assert db.get(DesignDocument, did).title == "Test poster"


def test_voice_data_is_never_sent_to_trash(client):
    r = client.post("/api/storage/preview", json={"items": [{"kind": "voice_profile", "id": 1}]})
    assert r.status_code == 422 and "Unknown item type" in r.json()["detail"]


def test_empty_trash_needs_typed_confirmation(client, make_project):
    pid = make_project(title="Empty test")["id"]
    _delete(client, [{"kind": "asset", "id": _asset(pid, "e.png")}])
    assert client.post("/api/storage/trash/empty", json={"confirm": "yes"}).status_code == 422
    res = client.post("/api/storage/trash/empty", json={"confirm": "EMPTY"}).json()
    assert res["purged"] >= 1
    body = client.get("/api/storage/trash").json()
    assert body["count"] == 0 and body["bytes"] == 0


def test_storage_report_measures_real_bytes(client, make_project):
    pid = make_project(title="Report test")["id"]
    before = {c["key"]: c for c in client.get("/api/storage/report", params={"models": False}).json()["categories"]}
    _asset(pid, "r.png", size=12_345, status="approved")
    after = client.get("/api/storage/report", params={"models": False}).json()
    cats = {c["key"]: c for c in after["categories"]}
    assert cats["image"]["bytes"] - before["image"]["bytes"] == 12_345
    assert cats["image"]["count"] - before["image"]["count"] == 1
    assert after["drive"]["total"] >= after["drive"]["free"] > 0
    assert {"projects", "image", "video", "audio", "designs", "voice", "documents", "backups", "trash", "temporary"} <= set(cats)
    assert after["models"] == []


def test_unused_detection_never_flags_referenced_or_approved(client, make_project):
    pid = make_project(title="Unused test")["id"]
    rej = _asset(pid, "rej.png", status="rejected")
    ref = _asset(pid, "ref.png", status="rejected")
    appr = _asset(pid, "appr.png", status="approved", shot_id="S1")
    alt = _asset(pid, "alt.png", status="candidate", shot_id="S1")
    new = _asset(pid, "new.png", status="candidate", shot_id="S2")
    with SessionLocal() as db:
        db.add(Timeline(project_id=pid, version=1, storyboard_id=1, content={"clips": [{"video_asset_id": ref}]}))
        db.commit()
    items = {i["id"]: i for i in client.get("/api/storage/unused").json()["items"] if i["kind"] == "asset"}
    assert items[rej]["safe"] and items[alt]["safe"]
    assert not items[new]["safe"] and "Not reviewed" in items[new]["reason"]
    assert ref not in items and appr not in items


def test_temporary_cleanup_protects_running_jobs(client, make_project):
    pid = make_project(title="Temp test")["id"]
    work = DATA / f"renders/project_{pid}/work_deadbeef"
    work.mkdir(parents=True, exist_ok=True)
    (work / "part.mp4").write_bytes(b"x" * 300)
    old = 1_000_000_000
    os.utime(work, (old, old))
    with SessionLocal() as db:
        job = RenderJob(id=str(uuid.uuid4()), project_id=pid, timeline_id=1, kind="preview", status="running")
        db.add(job)
        db.commit()
        jid = job.id
    busy = [i for i in client.get("/api/storage/temporary").json()["items"] if i["kind"] == "render_work"]
    assert busy and all(i["in_use"] for i in busy)         # listed, but locked while a render runs
    res = client.post("/api/storage/temporary/clean", json={"ids": [busy[0]["id"]], "confirm": True}).json()
    assert res["removed"] == 0 and res["skipped"] and work.exists()
    with SessionLocal() as db:
        db.get(RenderJob, jid).status = "failed"
        db.commit()
    temp = client.get("/api/storage/temporary").json()["items"]
    item = next(i for i in temp if i["kind"] == "render_work" and "work_deadbeef" in i["path"])
    assert item["bytes"] == 300
    res = client.post("/api/storage/temporary/clean", json={"ids": [item["id"]], "confirm": True}).json()
    assert res["removed"] == 1 and res["freed_bytes"] == 300 and not work.exists()


def test_app_temp_files_are_locked_while_comfyui_runs(client, monkeypatch):
    from app.ai import comfyui_runtime as rt
    temp_dir = DATA.parent / "temp"
    cache = temp_dir / "torchinductor_test"
    cache.mkdir(parents=True, exist_ok=True)
    (cache / "kernel.bin").write_bytes(b"x" * 64)
    old = 1_000_000_000
    os.utime(cache, (old, old))
    from app.storage import review
    monkeypatch.setattr(review, "_generation_busy", lambda db: "")   # jobs left by other tests are not this test's
    monkeypatch.setattr(rt, "_listening", lambda *a, **k: False)
    monkeypatch.setattr(rt, "status", lambda check=True: {"state": rt.ONLINE})
    item = next(i for i in client.get("/api/storage/temporary").json()["items"] if i["name"] == "torchinductor_test")
    assert item["in_use"] and "ComfyUI" in item["reason"]
    res = client.post("/api/storage/temporary/clean", json={"ids": [item["id"]], "confirm": True}).json()
    assert res["removed"] == 0 and cache.exists()
    monkeypatch.setattr(rt, "status", lambda check=True: {"state": rt.OFFLINE})
    item = next(i for i in client.get("/api/storage/temporary").json()["items"] if i["name"] == "torchinductor_test")
    assert not item["in_use"]
    res = client.post("/api/storage/temporary/clean", json={"ids": [item["id"]], "confirm": True}).json()
    assert res["removed"] == 1 and not cache.exists()


def test_temporary_list_never_offers_the_write_probe(client):
    from app.production.environment import PROBE_NAME
    temp_dir = DATA.parent / "temp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    probe = temp_dir / PROBE_NAME
    probe.write_bytes(b"ok")
    old = 1_000_000_000
    os.utime(probe, (old, old))
    names = [i["name"] for i in client.get("/api/storage/temporary").json()["items"]]
    assert PROBE_NAME not in names and probe.exists()
