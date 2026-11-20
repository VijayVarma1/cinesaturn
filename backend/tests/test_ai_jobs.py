"""
AI job tests against a simulated Ollama server (httpx.MockTransport).
No real model is needed; the live smoke test is run from the Settings page.
"""

import json

import httpx
import pytest

from app.ai.jobs import recover_interrupted_jobs
from app.ai.providers.ollama import OllamaProvider, parse_json_output
from app.ai.base import InvalidOutputError
from app.ai.registry import set_provider_instance
from app.core.database import SessionLocal
from app.models import GenerationJob


class FakeOllama:
    def __init__(self, reply="Hello from the fake model", status=200, loaded=None):
        self.reply, self.status, self.loaded = reply, status, loaded or []
        self.requests: list[dict] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else {}
        self.requests.append({"path": request.url.path, "body": body})
        path = request.url.path
        if path == "/api/version":
            return httpx.Response(200, json={"version": "0.40.16"})
        if path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen3:14b"}, {"name": "qwen2.5vl:7b"}]})
        if path == "/api/ps":
            return httpx.Response(200, json={"models": self.loaded})
        if path == "/api/generate":  # unload
            return httpx.Response(200, json={"done": True})
        if path == "/api/chat":
            if self.status == 404:
                return httpx.Response(404, json={"error": f"model '{body['model']}' not found"})
            return httpx.Response(200, json={
                "model": body["model"],
                "message": {"role": "assistant", "content": self.reply},
                "prompt_eval_count": 12, "eval_count": 34, "total_duration": 1_500_000_000,
            })
        return httpx.Response(404, json={"error": "unknown"})


@pytest.fixture
def fake_ollama():
    fake = FakeOllama()
    set_provider_instance("ollama", OllamaProvider("ollama", "http://127.0.0.1:11434", 30, transport=httpx.MockTransport(fake)))
    yield fake
    set_provider_instance("ollama", None)


def _submit(client, **body):
    return client.post("/api/ai/jobs", json={"task": "diagnostic", "prompt": "Say hello", **body})


def test_job_runs_and_records_result(client, fake_ollama):
    submitted = _submit(client)
    assert submitted.status_code == 202
    assert submitted.json()["status"] == "queued"

    job = client.get(f"/api/ai/jobs/{submitted.json()['id']}").json()
    assert job["status"] == "succeeded"
    assert job["result_text"] == "Hello from the fake model"
    assert (job["provider_id"], job["model_id"]) == ("ollama", "qwen3-14b")
    assert (job["prompt_tokens"], job["completion_tokens"], job["duration_ms"]) == (12, 34, 1500)

    sent = next(r for r in fake_ollama.requests if r["path"] == "/api/chat")["body"]
    assert sent["model"] == "qwen3:14b"
    assert sent["think"] is False
    assert sent["options"]["num_ctx"] == 4096 and sent["options"]["num_predict"] == 300
    assert sent["keep_alive"] == "5m"


def test_structured_job_parses_json(client, fake_ollama):
    fake_ollama.reply = '<think>internal</think>\n```json\n{"title": "Echoes", "logline": "A signal."}\n```'
    schema = {"type": "object", "properties": {"title": {"type": "string"}}, "required": ["title"]}
    job_id = _submit(client, task="creative_concept", json_schema=schema).json()["id"]
    job = client.get(f"/api/ai/jobs/{job_id}").json()
    assert job["status"] == "succeeded"
    assert job["result_json"] == {"title": "Echoes", "logline": "A signal."}
    sent = next(r for r in fake_ollama.requests if r["path"] == "/api/chat")["body"]
    assert sent["format"] == schema


def test_invalid_json_fails_cleanly(client, fake_ollama):
    fake_ollama.reply = "Sure! Here is a concept about space."
    job_id = _submit(client, task="creative_concept", json_schema={"type": "object"}).json()["id"]
    job = client.get(f"/api/ai/jobs/{job_id}").json()
    assert job["status"] == "failed" and job["error_code"] == "invalid_output"


