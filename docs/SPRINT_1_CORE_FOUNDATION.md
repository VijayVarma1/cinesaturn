# Sprint 1 — Core Platform Foundation (v0.3.0)

## What changed
- **Workflows are configuration.** `backend/app/workflows/definitions/*.json` (one file per workflow, file name = id).
  Active: `ai_filmmaking`, `industrial_safety_lfi`. Planned: `product_explainer`.
- **Stage catalogue** (`app/workflows/stages.py`): shared engine stages + domain stages. The registry refuses a
  workflow that uses another domain's stages (LFI evidence stages can't leak into other workflows).
- **Stage state machine** (`app/workflows/service.py`): not_started → in_progress → in_review → approved, or
  in_progress → completed for non-approval stages. A stage can't start until earlier stages are done.
  Reopening a finished stage marks later started stages `needs_revision`.
- **Database migrations** (Alembic, run automatically at start-up by `app/core/migrations.py`):
  - `0001_baseline` = the v0.2 `projects` table. Existing DBs are *stamped*, not rebuilt.
  - `0002_workflows` = `projects.workflow_id` (existing rows → `ai_filmmaking`), `updated_at`, `archived_at`,
    new `project_stages` table. Additive only.
  - Before any upgrade the DB is copied to `backend/backups/cineforge_pre_<revision>_<timestamp>.db`.
- **main.py** keeps all original routes and names (`app`, `engine`, `SessionLocal`, `Base`, `Project`,
  `ProjectCreate`, `ProjectResponse`, `get_db`); `create_all()` replaced by migrations.
- **Environment overrides:** `CINEFORGE_DATABASE_URL`, `CINEFORGE_DATA_DIR`, `CINEFORGE_BACKUP_DIR`,
  `CINEFORGE_WORKFLOW_DIR`, `CINEFORGE_CORS_ORIGINS`; frontend `VITE_API_URL`.

## API
| Method | Path | Notes |
|---|---|---|
| GET | /api/health | real DB check, version, schema_revision |
| POST | /api/projects | `workflow_id` optional (default `ai_filmmaking`); planned/unknown → 422 |
| GET | /api/projects?include_archived=&workflow_id= | archived hidden by default |
| PATCH | /api/projects/{id} | title, genre, description, status |
| POST | /api/projects/{id}/archive · /unarchive | |
| GET | /api/workflows?include_planned= | |
| GET | /api/workflows/{id} | stages + brief fields |
| GET | /api/projects/{id}/stages | progress %, current stage |
| PATCH | /api/projects/{id}/stages/{key} | `{status, notes?}`; invalid transition → 409 |

## Frontend
- `src/api/client.ts` (single API client), `src/types.ts`
- New pages: **My Projects** (filter by workflow, archive/restore), **Workflow Library**
- New-project modal: workflow picker. Project modal: live **stage pipeline** with Start / Submit / Approve /
  Request changes / Complete / Reopen. Project cards show workflow and real progress.
- Fixed pre-existing build blocker: unused `MonitorPlay` import in `AIDirector.tsx`.

## Tests — `backend/tests` (37)
Migrations on a v0.2-identical DB (stamp, backup, no row loss, idempotent, fresh DB), registry validation,
legacy v0.2 API payloads, project CRUD/archive/filter, stage transitions, and a guard that fails if
`structured_findings.py` loses any of its 7 functions, its 0.2.0 version, or drops below 531 lines.

## Not in this sprint
Creative brief storage, AI Director service (Sprint 2). LFI pipeline wiring stays for Sprint 9; LFI modules untouched.
