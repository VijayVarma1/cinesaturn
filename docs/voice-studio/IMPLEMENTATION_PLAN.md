# Voice Studio — implementation plan

Started 2026-12-09 on CineForge **0.19.0** (`master`, HEAD `3d86568`). Target version: **0.20.0**.

## 1. Repository audit (mandatory first action, 2026-12-09)
| Item | Finding |
|---|---|
| Branch / HEAD | `master`, `3d86568` "Validation record: Windows run 2 …" |
| Version | `APP_VERSION = "0.19.0"` (`backend/app/core/version.py`) |
| Working tree | clean; no stashes; no uncommitted work from any session |
| Other sessions | the 0.19.0 validation session (Claude-Session `…oWsBjGJFzXUXcjjBydE`) committed all its work (V-1…V-6). Its open items stay with it and are **not** touched here: Windows re-run of the backend suite after the V-5/V-6 test fixes, reviewer-threshold calibration (B-33), bundling onnxruntime/numpy in the installer (B-35). `docs/release/VALIDATION_0.19.0.md` says "in progress — not production-ready". |
| Phase 11 | still reopened (owner rejected #22); staged test 1 (#25, 0.18.2) was interrupted at the frame stage; not continued in this work |
| Backend | FastAPI + SQLAlchemy + Alembic (head `0013_document_search`), SQLite; jobs on `generation_jobs`; GPU coordinator `app/ai/gpu.py` (owners idle/text/image, measured release, `GPU_LOCK`) |
| Speech today | Windows SAPI and Piper providers (CPU) in `app/ai/providers/tts.py`; Audio Studio project voices in table `voice_profiles` (migration 0012) |
| AI engines | Ollama 0.40.18 (qwen3:14b, qwen2.5vl:7b, nomic-embed-text), ComfyUI 0.46.0 (SDXL, Wan2.2) |
| Backup | `production.service.create_backup` zips the DB + everything under `DATA_DIR`; restore tool `app/tools/restore_backup.py` |
| Packaging | Tauri 2 + PyInstaller, per-user NSIS; installed app data in `%LOCALAPPDATA%\CineForgeStudio` (system drive) |
| Standard / Production mode | `app/production/environment.py` (unchanged by this work) |
| Workstation (probe 2026-12-09) | RTX 3060 12 GB, driver 610.88 (CUDA ≤ 13), i9-12900K, 64 GB RAM, Windows 11 Pro, PS 5.1; **C: 28 GB free** → nothing may be cached on C:; G: 2.4 TB free; conda envs cineforge / cineforge-ai untouched |

### Baseline tests (before any change)
| Suite | Where | Result |
|---|---|---|
| Backend, 36 files | Linux VM (Py 3.12.16), file by file | **320 passed, 1 skipped, 0 failed** |
| Frontend (Vitest) | Linux copy (Node 22.13.1) | **5 files, 24 passed** |

## 2. Milestones (a commit at each)
| # | Milestone | Content |
|---|---|---|
| V0 | Audit and plan | this file, ARCHITECTURE, MODEL_EVALUATION, TEST_STRATEGY, DECISIONS |
| V1 | Runtime | isolated environments on the voice runtime folder, pinned packages, model download with checksums, licences, host probe |
| V2 | Benchmark | real inference: Maya 2 Native, Qwen3-TTS on identical references; ASR + speaker scoring; language matrix |
| V3 | Schema | migration `0014_voice_studio` (additive), models |
| V4 | Consent + profiles | consent manager, profile CRUD, versions, audit |
| V5 | Ingestion | upload + microphone takes, validation, originals kept, transcripts |
| V6 | Worker + adapters + GPU | worker process, engine adapters, coordinator owner "voice", runtime status |
| V7 | Text-to-Voice | segmentation, generation jobs, stitching, regeneration of one segment, post-processing, export |
| V8 | Library | browse/search/filter/sort/rename/export/delete, backup inclusion |
| V9 | Frontend | Voice Studio navigation: Profiles, Quick Voice Clone, Guided Voice Trainer, Text-to-Voice, Library, Runtime |
| V10 | Integration | project speakers → studio profiles (8 workflows), Audio/Editing Studio assets, outdated flags |
| V11 | Windows acceptance | real generation EN/HI/GU on the workstation, GPU handover with Ollama/ComfyUI, CPU mode, offline, backup |
| V12 | Documentation | INSTALLATION, USER_GUIDE, VOICE_TRAINER_GUIDE, PRIVACY_AND_CONSENT, TROUBLESHOOTING, notices, release notes |
| V13 | Report | PASS / FAIL / PARTIAL / NOT TESTED against the acceptance table |

## 3. Out of scope (stated, not hidden)
* Fine-tuning a model on a speaker's recordings: the trainer stores data in a layout a future fine-tune engine can
  read, but no training is implemented or claimed.
* Human listening validation: only the owner (or the speaker) can do it; it is recorded as NOT TESTED until done.
* Publishing or pushing a release.
