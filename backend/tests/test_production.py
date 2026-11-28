"""Production management: overview, activity, stage sync, duplication, export, storage, studio backups."""

import io
import json
import zipfile

from tests.test_audio import speech  # noqa: F401  (fixture)
from tests.test_editing import project_with_images
from tests.test_images_gpu import engines  # noqa: F401  (fixture)


def test_overview_counts_pending_and_activity(client, make_project, engines):  # noqa: F811
    pid, shots = project_with_images(client, make_project, "Overview", approve=False)
    client.post(f"/api/assets/{shots[0]['assets'][0]['id']}/approve")
    client.post(f"/api/assets/{shots[1]['assets'][0]['id']}/reject", json={"note": "Too dark"})
    ov = client.get(f"/api/projects/{pid}/overview").json()
    assert ov["asset_counts"]["image"] == {"approved": 1, "rejected": 1, "candidate": len(shots) - 2}
    assert any("image candidate" in p["item"] for p in ov["pending_approvals"])
    assert ov["storage"]["images"] > 0 and ov["storage"]["total"] >= ov["storage"]["images"]
    events = [e["event"] for e in ov["activity"]]
    assert "image rejected" in events and "storyboard approved" in events
    assert ov["activity"] == sorted(ov["activity"], key=lambda e: e["at"], reverse=True)
    assert any(s["key"] == "storyboard" and s["ready"] for s in ov["stages"])


def test_stage_sync_follows_order_and_stops_when_not_ready(client, make_project, engines):  # noqa: F811
    pid, _ = project_with_images(client, make_project, "Sync")
    r = client.post(f"/api/projects/{pid}/stages/sync").json()
    done = [c["stage"] for c in r["changes"]]
    assert done[:4] == ["story_development", "screenplay", "characters_locations", "storyboard"]
    assert "image_generation" in done          # every shot approved
    results = {c["stage"]: c["result"] for c in r["changes"]}
    assert results["video_generation"] == "skipped"   # optional: no approved animated clips
    assert "audio_production" not in done      # not ready: sync stops there
    status = {s["key"]: s["status"] for s in r["stages"]}
    assert status["storyboard"] == "approved" and status["video_generation"] == "skipped"
    assert client.post(f"/api/projects/{pid}/stages/sync").json()["changes"] == []   # idempotent


def test_duplicate_copies_setup_not_creative_work(client, make_project, engines):  # noqa: F811
    pid, _ = project_with_images(client, make_project, "Original")
    copy = client.post(f"/api/projects/{pid}/duplicate", json={"title": "Second cut"}).json()
    assert copy["title"] == "Second cut" and copy["id"] != pid
    ov = client.get(f"/api/projects/{copy['id']}/overview").json()
    assert ov["asset_counts"] == {} and ov["project"]["workflow_id"] == client.get(f"/api/projects/{pid}/overview").json()["project"]["workflow_id"]
    versions = client.get(f"/api/projects/{copy['id']}/brief/versions").json()
    assert len(versions) == 1 and versions[0]["version"] == 1 and "Copied from project" in versions[0]["notes"]
    assert not versions[0].get("approved_at")   # approval stays a decision for the new project


def test_export_package_has_manifest_and_approved_media(client, make_project, engines):  # noqa: F811
    pid, shots = project_with_images(client, make_project, "Export")
    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/projects/{pid}/export").content))
    manifest = json.loads(z.read("manifest.json"))
    assert manifest["format"] == "cineforge.project_export"
    assert len([a for a in manifest["assets"] if a["kind"] == "image"]) == len(shots)
    assert any(a["kind"] == "reference" for a in manifest["assets"])      # Phase 11: the approved portrait
    media = [n for n in z.namelist() if n.startswith("media/")]
    assert len(media) == len(shots) + 1 and all(a["sha256"] for a in manifest["assets"])   # + the portrait
    slim = zipfile.ZipFile(io.BytesIO(client.get(f"/api/projects/{pid}/export", params={"media": False}).content))
    assert slim.namelist() == ["manifest.json"]


def test_asset_search_matches_prompt_and_spoken_text(client, make_project, engines, speech):  # noqa: F811
    pid, shots = project_with_images(client, make_project, "Search")
    client.post(f"/api/projects/{pid}/timeline/generate", json={})
    client.post(f"/api/projects/{pid}/audio/speech", json={})
    word = client.get(f"/api/projects/{pid}/audio").json()["lines"][0]["text"].split()[0]
    hits = client.get("/api/assets", params={"project_id": pid, "search": word}).json()
    assert hits["total"] >= 1


def test_storage_and_studio_backup_roundtrip(client, make_project, engines):  # noqa: F811
    project_with_images(client, make_project, "Backup")
    s = client.get("/api/system/storage").json()
    assert s["drive_free"] > 0 and s["data_bytes"] > 0 and s["projects"]
    assert client.post("/api/system/backups", json={"note": "test"}).status_code == 202
    backups = client.get("/api/system/backups").json()
    assert backups and backups[0]["note"] == "test" and backups[0]["schema_revision"]
    v = client.post(f"/api/system/backups/{backups[0]['name']}/verify").json()
    assert v["ok"] and v["database_integrity"] == "ok" and v["projects"] >= 1
    assert client.post("/api/system/backups/../../etc/verify").status_code in (404, 405)


def test_a_backup_being_written_is_not_listed(client, make_project, engines):  # noqa: F811
    """Phase 10 finding: a backup still being written was listed and its verification answered 'not found'."""
    import zipfile as zf

    from app.production import service

    seen = {}
    real_zipfile = zf.ZipFile

    class Watching(real_zipfile):
        def writestr(self, name, data, *a, **k):
            if name == "manifest.json":    # the last entry: the backup is still being written now
                seen["listed"] = [b["name"] for b in service.list_backups()]
                seen["files"] = sorted(p.name for p in service.STUDIO_BACKUPS.iterdir())
            return super().writestr(name, data, *a, **k)

    project_with_images(client, make_project, "Partial")
    before = {b["name"] for b in service.list_backups()}
    service.zipfile.ZipFile = Watching
    try:
        out = service.create_backup("partial check")
    finally:
        service.zipfile.ZipFile = real_zipfile
    assert out.name not in seen["listed"] and set(seen["listed"]) == before
    assert any(n.startswith(".writing_") for n in seen["files"])
    assert out.name in {b["name"] for b in service.list_backups()}
    assert not any(p.name.startswith(".writing_") for p in service.STUDIO_BACKUPS.iterdir())


def test_restore_tool_verifies_and_refuses_tampering(client, make_project, engines, tmp_path):  # noqa: F811
    from app.production.service import STUDIO_BACKUPS
    from app.tools.restore_backup import main

    project_with_images(client, make_project, "Restore")
    client.post("/api/system/backups", json={})
    name = client.get("/api/system/backups").json()[0]["name"]
    assert main([str(STUDIO_BACKUPS / name)]) == 0      # dry run: verify + stage only
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(STUDIO_BACKUPS / name) as src, zipfile.ZipFile(bad, "w") as dst:
        for item in src.infolist():
            data = src.read(item)
            dst.writestr(item, b"tampered" if item.filename.endswith(".png") else data)
    assert main([str(bad)]) == 2
