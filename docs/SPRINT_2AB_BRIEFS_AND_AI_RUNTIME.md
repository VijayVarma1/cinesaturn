# Sprint 2 — Tracks A & B (v0.4.0)

## Track A — Creative briefs, documents, stage exit conditions
- **Versioned briefs** (`app/creative_briefs/service.py`, table `project_briefs`). Fields come from each workflow's
  `brief_fields`; every save is a new immutable version. Unknown fields, bad select values and wrong types → 422 per field.
  Drafts may be incomplete. The brief is **locked** while the Creative brief stage is in review or approved;
  reopen the stage to revise. Approving the stage stamps `approved_at` on the version that was approved.
- **Project documents** (`app/api/project_documents.py`, table `project_documents`). Reuses the existing validated
  ingestion (signature check, 50 MB limit, PDF/DOCX extraction) without modifying `incident_documents.py`
  or `document_ingestion.py`. `POST /api/incidents/upload` still works.
- **Exit conditions** (`app/workflows/conditions.py`), declared per stage in workflow JSON:
  | Workflow | Stage | Condition |
  |---|---|---|
  | all | creative_brief | `brief_complete` — every required brief field filled |
  | industrial_safety_lfi | report_ingestion | `source_document_ingested` — a document with extracted text |
  Checked on submit-for-review, complete and approve. Stages with no condition are reported `manual: true`
  (engine not built yet) and labelled "Manual" in the UI. Conditions apply to transitions, not retroactively.

## Track B — Provider-independent AI runtime
- **Registry** `backend/config/ai_providers.json` (override: `CINEFORGE_AI_CONFIG`): providers → models → tasks.
  Engines request a *task* (`creative_concept`, `screenplay`, `storyboard_image`…), never a model.
- **Providers:** `ollama` (native API), `openai_compatible` (LM Studio, llama.cpp — disabled until installed),
  `comfyui` (health + VRAM now; generation in Sprint 5).
- **Local-only by default:** a "local" provider must be a loopback address; a remote one needs both
  `"locality": "remote"` and `"allow_remote_providers": true`. API keys only via env var name, never in the file.
- **Jobs** (table `generation_jobs`): every call is recorded with task, chosen model, tokens, duration, result or
  error code (`provider_unavailable`, `model_not_found`, `provider_timeout`, `invalid_output`, `interrupted`).
  Fallback models are tried only when the primary is unavailable. Jobs left running by a restart are marked failed.
- **GPU policy:** `gpu_exclusive: true` — one AI job at a time. Measured on the RTX 3060: Qwen3 14B ≈ 9.4 GB at 4K
  context, Qwen2.5-VL 7B ≈ 5.4 GB, SDXL ≈ 7–8 GB, desktop baseline ≈ 2–3 GB. Text and image models cannot co-reside.
  `POST /api/ai/providers/ollama/unload` frees VRAM (Settings → "Free GPU memory").
- **Qwen3 thinking** is off (`"think": false`) for structured tasks; `num_ctx` 4096 keeps it fully on GPU.

### API
`GET|PUT /api/projects/{id}/brief` · `GET /api/projects/{id}/brief/versions` ·
`GET|POST /api/projects/{id}/documents` · `GET /api/ai/providers|models|tasks|runtime` ·
`POST /api/ai/providers/{id}/unload` · `POST /api/ai/jobs` (202) · `GET /api/ai/jobs[/{id}]`

### Frontend
Project window tabs: **Pipeline** (exit conditions shown per stage, Manual badge) · **Creative brief** (form generated
from the workflow schema, version history) · **Documents / Incident report** (upload, extraction status).
**Settings → AI Runtime**: provider health, GPU memory, loaded models, free-GPU button, model/task routing,
installed check, and a live text-generation test with tokens/s.

## Tests: 73 (was 39)
Briefs, documents (real DOCX), exit conditions, registry validation incl. remote-provider rejection, jobs against a
simulated Ollama (success, JSON schema, invalid JSON, missing model, offline, fallback rules, unload, restart recovery).

## Next: Track C (AI Director) and D
Concept + production-plan generation from an approved brief via the `creative_concept` / `production_plan` tasks,
saved as drafts for human approval; AI Director page wired to projects.
