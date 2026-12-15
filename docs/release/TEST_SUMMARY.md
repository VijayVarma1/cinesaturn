# Cinesaturn 1.0.0 — acceptance test summary

_Public summary of the 1.0.0 acceptance (built under the working name CineForge AI Studio). Results are unchanged; machine-specific details, private paths and private evidence locations were removed._

Reference workstation: Windows 11 (10.0.26300), NVIDIA RTX 3060 12 GB, a standard (non-administrator) Windows user,
2026-12-09. Statuses: PASS / FAIL / PARTIAL / NOT TESTED. Raw evidence (logs, screenshots) is kept in the maintainers' private records. Real-inference runs use licensed
synthetic reference voices (Maya 2 Native built-ins); no real person's voice was used. No run wrote to the real
installation's storage except the documented Voice Studio runtime-folder setting.

## 1. Release and installation
| Check | Status | Evidence |
|---|---|---|
| Installer build (NSIS, per user) | PASS | `CineForge-AI-Studio_1.0.0_x64-setup.exe`, 31.9 MB (rebuilt 2026-12-09 18:48 with the ComfyUI lifecycle; sections 1–7 were measured on the earlier build) |
| Portable build | PASS | `CineForge-AI-Studio_1.0.0_x64-portable.zip`, 40.9 MB |
| Checksums, release manifest, notices, release notes | PASS | `SHA256SUMS.txt` all match; `RELEASE_MANIFEST.json` version 1.0.0, schema 0014 |
| Installer metadata | PASS | ProductName "CineForge AI Studio", ProductVersion/FileVersion 1.0.0 |
| Model weights not in the installer | PASS | sizes above; not-bundled list in the manifest |
| Old 0.18.2 app removed before installing | PASS | its own uninstaller (`/S`), registry entry removed |
| Data directory clean before installation | PASS | storage root empty |
| Installation (standard user, no elevation) | PASS | installer exit 0; `%LOCALAPPDATA%\CineForge AI Studio`; uninstall entry 1.0.0; Start menu and desktop shortcuts |
| Installed program version | PASS | desktop 1.0.0; `cineforge-backend version` 1.0.0 |

