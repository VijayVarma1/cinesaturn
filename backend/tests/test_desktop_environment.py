"""Phase 9: operating modes, storage report, network policy, offline mode and host protection."""

import importlib

import pytest

from app.core import config
from tests.test_images_gpu import engines  # noqa: F401


def test_mode_reports_capabilities_and_falls_back_without_a_gpu(client, engines, monkeypatch):  # noqa: F811
    from app.production import environment
    monkeypatch.setattr(environment, "gpu_status", lambda: None)
    monkeypatch.setattr(config, "OPERATING_MODE", "gpu")
    d = client.get("/api/system/mode").json()
    assert d["configured"] == "gpu" and d["effective"] == "standard"          # graceful fallback
    assert "not available" in d["reason"] and d["gpu"]["present"] is False
    caps = {c["feature"]: c for c in d["capabilities"]}
    assert caps["Projects, workflows, approvals, asset library"]["available"] is True
    assert caps["Backup and restore"]["available"] is True
    assert all({"feature", "available", "needs", "reason"} <= c.keys() for c in d["capabilities"])


def test_gpu_mode_needs_enough_vram(monkeypatch):
    from app.production import environment
    monkeypatch.setattr(config, "OPERATING_MODE", "auto")
    monkeypatch.setattr(environment, "gpu_status", lambda: [{"name": "Small GPU", "memory_total_mib": 4096, "memory_used_mib": 1}])
    assert environment.gpu_reading()["suitable"] is False
    monkeypatch.setattr(environment, "gpu_status", lambda: [{"name": "RTX 3060", "memory_total_mib": 12288, "memory_used_mib": 1}])
    assert environment.gpu_reading()["suitable"] is True


def test_standard_mode_refuses_image_generation_with_a_clear_message(client, make_project, monkeypatch):
    monkeypatch.setattr(config, "OPERATING_MODE", "standard")
    pid = make_project("Std")["id"]
    r = client.post(f"/api/projects/{pid}/images/generate", json={"mode": "missing"})
    assert r.status_code == 409 and "GPU Production Mode" in r.json()["detail"]


def test_storage_report_lists_locations_with_space_and_writability(client):
    d = client.get("/api/system/paths").json()
    labels = {loc["label"] for loc in d["locations"]}
    assert {"Projects and media", "Backups", "Settings", "Temporary files"} <= labels
    for loc in d["locations"]:
        assert loc["writable"] is True and loc["free_gb"] is not None


def test_network_policy_lists_only_local_connections_and_no_telemetry(client):
    d = client.get("/api/system/network").json()
    assert d["telemetry"] == "none" and d["remote_enabled"] == 0
    assert all(c["locality"] == "local" for c in d["connections"] if c["enabled"])
    assert d["frontend_external_resources"].startswith("none")


def test_offline_mode_refuses_an_enabled_remote_provider(monkeypatch):
    from app.ai.registry import AIConfig
    monkeypatch.setattr(config, "OFFLINE", True)
    raw = {"allow_remote_providers": True,
           "providers": [{"id": "cloud", "kind": "openai_compatible", "base_url": "https://api.example.com/v1",
                          "locality": "remote", "enabled": True}],
           "models": [], "tasks": {}}
    with pytest.raises(ValueError, match="offline mode is on"):
        AIConfig.model_validate(raw)


def test_trusted_hosts_refuse_foreign_host_headers(monkeypatch):
    from fastapi.testclient import TestClient
    monkeypatch.setenv("CINEFORGE_ALLOWED_HOSTS", "127.0.0.1,localhost")
    import main
    try:
        importlib.reload(config)
        reloaded = importlib.reload(main)
        with TestClient(reloaded.app, base_url="http://127.0.0.1") as c:
            assert c.get("/api/health").status_code == 200
            assert c.get("/api/health", headers={"host": "evil.example"}).status_code == 400
    finally:
        monkeypatch.delenv("CINEFORGE_ALLOWED_HOSTS")
        importlib.reload(config)
        importlib.reload(main)


def test_ffmpeg_path_is_validated_saved_and_merged(client, tmp_path, monkeypatch):
    import json as _json
    import shutil

    from app.editing import ffmpeg
    real = shutil.which("ffmpeg")
    if not real:
        pytest.skip("FFmpeg not installed")
    cfg = tmp_path / "render.json"
    cfg.write_text(_json.dumps({"other_setting": 1}))
    monkeypatch.setattr(ffmpeg, "CONFIG_FILE", cfg)
    try:
        assert client.put("/api/render/ffmpeg-path", json={"path": str(tmp_path / "nope.exe")}).status_code == 422
        fake = tmp_path / "notepad"
        fake.write_text("x")
        r = client.put("/api/render/ffmpeg-path", json={"path": str(fake)})
        assert r.status_code == 422 and "ffmpeg" in r.json()["detail"]
        r = client.put("/api/render/ffmpeg-path", json={"path": real})
        assert r.status_code == 200 and r.json()["path"] == real
        saved = _json.loads(cfg.read_text())
        assert saved == {"other_setting": 1, "ffmpeg_path": real}            # merged, other keys kept
        assert client.put("/api/render/ffmpeg-path", json={"path": None}).status_code == 200
        assert _json.loads(cfg.read_text()) == {"other_setting": 1}
    finally:
        ffmpeg.discover.cache_clear()


def test_sapi_uses_the_fixed_system_powershell_not_path(tmp_path, monkeypatch):
    from app.ai.providers import tts
    fixed = tmp_path / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    fixed.parent.mkdir(parents=True)
    fixed.write_text("")
    impostor = tmp_path / "onpath"
    impostor.mkdir()
    (impostor / "powershell.exe").write_text("")
    monkeypatch.setenv("SystemRoot", str(tmp_path))
    monkeypatch.setenv("PATH", str(impostor))
    assert tts.powershell_exe() == str(fixed)                   # fixed location wins over PATH
    fixed.unlink()
    monkeypatch.setenv("SystemRoot", str(tmp_path / "nowhere"))
    monkeypatch.setenv("PATH", "")
    assert tts.powershell_exe() is None                          # nothing found: SAPI reports itself unavailable
