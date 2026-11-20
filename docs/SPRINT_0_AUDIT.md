# CineForge AI Studio — Sprint 0 Audit

Date: 2026-11-21 · Scope: read-only inspection of `<repository folder>` · Nothing was modified.

Method: directory listing, full read of all backend/frontend source, SQLite schema + row inspection, `py_compile` of every backend module (all pass), ComfyUI config/workflow inspection, `git status`.
Not possible from here: running the `cineforge` / `cineforge-ai` Conda environments (Windows-only). Runtime checks below that need them are marked **[verify on Windows]**.

---

## 1. Current architecture (as built)

```
 ┌──────────────────────── frontend (React 19 + TS 6 + Vite 8) ─────────────────────────┐
 │ main.tsx → App.tsx (single 600-line component, page switch via useState)              │
 │   ├─ Dashboard   → GET/POST /api/projects  (working)                                 │
 │   ├─ AIDirector.tsx → form → alert()       (placeholder, no backend call)            │
 │   └─ My Projects / Storyboards / Asset Library / Settings → dead links (preventDefault)│
 │ API_URL hard-coded http://localhost:8000                                              │
 └───────────────────────────────────────┬───────────────────────────────────────────────┘
                                         │ HTTP (CORS 5173/5174)
 ┌───────────────────────────── backend (FastAPI, Python 3.12) ──────────────────────────┐
 │ main.py  — engine, Base, Project model, schemas, routes ALL in one file               │
 │   /  /api/health  /api/projects (CRUD minus update)                                   │
 │   include_router(app/api/incident_documents.py) → POST /api/incidents/upload          │
 │                                   │                                                    │
 │                     app/services/document_ingestion.py (pypdf, python-docx)           │
 │                                                                                        │
 │ NOT exposed via API (script-run only):                                                 │
 │   incident_report_pipeline.py ─► incident_report_parser (G7 profile hard-wired)       │
 │                               ├► incident_fields  ├► incident_findings                │
 │                               └► discrepancy_engine                                    │
 │   structured_findings.py v0.2.0  (standalone — NOT called by the pipeline)            │
 │   app/schemas/incident.py, evidence.py (Pydantic; not persisted, not used by pipeline)│
 │ SQLite cineforge.db: 1 table `projects` (2 rows)                                      │
 └────────────────────────────────────────────────────────────────────────────────────────┘
 ┌──────────────────────────── ai-engine (Python 3.11, separate env) ────────────────────┐
 │ ComfyUI 0.46.0, extra_model_paths.yaml → ai-engine/models (G:)                        │
 │ juggernautXL_ragnarok.safetensors (7.1 GB) · 1 output image                            │
 │ CineForge_First_Image_Workflow.json (UI-format, 7 nodes, SDXL 1024×768, 20 steps)     │
 │ NO connection to backend — manually operated only                                     │
 └────────────────────────────────────────────────────────────────────────────────────────┘
```

## 2. Existing functionality inventory

| Area | Item | State |
|---|---|---|
| Backend | FastAPI app, `/`, `/api/health` | Working (health reports "connected" without checking DB) |
| Backend | Projects: create / list / get / delete | Working; **no update, no archive** |
| DB | `projects` (id, title, genre, description, status, created_at) | 2 rows: "The Last Horizon", "The Lost Civilization" — must be preserved |
| Backend | `POST /api/incidents/upload` | Working: ext + magic-byte + zip-bomb checks, 50 MB limit, chunked write, extraction |
| LFI | document_ingestion (165 l) | PDF pages, DOCX paragraphs+tables, encrypted reject, OCR flag |
| LFI | incident_report_parser (302 l) | `ReportProfile` dataclass + registry with **one** profile (G7) |
| LFI | incident_fields (161 l), incident_findings (164 l) | Regex identity fields; chronology + section finding candidates |
| LFI | discrepancy_engine (313 l) | Stated duration vs. chronology timing discrepancies |
| LFI | incident_report_pipeline (166 l) v0.3.0 | Orchestrates the above; human_review_required=True; no auto-correction |
| LFI | **structured_findings.py v0.2.0 — 531 newline-terminated lines** (≈532 in editor) | All 7 required public functions present + 6 helpers. Last G7 run: 3 root causes, 3 contributing factors, 3 OMS failures, 4 recommendations, **0 narrative conclusions** (known limitation confirmed) |
| LFI | Schemas `IncidentIntelligenceRecord`, `EvidenceRecord` | Defined, well-shaped; not yet populated by any code |
| Frontend | Dashboard, create-project modal, project detail modal, error/retry, loading states | Working |
| Frontend | AI Director form (title, concept, genre, duration, style) | UI only — `alert()` |
| AI | ComfyUI + SDXL checkpoint + shared model path on G: | Manually verified (1 image) |

