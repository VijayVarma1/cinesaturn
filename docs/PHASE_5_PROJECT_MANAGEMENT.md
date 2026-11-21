# Phase 5 — Production management and project lifecycle (v0.11.0)

## Implemented
| Capability | How |
|---|---|
| Production overview | `GET /api/projects/{id}/overview`: project, workflow, stages with each exit condition (met / reason), asset counts by kind and status, pending human decisions with where to make them, AI job counts by task/status, render history (QA result, approval), per-project storage (images/audio/renders), warnings (stages ready but not marked, failed jobs, missing files), production history. |
| Production history | Derived from the records' own timestamps (assets generated/approved/rejected with notes, screenplay/storyboard/timeline/mix versions and approvals, renders, film approval, stage start/approve/complete). No second log that could drift. |
| Stage sync (B-02) | `POST /api/projects/{id}/stages/sync` — human-triggered "Bring stages up to date": advances stages in order through the normal transition rules where already-approved work meets the exit conditions; stops at the first stage that isn't ready; stages without exit conditions always need a person. Idempotent. |
| Duplication | `POST /api/projects/{id}/duplicate` — same workflow and a copy of the latest brief as an **unapproved** v1. Creative work (screenplays, images, audio, renders) is deliberately not copied: its approvals belong to the original. |
| Archive / restore | Existing read-only archive + unarchive, now on the Production page with a confirmation. No destructive delete was added. |
| Export package | `GET /api/projects/{id}/export[?media=false]` — zip with `manifest.json` (project, stages, every asset with provenance + SHA-256, approved timeline, approved mix, approved film + QA, history) and the approved media. |
| Asset search | Asset Library search now matches shot/line ids **and** prompt text, spoken text and file names. |
| Storage | `GET /api/system/storage` — data folder usage, drive free/used, low-space flag (< 10 GB), per-project usage. The sidebar "Studio storage" placeholder (B-14) now shows real figures. |
| Studio backup | `POST /api/system/backups` — consistent SQLite snapshot (online backup API, safe while running) + every media file, manifest with SHA-256 per file and schema revision; disk-space check; one at a time. `GET` lists, `POST …/verify` re-hashes every file and runs `PRAGMA integrity_check`. |
| Restore | Offline CLI `python -m app.tools.restore_backup <zip> [--apply]`: verifies every hash before anything changes, refuses if the backend is running, keeps the current DB and data folder as `*_before_restore_<time>` (nothing deleted), dry run changes nothing. |
| UI | Production page (overview, stage sync, duplicate, export, archive/restore, history); Settings → Backups (create, list, verify, restore command); live storage card. |

## Database
No migration.

## Tests
`tests/test_production.py` — 7 tests: overview counts/pending/history order, stage sync order + stop + idempotence, duplicate copies setup
only (brief unapproved), export with and without media, asset search by spoken text, storage + backup + verify (+ path traversal),
restore tool verifies and refuses a tampered backup. Full suite: **161 passed**. Frontend: tsc clean, eslint 0 errors.

## Live checks (Windows, real data)
| Check | Result |
|---|---|
| Overview of project 4 | 66/1/10 images, 25 audio candidates, 3 pending decisions, stages 3–6 "ready" (not changed: syncing is the user's action) |
| Storage | data 117 MB; G: 2.5 TB free (32.9 % used) |
| Studio backup | 119 MB, 110 files, schema 0009_audio |
| Backup verification | 110/110 SHA-256 match, database integrity ok, 4 projects |
| Restore dry run on that backup (dev VM against the G: file) | verified, nothing changed |

## Defects found and fixed during the phase
- The restore tool's dry run left a staging folder behind, and its staging folder ignored the test isolation (4 staging folders were
  created in `backend/` by test runs — removed). Staging now lives under the backup folder and is always cleaned up.

## Known limitations
- Restore of a single project (as opposed to the whole studio) is not implemented; the project export is for archive/hand-over.
- Duplication copies the setup (workflow + brief), not creative work.
