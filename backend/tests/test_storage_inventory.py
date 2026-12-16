"""File-level Storage Manager: inventories, previews and selective deletion on disposable test data only
(a temporary data folder created by conftest; never a real or production project)."""
import os
import time
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

import main
from app.core.config import BACKUP_DIR, DATA_DIR
from app.core.database import SessionLocal
from app.models import ProjectDocument, RenderJob
from app.models.document import DocumentChunk
from app.models.gpu_asset import Asset
from app.models.lfi import EvidenceItem
from app.storage.safety import backup_root

DATA = Path(DATA_DIR)
BACKUPS = Path(BACKUP_DIR)


def _file(path: Path, size: int = 1000) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(os.urandom(size))
    return path


def _asset(pid, rel, status="candidate", kind="image", size=1000, **kw) -> int:
    if not (DATA / rel).exists():
        _file(DATA / rel, size)
    with SessionLocal() as db:
        a = Asset(project_id=pid, kind=kind, relative_path=rel, sha256="0" * 64, status=status, **kw)
        db.add(a)
        db.commit()
        return a.id


def _inv(client, category):
    r = client.get(f"/api/storage/inventory/{category}")
    assert r.status_code == 200, r.text
    return r.json()


def _by_name(inv, pid=None):
    """Items by file name; with pid, only that project's (tests share one data folder)."""
    return {i["name"]: i for i in inv["items"] if pid is None or i["project_id"] == pid}


def _trash(client, items):
    r = client.post("/api/storage/trash", json={"items": items, "confirm": True})
    assert r.status_code == 200, r.text
    return r.json()


def test_every_category_opens_and_matches_the_overview(client, make_project):
    pid = make_project(title="Inventory totals")["id"]
    _asset(pid, f"assets/project_{pid}/storyboard_1/t_{uuid.uuid4().hex[:6]}.png", size=1234)
    report = {c["key"]: c for c in client.get("/api/storage/report", params={"models": False}).json()["categories"]}
    for key in ("projects", "image", "video", "audio", "renders", "designs", "voice", "documents", "backups"):
        inv = _inv(client, key)
        assert inv["totals"]["files"] == report[key]["count"], key
        assert inv["totals"]["bytes"] == report[key]["bytes"], key
        assert inv["totals"]["files"] == len(inv["items"])
        t = inv["totals"]
        assert t["eligible"] + t["protected"] + t["in_use"] == t["files"]
        for i in inv["items"]:                             # measured, not estimated
            if not i["missing"]:
                assert i["bytes"] == Path(i["path"]).stat().st_size
    assert client.get("/api/storage/inventory/models").status_code == 404


def test_image_statuses_and_eligibility(client, make_project):
    pid = make_project(title="Image statuses")["id"]
    base = f"assets/project_{pid}/storyboard_1"
    approved = _asset(pid, f"{base}/approved.png", status="approved")
    rejected = _asset(pid, f"{base}/rejected.png", status="rejected")
    used = _asset(pid, f"{base}/used.png", status="candidate")
    _asset(pid, f"{base}/user.png", status="candidate", spec={"source_asset_id": used})
    _asset(pid, f"{base}/shared.png", status="rejected")
    _asset(pid, f"{base}/shared.png", status="rejected")
    _asset(pid, f"{base}/gone.png", status="rejected")
    (DATA / f"{base}/gone.png").unlink()
    # a QA frame: no asset row, but its name is recorded in another asset's generation data
    _asset(pid, f"{base}/clip.mp4", kind="video", status="candidate", generation={"qa": {"frames": ["qa_frame_01.png"]}})
    _file(DATA / f"{base}/video/qa/qa_frame_01.png")
    _file(DATA / f"{base}/leftover_old.png", 777)          # nothing records it
    items = _by_name(_inv(client, "image"), pid)
    assert items["approved.png"]["status"] == "approved" and not items["approved.png"]["ok"]
    assert items["rejected.png"]["ok"] and items["rejected.png"]["ref"] == {"kind": "asset", "id": rejected}
    assert items["used.png"]["status"] == "referenced" and not items["used.png"]["ok"]
    assert items["shared.png"]["status"] == "shared" and not items["shared.png"]["ok"]
    assert items["gone.png"]["status"] == "missing" and items["gone.png"]["ok"] and items["gone.png"]["bytes"] == 0
    assert items["qa_frame_01.png"]["status"] == "referenced" and not items["qa_frame_01.png"]["ok"]
    left = items["leftover_old.png"]
    assert left["status"] == "unused" and left["ok"] and left["ref"]["kind"] == "file" and left["bytes"] == 777
    assert left["project"] == "Image statuses" and left["workflow"]
    assert items["approved.png"]["preview"] and items["approved.png"]["modified"]
    assert approved


