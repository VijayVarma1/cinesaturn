from pathlib import Path

from app.api.incident_documents import UPLOAD_DIR
from tests.helpers import docx_bytes, upload_source_document


def test_upload_docx_extracts_and_stores(make_project, client):
    pid = make_project("Doc Upload", workflow_id="industrial_safety_lfi")["id"]
    doc = upload_source_document(client, pid)
    assert doc["status"] == "extracted"
    assert doc["format"] == "docx"
    assert doc["original_filename"] == "report.docx"
    assert (UPLOAD_DIR / f"{doc['document_id']}.docx").exists()
    assert str(UPLOAD_DIR).startswith(str(Path(__import__("os").environ["CINEFORGE_DATA_DIR"])))  # never the real data dir

    listed = client.get(f"/api/projects/{pid}/documents").json()
    assert [d["document_id"] for d in listed] == [doc["document_id"]]


def test_rejects_wrong_type_and_fake_files(make_project, client):
    pid = make_project("Bad Docs")["id"]
    bad_ext = client.post(f"/api/projects/{pid}/documents", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert bad_ext.status_code == 400

    before = set(UPLOAD_DIR.glob("*.pdf"))  # other tests may have stored valid PDFs in the shared test folder
    fake_pdf = client.post(f"/api/projects/{pid}/documents", files={"file": ("x.pdf", b"not a pdf", "application/pdf")})
    assert fake_pdf.status_code == 400
    assert client.get(f"/api/projects/{pid}/documents").json() == []
    assert set(UPLOAD_DIR.glob("*.pdf")) == before  # rejected file removed


def test_invalid_role_rejected(make_project, client):
    pid = make_project("Role")["id"]
    response = client.post(
        f"/api/projects/{pid}/documents",
        files={"file": ("r.docx", docx_bytes(), "application/octet-stream")},
        data={"role": "malware"},
    )
    assert response.status_code == 422


def test_report_ingestion_requires_document(make_project, client):
    pid = make_project("Ingestion Gate", workflow_id="industrial_safety_lfi")["id"]
    client.patch(f"/api/projects/{pid}/stages/report_ingestion", json={"status": "in_progress"})

    blocked = client.patch(f"/api/projects/{pid}/stages/report_ingestion", json={"status": "completed"})
    assert blocked.status_code == 409
    assert "no source document" in blocked.json()["detail"]

    upload_source_document(client, pid)
    done = client.patch(f"/api/projects/{pid}/stages/report_ingestion", json={"status": "completed"})
    assert done.status_code == 200


def test_legacy_incident_upload_endpoint_still_works(client):
    response = client.post(
        "/api/incidents/upload",
        files={"file": ("legacy.docx", docx_bytes(), "application/octet-stream")},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "extracted"


def test_documents_for_missing_project(client):
    assert client.get("/api/projects/999999/documents").status_code == 404