def test_missing_model_reports_install_hint(client, fake_ollama):
    fake_ollama.status = 404
    job = client.get(f"/api/ai/jobs/{_submit(client).json()['id']}").json()
    assert job["status"] == "failed"
    assert job["error_code"] == "model_not_found"
    assert "ollama pull" in job["error_message"]


def test_ollama_offline_is_reported(client):
    def refuse(request):
        raise httpx.ConnectError("refused", request=request)

    set_provider_instance("ollama", OllamaProvider("ollama", "http://127.0.0.1:11434", 5, transport=httpx.MockTransport(refuse)))
    try:
        job = client.get(f"/api/ai/jobs/{_submit(client).json()['id']}").json()
        assert job["error_code"] == "provider_unavailable"
        assert "Start Ollama" in job["error_message"]
        providers = {p["id"]: p for p in client.get("/api/ai/providers").json()}
        assert providers["ollama"]["health"]["status"] == "offline"
    finally:
        set_provider_instance("ollama", None)


def test_request_validation(client, fake_ollama):
    assert _submit(client, task="unknown_task").status_code == 422
    assert _submit(client, task="storyboard_image").status_code == 422  # image task, not text
    assert _submit(client, json_schema={"type": "object"}).status_code == 422  # diagnostic is not structured
    assert _submit(client, project_id=999999).status_code == 404
    assert client.post("/api/ai/jobs", json={"task": "diagnostic", "prompt": ""}).status_code == 422


def test_jobs_linked_to_project(client, fake_ollama, make_project):
    pid = make_project("AI Linked")["id"]
    job_id = _submit(client, project_id=pid).json()["id"]
    assert [j["id"] for j in client.get(f"/api/ai/jobs?project_id={pid}").json()] == [job_id]


def test_registry_endpoints(client, fake_ollama):
    providers = {p["id"]: p for p in client.get("/api/ai/providers").json()}
    assert providers["ollama"]["health"] == {"status": "online", "version": "0.40.16"}
    assert providers["lmstudio"]["enabled"] is False and providers["lmstudio"]["health"] is None

    models = {m["id"]: m for m in client.get("/api/ai/models").json()}
    assert models["qwen3-14b"]["installed"] is True
    assert models["juggernaut-xl"]["installed"] is None  # ComfyUI models are not listed by Ollama

    assert client.get("/api/ai/tasks").json()["screenplay"]["model"] == "qwen3-14b"


def test_unload_frees_loaded_models(client, fake_ollama):
    fake_ollama.loaded = [{"name": "qwen3:14b", "size": 10, "size_vram": 9_400_000_000}]
    runtime = client.get("/api/ai/runtime").json()
    assert runtime["loaded_models"][0]["vram_bytes"] == 9_400_000_000
    result = client.post("/api/ai/providers/ollama/unload").json()
    assert result["unloaded"] == ["qwen3:14b"]
    unload_call = [r for r in fake_ollama.requests if r["path"] == "/api/generate"][-1]["body"]
    assert unload_call == {"model": "qwen3:14b", "keep_alive": 0}
    assert client.post("/api/ai/providers/nope/unload").status_code == 404


def test_interrupted_jobs_are_recovered(client, fake_ollama):
    with SessionLocal() as db:
        db.add(GenerationJob(id="stuck-job", task="diagnostic", provider_id="ollama", model_id="qwen3-14b",
                             status="running", request={"prompt": "x"}))
        db.commit()
        assert recover_interrupted_jobs(db) >= 1
    job = client.get("/api/ai/jobs/stuck-job").json()
    assert job["status"] == "failed" and job["error_code"] == "interrupted"


def test_parse_json_output_variants():
    assert parse_json_output('{"a": 1}') == {"a": 1}
    assert parse_json_output("<think>x</think>{\"a\": 2}") == {"a": 2}
    assert parse_json_output("```json\n[1, 2]\n```") == [1, 2]
    with pytest.raises(InvalidOutputError):
        parse_json_output("not json")
