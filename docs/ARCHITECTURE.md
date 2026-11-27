# CineForge AI Studio — Architecture

Version 0.15.0 · Reviewed 2026-11-28 against commit `cb463d1` and the current code · Audience: developers, IT, reviewers

This document describes how CineForge is built and why. For setup see the [README](../README.md); for the history
of each decision see the phase reports in `docs/`.

---

## 1. Principles

| Principle | What it means in the code |
|---|---|
| **General-purpose studio** | Workflows are configuration over shared engines. No engine is duplicated per workflow; domain logic (LFI) is kept out of the shared engines. |
| **Local-first** | Every runtime runs on the user's computer. Remote providers are refused unless configured and explicitly allowed; offline mode refuses them even then. |
| **Human in charge** | Creative stages end with an approval gate. The software proposes; a person decides. |
| **Nothing is lost** | Screenplays, storyboards and timelines are versioned; migrations are additive; upgrades are preceded by a verified backup; clean-up moves to a recycle folder and never deletes. |
| **Honest automation** | QA and consistency checks are advisory evidence for the reviewer, never a substitute for approval. |
| **One GPU owner** | Text models and image models never hold the GPU at the same time. |

## 2. System overview

```mermaid
flowchart LR
    subgraph Desktop["Desktop app (Windows)"]
        UI["React + TypeScript UI<br/>Tauri 2 window (WebView2)"]
        Shell["Tauri shell (Rust)<br/>starts / stops the service"]
    end
    subgraph Service["Local service: cineforge-backend (FastAPI)<br/>127.0.0.1:38100-38149 (dev: :8000)"]
        API["HTTP API, 122 routes<br/>request IDs, host allow-list, CORS"]
        Engines["Shared engines (section 3)"]
        LFI["LFI domain module (section 3.1)"]
        DB[("SQLite<br/>cineforge.db")]
        Media[("Media folders<br/>images, audio, renders, documents, logs")]
    end
    subgraph Runtimes["Optional local runtimes (not bundled)"]
        Ollama["Ollama :11434<br/>qwen3:14b, qwen2.5vl:7b"]
        Comfy["ComfyUI :8188<br/>Juggernaut XL (SDXL) + IP-Adapter Plus"]
        Speech["Windows SAPI / Piper"]
        FFmpeg["FFmpeg (approved copy)"]
    end
    Shell -- "spawn, stdin 'shutdown', parent-PID watch" --> Service
    UI -- "HTTP (loopback)" --> API
    API --> Engines
    API --> LFI
    LFI --> Engines
    Engines --> DB
    Engines --> Media
    Engines --> Ollama
    Engines --> Comfy
    Engines --> Speech
    Engines --> FFmpeg
```

In development the same UI runs in a browser (Vite, port 5174) against `uvicorn main:app` on port 8000. The engines
are identical; only the way the service is started differs.

## 3. Shared engines

| Engine | Code | Responsibility |
|---|---|---|
| Project management | `app/services/project_service.py`, `app/api/projects.py`, `app/production/` | Projects, archive, duplicate, history, export, studio backups |
| Workflow registry and orchestration | `app/workflows/` (`registry`, `stages`, `conditions`, `hooks`, `service`) | Loads `definitions/*.json`; stage state machine, exit conditions, approval gates, stage sync, domain hooks |
| Creative brief | `app/creative_briefs/`, `app/api/briefs.py` | Brief fields per workflow, format and aspect ratio |
| Documents | `app/services/document_ingestion.py`, `app/api/project_documents.py` | PDF/DOCX ingestion with signature checks (shared, used by LFI and other workflows) |
| AI Director | `app/director/` | Concept options from the brief (structured JSON) |
| Screenplay | `app/screenplay/` | Scene-by-scene generation, revision notes, versions |
| Storyboard and shot planning | `app/storyboard/` | Scenes, shots, visual identities (character / location / prop); image-spec assembly pinned per storyboard (`legacy`, 1.2 native, 1.3 style-led) |
| Character and location consistency | `app/images/references.py`, `app/images/drift.py` | Reference images, IP-Adapter conditioning, advisory drift check with the vision model |
| Asset library | `app/models/gpu_asset.py` (`assets`), `app/api/images.py` | Every generated or imported asset, with SHA-256, status (candidate / approved / rejected), spec and generation record |
| Image generation | `app/images/service.py`, `app/images/text_cards.py`, `app/ai/providers/comfyui.py` | ComfyUI workflows, variants, text cards at native frame size |
| Video generation | — | Optional stage, `skipped` until a local video provider exists (B-15) |
| Audio and narration | `app/audio/service.py`, `app/audio/mix.py` | Narration takes per screenplay line, imports with licence basis, mixdown |
| Editing and assembly | `app/editing/timeline.py` | Versioned timelines from approved assets only, validation |
| Rendering | `app/editing/render.py`, `final.py`, `ffmpeg.py` | Previews and final renders; cards, labels, subtitles; FFmpeg behind a renderer interface |
| QA and approvals | `app/editing/final.py` (`production_qa`), workflow approval gates | Black frames, freezes, silence, loudness, duration, frame rate, "text fits the frame", then human approval |
| Model and runtime management | `app/ai/` (`registry`, `jobs`, `gpu`, `runtime`, `providers/`) | Provider registry, task routing, job runner, GPU coordinator, output limits |
| System | `app/production/environment.py`, `diagnostics.py`, `cleanup.py`, `app/api/system.py` | Operating mode, storage report, network policy, diagnostics, storage clean-up |