def test_untracked_file_trash_restore_purge_and_recalculation(client, make_project):
    pid = make_project(title="Untracked file")["id"]
    rel = f"assets/project_{pid}/storyboard_1/orphan_{uuid.uuid4().hex[:6]}.png"
    _file(DATA / rel, 4321)
    before = _inv(client, "image")["totals"]
    out = _trash(client, [{"kind": "file", "id": f"data:{rel}"}])
    assert len(out["trashed"]) == 1 and not (DATA / rel).exists()
    after = _inv(client, "image")["totals"]
    assert before["bytes"] - after["bytes"] == 4321 and before["files"] - after["files"] == 1
    tid = out["trashed"][0]["trash_id"]
    # restoring never overwrites: a new file now has the same name
    _file(DATA / rel, 10)
    assert client.post("/api/storage/trash/restore", json={"ids": [tid]}).json()["restored"] == 1
    restored = DATA / rel.replace(".png", " (restored 2).png")
    assert restored.stat().st_size == 4321 and (DATA / rel).stat().st_size == 10
    rel2 = restored.relative_to(DATA).as_posix()
    tid = _trash(client, [{"kind": "file", "id": f"data:{rel2}"}])["trashed"][0]["trash_id"]
    res = client.post("/api/storage/trash/purge", json={"ids": [tid], "confirm": True}).json()
    assert res["purged"] == 1 and res["freed_bytes"] == 4321 and not restored.exists()


def test_file_deletion_safeguards(client, make_project):
    pid = make_project(title="File safeguards")["id"]
    base = f"assets/project_{pid}/storyboard_1"
    owned = f"{base}/owned.png"
    _asset(pid, owned)
    named = f"{base}/named.png"
    _asset(pid, f"{base}/c.mp4", kind="video", generation={"frames": ["named.png"]})
    _file(DATA / named)
    work = f"renders/project_{pid}/work_abc/part.mp4"
    _file(DATA / work)
    busy = f"{base}/busy.png"
    _file(DATA / busy)
    prev = client.post("/api/storage/preview", json={"items": [
        {"kind": "file", "id": f"data:{owned}"}, {"kind": "file", "id": f"data:{named}"},
        {"kind": "file", "id": f"data:{work}"}, {"kind": "file", "id": "data:../outside.txt"},
        {"kind": "file", "id": "data:piper/runtime/x.py"}]})
    assert prev.status_code == 400                         # the path outside the data folder stops the request
    prev = client.post("/api/storage/preview", json={"items": [
        {"kind": "file", "id": f"data:{owned}"}, {"kind": "file", "id": f"data:{named}"},
        {"kind": "file", "id": f"data:{work}"}, {"kind": "file", "id": "data:piper/runtime/x.py"}]}).json()
    reasons = [i["reason"] for i in prev["items"]]
    assert prev["count"] == 0
    assert "asset record owns" in reasons[0] and "named by" in reasons[1].lower()
    assert "not in a project folder" in reasons[2] and "not in a project folder" in reasons[3]
    with SessionLocal() as db:                             # a running job locks the project's loose files
        job = RenderJob(id=str(uuid.uuid4()), project_id=pid, timeline_id=1, kind="preview", status="running")
        db.add(job)
        db.commit()
        jid = job.id
    item = _by_name(_inv(client, "image"), pid)["busy.png"]
    assert item["in_use"] and not item["ok"] and item["status"] == "in_use"
    with SessionLocal() as db:
        db.get(RenderJob, jid).status = "failed"
        db.commit()
    assert _by_name(_inv(client, "image"), pid)["busy.png"]["ok"]


