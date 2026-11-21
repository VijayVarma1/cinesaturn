"""Shared helpers for building real inputs (complete briefs, real DOCX files)."""

import io

from docx import Document

COMPLETE_BRIEFS = {
    "ai_filmmaking": {
        "concept": "A lighthouse keeper discovers the light is signalling to something beneath the sea.",
        "genre": "Mystery",
        "duration": "10 minutes",
    },
    "industrial_safety_lfi": {
        "incident_title": "Synthetic test incident",
        "organisation_site": "Test site",
        "incident_date": "14/03/2025",
        "incident_category": "Process safety",
        "actual_consequences": "No injury; minor equipment damage.",
        "anonymisation": "Role titles only - no names",
        "audience": "Front-line operators",
        "learning_objective": "Recognise and stop work when isolation cannot be verified.",
        "duration": "5 minutes",
        "language": "English",
        "confidentiality": "Internal",
    },
}


def docx_bytes(text: str = "Incident Investigation Report\nSequence of Events\n08:00 Work started.") -> bytes:
    document = Document()
    for line in text.splitlines():
        document.add_paragraph(line)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def save_complete_brief(client, project_id: int, workflow_id: str) -> dict:
    response = client.put(f"/api/projects/{project_id}/brief", json={"data": COMPLETE_BRIEFS[workflow_id]})
    assert response.status_code == 200, response.text
    return response.json()


def upload_source_document(client, project_id: int, role: str = "incident_investigation_report") -> dict:
    response = client.post(
        f"/api/projects/{project_id}/documents",
        files={"file": ("report.docx", docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        data={"role": role},
    )
    assert response.status_code == 201, response.text
    return response.json()
