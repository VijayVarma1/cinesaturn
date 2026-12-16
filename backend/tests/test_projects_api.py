V02_FIELDS = {"id", "title", "genre", "description", "status", "created_at"}


def test_root_and_health(client):
    assert client.get("/").json()["status"] == "online"
    health = client.get("/api/health").json()
    assert health["database"] == "connected"
    assert health["schema_revision"] == "0018_trash"
    assert health["workflows"] >= 3


def test_v02_create_payload_still_works(client):
    # Exactly what the v0.2 frontend sends
    response = client.post("/api/projects", json={
        "title": "  Legacy Client Film  ", "genre": "Short Film", "description": "d",
    })
    assert response.status_code == 201
    body = response.json()
    assert V02_FIELDS <= body.keys()
    assert body["title"] == "Legacy Client Film"
    assert body["status"] == "Draft"
    assert body["workflow_id"] == "ai_filmmaking"
    assert body["progress"] == 0
    assert body["current_stage"] == "creative_brief"


def test_create_with_workflow(make_project):
    project = make_project("Valve Failure LFI", workflow_id="industrial_safety_lfi")
    assert project["workflow_name"] == "Industrial Safety LFI"
    assert project["current_stage"] == "report_ingestion"


def test_unknown_or_planned_workflow_rejected(client, monkeypatch):
    import app.workflows.registry as registry

    real = registry._registry()
    planned = real["product_explainer"].model_copy(update={"id": "future_workflow", "status": "planned"})
    monkeypatch.setattr(registry, "_registry", lambda: {**real, "future_workflow": planned})
    assert client.post("/api/projects", json={"title": "x", "workflow_id": "nope"}).status_code == 422
    assert client.post("/api/projects", json={"title": "x", "workflow_id": "future_workflow"}).status_code == 422
    # Phase 7: Product Explainer is active
    assert client.post("/api/projects", json={"title": "x", "workflow_id": "product_explainer"}).status_code == 201


def test_blank_title_rejected(client):
    assert client.post("/api/projects", json={"title": "   "}).status_code == 422
    assert client.post("/api/projects", json={"title": ""}).status_code == 422


def test_list_get_delete(client, make_project):
    project = make_project("To Delete")
    ids = [p["id"] for p in client.get("/api/projects").json()]
    assert project["id"] in ids
    assert ids == sorted(ids, reverse=True)

    assert client.get(f"/api/projects/{project['id']}").json()["title"] == "To Delete"

    deleted = client.delete(f"/api/projects/{project['id']}")
    body = deleted.json()
    assert body["message"] == "Project moved to Trash" and body["project_id"] == project["id"] and body["trash_id"]
    assert client.get(f"/api/projects/{project['id']}").status_code == 404
    assert client.get(f"/api/projects/{project['id']}/stages").status_code == 404


def test_update_project(client, make_project):
    project = make_project("Old Title")
    response = client.patch(f"/api/projects/{project['id']}", json={"title": " New Title ", "status": "In Production"})
    assert response.status_code == 200
    assert response.json()["title"] == "New Title"
    assert response.json()["status"] == "In Production"
    assert response.json()["workflow_id"] == project["workflow_id"]

    assert client.patch(f"/api/projects/{project['id']}", json={}).status_code == 422
    assert client.patch(f"/api/projects/{project['id']}", json={"title": "  "}).status_code == 422
    assert client.patch("/api/projects/999999", json={"title": "x"}).status_code == 404


def test_archive_hides_from_default_list(client, make_project):
    project = make_project("Archive Me")
    archived = client.post(f"/api/projects/{project['id']}/archive").json()
    assert archived["archived_at"] is not None

    default_ids = [p["id"] for p in client.get("/api/projects").json()]
    all_ids = [p["id"] for p in client.get("/api/projects?include_archived=true").json()]
    assert project["id"] not in default_ids
    assert project["id"] in all_ids

    # archived projects are read-only for stage changes
    blocked = client.patch(f"/api/projects/{project['id']}/stages/creative_brief", json={"status": "in_progress"})
    assert blocked.status_code == 409

    restored = client.post(f"/api/projects/{project['id']}/unarchive").json()
    assert restored["archived_at"] is None


def test_filter_by_workflow(client, make_project):
    lfi = make_project("Filter LFI", workflow_id="industrial_safety_lfi")
    results = client.get("/api/projects?workflow_id=industrial_safety_lfi").json()
    assert lfi["id"] in [p["id"] for p in results]
    assert all(p["workflow_id"] == "industrial_safety_lfi" for p in results)


def test_workflow_endpoints(client):
    workflows = client.get("/api/workflows").json()
    assert workflows[0]["status"] == "active"
    assert {w["id"] for w in client.get("/api/workflows?include_planned=false").json()} >= {"ai_filmmaking", "industrial_safety_lfi"}

    detail = client.get("/api/workflows/industrial_safety_lfi").json()
    assert detail["stages"][0]["key"] == "report_ingestion"
    assert detail["stages"][0]["sequence"] == 1
    assert any(f["key"] == "learning_objective" for f in detail["brief_fields"])
    assert client.get("/api/workflows/missing").status_code == 404


def test_datetimes_are_explicit_utc(client, make_project):
    # Without an offset, browsers treat the value as local time (IST shows "5h ago").
    project = make_project("Timezone Check")
    for field in ("created_at", "updated_at"):
        value = project[field]
        assert value.endswith("Z") or value.endswith("+00:00"), (field, value)

    client.patch(f"/api/projects/{project['id']}/stages/creative_brief", json={"status": "in_progress"})
    stage = client.get(f"/api/projects/{project['id']}/stages").json()["stages"][0]
    assert stage["started_at"].endswith("Z") or stage["started_at"].endswith("+00:00")


def test_legacy_naive_rows_read_back_as_utc(client):
    # The two v0.2 rows were stored naive; they must come back with an offset too.
    for project in client.get("/api/projects?include_archived=true").json():
        assert project["created_at"].endswith("Z") or project["created_at"].endswith("+00:00")