### 3.1 Industrial Safety LFI domain module

| Part | Code |
|---|---|
| LFI service, evidence register, discrepancy analysis, document register, extraction orchestration | `app/lfi/` (`service`, `extraction`, `discrepancies`, `documents`) |
| LFI extraction engines used by `app/lfi/` | `app/services/incident_report_parser.py`, `incident_report_pipeline.py`, `incident_fields.py`, `incident_findings.py`, `discrepancy_engine.py`, `structured_findings.py` (v0.2.0, preserved) |
| Schemas | `app/schemas/incident.py`, `app/schemas/evidence.py` |
| API | `app/api/lfi.py`; legacy upload route `POST /api/incidents/upload` (`app/api/incident_documents.py`) |
| UI | `frontend/src/pages/LfiWorkspace.tsx` |
| Workflow | `industrial_safety_lfi.json` (15 stages) |

**Separation.** The workflow layer calls LFI code only through named hooks and exit conditions
(`app/workflows/hooks.py`, `conditions.py`). These are imported lazily, and only when a workflow definition asks for
them. The shared engines (director, screenplay, storyboard, images, audio, editing) never import LFI code. Two shared
paths touch it:

- Project-document upload (`app/api/project_documents.py`) calls the LFI document register after saving a file. The
  import is lazy, and the upload never fails because of it.
- The shared upload helpers (chunk size, upload folder, file-signature check) live in the LFI-named
  `app/api/incident_documents.py`.

The LFI extraction engines physically live in `app/services/`, which is history from the original v0.2 incident
tool. Section 13 proposes the tidy-up.

## 4. Workflow model

```mermaid
flowchart LR
    B[Creative brief] --> SD["Story development /<br/>key messaging /<br/>learning design"] --> S[Screenplay] --> C[Characters and locations]
    C --> SB[Storyboard] --> I[Image generation] --> V["Video generation<br/>(optional, skipped)"] --> A[Audio production]
    A --> E[Editing] --> Q[Quality review] --> X[Final export]
```

- **Standard workflows (11 stages).** Approval gates: creative brief, story development / key messaging / learning
  design, screenplay, storyboard, quality review. The other stages complete when their exit conditions are met,
  and those conditions depend on approved assets. For example, every shot needs an approved image, and every
  narration line needs an approved take.
- **Industrial Safety LFI (15 stages).** Report ingestion, incident extraction, discrepancy review ✓, evidence
  verification ✓, creative brief ✓, learning narrative ✓, screenplay ✓, storyboard ✓, image generation, video generation
  (optional), audio production, editing, factual review ✓, quality review ✓, final export (✓ = approval gate).
- **Status model:** `not_started → in_progress → in_review → approved` (or `completed` for stages without a gate,
  `skipped` for optional ones). Reopening a stage marks the later stages that have started as `needs_revision`.
- A stage starts only when all earlier stages are done. Exit conditions are computed from real artefacts and shown
  as a checklist.

## 5. Data model and storage

**Database.** SQLite via SQLAlchemy 2. Schema managed by Alembic migrations `0001`–`0011`, additive only.

