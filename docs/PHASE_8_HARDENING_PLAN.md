# Phase 8 — Hardening: audit and proposed plan

Date 2026-11-21 · baseline 0.13.2 (`126db9f`) · prerequisite met: all six acceptance films ACCEPTED by the operator (Phase 7.3).
This document is a **read-only audit and a proposal**. Nothing has been implemented yet. Phase 9 (Windows deployment and
packaging, B-12) is out of scope.

## Audit findings
| Area | Current state | Assessment |
|---|---|---|
| Network exposure | uvicorn on 127.0.0.1:8000 (default); CORS limited to localhost:5173/5174 | good for single-user local use |
| Authentication | none (single local operator) | acceptable locally; multi-user sign-off is B-24 |
| Upload limits | documents 50 MB, audio 200 MB, references 20 MB, incident documents limited | present; check that every route streams instead of reading whole files into memory |
| Dependencies | requirements.txt: 41 exact pins; package-lock.json present | good |
| Startup recovery | interrupted AI jobs, screenplays, storyboards and renders are recovered on start | good (live-proven in 7.2) |
| Migrations / backups | automatic DB backup before each migration; Phase 5 backups/restore | good |
| **Logging** | no logging configuration, no log files; errors live only in job records | **gap**: field diagnosis is hard |
| **Run mode** | backend is run with `--reload`; any .py change restarts it and kills background work (happened in 7.2) | **gap**: need a production start mode |
| **Platform parity** | the dev VM has FFmpeg 4.4 while Windows has 8.1; three Windows-only render bugs (text overflow, box glyphs) were found only by eye | **gap**: render tests must run on Windows too |
| **Text-layout QA** | production QA does not check text legibility or overflow | gap (B-34) |
| Disk growth | assets 324 MB, audio 120 MB, renders 91 MB, plus ComfyUI output 319 MB (a duplicate of every image); superseded renders are kept for ever | needs a retention policy and visibility (never automatic deletion) |
| Broad exception handlers | 11 `except Exception` in app code | review each; make sure every one is logged |
| Frontend tests | none (tsc + ESLint + build only) | gap for regressions in approval UIs |
| Model/runtime guardrails | qwen3 output cap and bounded schemas (7.2); GPU coordinator verified | good; extend caps to every model |

## Proposed Phase 8 work (priority order)
| ID | Item | Why |
|---|---|---|
| H-01 | Structured logging to rotating files (`backend/data/logs`), request IDs, job IDs, no confidential content in logs | diagnose problems on the workstation |
| H-02 | Production start scripts (PowerShell): backend without `--reload`, plus a health check; keep `--reload` for development only | prevent restarts that kill work |
| H-03 | Windows test run: a PowerShell script running the backend suite plus real FFmpeg 8.1 render tests (cards, labels, subtitles, all three frame formats) | close the Linux/Windows gap |
| H-04 | Text-layout QA (B-34): measure rendered card and label boxes against the frame; fail QA on overflow | the defect class found in 7.2 |
| H-05 | Storage report and retention: per-project disk usage, superseded renders, ComfyUI output duplicates; a human-confirmed clean-up that moves to a recycle folder (never deletes automatically) | disk growth |
| H-06 | Upload streaming and limits audit on every upload route; type sniffing | memory safety |
| H-07 | Review of the 11 broad exception handlers: log every one, and narrow where possible | silent failures |
| H-08 | Output caps and timeouts for every configured model and task (not only qwen3) | runaway generation |
| H-09 | Frontend smoke tests (Vitest + Testing Library) for approval gates, stage pipeline and Image Studio review | UI regressions |
| H-10 | Health dashboard additions: last errors, disk, GPU owner, engine versions | operator visibility |

Not proposed for Phase 8 unless requested: B-31/B-32/B-33 (quality features), B-24 (multi-user), B-18/B-19 (features), B-12 (Phase 9).

## Constraints carried forward
Human approval gates untouched; additive migrations only, with backup; no CUDA/PyTorch/ComfyUI upgrades; no silent installs or
downloads (H-09 needs npm dev dependencies, which require your approval); production assets and acceptance projects preserved.