def test_projects_explorer_counts_each_file_once(client, make_project):
    p = make_project(title="Explorer project")
    pid = p["id"]
    base = f"assets/project_{pid}/storyboard_1"
    _asset(pid, f"{base}/a.png", status="approved", size=100)
    _asset(pid, f"{base}/a.png", status="approved", size=100)   # two records, one physical file
    _asset(pid, f"audio/project_{pid}/speech/line.wav", kind="audio", size=300)
    _file(DATA / f"renders/project_{pid}/final/film.mp4", 500)
    inv = _inv(client, "projects")
    proj = next(x for x in inv["projects"] if x["id"] == pid)
    mine = [i for i in inv["items"] if i["project_id"] == pid]
    assert proj["files"] == len(mine) == 3 and proj["bytes"] == 900
    assert len({i["id"] for i in mine}) == 3
    assert {s["key"] for s in proj["sections"]} == {"images", "audio", "final"}
    assert proj["workflow"] and proj["approved"] == 0      # the shared approved file shows as shared
    # project deletion warns about approved assets and lists the contents
    preview = client.post("/api/storage/preview", json={"items": [{"kind": "project", "id": pid}]}).json()["items"][0]
    assert preview["ok"] and preview["details"]["approved_assets"] == 2
    assert any("approved asset" in w for w in preview["warnings"])


def test_documents_delete_and_restore_with_search_passages(client, make_project):
    pid = make_project(title="Document project")["id"]
    did_free, did_cited = str(uuid.uuid4()), str(uuid.uuid4())
    for d in (did_free, did_cited):
        _file(DATA / "incident_documents" / f"{d}.pdf", 600)
    with SessionLocal() as db:
        free = ProjectDocument(project_id=pid, document_id=did_free, original_filename="free.pdf",
                               stored_filename=f"{did_free}.pdf", format="pdf", status="extracted", size_bytes=600)
        cited = ProjectDocument(project_id=pid, document_id=did_cited, original_filename="cited.pdf",
                                stored_filename=f"{did_cited}.pdf", format="pdf", status="extracted", size_bytes=600)
        db.add_all([free, cited])
        db.flush()
        db.add(DocumentChunk(project_id=pid, document_id=did_free, chunk=0, text="harbour crane inspection"))
        db.add(EvidenceItem(project_id=pid, evidence_id="E1", document_id=did_cited, statement="s",
                            evidence_type="FACT", category="chronology"))
        db.commit()
        ids = (free.id, cited.id)
    items = _by_name(_inv(client, "documents"), pid)
    assert items[f"{did_free}.pdf"]["ok"] and items[f"{did_free}.pdf"]["preview"]
    assert not items[f"{did_cited}.pdf"]["ok"] and "evidence" in items[f"{did_cited}.pdf"]["reason"]
    out = _trash(client, [{"kind": "document", "id": ids[0]}, {"kind": "document", "id": ids[1]}])
    assert len(out["trashed"]) == 1 and len(out["refused"]) == 1
    with SessionLocal() as db:
        assert db.get(ProjectDocument, ids[0]) is None
        assert not db.query(DocumentChunk).filter_by(document_id=did_free).count()
    assert client.post("/api/storage/trash/restore", json={"ids": [out["trashed"][0]["trash_id"]]}).json()["restored"]
    with SessionLocal() as db:
        assert db.get(ProjectDocument, ids[0]).original_filename == "free.pdf"
        assert db.query(DocumentChunk).filter_by(document_id=did_free).count() == 1
    assert (DATA / "incident_documents" / f"{did_free}.pdf").exists()


def test_backup_safeguards_and_second_confirmation(client):
    root = backup_root()
    old = _file(root / "exports" / "project_9991_20260101-000000.zip", 800)
    new = _file(root / "exports" / "project_9991_20260102-000000.zip", 900)
    os.utime(old, (time.time() - 100, time.time() - 100))
    only = _file(root / "exports" / "project_9992_20260101-000000.zip", 700)
    report = _file(root / "upgrade_reports" / "upgrade_test.json", 50)
    items = {i["name"]: i for i in _inv(client, "backups")["items"]}
    assert items[old.name]["ok"]
    assert "newest" in items[new.name]["reason"] and not items[new.name]["ok"]
    assert "only" in items[only.name]["reason"] and not items[only.name]["ok"]
    assert "audit" in items[report.name]["reason"] and not items[report.name]["ok"]
    tid = _trash(client, [{"kind": "backup", "id": items[old.name]["id"]}])["trashed"][0]["trash_id"]
    assert not old.exists() and (root / ".trash").exists()
    assert old.name not in {i["name"] for i in _inv(client, "backups")["items"]}
    r = client.post("/api/storage/trash/purge", json={"ids": [tid], "confirm": True})
    assert r.status_code == 409 and "backup" in r.json()["detail"]
    assert client.post("/api/storage/trash/empty", json={"confirm": "EMPTY"}).status_code == 409
    assert client.post("/api/storage/trash/restore", json={"ids": [tid]}).json()["restored"] == 1
    assert old.exists()
    tid = _trash(client, [{"kind": "backup", "id": f"backups:exports/{old.name}"}])["trashed"][0]["trash_id"]
    res = client.post("/api/storage/trash/purge", json={"ids": [tid], "confirm": True, "confirm_backups": True}).json()
    assert res["purged"] == 1 and res["freed_bytes"] == 800
    assert new.exists() and only.exists() and report.exists()
    for f in (new, only, report):                          # leave the shared test folder as it was
        f.unlink()