| Migration | Tables |
|---|---|
| 0001 baseline, 0002 workflows | `projects`, `project_stages` |
| 0003 briefs, documents, jobs | `project_briefs`, `project_documents`, `generation_jobs` |
| 0004 director | `director_outputs` |
| 0005 screenplays | `screenplays`, `screenplay_scenes` |
| 0006 storyboards (+ 0011 `spec_assembly`) | `storyboards`, `storyboard_scenes`, `visual_identities` |
| 0007 GPU and assets | `gpu_state`, `assets` |
| 0008 timelines and renders | `timelines`, `render_jobs` |
| 0009 audio | `voice_profiles`, `audio_mixes` |
| 0010 LFI | `lfi_evidence`, `lfi_discrepancies`, `lfi_outputs` (+ document fingerprints) |

**Files.** Media are stored under the data folder and referenced by relative path plus SHA-256. A render never uses a
file that has changed since it was approved.

**Desktop storage root.** All data lives under one root, resolved in this order: `--home` → `CINEFORGE_HOME` →
portable (`portable.flag`) → saved location → `%LOCALAPPDATA%\CineForgeStudio`.

```
<root>\
  database\cineforge.db     SQLite
  data\                     images, audio, renders, documents; logs\cineforge.log
  backups\                  pre-upgrade backups, studio backups, upgrade_reports\
  config\                   ai_providers.json, render.json (FFmpeg path), audio.json   (user-editable; never overwritten)
  temp\                     the app's own temporary files (older than 24 h removed at start)
  runtime\                  backend.lock (one service per root), runtime.json (port, pid)
  settings.json             mode (auto | standard | gpu), offline, preferred port, models folder
```

`cineforge-backend relocate --to <folder>` copies every file, verifies its SHA-256, switches the saved location and
keeps the old folder. In development the same settings come from environment variables and default to `backend\`.

## 6. AI runtime and GPU coordinator

**Configuration** (`config/ai_providers.json`):

- **Providers.** `ollama` and `comfyui` are on. `windows_sapi` and `piper` handle speech. `lmstudio` and `llamacpp`
  (OpenAI-compatible) are present but off.
- **Models.** `qwen3-14b` (text, structured output), `qwen2.5vl-7b` (vision), `juggernaut-xl` (SDXL image, with the
  IP-Adapter reference settings), `sapi` and `piper`.
- **Task routing.** `creative_concept`, `production_plan`, `screenplay`, `storyboard`, `visual_identity`,
  `lfi_evidence`, `lfi_narrative` and `diagnostic` go to qwen3-14b. `image_understanding` and
  `document_understanding` go to qwen2.5vl-7b. `storyboard_image` goes to juggernaut-xl, and `speech` to SAPI.

**Rules:**

- **Locality.** A `local` provider must point at a loopback address. A `remote` provider needs
  `allow_remote_providers`, and offline mode refuses it even then.
- **Bounded generation.** Every Ollama request carries `num_predict` (from the config, else `num_ctx`). Structured
  outputs use schemas whose arrays have a `maxItems` limit. Together these prevent runaway generations.
- **Job runner** (`app/ai/jobs.py`). Jobs run in the background with fallbacks for unavailable providers. Outcomes are
  logged with safe error codes, and interrupted jobs are recovered at start-up.
- **GPU coordinator** (`app/ai/gpu.py`). There is one owner state: `idle`, `text`, `image`, `releasing` or
  `recovery_required`. It is stored in `gpu_state` and reconciled from live readings: Ollama's loaded models,
  ComfyUI's system stats, and `nvidia-smi`. Before switching owner the coordinator releases the other engine. If a
  release fails, the state becomes `recovery_required`, which the operator resolves in Settings. FFmpeg encodes on the
  CPU (libx264) by default, so it never competes with the GPU engines.

## 7. Operating modes

| Mode | When | Behaviour |
|---|---|---|
| **GPU Production Mode** | An NVIDIA GPU with ≥ 8000 MiB VRAM is detected (`auto` or `gpu`) | All features, including image generation through ComfyUI |
| **Standard Mode** | No suitable GPU, or `mode: standard` | Image generation is refused with a clear message. Text features work wherever Ollama runs (CPU is fine). Text cards, narration, editing, rendering, QA, export and backups always work. |

If `gpu` is requested but no suitable GPU is present, the app falls back to Standard Mode and gives the reason.
`GET /api/system/mode` returns the capability list that the Settings page shows.

## 8. Desktop runtime

```mermaid
sequenceDiagram
    participant U as User
    participant T as Tauri shell
    participant B as cineforge-backend
    U->>T: start CineForge AI Studio
    T->>T: splash window (starting.html)
    T->>B: serve --watch-stdin --parent-pid <pid>   (no console window)
    B->>B: resolve storage root, take instance lock, bind 127.0.0.1:38100-38149
    B->>B: safe migrations, recover interrupted jobs
    B-->>T: CINEFORGE_READY {"url": "http://127.0.0.1:38100", ...}
    T->>T: main window, window.__CINEFORGE_API__ = url
    U->>T: close the window
    T->>B: stdin "shutdown" (up to 15 s, then kill)
    B->>B: graceful stop, remove runtime.json, release lock
