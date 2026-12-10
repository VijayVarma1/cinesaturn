"""Phase 8 hardening tests."""

import logging

from app.core.logging import LOG_FILE, configure_logging, get_logger, safe_error
from tests.test_audio import speech  # noqa: F401  (fixture)
from tests.test_images_gpu import engines  # noqa: F401  (fixture)


def flush():
    for h in logging.getLogger("cineforge").handlers:
        h.flush()


def test_request_id_and_log_line_without_query_or_content(client, make_project):
    configure_logging()
    r = client.post("/api/projects", json={"title": "Secret Title 123", "genre": "x", "description": "confidential brief",
                                           "workflow_id": "ai_filmmaking"}, headers={"X-Request-ID": "test-req-42"})
    assert r.headers["X-Request-ID"] == "test-req-42"
    bad = client.get("/api/assets?search=very-private-term", headers={"X-Request-ID": "bad id with spaces"})
    assert bad.headers["X-Request-ID"] != "bad id with spaces"
    flush()
    text = LOG_FILE.read_text(encoding="utf-8")
    assert "[test-req-42] POST /api/projects -> 201" in text
    assert "Secret Title" not in text and "confidential" not in text and "very-private-term" not in text


def test_job_runner_logs_outcome_codes_not_content(client, make_project):
    from app.ai.jobs import create_text_job, run_job
    from app.core.database import SessionLocal
    configure_logging()
    with SessionLocal() as db:
        job = create_text_job(db, task="screenplay", prompt="TOP SECRET incident narrative", project_id=None)
        jid = job.id
    run_job(jid)            # no Ollama in tests -> fails with a provider error
    flush()
    text = LOG_FILE.read_text(encoding="utf-8")
    assert f"ai job start: 1 job(s) {jid[:8]}" in text and "ai job done in" in text
    assert "TOP SECRET" not in text


def test_safe_error_withholds_unknown_messages():
    assert safe_error("provider_timeout", "Ollama did not respond within 600s.").startswith("provider_timeout: Ollama")
    assert safe_error("invalid_output", "model said: the incident at plant 4") == "invalid_output (details in the job record)"
    assert get_logger("x").name == "cineforge.x"


def test_cleanup_lists_only_provably_redundant_files_and_moves_on_confirmation(client, make_project, engines, speech,
                                                                                  tmp_path, monkeypatch):  # noqa: F811
    import json
    import shutil

    from app.core.config import DATA_DIR
    from app.editing import final
    from tests.test_final import ready_project
    monkeypatch.setitem(final.PROFILES, "1080p", ("16:9", 320, 180))
    pid, tl = ready_project(client, make_project, "Cleanup")
    client.post(f"/api/projects/{pid}/timeline/{tl['id']}/approve", json={"acknowledge_warnings": True})
    first = client.post(f"/api/projects/{pid}/timeline/{tl['id']}/final", json={"subtitles": "soft"}).json()["id"]
    second = client.post(f"/api/projects/{pid}/timeline/{tl['id']}/final", json={"subtitles": "soft"}).json()["id"]
    assert client.post(f"/api/projects/{pid}/renders/{second}/full-review",
                       json={"confirmed": True, "tracking": "unavailable"}).status_code == 200
    assert client.post(f"/api/projects/{pid}/renders/{second}/approve",
                       json={"acknowledge_warnings": True, "contact_sheet_reviewed": True}).status_code == 200
    comfy = tmp_path / "comfy_out"
    comfy.mkdir()
    monkeypatch.setenv("CINEFORGE_COMFYUI_OUTPUT", str(comfy))
    asset = client.get(f"/api/projects/{pid}/images").json()["shots"][0]["assets"][0]
    rel = client.get(f"/api/assets/{asset['id']}").json()["relative_path"]
    shutil.copyfile(DATA_DIR / rel, comfy / "dup_00001_.png")
    (comfy / "unique_00001_.png").write_bytes(b"not an asset")
    work = DATA_DIR / "renders" / f"project_{pid}" / "work_deadbeef"
    work.mkdir(parents=True)
    (work / "x.txt").write_text("leftover")

    report = client.get("/api/system/cleanup").json()
    kinds = {c["kind"]: c for c in report["candidates"] if c.get("project_id") in (pid, None)}
    renders = [c for c in report["candidates"] if c["kind"] == "superseded_render" and c["project_id"] == pid]
    assert len(renders) == 1 and first[:8] in renders[0]["reason"]
    dups = [c for c in report["candidates"] if c["kind"] == "comfyui_duplicate"]
    assert [c["path"].endswith("dup_00001_.png") for c in dups] == [True]          # the unique file is not listed
    assert "render_work" in kinds
    ids = [renders[0]["id"], dups[0]["id"], kinds["render_work"]["id"]]
    assert client.post("/api/system/cleanup", json={"ids": ids}).status_code == 422  # no confirmation, nothing moves
    r = client.post("/api/system/cleanup", json={"ids": ids + ["not-a-candidate"], "confirm": "MOVE"})
    assert r.status_code == 200 and r.json()["moved"] == 3 and r.json()["skipped"] == ["not-a-candidate"]
    manifest = json.loads(open(r.json()["manifest"], encoding="utf-8").read())
    for item in manifest["items"]:
        from pathlib import Path
        assert not Path(item["original_path"]).exists() and Path(item["recycle_path"]).exists()
    assert (comfy / "unique_00001_.png").exists()
    renders_after = client.get(f"/api/projects/{pid}/timeline").json()["renders"]
    assert {x["id"] for x in renders_after} >= {first, second}                     # database untouched


