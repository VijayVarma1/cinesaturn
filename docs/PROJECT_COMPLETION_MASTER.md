# CineForge AI Studio — Project Completion Master

Living document. Updated at the end of every phase. Last update: 2026-11-28 (Phase 9 CLOSED on the workstation with v0.16.1; clean machine NOT VERIFIED; Phase 10 in progress).

## Status
| Phase | Status |
|---|---|
| 0 Audit | Done 2026-11-21 |
| 1 Close image generation | **Done** — see SPRINT_5_CLOSURE_REPORT.md; human decisions H-1..H-4 open |
| 2 Editing & assembly engine | **Backend done + live-verified; Editing Studio UI built** (B-03..B-06). Pending: user UI check |
| 3 Audio | **Done (v0.9.0)** — see PHASE_3_AUDIO_ENGINE.md. Live: speech generation; mixdown awaits human take approval |
| 4 Final rendering + QA | **Done (v0.10.0)** — see PHASE_4_RENDERING_AND_QA.md. Windows final render awaits human approvals H-5..H-7 |
| 5 Project management | **Done (v0.11.0)** — see PHASE_5_PROJECT_MANAGEMENT.md |
| 6 Industrial Safety LFI | **Done (v0.12.0)** — see PHASE_6_INDUSTRIAL_SAFETY_LFI.md, PHASE_6_TEST_REPORT.md |
| 7 Workflow expansion | **Done (v0.13.0)** — 8 active workflows; Product Explainer live end to end (9:16). See PHASE_7_WORKFLOW_EXPANSION.md, PHASE_7_TEST_REPORT.md |
| 7.1 Reference consistency (B-26) | **Done (v0.13.1)** — IP-Adapter Plus references, drift check; see PHASE_7_1_REFERENCE_CONSISTENCY.md, PHASE_7_1_TEST_REPORT.md |
| 7.2 Workflow acceptance testing | **Done (v0.13.2)** — all 5 new workflows live end to end (16:9, 1:1, 9:16), references, GPU stability; 11 defects fixed; see PHASE_7_2_ACCEPTANCE_TESTING.md, PHASE_7_2_TEST_REPORT.md |
| 7.3 Human production acceptance review | **Done** — all six acceptance films ACCEPTED by the operator (2026-11-21); see PHASE_7_3_HUMAN_REVIEW_REPORT.md, phase_7_3_human_review/ |
| 8 Hardening (H-01..H-10) | **Done (v0.14.0)** — logging, start scripts, Windows tests, text-fit QA, storage clean-up, streamed uploads, output caps, frontend tests, diagnostics; see PHASE_8_HARDENING.md, PHASE_8_TEST_REPORT.md. Operator: `npm install` + Windows test run |
| 9 Windows desktop deployment (B-12, B-30) | **In progress (v0.15.0)**: desktop runtime, safe upgrades, Standard/GPU modes, network policy, Tauri shell; installer and portable zip built on Windows; install/upgrade/uninstall and clean-machine tests pending. See PHASE_EXECUTION_REGISTER.md, ARCHITECTURE.md |
| 10 End-to-end production acceptance (B-13) | Not started |

## Backlog (dependency order)
| ID | Item | Depends on |
|---|---|---|
| B-01 | ✅ FFmpeg CLI backend, discovery, health (`/api/render/health`) | — |
| B-02 | Stage sync: offer "bring stages up to date" from approved artifacts (human-triggered) | — |
| B-03 | ✅ Versioned timelines from approved storyboard + approved images | — |
| B-04 | ✅ Timeline validation | B-03 |
| B-05 | ✅ Editing Studio UI (needs user visual check) | B-03, B-04 |
| B-06 | ✅ Preview renders (scene/film, progress, cancel, validation) | B-01, B-03 |
| B-07 | Audio engine: tracks model, TTS provider interface (local), SRT import/export, mixing via FFmpeg | B-01 |
| B-08 | Final render queue: H.264/H.265, 1080p, formats, subtitles, WAV, disk checks, logs, output validation | B-01, B-07 |
| B-09 | QA engine: ffprobe/blackdetect/freezedetect/silencedetect/astats + timeline checks, report, human approval | B-08 |
| B-10 | Workflow expansion (6 more workflows as configuration) + Product Explainer end to end | B-03..B-09 |
| B-11 | LFI evidence chain (ingestion, evidence register, provenance, verification) using structured_findings | — |
| B-12 | Packaging evaluation (Tauri / portable), backups, health checks, upgrade/rollback | all |
| B-13 | End-to-end acceptance project | all |
| B-14 | Sidebar 'Studio storage' card is a placeholder ("configured later") → real disk usage + free space (also needed for Phase 4 disk checks) | — |
| B-15 | ✅ `video_generation` optional per workflow (`skipped` status) until a video provider exists | — |
| B-16 | ✅ Native 9:16 / 1:1 images (spec 1.2 with composition guidance) | — |

