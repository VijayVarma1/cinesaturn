# CineForge AI Studio — Project Completion Master

Living document. Updated at the end of every phase. Last update: 2026-11-21 (Phase 1 closed, Phase 2 started).

## Status
| Phase | Status |
|---|---|
| 0 Audit | Done 2026-11-21 |
| 1 Close image generation | **Done** — see SPRINT_5_CLOSURE_REPORT.md; human decisions H-1..H-4 open |
| 2 Editing & assembly engine | In progress |
| 3 Audio | Not started |
| 4 Final rendering | Not started |
| 5 Automated QA | Not started |
| 6 Workflow expansion | Not started (3 workflows exist: ai_filmmaking, industrial_safety_lfi, product_explainer) |
| 7 LFI completion | Not started (structured_findings.py v0.2.0 preserved) |
| 8 Enterprise deployment | Not started |
| 9 End-to-end acceptance | Not started |

## Backlog (dependency order)
| ID | Item | Depends on |
|---|---|---|
| B-01 | Render backend interface + FFmpeg CLI implementation, discovery, health in Settings | FFmpeg on Windows (R-1) |
| B-02 | Stage sync: offer "bring stages up to date" from approved artifacts (human-triggered) | — |
| B-03 | Timeline model (versioned), generation from approved storyboard + approved images | — |
| B-04 | Timeline validation (missing/unapproved media, durations, transitions, formats) | B-03 |
| B-05 | Editing Studio UI: order, durations, transitions, motion, format, preview | B-03, B-04 |
| B-06 | Preview render job (low-res, async, progress, cancel) | B-01, B-03 |
| B-07 | Audio engine: tracks model, TTS provider interface (local), SRT import/export, mixing via FFmpeg | B-01 |
| B-08 | Final render queue: H.264/H.265, 1080p, formats, subtitles, WAV, disk checks, logs, output validation | B-01, B-07 |
| B-09 | QA engine: ffprobe/blackdetect/freezedetect/silencedetect/astats + timeline checks, report, human approval | B-08 |
| B-10 | Workflow expansion (6 more workflows as configuration) + Product Explainer end to end | B-03..B-09 |
| B-11 | LFI evidence chain (ingestion, evidence register, provenance, verification) using structured_findings | — |
| B-12 | Packaging evaluation (Tauri / portable), backups, health checks, upgrade/rollback | all |
| B-13 | End-to-end acceptance project | all |

## Requirements needing the user / IT
- **R-1 FFmpeg on Windows.** Not present on the machine. Not installed silently. Recommended (no admin):
  `conda install -n cineforge -c conda-forge ffmpeg`. Licensing: conda-forge's build includes GPL encoders
  (libx264/libx265) — fine for internal use; redistribution in an installer needs an LGPL build + NVENC/openh264
  for H.264 (Phase 8 review). The renderer also accepts an explicit `ffmpeg_path`.
- H-1..H-4 human creative decisions (closure report).

## Architecture decisions
- AD-1 Render engine is provider-independent: timelines reference assets, never ComfyUI. FFmpeg is one backend
  behind `RenderBackend`.
- AD-2 Timelines only accept **approved** assets of a **current approved** storyboard; rejected/candidate never used.
- AD-3 Every timeline edit creates a new version (history kept), like screenplays/storyboards.
- AD-4 GPU coordinator unchanged; FFmpeg CPU encoding (libx264) by default so rendering never competes for VRAM
  with ComfyUI/Ollama. NVENC is an option later, via the coordinator.

## Database migration history
0001 baseline · 0002 workflows · 0003 briefs/documents/jobs · 0004 director · 0005 screenplays ·
0006 storyboards · 0007 gpu_state + assets. Each migration runs after an automatic backup.

## Test record
| Date | Backend | Frontend |
|---|---|---|
| 2026-11-21 Phase 1 | 128 passed | tsc clean, eslint 0 errors (1 pre-existing warning) |

## Known defects / limitations
- Stage records lag approvals (B-02).
- Lighthouse Keeper identity lacks presentation (H-1).
- Vite production build is verified on Windows only (dev VM lacks the native rolldown binary).

## Continuation instructions
- Tests (dev VM): `PYTHONDONTWRITEBYTECODE=1 $HOME/cfenv12/bin/python -m pytest -p no:cacheprovider -p no:warnings -q`
- Windows: `conda activate cineforge`; backend `uvicorn main:app --reload --port 8000`; ComfyUI in `cineforge-ai`.
- Git from the VM: `git -c core.fileMode=false -c core.autocrlf=true -c user.name=studio-user -c user.email=…`
- Next task: see the first unfinished backlog item of the phase in progress.