```

- **Packaging.** The backend is frozen with PyInstaller (onedir, no UPX). The build fails if any bundled DLL differs
  from the packaging environment's copy. The Tauri app carries the frozen service as the resource `backend\`. The NSIS
  installer installs per user (`installMode: currentUser`). The portable zip includes `portable.flag`, so its data is
  kept beside the program.
- **Failure path.** The service prints `CINEFORGE_FAILED {code, message}`, with a code such as `already_running`,
  `no_port`, `import_failed` or `startup_failed`. The shell then shows `startup-error.html` with the message and the
  log location.
- **Single instance.** A second launch focuses the existing window (single-instance plugin). The service also holds an
  OS file lock per storage root.
- **System footprint.** No Windows services, drivers or registry entries beyond the installer's own uninstall record.
  WebView2 comes with Windows 11, so the installer does not download it (`webviewInstallMode: skip`).

## 9. Security and privacy

| Control | Implementation |
|---|---|
| Network exposure | Binds `127.0.0.1` only, with `SO_EXCLUSIVEADDRUSE` on Windows; port range 38100–38149 |
| DNS rebinding | `TrustedHostMiddleware` accepts only the `127.0.0.1` and `localhost` Host headers (desktop build) |
| Cross-origin | CORS limited to the desktop origin (`http://tauri.localhost`) and the development ports |
| Content Security Policy | `default-src 'self'`; connections and media only to `127.0.0.1`; no frames, objects or form posts |
| External resources | None. Fonts are bundled (`@fontsource`, OFL); there is no telemetry and no update check. |
| Logs | `data\logs\cineforge.log`, rotating 5 MB × 5. Requests are logged by path only and jobs by safe error codes. No prompts, scripts, document text or incident narratives are logged. |
| Uploads | Streamed with size limits. PDF and DOCX are checked by signature, images by decoding (40-megapixel limit), audio by ffprobe |
| Paths | Media resolved under the data folder only; served files are checked against it |
| Upgrades | Space check → verified backup → marker file → migrate → validate (revision, integrity, row counts) → automatic restore on failure. The failed database is kept, and an upgrade report is written. |
| Clean-up | Candidates recomputed on the server; typed confirmation; files moved to the recycle folder with a manifest |

**Known limitation.** Other processes on the same computer can reach the loopback port, as they can for Ollama and
ComfyUI. A per-session API token is in the proposed backlog.

## 10. Rendering and QA pipeline

1. Validate the timeline: approved assets only, files unchanged (SHA-256), durations, fades that fit their shots.
2. Build the FFmpeg graph: per-clip fit and motion, `xfade` transitions with a fixed timebase after each join,
   font-measured cards and labels (one `drawtext` per line), soft or burned subtitles, and the audio mix.
3. Encode with libx264 on the CPU by default. libx265 and NVENC are available as options.
4. Run the QA checks. Critical failures block approval; warnings are shown to the reviewer.
5. A human approves the final render, and its file hash is recorded.

## 11. Frontend

React 19 + TypeScript + Vite 8. A single `api/client.ts` talks to the service. In the desktop app its address comes
from `window.__CINEFORGE_API__`; in development it is `VITE_API_URL` or `http://localhost:8000`.

