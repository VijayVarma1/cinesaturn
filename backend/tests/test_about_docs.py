"""About menu: the real README / ARCHITECTURE served to the in-app viewer, path safety, the credits inventory and its
generated Markdown, and the Dashboard's real-data summary."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_viewer_gets_the_actual_documents(client):
    idx = client.get("/api/docs").json()
    assert {d["name"] for d in idx["documents"] if d["available"]} >= {"readme", "architecture", "notices"}
    readme = client.get("/api/docs/named/readme").json()
    assert readme["markdown"] == (ROOT / "README.md").read_text(encoding="utf-8")
    arch = client.get("/api/docs/named/architecture").json()
    assert arch["markdown"].startswith("#") and "```mermaid" in arch["markdown"]
    other = client.get("/api/docs/file", params={"path": "docs/technical/POSTER_STUDIO.md"})
    assert other.status_code == 200


def test_viewer_refuses_anything_outside_the_documentation(client):
    for bad in ("../backend/cineforge.db", "docs/../backend/main.py", "backend/main.py", "C:/Windows/win.ini",
                "docs/credits/../../backend/requirements.txt", ""):
        assert client.get("/api/docs/file", params={"path": bad}).status_code == 404, bad
    assert client.get("/api/docs/named/secrets").status_code == 404


def test_credits_inventory_is_valid_and_the_markdown_is_generated_from_it(client):
    data = client.get("/api/docs/credits").json()
    assert data["appreciation"] and len(data["categories"]) == 12
    statuses = {c["verification"]["status"] for c in data["components"]}
    assert statuses <= {"verified", "recorded", "unverified"}
    names = {c["name"] for c in data["components"]}
    for needed in ("ComfyUI", "Ollama", "FFmpeg", "Juggernaut XL (Ragnarok)", "Qwen3 14B", "Maya 2 Native",
                   "Piper (piper-tts)", "Mermaid", "React", "Real-ESRGAN x4plus", "Tauri"):
        assert needed in names
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "release" / "make_credits.py"), "--check"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_dashboard_summary_counts_real_records(client, make_project):
    before = client.get("/api/system/summary").json()
    make_project("Summary check")
    after = client.get("/api/system/summary").json()
    assert after["projects"] == before["projects"] + 1
    assert set(after) >= {"projects", "projects_active", "scenes", "images", "images_approved", "video_clips",
                          "audio_files", "ai_jobs_succeeded", "final_renders", "designs", "design_exports"}
    assert all(isinstance(v, int) and v >= 0 for v in after.values())
