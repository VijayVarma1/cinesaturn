"""Global search and the notification centre (top bar)."""
import uuid
from datetime import timedelta

import pytest

from app.core.database import SessionLocal
from app.models import GenerationJob, ProjectDocument
from app.models.design import DesignDocument
from app.models.document import DocumentChunk
from app.models.editing import RenderJob
from app.models.gpu_asset import Asset
from app.models.project import utc_now
from app.models.screenplay import Screenplay, ScreenplayScene
from app.models.storyboard import VisualIdentity
from app.workspace import notifications

TAG = "Zq" + uuid.uuid4().hex[:6]          # unique word per run: tests share one database


def _add(*rows):
    with SessionLocal() as db:
        for r in rows:
            db.add(r)
        db.commit()


def _groups(client, q):
    body = client.get("/api/search", params={"q": q}).json()
    return {g["key"]: g["results"] for g in body["groups"]}, body


# ------------------------------------------------------------------ search

def test_search_needs_two_characters_and_escapes_wildcards(client):
    assert client.get("/api/search", params={"q": "a"}).json() == {"query": "a", "groups": [], "total": 0}
    groups, body = _groups(client, "%_")
    assert body["total"] == 0                                    # LIKE wildcards are literal text


def test_search_finds_real_records_in_every_category(client, make_project):
    p = make_project(title=f"{TAG} Harbour Film", description="a film about tides", workflow_id="creative_storytelling")
    pid = p["id"]
    with SessionLocal() as db:
        sp = Screenplay(project_id=pid, version=1, brief_version=1, plan_output_id=1, title=f"{TAG} screenplay")
        db.add(sp)
        db.flush()
        db.add(ScreenplayScene(screenplay_id=sp.id, number=2, plan_scene={"title": "x"},
                               content={"heading": f"EXT. {TAG} PIER - NIGHT", "elements": []}))
        db.add(VisualIdentity(project_id=pid, kind="character", name=f"{TAG} Keeper", prompt_fragment="old keeper"))
        db.add(Asset(project_id=pid, kind="image", relative_path=f"images/project_{pid}/{TAG}_shot.png", sha256="0" * 64))
        db.add(ProjectDocument(project_id=pid, document_id=f"doc-{TAG}", original_filename="notes.pdf",
                               stored_filename="x.pdf", format="pdf", status="extracted", size_bytes=10, page_count=3))
        db.add(DocumentChunk(project_id=pid, document_id=f"doc-{TAG}", page=2, chunk=0,
                             text=f"The tide table lists {TAG} at the harbour mouth."))
        db.add(DesignDocument(title=f"{TAG} festival poster", project_id=pid))
        db.commit()
    groups, body = _groups(client, TAG.lower())                  # case-insensitive
    assert groups["projects"][0]["target"] == {"page": "project", "project_id": pid}
    assert {r["title"] for r in groups["scenes"]} >= {f"{TAG} screenplay", f"Scene 2: EXT. {TAG} PIER - NIGHT"}
    assert all(r["target"] == {"page": "screenplay", "project_id": pid} for r in groups["scenes"])
    assert groups["identities"][0]["description"].startswith("Character")
    assert groups["identities"][0]["target"]["page"] == "storyboard"
    assert groups["assets"][0]["title"] == f"{TAG}_shot.png" and groups["assets"][0]["target"]["page"] == "images"
    doc = groups["documents"][0]
    assert doc["title"] == "notes.pdf" and doc["description"].startswith("p. 2") and TAG in doc["description"]
    assert doc["target"] == {"page": "project-documents", "project_id": pid}
    assert groups["designs"][0]["target"]["page"] == "posters"
    assert body["total"] == sum(len(v) for v in groups.values())


def test_search_workflows_and_archived_projects(client, make_project):
    groups, _ = _groups(client, "documentar")
    assert any(r["title"] == "Documentaries" and r["target"]["page"] == "workflows" for r in groups["workflows"])
    p = make_project(title=f"{TAG} Old Reel")
    _add(VisualIdentity(project_id=p["id"], kind="location", name=f"{TAG} Mill", prompt_fragment="mill"))
    assert client.post(f"/api/projects/{p['id']}/archive").status_code == 200
    groups, _ = _groups(client, f"{TAG} Mill")
    hit = groups["identities"][0]
    assert "(archived)" in hit["description"]
    assert hit["target"] == {"page": "project", "project_id": p["id"]}   # studios list active projects only