| Area | Files |
|---|---|
| Studios | `pages/`: MyProjects, WorkflowLibrary, ScreenplayStudio, StoryboardStudio, ImageStudio, AudioStudio, EditingStudio, AssetLibrary, Production, LfiWorkspace, Settings; `AIDirector.tsx` |
| Shared components | `components/`: StagePipeline (approval gates), BriefEditor, DocumentPanel, FinalRenderPanel, ProjectTabs, StudioPanels (diagnostics, backups, clean-up, mode, storage, network, renderer) |
| Desktop shell | `src-tauri/` (Rust): splash, start-up error page, service lifecycle, CSP |

## 12. Testing

| Layer | Tooling | Scope |
|---|---|---|
| Backend | pytest, `backend/tests/` (26 files, 245 tests) | Engines, API, safe migrations, workflows and gates, LFI, real FFmpeg rendering, launcher as a real subprocess |
| Frontend | Vitest + Testing Library + jsdom (15 tests) | Approval gates, Image Studio review, Settings panels |
| Acceptance | `backend/tools/acceptance/` | Real engines end to end on `[ACCEPTANCE]` projects; machine verification and human acceptance recorded separately |
| Windows | `scripts/windows/run-tests.ps1` (`-RenderOnly`, `-Frontend`), packaged-service smoke test | FFmpeg 8.1, Windows fonts and SAPI, packaged start/stop |

Tests run against a temporary database, data folder and settings folder that are removed afterwards.

## 13. Known limitations and technical debt (review 2026-11-28)

| Item | Impact | Proposal |
|---|---|---|
| LFI extraction engines live in `app/services/`, alongside the shared document ingestion | Naming only; the shared engines do not import them | Move them to `app/lfi/engines/` in a dedicated refactor with the LFI tests as the safety net (preserve `structured_findings` v0.2.0) |
| Shared upload helpers live in `app/api/incident_documents.py`; every project-document upload calls the LFI document register | LFI code runs for uploads in every workflow (harmless: lazy and failure-tolerant) | Move the helpers to `app/core/uploads.py`; call the register only from an LFI workflow hook |
| Four backup copies of `structured_findings.py` (`.backup`, `.bak`) are tracked in git | Clutter; they are not imported | Remove them from the repository (git history keeps them) |
| Root `package.json` and `index.js` are an IDE template ("Happy developing") | Confusing; not used by the app | Remove them, or replace with workspace scripts |
| `.idea/` is partly tracked (`vcs.xml` shows local changes) | IDE noise in commits | Ignore `.idea/` entirely |
| `app/agents/` is an empty package | None | Remove, or use it when agents are introduced |
| Loopback API without a token | Other local processes can call the API | Per-session token (backlog) |
| Video generation | The stage is always skipped | Waits for a local image-to-video engine |
| Installer is not code-signed | SmartScreen and application control may warn or block | Sign with the organisation's certificate |
| Phase 9 acceptance | Install, upgrade, backup/restore, uninstall and clean-machine tests are not yet recorded | Run and record them before closing Phase 9 |
| No licence for CineForge itself | Distribution terms are undefined | The owner chooses a licence |

## 14. Architecture decisions

| ID | Decision |
|---|---|
| AD-1 | Rendering is provider-independent; timelines reference assets, never ComfyUI |
| AD-2 | Timelines accept only approved assets of the current approved storyboard |
| AD-3 | Every content edit creates a new version; history is kept |
| AD-4 | FFmpeg encodes on the CPU by default so it never competes with the GPU engines |
| 7.2 | Prompt assembly is pinned per storyboard (`spec_assembly`), so existing projects keep their look |
| 9 | Tauri 2 + PyInstaller onedir; per-user NSIS; one storage root, relocatable with verification; FFmpeg, ComfyUI (GPL-3.0), IP-Adapter node and model weights are not bundled |

## 15. Extending CineForge

- **New workflow:** add a JSON definition in `app/workflows/definitions/`. If it needs domain logic, add a module
  (like `app/lfi/`) and connect it through workflow hooks. Never copy a shared engine.
- **New model or provider:** add it to `config/ai_providers.json` (local by default). For a new kind, add a provider
  class in `app/ai/providers/`. Remote providers need explicit approval.
- **Schema change:** add an additive Alembic migration. The safe-upgrade procedure handles backup, validation and
  rollback.