## 2. Installed application on its real storage root (a data drive)
| Check | Status | Evidence |
|---|---|---|
| Launches; backend health reports 1.0.0 | PASS | healthy, schema `0014_voice_studio` |
| About line shows 1.0.0 | PASS | window footer "CineForge AI Studio · Version 1.0.0" (checked in the window) |
| Database initialises cleanly | PASS | new `database\cineforge.db`; only `alembic_version`, `gpu_state` and the empty FTS index have rows |
| Eight workflows appear | PASS | AI Filmmaking … Product Explainer (API and Workflow Library page) |
| Voice Studio appears; empty profiles; empty Audio Library | PASS | API counts 0; Voice Studio pages "Profiles (0)", "No generated audio yet" |
| Empty projects (incl. archived), assets, backups | PASS | all 0 (first live check reported a FAIL that was a bug in the check — it counted the keys of the asset-library response; corrected and re-run after restart: PASS) |
| No old generated films or images | PASS | 0 media files under `data\` |
| Storage paths | PASS | every location under the storage root; voice data in `<storage root>\data\voice_studio` |
| Voice model runtime discoverable | PASS | runtime folder set to `…\ai-engine\voice`; Maya 2 Native and Qwen3-TTS installed; offered EN/HI *supported*, GU *experimental* |
| Ollama integration | PASS | online |
| ComfyUI integration | PASS (configured) | offline until started; real use in section 5 |
| Operating mode | PASS | GPU Production Mode (RTX 3060, 12288 MiB) |
| Single instance | PASS | second launch: 1 desktop and 1 service process |
| Shutdown | PASS | closing the window leaves no process; `runtime.json` removed |
| Restart; configuration persists | PASS | starts again; voice runtime folder kept; libraries still empty |

## 3. Installed service on an isolated storage root (`v1_installed_check.py`)
Same installed binaries, started with `--home` on a test root, so the real installation stays empty.
| Check | Status | Evidence |
|---|---|---|
| Fresh database with empty libraries | PASS | 0 projects, profiles, audio, assets |
| Storage root | PASS | the test root (first run reported FAIL because the check compared escaped JSON; corrected and re-run: PASS) |
| A new project in each of the eight workflows | PASS | 11 stages each, 15 for Industrial Safety LFI |
| Consent enforcement | PASS | without consent: prepare reference 403, generate 403 |
| Quick clone EN/HI/GU | PASS | consent 201; references 201 ×3 |
| English generation | PASS | 4.9 s audio (first call includes engine start) |
| Hindi generation | PASS | 4.6 s audio |
| Gujarati generation (experimental) | PASS (machine) | 6.6 s audio; language stays *experimental* |
| WAV export / MP3 export | PASS | RIFF 468 kB / MP3 119 kB to a chosen folder |
| Audio Library | PASS | 3 items |
| Guided Voice Trainer available | PASS | trainer scripts served |
| Studio voice saved to a project (Audio Studio) | PASS | 201 |
| Restart persistence | PASS | 8 projects, 1 profile, 3 audio items, runtime setting |
| Fresh studio backup, SHA-256 verified | PASS | 23 files, 0 mismatches |
| Restore into an isolated environment | PASS | `cineforge-backend --home <other> restore --apply`: every file verified |
| Restored projects and voice profile | PASS | 8 projects, 1 profile |
| File hashes after restore | PASS | 19 voice files, 0 mismatches |
| Restored profile usable | PASS | real Gujarati generation |
| Portable build (unpacked to a new folder) | PASS | health 1.0.0; usable without the runtime; runtime discovery; real generation; voice data relocation; engine stops with the service; restart |

## 4. Filmmaking pipeline (1.0.0 source, dedicated test project and database)
| Check | Status | Evidence |
|---|---|---|
| Speakers → studio voices; 6/6 lines in real Maya voices | PASS | test log |
| Narration and dialogue tracks; positioning; segment replacement | PASS | |
| Timeline lengthened for real speech (new version) | PASS | 120.0 → 156.7 s |
| Mix render and approval; final render; audio integrity | PASS | film 158.75 s, mix 156.69 s, QA errors none |
| Timeline and mix persist after restart | PASS | |
| Story, storyboard and frames in this run | note | deterministic fixtures; real image and video generation in section 5 |

## 5. GPU, image and video (real engines)
| Check | Status | Evidence |
|---|---|---|
| Maya voice → release (VRAM measured) | PASS | 10215 → 2565 MiB |
| Real ComfyUI SDXL image (Juggernaut XL, 832×480, 20 steps) | PASS | 50.7 s, 9272 MiB |
| ComfyUI release | PASS | → 2648 MiB, owner idle |
| Maya again, second segment | PASS | 49.2 s incl. engine start |
| Ollama handover voice → text → voice | PASS | qwen3:14b loaded only while text owned the GPU |
| Queued job waits for the GPU lock | PASS | 8.8 s |
| Real video: Wan 2.2 TI2V 5B movement clip from the new test image | PASS | 10.9 min, peak 12068 MiB, `motion_00001_.mp4` (feasibility tool path, outside the coordinator; it unloads Ollama first) |
| Video and image through the app's Image/Video Studio with an approved storyboard | PARTIAL | automated tests with a fake ComfyUI; not run with real engines in this acceptance |
| Lip-sync (Wan 2.2 S2V) | NOT TESTED | |
| Real LLM generation of brief → concept → screenplay → storyboard | NOT TESTED | covered by automated tests with deterministic engines; Ollama itself verified online |
| First attempt of the GPU stage | note | ComfyUI did not start (`conda run` failed transiently in that launcher run; the backend suite failed the same way at the same time); re-run with ComfyUI output logged: PASS |

## 6. Regression
| Suite | Status | Evidence |
|---|---|---|
| Backend (Windows, PS 5.1, conda `cineforge`, FFmpeg 8.1) | PASS | 337 passed, 1 skipped , includes the new version-consistency tests |
| Frontend (Vitest) | PASS | 34 passed (7 files); tsc clean |
| Tests weakened | none | changes: version test added; an old-version literal in a fixture updated |

## 8. Automatic ComfyUI lifecycle (added to 1.0.0 on 2026-12-09)
Real ComfyUI (`ai-engine\ComfyUI`, conda environment `cineforge-ai`) with a real CineForge service on throw-away
storage roots (`backend/tools/comfyui_lifecycle_check.py`; evidence in the maintainers' records).
| Check | Development (uvicorn) | Desktop launcher from source | Packaged backend (rebuilt 1.0.0) |
|---|---|---|---|
| ComfyUI offline -> started automatically; service usable while it starts (Voice Studio answers) | PASS (9.2 s) | PASS (9.2 s) | PASS (9.2 s) |
| Readiness via `/system_stats`; image engine health "online", managed | PASS | PASS | PASS |
| GPU handover with the managed ComfyUI (Ollama text job, measured) | PASS | PASS | PASS |
| Closing CineForge stops its own ComfyUI, no orphaned Python | PASS (graceful shutdown logged) | PASS | PASS |
| Restart starts ComfyUI again | PASS | PASS | PASS |
| Service killed without shutdown -> ComfyUI ended (Job Object) | n/a | PASS | PASS |
| External ComfyUI reused, no second instance; not stopped by Stop or by closing | PASS | PASS | PASS |
| Broken ComfyUI folder -> "exited during start-up (exit code 3)" with the log lines | PASS | PASS | PASS |
| Nothing left running at the end | PASS | PASS | PASS |

Also: the real Maya -> SDXL image -> ComfyUI release -> Maya -> Ollama handover and queue test passed against a
CineForge-managed ComfyUI (packaged backend, identical code built as 1.0.1 before the owner decided to keep 1.0.0). Killing the owner's development server ended its managed ComfyUI as well. Suites after the change: backend **350 passed, 1 skipped** (13 new lifecycle tests);
frontend **40 passed** (6 new); tsc clean; eslint 0 errors.

| Not tested | Status |
|---|---|
| Installed application reinstalled with the new build (owner-approved), ComfyUI folder set | PASS — installer exit 0, checksum matches, data kept (1 project), service healthy 1.0.0, ComfyUI started automatically (managed, 7.9 s, `cineforge-ai` environment); Image Studio window shows "ComfyUI: Online · 0.46.0 · started by CineForge" |
| Closing the desktop window stops its ComfyUI | NOT TESTED in the window (owner declined the window close/restart test); the same packaged backend's shutdown, restart and killed-service cases passed above, and the Tauri shell only stops that backend |

## 7. Not tested / limitations
| Item | Status |
|---|---|
| Human listening (EN, HI, GU) | NOT TESTED — Gujarati stays experimental |
| Guided Voice Trainer with a real microphone | NOT TESTED |
| App-level storage relocation (`relocate`) on the real installation | PARTIAL — unit-tested; not run on the real installation (it would move the saved location); voice data relocation tested for real |
| Clean standard-user machine | NOT TESTED |
| Code signing | not signed |

**Verdict.** CineForge AI Studio 1.0.0 is installed and verified on this workstation. Machine-verifiable criteria pass.
Human listening, real-microphone use and a clean-machine test remain open and are listed as limitations.

## Later test runs

After 1.0.0 features were added (Poster & Banner Studio, glass appearance, About menu, storage recommendations), the automated suites were run again on 2026-12-16: backend 464 passed, 1 skipped; frontend 157 passed. A clean-machine installation test on a second computer has **not** been recorded yet.