# ------------------------------------------------------------------ notifications

def _mine(client, pid):
    body = client.get("/api/notifications").json()
    return [n for n in body["items"] if n["target"].get("project_id") == pid], body


def test_notifications_from_real_events_grouped_and_without_routine_work(client, make_project):
    p = make_project(title=f"{TAG} Notify")
    pid, now = p["id"], utc_now()
    jobs = [GenerationJob(id=str(uuid.uuid4()), project_id=pid, task="storyboard_image", provider_id="comfyui",
                          model_id="m", status="succeeded", finished_at=now - timedelta(minutes=i)) for i in range(3)]
    jobs.append(GenerationJob(id=str(uuid.uuid4()), project_id=pid, task="shot_video", provider_id="comfyui",
                              model_id="m", status="failed", error_message="out of memory", finished_at=now))
    jobs.append(GenerationJob(id=str(uuid.uuid4()), project_id=pid, task="image_understanding", provider_id="ollama",
                              model_id="m", status="succeeded", finished_at=now))          # routine: no notice
    jobs.append(GenerationJob(id=str(uuid.uuid4()), project_id=pid, task="screenplay", provider_id="ollama",
                              model_id="m", status="succeeded", finished_at=now - timedelta(days=30)))  # too old
    _add(*jobs,
         RenderJob(id=str(uuid.uuid4()), project_id=pid, timeline_id=1, kind="final", status="succeeded", finished_at=now),
         RenderJob(id=str(uuid.uuid4()), project_id=pid, timeline_id=1, kind="preview", status="failed", error="ffmpeg"),
         Asset(project_id=pid, kind="image", relative_path=f"images/{TAG}.png", sha256="1" * 64))
    mine, body = _mine(client, pid)
    titles = {n["title"] for n in mine}
    assert "Storyboard images: 3 jobs completed" in titles                 # grouped: one per project, task and day
    assert "Shot videos: 1 job failed" in titles
    assert not any("Automatic image checks" in t or "Screenplay" in t for t in titles)
    assert "Final film rendered" in titles and "Preview render failed" in titles
    appr = [n for n in mine if n["category"] == "approval"]
    assert {n["target"]["page"] for n in appr} >= {"images", "editing"}   # image candidate + unapproved final film
    failed = next(n for n in mine if n["title"] == "Shot videos: 1 job failed")
    assert "out of memory" in failed["detail"] and failed["target"] == {"page": "video", "project_id": pid}
    assert all(n["at"] for n in mine) and len({n["id"] for n in body["items"]}) == len(body["items"])
    assert body["unread"] == sum(1 for n in body["items"] if not n["read"])


def test_read_state_persists_and_mark_all(client, make_project):
    p = make_project(title=f"{TAG} Read")
    _add(GenerationJob(id=str(uuid.uuid4()), project_id=p["id"], task="storyboard", provider_id="ollama", model_id="m",
                       status="succeeded", finished_at=utc_now()))
    mine, _ = _mine(client, p["id"])
    nid = mine[0]["id"]
    assert client.post("/api/notifications/read", json={"ids": [nid]}).json() == {"marked": 1}
    assert notifications.load_state()["read"][nid]                       # written to the settings file
    again, _ = _mine(client, p["id"])                                    # a fresh request reads the file again
    assert next(n for n in again if n["id"] == nid)["read"] is True
    client.post("/api/notifications/read-all")
    body = client.get("/api/notifications").json()
    assert body["unread"] == 0 and all(n["read"] for n in body["items"])


def test_archived_projects_produce_no_notifications(client, make_project):
    p = make_project(title=f"{TAG} Archived")
    _add(GenerationJob(id=str(uuid.uuid4()), project_id=p["id"], task="storyboard", provider_id="ollama", model_id="m",
                       status="failed", finished_at=utc_now()))
    assert _mine(client, p["id"])[0]
    client.post(f"/api/projects/{p['id']}/archive")
    assert _mine(client, p["id"])[0] == []


@pytest.mark.parametrize("free,expect", [(5 * 1024**3, True), (500 * 1024**3, False)])
def test_low_space_notice_uses_the_storage_threshold(client, monkeypatch, free, expect):
    import shutil
    monkeypatch.setattr(notifications.shutil, "disk_usage", lambda p: shutil._ntuple_diskusage(10**13, 0, free))
    ids = {n["id"] for n in client.get("/api/notifications").json()["items"]}
    assert ("system:low-space" in ids) is expect
