"""The product version has one source (repository VERSION file); every carrier must agree with it."""
import json
import re
import subprocess
import sys
from pathlib import Path

from app.core.version import APP_NAME, APP_VERSION

ROOT = Path(__file__).resolve().parents[2]


def test_version_file_is_the_single_source():
    v = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    assert re.fullmatch(r"\d+\.\d+\.\d+", v)
    assert APP_VERSION == v
    assert APP_NAME == "CineForge AI Studio"
    tauri = json.loads((ROOT / "frontend" / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8"))
    assert tauri["version"] == v and tauri["productName"] == APP_NAME
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "release" / "set_version.py"), "--check"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_api_reports_the_version(client):
    assert client.get("/").json()["version"] == APP_VERSION
    assert client.get("/api/health").json()["version"] == APP_VERSION
