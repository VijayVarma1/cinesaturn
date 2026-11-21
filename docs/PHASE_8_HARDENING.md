# Phase 8 — Hardening (v0.14.0)

Date 2026-11-21 · baseline 0.13.2 (`1165100`) · plan: PHASE_8_HARDENING_PLAN.md · test report: PHASE_8_TEST_REPORT.md

Scope: H-01 to H-10, as approved by the operator. No new workflows, no model or engine upgrades, no database
migration (schema stays `0011_spec_assembly`), no production film, asset or approval state changed.

## H-01 Structured logging
- `backend/app/core/logging.py`: logger `cineforge.*`, rotating file `backend/data/logs/cineforge.log` (5 MB x 5, UTF-8),
  level from `CINEFORGE_LOG_LEVEL` (default INFO).
- Every HTTP request gets a request ID (taken from a valid `X-Request-ID` header or generated), returned in the
  `X-Request-ID` response header and written on every log line. Logged: method, **path only** (never the query
  string), status, duration. Successful GETs log at DEBUG to keep the file small; 5xx at ERROR. An unhandled
  exception returns `{"detail": "Internal server error", "request_id": ...}` so the operator can find it in the log.
- Job runners (AI jobs, image batches, speech batches, preview and final renders) log start and outcome: status counts
  and failed job IDs with a **safe error code** only. Prompts, scripts, evidence and error text from user content are
  never logged (`safe_error` passes a message through only for infrastructure codes such as `provider_unavailable`).

## H-02 Production start scripts (`scripts/windows/`)
| Script | Purpose |
|---|---|
| `start-backend.ps1` | uvicorn on 127.0.0.1:8000 **without** `--reload` (`-Dev` adds it). Checks conda and the port first |
| `start-comfyui.ps1` | ComfyUI in env `cineforge-ai` (port 8188) |
| `start-frontend.ps1` | Vite dev server on 5174 |
| `check-health.ps1` | Calls `/api/health` and `/api/system/diagnostics` and prints a summary |
| `run-tests.ps1` | Backend suite (`-RenderOnly` for real-FFmpeg render tests, `-Frontend` for Vitest) |
All scripts are ASCII, stop on errors, and never change settings, install software or download models.
Run from the repository root, e.g. `powershell -ExecutionPolicy Bypass -File .\scripts\windows\start-backend.ps1`.

## H-03 Windows test run
`run-tests.ps1` runs pytest in the `cineforge` env with the real FFmpeg 8.1 and Windows fonts. The tests use a temporary
data folder that is now **removed at the end of the session** (`conftest.pytest_sessionfinish`; set
`CINEFORGE_KEEP_TEST_DATA=1` to keep it). Earlier runs leaked up to ~900 MB of temp data each.

## H-04 Text-layout QA (closes B-34)
- Card and label wrapping now measures each line with the real font (Pillow `getlength`) instead of a fixed
  characters-per-line estimate; cards may use 86% of the frame width, labels 60%.
- Final-render QA has a new critical check, **"text fits the frame"**: every intro/outro card line and every disclosure
  label is measured against the frame; overflow or control characters fail QA, with the offending line named.
- `tests/test_render_text_layout.py` renders real outro cards with FFmpeg in 16:9, 9:16 and 1:1 and checks the pixels.

## H-05 Storage clean-up (operator-confirmed, never deletes)
- `GET /api/system/cleanup` lists candidates: superseded final renders (unapproved, older than the project's approved
  final), ComfyUI output files that are byte-identical to an asset in the library (SHA-256), and leftover render work
  folders of finished jobs. Approved work is never listed.
- `POST /api/system/cleanup {ids, confirm: "MOVE"}` re-checks every ID on the server and **moves** the chosen items to
  `backend/data/recycle/<timestamp>/` with `manifest.json` (original path, recycle path, kind, bytes, SHA-256, reason).
  The database is not changed. To restore, move items back using the manifest.
- Settings page: **Storage clean-up** panel (scan on request, tick items, type MOVE, move).
- Live scan on the workstation (not executed): 236 ComfyUI duplicates (316 MB) and 3 superseded renders (12 MB, the
  three earlier renders of acceptance project p10). Nothing was moved — that is the operator's decision; note that the
  Phase 7.3 rule keeps acceptance outputs, so leave the p10 renders unticked unless you decide otherwise.

## H-06 Uploads
- New `app/core/uploads.py` `save_upload`: streams to disk in 1 MB chunks, hashes while streaming, stops at the limit and
  removes the partial file on any error.
- Audio import no longer reads up to 200 MB into memory: form fields are validated **before** any byte is stored, then
  the file is streamed, then probed with ffprobe (content check); too large returns 413.
- Reference images: decompression-bomb guard (at most 40 megapixels, checked from the header before decoding) → 413.
- Documents (project and incident) were already streamed with a 50 MB limit and a signature check.

## H-07 Broad exception handlers
All 11 `except Exception` handlers reviewed. Each is a deliberate boundary (worker must survive; third-party PDF/DOCX
parsers raise arbitrary types; queueing errors are recorded on the scene). They stay broad but **now log** the exception
type and location (never content). The two upload handlers that delete a partial file and re-raise are unchanged; the
request middleware logs those.

## H-08 Output caps
- `qwen2.5vl-7b` now has `num_predict: 4096` (qwen3-14b already had it).
- Safety net in the Ollama provider: a request without `num_predict` gets `num_ctx` (or 4096), so no generation is
  unbounded even if a future model entry forgets it. A test checks every configured Ollama model.

## H-09 Frontend tests
- Dev dependencies: vitest 5.1, @testing-library/react 16.3, @testing-library/dom 10, @testing-library/jest-dom 8,
  @testing-library/user-event 14.6, jsdom 29.1 (pinned below 30 for Node 22.13 — see PHASE_8_TEST_REPORT.md,
  "Vitest startup failure on Node 22.13.1").
- Supported Node.js for the frontend: `^22.13.0 || ^24.0.0 || >=26.0.0` (`engines` in `frontend/package.json`;
  npm warns but does not block outside this range). `npm test` runs `vitest run`; `vitest.config.ts` merges the Vite config.
- 12 tests: StagePipeline approval gates (6), Image Studio review (4), clean-up and diagnostics panels (2).
- **On Windows, run `npm ci` once in `frontend\`** (Node 22.13 or newer) (only `package.json`/`package-lock.json` were changed on G:).

## H-10 Diagnostics
- `GET /api/system/diagnostics`: engines (status, version, required/optional), GPU (coordinator state, card, memory),
  disk (free, total, studio data), recent (failed AI jobs and renders in 24 h, ERROR lines in the log), plus a
  `problems` list and `status` ok/attention. Counts and states only.
- Settings page: **Diagnostics** panel. `check-health.ps1` prints the same.