## 3. Missing functionality inventory (vs. target)

- **Core:** workflow registry/config/state, project↔workflow link, production stages, project update/archive, creative brief, AI Director service, LLM provider layer, screenplay, storyboard/shots, characters/locations, asset library + versioning, job queue, runtime/model manager, video, audio, rendering, QA/approval. **None exist.**
- **LFI:** upload → pipeline not wired; structured_findings not in pipeline; no persistence of extraction results or review decisions; single report profile; no evidence-ID linkage between findings and `EvidenceRecord`; no human-review API/UI; no narrative generation.
- **ComfyUI:** no backend client, no API-format workflow (the saved JSON is UI-format and can't be POSTed to `/prompt` as is), no job tracking, outputs land in ComfyUI/output not the project asset store.
- **Frontend:** no router, no API client module, no Workflow Library / My Projects / Settings pages.
- **Tests:** zero tests anywhere (backend/tests doesn't exist; frontend has no test runner).

## 4. Technical debt & risk register

| # | Risk | Severity | Note / mitigation |
|---|---|---|---|
| R1 | **Git repo has no commits.** Everything is only staged/untracked. One bad edit is unrecoverable | **Critical** | Baseline commit before Sprint 1 (commands provided) |
| R2 | `backend/requirements.txt` is **empty** — env can't be reproduced | High | `pip freeze` from `cineforge` env into it |
| R3 | No migration tooling; schema = `create_all()`. Adding columns won't alter the existing table | High | Introduce Alembic with a baseline revision stamped on current DB |
| R4 | `main.py` holds engine, models, schemas and routes | Medium | Extract to `app/core/database.py`, `app/models/project.py` while keeping `main.py` re-exports |
| R5 | LFI pipeline imports `G7_INCIDENT_REPORT_PROFILE` directly; profile_id `g7_investigation_v1` | Medium | Sprint 9: select profile by id via `get_report_profile()`; add neutral id alias, keep old constant |
| R6 | `structured_findings.py.backup` is **not a backup** — it's a generator script wrapping the code in a string. The three `.bak` files are identical (13,321 B, older version) | Medium | Move all four into `backend/_archive/` (not delete) after baseline commit; never restore `.backup` by renaming |
| R7 | Confidential incident PDFs sit in repo tree (`backend/1. Incident investigation report.pdf`, `data/incident_documents/*.pdf`) and are untracked-but-addable | High (confidentiality) | Add to `.gitignore` before `git add .` |
| R8 | `cineforge.db`, `__pycache__`, `.idea` tracked/untracked mix | Low | `.gitignore` |
| R9 | Stray root `package.json` + `index.js` ("Happy developing") from `npm init` | Low | Leave for now; remove with approval |
| R10 | Frontend `API_URL` hard-coded; CORS hard-coded | Low | `VITE_API_URL` env + config |
| R11 | `/api/health` claims DB connected without a query | Low | Real `SELECT 1` |
| R12 | Upload endpoint has no auth, no project association, no retention | Known | Sprint 11 |
| R13 | Only 12 GB VRAM — SDXL fine; most video models (Wan 14B, Hunyuan) need offload/quantisation | Known | Sprint 6 hardware evaluation |
| R14 | Version strings disagree (backend 0.2.0, pipeline 0.3.0, frontend 0.0.0) | Low | Single `app/core/version.py` |

## 5. Migration plan (incremental, nothing moved wholesale)

1. **Sprint 0.5 — Safety net (≈15 min, you run it):** `.gitignore`, `requirements.txt` freeze, DB backup copy, baseline git commit.
2. **Sprint 1 — Core foundation:** add `app/core/database.py`, Alembic, `projects` columns + `project_stages` table, file-based workflow registry, new APIs, frontend workflow picker + Workflow Library + project stage view, pytest suite. `main.py` keeps working names.
3. Sprint 2+ per roadmap. LFI modules stay in `app/services/` until Sprint 9, then move to `app/domains/industrial_safety_lfi/` with re-export shims at the old import paths.

---

## 6. Sprint 1 — Core Platform Foundation (proposed)

### Backend files
| Action | Path | Purpose |
|---|---|---|
| new | `backend/app/core/database.py` | `engine`, `SessionLocal`, `Base`, `get_db` (moved out of main.py; main.py imports them so nothing breaks) |
| new | `backend/app/core/version.py` | `APP_VERSION = "0.3.0"` |
| new | `backend/app/models/project.py` | `Project` (+ `workflow_id`, `updated_at`, `archived_at`) |
| new | `backend/app/models/production.py` | `ProjectStage` (project_id, stage_key, sequence, status, started_at, completed_at, approved_by, notes) |
| new | `backend/app/workflows/stages.py` | Common stage catalogue: brief, story, screenplay, characters, storyboard, images, video, audio, edit, qa, export + LFI-only: ingest, extract, evidence_review, learning_narrative |
| new | `backend/app/workflows/definitions/*.json` | `ai_filmmaking.json`, `industrial_safety_lfi.json`, `product_explainer.json` (status: planned) — config-driven: stages, brief fields, approval gates, required inputs |
| new | `backend/app/workflows/registry.py` | Loads/validates definitions (Pydantic), `list_workflows()`, `get_workflow()` |
| new | `backend/app/workflows/service.py` | Create stages for a project; status transitions (pending → in_progress → review → approved; approval gates enforced) |
| new | `backend/app/api/workflows.py` | Workflow + project-stage routes |
| new | `backend/app/api/projects.py` | PATCH / archive / unarchive (existing 4 project routes stay in main.py for now) |
| new | `backend/alembic.ini`, `backend/migrations/` | Rev 0001 = baseline (current schema, stamped), Rev 0002 = Sprint 1 changes |
| modify | `backend/main.py` | Import from `app.core.database`/`app.models.project`; include new routers; response model gains `workflow_id`, `updated_at`, `archived_at`; `ProjectCreate.workflow_id` optional, default `ai_filmmaking` |
| fill | `backend/requirements.txt` | frozen deps + `alembic`, `pytest`, `httpx` |

### API
```
GET    /api/workflows                         list (id, name, category, status, stage count)
GET    /api/workflows/{workflow_id}           full definition incl. stages & brief fields
POST   /api/projects                          + optional workflow_id  (backward compatible)
PATCH  /api/projects/{id}                     title/genre/description/status
POST   /api/projects/{id}/archive | /unarchive
GET    /api/projects?include_archived=false
GET    /api/projects/{id}/stages              ordered stages + status + progress %
PATCH  /api/projects/{id}/stages/{stage_key}  status transition (validated)
GET    /api/health                            real DB check + version
```

### Database (Alembic 0002, additive only)
- `projects`: `+ workflow_id VARCHAR(64) NOT NULL DEFAULT 'ai_filmmaking'`, `+ updated_at`, `+ archived_at NULL`
- `+ project_stages` (FK projects.id ON DELETE CASCADE, unique(project_id, stage_key))
- Data step: both existing projects → `ai_filmmaking`, stages generated.
- Pre-migration: `cineforge.db` copied to `backend/backups/cineforge_<timestamp>.db`.

### Frontend
- new `src/api/client.ts` (fetch wrapper, `VITE_API_URL`), `src/types.ts`
- new `src/pages/WorkflowLibrary.tsx`, `src/pages/MyProjects.tsx`, `src/components/StagePipeline.tsx`
- modify `App.tsx`: wire **My Projects** and new **Workflow Library** nav; create-project modal gets a workflow picker; project modal shows the stage pipeline and real progress % (replaces hard-coded 0%)
- existing visual identity, CSS classes and Dashboard layout untouched

### Tests (`backend/tests/`, pytest + TestClient on a temp DB)
1. Legacy compatibility: existing 4 project endpoints unchanged in shape (+ new fields)
2. Migration: a copy of a v0.2 DB upgrades; old rows get `ai_filmmaking` + stages; no row loss
3. Registry: all definitions load; stage keys exist in catalogue; LFI workflow includes `evidence_review` approval gate
4. Create project with/without `workflow_id`; unknown workflow → 422
5. Stage transitions: illegal jump (pending → approved) → 409; approval gate respected
6. Archive hides from default list
7. `structured_findings` smoke: module imports, 7 public functions present (parity guard)

### Expected outputs
`pytest` all green · `alembic current` = 0002 · `GET /api/projects` returns the 2 original projects with `workflow_id: "ai_filmmaking"` · `npm run build` passes · UI: create an LFI project, see its stage list.
