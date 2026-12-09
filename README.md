# CineForge AI Studio

A local-first AI filmmaking and video production studio for Windows.

CineForge takes a project from a creative brief to a finished, quality-checked film. Every step runs on your own
computer: concept, screenplay, storyboard, images, narration and music, editing, and rendering. A person approves the
work at each gate. Nothing is uploaded, there is no telemetry, and no cloud account is required.

It is a **general-purpose** studio. Industrial Safety LFI (learning from incidents) is one specialised workflow among
eight, not the purpose of the product.

**Version 0.16.1** (release candidate 2): Phases 0–9 are complete (Windows desktop deployment closed on the development workstation; the clean-machine test is still to be done). Phase 10, end-to-end production acceptance, is in progress.
See [Project status](#project-status).

---

## Contents

- [What it does](#what-it-does)
- [Workflows](#workflows)
- [How it fits together](#how-it-fits-together)
- [Project status](#project-status)
- [Requirements](#requirements)
- [Running for development](#running-for-development)
- [Building the Windows desktop app](#building-the-windows-desktop-app)
- [Installing and using the desktop app](#installing-and-using-the-desktop-app)
- [Tests](#tests)
- [Repository layout](#repository-layout)
- [Privacy and security](#privacy-and-security)
- [Documentation](#documentation)
- [Licensing](#licensing)

---

## What it does

| Stage | What happens | Engine (all local) |
|---|---|---|
| Creative brief | Goals, audience, tone, format (16:9, 9:16, 1:1) and source documents | built in |
| Story development / key messaging / learning design | AI Director proposes concepts from the brief; the user chooses one | Ollama (qwen3:14b) |
| Screenplay | Scene-by-scene script, versioned, reviewed and approved | Ollama |
| Characters & locations | Visual identities for characters, locations and props, with optional reference images | Ollama + reference images |
| Storyboard | Shot list with camera, lens, movement and duration | Ollama |
| Image generation | One frame per shot, with variants; reference images keep identities consistent; text cards drawn at exact frame size | ComfyUI (SDXL + IP-Adapter Plus), Pillow |
| Consistency check | Advisory comparison of each frame with its references | Ollama (qwen2.5vl:7b) |
| Video generation | Optional stage, skipped until a local video engine exists | — |
| Audio production | Narration takes per line, imported music and sound with licence records, mixdown | Windows SAPI, Piper or Voice Studio voices, FFmpeg |
| Voice Studio (shared, all workflows) | Authorised voice profiles with recorded consent, quick clone, guided recording, text-to-voice in English, Hindi and Gujarati (experimental), library, WAV/MP3 export | Maya 2 Native (optional local voice runtime), FFmpeg |
| Editing | Versioned timelines built only from approved assets, with validation and previews | FFmpeg |
| Quality review | Final render (H.264/H.265, subtitles, intro/outro cards) plus automatic QA, then human approval | FFmpeg + built in |
| Final export | Export package, studio backup | built in |

**Human approval gates.** Stages marked for approval cannot be passed until a person approves them. The application
never approves creative work by itself.

## Workflows

Eight active workflows, each defined as configuration in `backend/app/workflows/definitions/*.json`. They all share
the same engines:

| Workflow | Stages | Workflow-specific stages |
|---|---|---|
| AI Filmmaking | 11 | story development |
| Corporate Films | 11 | key messaging |
| Product Explainer | 11 | key messaging |
| Marketing & Promotional | 11 | key messaging |
| Education & Training | 11 | learning design |
| Documentaries | 11 | story development |
| Creative Storytelling | 11 | story development |
| Industrial Safety LFI | 15 | report ingestion, incident extraction, discrepancy review, evidence verification, learning narrative, factual review |

New workflows are added as configuration, plus a separate domain module where they need one. Shared engines are
never copied per workflow.

## How it fits together

```
React + TypeScript UI ──HTTP, 127.0.0.1 only──▶ FastAPI service ──▶ SQLite database + media folders
 (browser in development,                       │
  Tauri window in the desktop app)              ├──▶ Ollama   (optional; local text and vision models)
                                                ├──▶ ComfyUI  (optional; local image generation on the GPU)
                                                ├──▶ Windows SAPI / Piper (speech)
                                                └──▶ FFmpeg   (rendering and QA; an approved copy, not bundled)
```

A GPU coordinator makes sure the text models and the image models never hold the GPU at the same time.
Full details are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Project status

| Phase | Status |
|---|---|
| 0–7 | Done: foundation, briefs, AI Director, screenplay, storyboard, images, audio, editing, final rendering and QA, project management, Industrial Safety LFI, workflow expansion to eight workflows |
| 7.1–7.3 | Done: reference consistency, workflow acceptance testing, and human review. Six acceptance films were accepted by the operator on 2026-11-21. |
| 8 Hardening | Done (v0.14.0): logging, start scripts, Windows tests, text-fit QA, storage clean-up, streamed uploads, output limits, frontend tests, diagnostics |
| 9 Windows desktop deployment | **Final checks (v0.16.0 RC1).** Verified on the workstation: install, launch, backup, single instance, clean shutdown, uninstall keeps data, reinstall, in-place upgrade, portable. Pending: clean Windows 11 machine, packaged restore console check, licence and code-signing decisions. |
| 10 End-to-end production acceptance | Not started |

The phase-by-phase register, with acceptance criteria and evidence, is in
[docs/PHASE_EXECUTION_REGISTER.md](docs/PHASE_EXECUTION_REGISTER.md).

## Requirements

**End users (desktop app)**

- Windows 11, which includes the WebView2 runtime. No administrator rights are needed.
- No Python, Node.js, conda or Git.
- **FFmpeg**: an approved copy, not bundled. Set its path in *Settings → Renderer (FFmpeg)*.
- Optional: **Ollama**, for AI Director, screenplay, storyboard and LFI extraction.
- Optional: **ComfyUI** on an NVIDIA GPU with about 8 GB of VRAM or more, for image generation.

Without a suitable GPU the app runs in **Standard Mode**. Projects, documents, editing, narration, rendering, export
and backups all still work. *Settings → Operating mode* lists which features need an optional runtime.

**Development**

- conda environments `cineforge` (backend, Python 3.12) and `cineforge-ai` (ComfyUI)
- Node.js 22.13 or newer
- FFmpeg

The development workstation uses an RTX 3060 12 GB, FFmpeg 8.1 and Ollama with `qwen3:14b` and `qwen2.5vl:7b`.

## Running for development

```powershell
.\scripts\windows\start-backend.ps1 -Dev     # FastAPI on port 8000 (reloads on code changes)
.\scripts\windows\start-frontend.ps1         # Vite on port 5174 -> open http://localhost:5174
.\scripts\windows\start-comfyui.ps1          # optional image engine on port 8188
.\scripts\windows\check-health.ps1           # service, engines, GPU, disk, recent failures
```

Avoid editing backend `.py` files while a long job (generation or rendering) is running. The `-Dev` reload restarts the
service and stops background work.

## Building the Windows desktop app

These scripts run on the **build machine** only. Toolchains go to `G:\toolchains`, and nothing is installed
system-wide.

```powershell
.\scripts\windows\build\setup-build-tools.ps1   # once: Rust (rustup) + a separate packaging environment (PyInstaller)
.\scripts\windows\build\build-backend.ps1       # packaged service, DLL check, smoke test
.\scripts\windows\build\build-desktop.ps1       # stop the Vite dev server first; installer + portable zip
```

The output goes to `release\<version>\`, which git ignores:

- `CineForge-AI-Studio_<version>_x64-setup.exe`: per-user installer
- `CineForge-AI-Studio_<version>_x64-portable.zip`: unzip anywhere; the data stays beside the program
- `SHA256SUMS.txt`

## Installing and using the desktop app

1. Run `CineForge-AI-Studio_<version>_x64-setup.exe`. It installs for the current user, with no administrator prompt.
2. Start **CineForge AI Studio**. A start-up window appears while the local service starts.
3. Data is kept in `%LOCALAPPDATA%\CineForgeStudio`, in the folders `database`, `data`, `backups`, `config`, `temp` and
   `runtime`. To move it to another drive, close the app and run
   `cineforge-backend relocate --to D:\CineForgeData`. The program is in the `backend` folder of the installation.
   Every file is copied and verified, and the old folder is kept.
4. Uninstalling removes the program only. **Projects and data are never deleted.**

## Tests

```powershell
.\scripts\windows\run-tests.ps1               # backend suite with real FFmpeg, Windows fonts and SAPI
.\scripts\windows\run-tests.ps1 -RenderOnly   # rendering tests (cards, labels, subtitles; 16:9, 9:16, 1:1)
.\scripts\windows\run-tests.ps1 -Frontend     # frontend component tests (Vitest)
```

Results on 2026-11-28:
- Backend: 245 passed across 26 test files.
- Frontend: TypeScript clean, 15 Vitest tests passed, ESLint 0 errors and 1 pre-existing warning.

The tests use a temporary folder for the database, media and settings. They never touch your projects.

## Repository layout

```
backend/
  main.py                   FastAPI application: routers, request IDs, host and CORS checks, start-up
  cineforge_desktop.py      launcher for the packaged desktop service
  app/
    core/                   configuration, database, safe migrations, logging, uploads, version
    workflows/              workflow registry, stages, approval conditions, hooks, definitions/*.json
    ai/                     provider registry, Ollama / ComfyUI / speech providers, job runner, GPU coordinator
    creative_briefs/ director/ screenplay/ storyboard/ images/ audio/ editing/   shared engines
    production/             storage, backups, clean-up, diagnostics, operating mode, network policy
    lfi/                    Industrial Safety LFI domain module
    services/               document ingestion (shared) and the LFI extraction engines (incident parser,
                            findings, discrepancy engine, structured_findings v0.2.0)
    api/                    HTTP routers (122 routes)
    models/ schemas/ tools/
  migrations/               Alembic migrations 0001–0011 (additive only)
  config/ai_providers.json  providers, models, task routing, output limits
  packaging/                PyInstaller spec
  tests/                    pytest suite
  tools/acceptance/         acceptance-test runner and scenarios
frontend/
  src/pages/                Projects, Workflows, Screenplay, Storyboard, Image, Audio, Editing, Asset Library,
                            Production, LFI workspace, Settings (the AI Director is src/AIDirector.tsx)
  src/components/           stage pipeline, brief editor, documents, final render, Settings panels
  src-tauri/                Tauri 2 desktop shell (Rust)
scripts/windows/            start, health and test scripts; build/ for packaging
scripts/release/            third-party notices generator
docs/                       architecture, phase reports, execution register, release documents
ai-engine/                  ComfyUI, custom nodes and models (git-ignored; large files stay on G:)
```

## Privacy and security

- **Local by default.** AI runtimes run on this computer. A remote provider must be configured and explicitly
  allowed, and offline mode refuses one even then.
- **No telemetry, no update checks, no external fonts or scripts.** *Settings → Network and privacy* lists every
  connection.
- **Loopback only.** The service listens on `127.0.0.1`. The desktop build also rejects foreign Host headers
  (protection against DNS rebinding).
- **Logs contain no content.** There are no prompts, scripts, incident narratives or document text: only request IDs,
  paths and safe error codes.
- **Safe upgrades.** The database is backed up and the backup verified before any schema change. A failed or
  interrupted upgrade is rolled back automatically, and nothing is deleted.
- **Uploads** are streamed to disk with size limits and checked by their content, not their extension.

## Documentation

| Document | Contents |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System architecture, engines, data model, desktop runtime, known technical debt |
| [docs/PHASE_EXECUTION_REGISTER.md](docs/PHASE_EXECUTION_REGISTER.md) | Phase 9 onward: implementation, acceptance criteria, evidence |
| [docs/PROJECT_COMPLETION_MASTER.md](docs/PROJECT_COMPLETION_MASTER.md) | Phase history, backlog, architecture decisions, test record |
| [docs/PROJECT_COMPLETION_BACKLOG.md](docs/PROJECT_COMPLETION_BACKLOG.md) | Backlog and human decisions |
| [docs/PHASE_8_HARDENING.md](docs/PHASE_8_HARDENING.md), [docs/PHASE_8_TEST_REPORT.md](docs/PHASE_8_TEST_REPORT.md) | Hardening and its Windows results |
| [docs/release/INSTALLATION_AND_DEPLOYMENT.md](docs/release/INSTALLATION_AND_DEPLOYMENT.md) | Install, upgrade, uninstall, portable, IT deployment, storage, GPU modes, command line |
| [docs/release/USER_GUIDE.md](docs/release/USER_GUIDE.md) | Working through a project, stage by stage |
| [docs/release/BACKUP_RESTORE_UPGRADE.md](docs/release/BACKUP_RESTORE_UPGRADE.md) | Automatic protection, studio backups, restore, rollback |
| [docs/release/SECURITY_AND_PRIVACY.md](docs/release/SECURITY_AND_PRIVACY.md) | Every network connection, offline mode, local-service protection, logs |
| [docs/release/TROUBLESHOOTING.md](docs/release/TROUBLESHOOTING.md) | Symptoms, causes and fixes |
| [docs/release/RELEASE_NOTES.md](docs/release/RELEASE_NOTES.md) | Release notes and known limitations |
| [docs/voice-studio/README.md](docs/voice-studio/README.md) | Voice Studio: user guide, consent and privacy, installation, model evaluation, architecture |
| [docs/release/CLEAN_MACHINE_ACCEPTANCE.md](docs/release/CLEAN_MACHINE_ACCEPTANCE.md) | Clean Windows 11 test procedure |
| [docs/release/LICENSING_REVIEW.md](docs/release/LICENSING_REVIEW.md) | What is and is not redistributed, and why |
| [docs/release/THIRD_PARTY_NOTICES.md](docs/release/THIRD_PARTY_NOTICES.md) | Licences of the bundled components |
| [docs/PHASE_9_TEST_REPORT.md](docs/PHASE_9_TEST_REPORT.md) | Windows build and installed-app test results |
| `docs/PHASE_*`, `docs/SPRINT_*`, `docs/phase_7_3_human_review/` | Earlier phase, sprint and review records |

## Licensing

- **Third-party components:** see [docs/release/THIRD_PARTY_NOTICES.md](docs/release/THIRD_PARTY_NOTICES.md).
- **Not bundled:** FFmpeg (GPL builds), ComfyUI and ComfyUI_IPAdapter_plus (GPL-3.0), Ollama, and all AI model weights.
  Each is installed separately under its own licence.
- **CineForge itself:** proprietary, all rights reserved. No open-source licence is granted (owner decision,
  2026-11-28). The owner distributes it for use inside and outside the organisation. Third-party notices are
  included with every copy, as their licences require.