def test_audio_upload_is_streamed_validated_first_and_bounded(client, make_project, engines, speech, monkeypatch):  # noqa: F811
    from app.audio import service
    from app.core.config import DATA_DIR
    from tests.test_audio import audio_project, tone
    pid = audio_project(client, make_project, "Uploads")
    folder = DATA_DIR / "audio" / f"project_{pid}" / "imported"
    form = {"category": "music", "licence": "original", "source_note": ""}
    r = client.post(f"/api/projects/{pid}/audio/import", data={**form, "licence": "stolen"},
                    files={"file": ("a.wav", tone(1.0), "audio/wav")})
    assert r.status_code == 422 and not (folder.exists() and any(folder.iterdir()))       # rejected before writing
    monkeypatch.setattr(service, "MAX_IMPORT_BYTES", 50_000)
    r = client.post(f"/api/projects/{pid}/audio/import", data=form, files={"file": ("big.wav", tone(3.0), "audio/wav")})
    assert r.status_code == 413 and not (folder.exists() and any(folder.iterdir()))       # partial file removed
    r = client.post(f"/api/projects/{pid}/audio/import", data=form, files={"file": ("ok.wav", tone(0.2), "audio/wav")})
    assert r.status_code in (200, 201), r.text
    assert len([f for f in folder.iterdir()]) == 1


def test_reference_upload_refuses_decompression_bombs(client, make_project, engines):  # noqa: F811
    import struct
    import zlib

    from tests.test_images_gpu import approved_storyboard_project
    from tests.test_references import identity, upload
    pid = approved_storyboard_project(client, make_project, "Bomb")
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    bomb = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 30000, 30000, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\x00" * 100)) + chunk(b"IEND", b""))
    mara = identity(client, pid, "Mara")
    client.post(f"/api/projects/{pid}/storyboard/identities/{mara['id']}/lock")
    r = upload(client, pid, mara["id"], bomb, "bomb.png")
    assert r.status_code == 413 and "megapixels" in r.json()["detail"]


def test_every_ollama_model_has_a_bounded_output():
    from app.ai.registry import load_config
    for m in load_config().models:
        if m.provider == "ollama":
            opts = m.default_options
            assert opts.get("num_ctx") and opts.get("num_predict"), m.id
            assert 0 < opts["num_predict"] <= opts["num_ctx"], m.id


def test_ollama_requests_always_carry_num_predict(monkeypatch):
    from app.ai.base import ChatMessage
    from app.ai.providers import ollama
    sent = []
    provider = ollama.OllamaProvider.__new__(ollama.OllamaProvider)
    monkeypatch.setattr(provider, "_request", lambda method, path, **kw: sent.append(kw["json"])
                        or {"message": {"content": "ok"}, "done_reason": "stop"}, raising=False)
    msgs = [ChatMessage(role="user", content="hi")]
    for options, expected in [(None, ollama.DEFAULT_NUM_PREDICT), ({"num_ctx": 2048}, 2048), ({"num_predict": 99}, 99)]:
        provider.generate_text("m", msgs, options=options)
        assert sent[-1]["options"]["num_predict"] == expected


def test_diagnostics_reports_engines_gpu_disk_and_recent_failures(client, engines):  # noqa: F811
    from app.core.database import SessionLocal
    from app.models.ai_job import GenerationJob
    with SessionLocal() as db:
        db.add(GenerationJob(id="diag-failed-1", task="diagnostic", provider_id="ollama", model_id="qwen3-14b",
                             status="failed", error_code="internal_error",
                             error_message="secret prompt text should never appear"))
        db.commit()
    r = client.get("/api/system/diagnostics")
    assert r.status_code == 200, r.text
    d = r.json()
    assert {"engines", "gpu", "disk", "recent", "problems", "status", "version"} <= d.keys()
    names = {e["name"] for e in d["engines"]}
    assert "ffmpeg" in names and all({"name", "status", "version"} <= e.keys() for e in d["engines"])
    assert {"state", "used_mib", "total_mib"} <= d["gpu"].keys()
    assert d["disk"]["total_gb"] > 0 and d["disk"]["free_gb"] >= 0
    assert d["recent"]["failed_jobs_24h"] >= 1 and d["status"] == "attention"
    assert "secret prompt" not in r.text