def test_voice_data_is_listed_but_deleted_only_in_voice_studio(client):
    from app.voice import storage as voice_storage
    f = _file(voice_storage.data_dir() / "GeneratedAudio" / "line_test.wav", 400)
    t = _file(voice_storage.data_dir() / "Temporary" / "scratch.wav", 10)
    items = _by_name(_inv(client, "voice"))
    assert items["line_test.wav"]["record"] == "Generated speech"
    assert not items["line_test.wav"]["ok"] and items["line_test.wav"]["ref"] is None
    assert "Voice Studio" in items["line_test.wav"]["reason"] and "scratch.wav" not in items
    f.unlink()
    t.unlink()


def test_renders_map_to_their_render_and_approved_films_are_kept(client, make_project):
    pid = make_project(title="Render files")["id"]
    film = f"renders/project_{pid}/final/film_a.mp4"
    _file(DATA / film, 300)
    _file(DATA / f"renders/project_{pid}/final/contact/film_a/frame_001.jpg", 20)
    with SessionLocal() as db:
        r = RenderJob(id=str(uuid.uuid4()), project_id=pid, timeline_id=1, kind="final", status="succeeded",
                      relative_path=film, output={"approved_at": "2026-12-01"})
        db.add(r)
        db.commit()
        rid = r.id
    items = _by_name(_inv(client, "renders"), pid)
    assert items["film_a.mp4"]["ref"] == {"kind": "render", "id": rid}
    assert items["frame_001.jpg"]["ref"] == {"kind": "render", "id": rid}
    assert items["film_a.mp4"]["status"] == "approved" and not items["frame_001.jpg"]["ok"]


def test_file_preview_and_download_are_limited_to_studio_data(client, make_project):
    pid = make_project(title="Preview files")["id"]
    rel = f"assets/project_{pid}/storyboard_1/p.png"
    _asset(pid, rel, size=64)
    r = client.get("/api/storage/file", params={"id": f"data:{rel}"})
    assert r.status_code == 200 and r.headers["content-type"] == "image/png" and len(r.content) == 64
    assert r.headers["content-disposition"].startswith("inline")
    d = client.get("/api/storage/file", params={"id": f"data:{rel}", "download": True})
    assert d.headers["content-disposition"].startswith("attachment")
    _file(DATA / "piper" / "runtime" / "lib.py", 10)
    assert client.get("/api/storage/file", params={"id": "data:piper/runtime/lib.py"}).status_code == 403
    assert client.get("/api/storage/file", params={"id": "data:../../etc/passwd"}).status_code == 400
    assert client.get("/api/storage/file", params={"id": "data:trash/x.png"}).status_code == 400
    assert client.get("/api/storage/file", params={"id": "nowhere:x"}).status_code == 400
    assert client.get("/api/storage/file", params={"id": f"data:{rel}.missing"}).status_code == 404


def test_trash_survives_a_restart_and_legacy_delete_uses_the_trash(client, make_project):
    pid = make_project(title="Legacy delete")["id"]
    _asset(pid, f"assets/project_{pid}/storyboard_1/keep.png", size=55)
    r = client.delete(f"/api/projects/{pid}")
    assert r.status_code == 200 and r.json()["trash_id"]
    assert not (DATA / f"assets/project_{pid}").exists()      # the files went to Trash with the project
    assert client.get(f"/api/projects/{pid}/stages").status_code == 404
    assert client.delete(f"/api/projects/{pid}").status_code == 404
    with TestClient(main.app) as restarted:                     # a second start-up sees the same Trash
        listed = restarted.get("/api/storage/trash").json()["items"]
        assert any(i["kind"] == "project" and i["ref_id"] == str(pid) for i in listed)
        tid = r.json()["trash_id"]
        assert restarted.post("/api/storage/trash/restore", json={"ids": [tid]}).json()["restored"] == 1
    assert (DATA / f"assets/project_{pid}/storyboard_1/keep.png").stat().st_size == 55
    assert client.get(f"/api/projects/{pid}/stages").status_code == 200