## Requirements needing the user / IT
- **R-1 FFmpeg on Windows — RESOLVED.** FFmpeg 8.1 essentials (gyan.dev) found at C:\ffmpeg on PATH; libx264/libx265/NVENC available. Original note: Not installed silently. Recommended (no admin):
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
0006 storyboards · 0007 gpu_state + assets · 0008 timelines + render_jobs · 0009 voice_profiles + audio_mixes · 0010 lfi_evidence + lfi_discrepancies + lfi_outputs + document fingerprints. Phase 7 needed no migration (new status and configuration only). 0011 storyboards.spec_assembly (Phase 7.2: pins prompt assembly per storyboard). Each migration runs after an automatic backup.

## Test record
| Date | Backend | Frontend |
|---|---|---|
| 2026-11-21 Phase 1 | 128 passed | tsc clean, eslint 0 errors (1 pre-existing warning) |
| 2026-11-21 Phase 7.2 | 213 passed (dev VM) + 5 live acceptance films on Windows | unchanged (tsc clean) |
| 2026-11-21 Phase 7.1 | 195 passed (dev VM) + live A/B on Windows (1:1) | tsc clean, eslint 0 errors |
| 2026-11-21 Phase 7 | 184 passed (dev VM) + live Product Explainer end to end on Windows | tsc clean, eslint 0 errors |
| 2026-11-21 Phase 6 | 172 passed (dev VM) | tsc clean, eslint 0 errors |
| 2026-11-21 Phase 5 | 161 passed (dev VM); Windows: 160 passed + 1 expected skip (off-Windows SAPI check), FFmpeg 8.1 | tsc clean, eslint 0 errors; Windows `npm run build` OK |
| 2026-11-21 Phase 4 | 154 passed | tsc clean, eslint 0 errors |
| 2026-11-21 Phase 3 | 150 passed | tsc clean, eslint 0 errors |
| 2026-11-21 Phase 2 | 140 passed (incl. real FFmpeg renders in dev VM, FFmpeg 4.4) | tsc clean, eslint 0 errors |

## Known defects / limitations
- Stage records lag approvals (B-02).
- Lighthouse Keeper identity lacks presentation (H-1).
- Vite production build is verified on Windows only (dev VM lacks the native rolldown binary).
- Product/prop drift: reduced with references (mean consistency 25 → 72 live), not eliminated; whole-frame conditioning → B-29.
- No image-to-video provider; `video_generation` is optional and skipped.

## Continuation instructions
- Tests (dev VM): `PYTHONDONTWRITEBYTECODE=1 $HOME/cfenv12/bin/python -m pytest -p no:cacheprovider -p no:warnings -q`
- Windows: `conda activate cineforge`; backend `uvicorn main:app --reload --port 8000`; ComfyUI in `cineforge-ai`.
- Git from the VM: `git -c core.fileMode=false -c core.autocrlf=true -c user.name=studio-user -c user.email=…`
- Next task: see the first unfinished backlog item of the phase in progress.

## Phase 2 live evidence (Windows, FFmpeg 8.1, project 4)
- Timeline v2 generated from storyboard v1: 66 clips, 271.75 s, 0 errors, 0 warnings (v1 kept in history:
  blocked by a 1.0 s fade on a 1.0 s last shot -> fixed: generated fades fit the shot).
- Scene 1 preview: 7 clips, 35.25 s, 640x360 H.264, rendered in 2 s. Whole film: 66 clips, 271.75 s = expected,
  ~20 s, progress reported 0 -> 1.
- Defect found live and fixed: xfade after concat failed (timebase 1/1000000 vs 1/fps); settb after every join.
- 9:16 'fill' crops keep 23% of each 2.39:1 frame; centred crops cut the subject out -> per-clip focus + warning.
- UI: Editing Studio renders and navigates; the dev browser pane cannot call the API cross-origin, so the
  interactive UI check is done by the user.

## Next task
Phase 2 close-out after the user's UI check, then Phase 3 (audio): tracks model, local TTS provider interface,
SRT import/export, FFmpeg mixing, silence/clipping detection.

## Phase sequence note
From 2026-11-21 the phase numbering follows the second directive: 3 Audio · 4 Final rendering + QA · 5 Project management · 6 LFI · 7 Workflow expansion · 8 Hardening · 9 Windows deployment. Backlog and human gates: PROJECT_COMPLETION_BACKLOG.md. Audit: CINEFORGE_CONTINUATION_AUDIT.md.
