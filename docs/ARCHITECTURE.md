# CineForge AI Studio — Architecture

Version 1.0.0 · Describes the implementation in this repository (checked against the source on 2026-12-09) ·
Audience: developers, IT and reviewers. Setup and use: [README](../README.md).

---

## 1. System architecture

```mermaid
flowchart LR
    subgraph Desktop["Desktop application (Windows)"]
        UI["React 19 + TypeScript UI<br/>Tauri 2 window (WebView2)"]
        Shell["Tauri shell (Rust)<br/>starts / stops the service"]
    end
    subgraph Service["cineforge-backend — FastAPI on 127.0.0.1:38100-38149 (dev :8000)"]
        API["HTTP API (180 routes)"]
        Eng["Shared engines<br/>director · screenplay · storyboard · images · video<br/>voice · audio · editing · render · quality · search"]
        WF["Workflow registry + stage engine"]
        LFI["Industrial Safety LFI module"]
        GPU["GPU coordinator + job runner"]
        DB[("SQLite<br/>database/cineforge.db")]
        FS[("Storage root<br/>data · backups · config")]
    end
    subgraph RT["Local runtimes (installed separately)"]
        OL["Ollama :11434"]
        CU["ComfyUI :8188"]
        VW["Voice Studio worker<br/>(isolated env, 127.0.0.1:random)"]
        FF["FFmpeg / ffprobe"]
        SP["Windows SAPI / Piper"]
    end
    Shell -- "spawn · stdin shutdown · parent-PID watch" --> Service
    UI -- "HTTP on loopback" --> API
    API --> WF --> Eng
    API --> Eng
    WF -. "named hooks" .-> LFI
    Eng --> GPU
    GPU --> OL & CU & VW
    Eng --> FF & SP
    Eng --> DB & FS
```

Principles visible in the code: one set of shared engines for all workflows; local-only runtimes; every creative
stage ends with a human approval; generated material is versioned and fingerprinted; one GPU owner at a time;
automatic checks are evidence for a reviewer and never approve anything.

## 2. Frontend
`frontend/` — React 19, TypeScript, Vite 8; tests with Vitest, Testing Library and jsdom.

| Area | Files |
|---|---|
| Shell and navigation | `src/App.tsx` (sidebar, project view, About line from `__APP_VERSION__`, defined from the repository `VERSION` file in `vite.config.ts`) |
| API client | `src/api/client.ts` (+ `api/voice.ts`); base URL = `window.__CINEFORGE_API__` in the desktop app, `VITE_API_URL` or `http://localhost:8000` in development |
| Studios | `src/pages/`: MyProjects, WorkflowLibrary, ScreenplayStudio, StoryboardStudio, ImageStudio, VideoStudio, AudioStudio, VoiceStudio, EditingStudio, AssetLibrary, Production, LfiWorkspace, Settings; `src/AIDirector.tsx` |
| Shared components | `src/components/`: StagePipeline (stages and approval gates), BriefEditor, DocumentPanel, DocumentSearch, FinalRenderPanel, ContactSheet, ProjectTabs, StudioPanels (diagnostics, backups, clean-up, mode, storage, network, renderer) |
| Help & Tutorial | `src/tutorial/`: `content.json` (lesson registry: 16 lessons, quick-reference questions, workflow guidance, the example project), `lessons.ts` (types, search, lifecycle), `progress.ts` (progress in the WebView's localStorage key `cineforge.tutorial.v1`, never in the database), `TutorialPanel.tsx` (drawer opened from the header), `Spotlight.tsx` (outlines real controls marked `data-tutorial="…"`). Read-only towards the backend; works offline. `scripts/release/export_tutorial_docs.py` generates `docs/user-guide/MODULES.md` from the registry (`--check` and `backend/tests/test_tutorial_content.py` keep them in step). |
| Styles | `src/styles/`, bundled fonts (`@fontsource`); no external resources |

## 3. Backend
`backend/` — Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic. Entry points: `main.py` (development,
`uvicorn main:app`) and `cineforge_desktop.py` (packaged service `cineforge-backend.exe`: `serve`, `paths`, `check`,
`relocate`, `restore`, `version`).

| Package | Responsibility |
|---|---|
| `app/api/` | Routers: projects, workflows, briefs, director, screenplay, storyboard, images, video, audio, voice, editing, quality, lfi, project_documents, incident_documents, production, system, ai |
| `app/core/` | configuration and paths (`config.py`), database engine, safe migrations (`migrations.py`), logging, uploads, `version.py` |
| `app/models/`, `app/schemas/` | ORM tables, request/response schemas |
| `app/workflows/` | registry, stage state machine, exit conditions, hooks |
| `app/ai/` | provider registry and task routing, providers (Ollama, ComfyUI, OpenAI-compatible local servers, SAPI/Piper, Voice Studio), job runner, GPU coordinator, embeddings |
| `app/creative_briefs/`, `app/director/`, `app/screenplay/`, `app/storyboard/` | creative engines |
| `app/images/`, `app/video/`, `app/voice/`, `app/audio/`, `app/editing/` | media engines |
| `app/quality/`, `app/search/` | deterministic quality checks on AI text; document search |
| `app/lfi/`, `app/services/` (incident parser, findings, `structured_findings.py` v0.2.0) | Industrial Safety LFI domain |
| `app/production/` | environment and operating mode, diagnostics, studio backup/export, storage clean-up |
| `app/tools/restore_backup.py` | verified restore |

## 4. AI engine
| Runtime | Used for | Integration |
|---|---|---|
| Ollama | text (Qwen3 14B), vision (Qwen2.5-VL 7B), embeddings (nomic-embed-text, optional) | `providers/ollama.py`; every request bounded by `num_predict`; structured output with bounded JSON schemas |
| ComfyUI | images (Juggernaut XL SDXL, IP-Adapter Plus/Plus-Face, CLIP-ViT-H), video (Wan 2.2 TI2V 5B, S2V 14B fp8 + lightx2v LoRA, umt5-xxl, Wan VAEs) | `providers/comfyui.py` builds API workflows; models in `ai-engine/models` via `extra_model_paths.yaml`; started and stopped by CineForge (`comfyui_runtime.py`, section 16a) |
| Voice Studio worker | Maya 2 Native (speech), Qwen3-TTS (evaluated, manual only), faster-whisper (transcripts), SpeechBrain ECAPA (speaker check) | separate process in an isolated conda environment (section 12) |
| Windows SAPI / Piper | basic narration | `providers/tts.py` |
| LM Studio / llama.cpp | optional OpenAI-compatible local text | `providers/openai_compatible.py` (disabled by default) |

Task routing (`config/ai_providers.json` → `tasks`): `creative_concept`, `production_plan`, `screenplay`,
`storyboard`, `visual_identity`, `lfi_evidence`, `lfi_narrative`, `search_rerank`, `diagnostic` → qwen3-14b;
`image_understanding`, `document_understanding` → qwen2.5vl-7b; `storyboard_image` → juggernaut-xl; `shot_video` →
wan22-ti2v-5b; `shot_lipsync` → wan22-s2v-14b; `speech` → SAPI with Piper fallback; `text_embedding` →
nomic-embed-text. Locality is enforced: a `local` provider must use a loopback address; remote providers need
`allow_remote_providers` and are refused in offline mode.

## 5. Database
SQLite through SQLAlchemy 2; schema owned by Alembic migrations `0001`–`0015` (additive only). The desktop service
upgrades a database only through the safe procedure in `app/core/migrations.py`: free-space check → verified backup →
marker → migrate → validate (revision, integrity, row counts) → automatic restore on failure; an upgrade report is
written. A new storage root starts with an empty database created by the same migrations.

| Migration | Tables |
|---|---|
| 0001–0002 | `projects`, `project_stages` |
| 0003 | `project_briefs`, `project_documents`, `generation_jobs` |
| 0004 | `director_outputs` |
| 0005 | `screenplays`, `screenplay_scenes` |
| 0006, 0011 | `storyboards`, `storyboard_scenes`, `visual_identities` (+ pinned `spec_assembly`) |
| 0007 | `gpu_state`, `assets` |
| 0008 | `timelines`, `render_jobs` |
| 0009, 0012 | `voice_profiles` (character voices), `audio_mixes`, dialogue fields |
| 0010 | `lfi_evidence`, `lfi_discrepancies`, `lfi_outputs` |
| 0013 | `document_chunks` + FTS5 index `document_chunks_fts` |
| 0014 | `voice_studio_profiles`, `_consents`, `_recordings`, `_references`, `_profile_versions`, `_assets`, `_audit` |
| 0015 | `director_concept_versions` + `director_outputs.selected_concept_version_id` (existing concepts backfilled as version 1) |

## 6. Workflow registry
`app/workflows/definitions/*.json` defines eight workflows (id, name, category, brief fields, required inputs,
stages, director settings). `registry.py` loads and validates them; `stages.py` runs the state machine
(`not_started → in_progress → in_review → approved | completed | skipped`; reopening marks later started stages
`needs_revision`); `conditions.py` computes exit conditions from real artefacts (for example "every shot has an
approved image"); `hooks.py` connects domain modules by name, imported lazily.

```mermaid
flowchart LR
    B[Brief] --> D[Story development] --> S[Screenplay] --> C[Characters & locations] --> SB[Storyboard]
    SB --> I[Images] --> V["Video (optional)"] --> A[Audio] --> E[Editing] --> Q[Quality review] --> X[Export]
```
Industrial Safety LFI prepends report ingestion, incident extraction, discrepancy review and evidence verification,
replaces story development with a learning narrative, and adds a factual review before quality review.

## 7. AI Director
`app/director/` — from the approved brief, structured-output requests produce concept options and a stage-by-stage
production plan (`director_outputs`, versioned). The workflow definition sets the director's genre and emphasis.

Concepts are edited as immutable versions (`app/director/concepts.py`, table `director_concept_versions`). The concept
set keeps the model's original output untouched; each concept starts as version 1 (`ai_generated`). Saving an edit adds
a `user_edited` version (refused if the concept changed since the editor opened); *Improve with AI* adds a `proposed`
`ai_refined` version that a person accepts (it becomes current) or rejects (kept, `rejected`); *Regenerate* adds an
`ai_regenerated` version to one concept only; *Restore* and *Duplicate* copy a version. The current version is the
most recently saved one. Approving stores the exact version (`selected_concept_version_id`); `selected_concept()`
returns that version's content to every consumer (plan, screenplay, storyboard, stage conditions). The plan request
carries the whole approved version and the plan records `concept.version_id`; a plan made from any other version is
neither current nor approvable. Traceability: brief version → concept set → concept versions (`based_on_version_id`,
source, instruction, model) → approved version → plan.

## 8. Screenplay engine
`app/screenplay/` — one scene per request (bounded JSON), revision with notes, every change a new version; a failed
revision keeps the previous version. Dialogue lines carry speakers used later by Audio Studio and lip sync.

## 9. Storyboard engine
`app/storyboard/` — visual identities (character, location, prop) and shots per scene (framing, lens, movement,
duration, characters, text on screen). Image-spec assembly is pinned per storyboard (`spec_assembly`), so existing
storyboards keep their look when prompt rules change. `app/quality/checks.py` flags shots an image model cannot draw
(for example transitions).

## 10. Asset Library
Table `assets`: every generated or imported image, clip and audio file with kind, relative path, SHA-256, status
(candidate / approved / rejected), the exact generation spec and job. Renders refuse a file whose hash changed after
approval. UI: `pages/AssetLibrary.tsx`; API `GET /api/assets`, `/api/assets/{id}` and the per-studio project routes.

## 11. Image and video generation
- **Images** (`app/images/`): per-shot frames from ComfyUI with reference conditioning from approved identity images
  (IP-Adapter; face adapter for characters), variants with reproducible seeds, text cards drawn at native frame size
  (`text_cards.py`), advisory consistency check with the vision model (`drift.py`).
- **Video** (`app/video/`): movement clips (Wan 2.2 TI2V 5B) from approved frames and lip-synced dialogue (Wan 2.2
  S2V 14B) from an approved frame plus an approved speech take. Each clip is a job and a candidate asset storing the
  hashes of its inputs. `review.py` checks three frames per clip with the vision model and rejects clips with an
  unplanned person or a changed face (a person can reinstate them); it also checks voice pitch against the character
  and reviews lip-synced moments of the rendered film. Video runs as the GPU's image owner under the GPU lock.

## 12. Voice Studio
```mermaid
flowchart LR
    subgraph BE["backend (conda env cineforge; no torch)"]
        V["app/voice/<br/>profiles · consent · recordings · references<br/>generation · segment · library · trainer · transcripts"]
        R["app/voice/runtime.py"]
        G["app/ai/gpu.py (owner: voice)"]
    end
    subgraph VR["voice runtime folder (optional, configurable)"]
        W["voice_runtime/worker.py<br/>127.0.0.1, random port, per-start token"]
        M["envs/maya → Maya 2 Native"]
        Q["envs/qwen → Qwen3-TTS"]
        T["envs/tools → faster-whisper, ECAPA (CPU)"]
    end
    V --> R -- "start / HTTP JSON / stop" --> W --> M & Q & T
    R --> G
```
- Consent gate (`consent.py`): preparing references and generating require an active consent covering the action and
  the language; revocation blocks immediately; every consent, block, generation, export and deletion goes to
  `voice_studio_audit` (no audio, no text).
- Engines and languages come from `config/voice_engines.json` (measured matrix; only *supported*/*experimental*
  languages are offered, and only when an engine validated for them is installed). Routing: Maya 2 Native for
  en/hi/gu; Qwen3-TTS English experimental, manual only.
- Files live in the voice data folder (default `<data>/voice_studio`, configurable; paths resolved against it only):
  originals untouched and hashed, working copies, prepared references, versions, generated takes. Models are pinned
  in `<runtime>/models/manifest.json` and SHA-256 verified at install.
- Long text is split at sentence/paragraph ends (`segment.py`), generated in order and stitched; a single segment can
  be regenerated. The worker unloads after 10 idle minutes and stops with the backend (parent-PID watchdog).
- `provider.py` exposes studio voices to Audio Studio as the speech model `voice-studio`.

## 13. Audio Studio
`app/audio/service.py` — lines from the approved screenplay; takes from SAPI, Piper or Voice Studio; one approved take
per line; character voices; imported music and effects with their licence basis; outdated-voice flag for Voice Studio
takes. `mix.py` builds the mix (positions from the timeline, ducking, loudness), rendered and approved like any other
asset.

## 14. Editing Studio
`app/editing/timeline.py` — timelines generated only from approved assets of the current approved storyboard; clips
with duration 0.5–60 s, transitions, motion; every edit is a new version. Validation: approved, present and unchanged
files; fades that fit; audio positions inside the film.

## 15. Rendering
`app/editing/render.py`, `final.py`, `ffmpeg.py`, `media.py`, `contact_sheet.py`:
1. validate the timeline and mix; 2. build the FFmpeg graph (fit and motion per clip, `xfade` with a fixed timebase,
font-measured cards and labels, soft or burned subtitles, the approved mix); 3. encode with libx264 on the CPU by
default (libx265, NVENC optional); 4. QA (black frames, freezes, silence, loudness, duration, frame rate, text fit);
5. contact sheet; 6. a person approves, and the file hash is recorded. FFmpeg is found from Settings → Renderer
(`render.json`) or PATH; it is not bundled.

Final-film approval (`app/editing/final.py`): each final render is numbered (`render_versions`) and has an
`approval_state`. Approval of the newest render only (`_final_for_review`) needs QA without critical problems, the
spoken-line film review done or acknowledged, a recorded contact-sheet review (`output.contact_sheet_review`) and a
recorded full-film review (`output.full_review`: player-reported played seconds ≥ 95 % of the film, or tracking
unavailable, plus the explicit statement). The approval record (`output.approval`, appended to `approval_history`)
holds project, render id and version, file and SHA-256, time, reviewer (Windows account in the personal workspace —
CineForge has no user accounts), QA result, both reviews and the timeline/mix provenance. A newer render supersedes
the old approval (kept, `superseded_by`); `film_approved_reason` (stage 11's condition) requires the newest render to
be approved. The project status label follows the pipeline (`refresh_project_status`): "Completed" when every stage is done, "In production" again if a stage is reopened; checked on every stage change, stage sync and at start-up. The spoken-line review (`app/video/review.py`) records `failed` on any error, reports a stale `running`
as `interrupted` (also at start-up) and can be re-run.

## 16. GPU coordination
`app/ai/gpu.py` keeps one owner state in `gpu_state`: `idle`, `text`, `image`, `voice`, `releasing`,
`recovery_required`. Before a GPU job the coordinator releases the current owner (Ollama: unload models; ComfyUI:
`/free`; voice: stop the worker process) and measures VRAM with `nvidia-smi` and the runtimes' own reports. A failed
release sets `recovery_required`, resolved in Settings. `GPU_LOCK` in `app/ai/jobs.py` serialises GPU jobs, so a
queued job waits. Operating mode (`app/production/environment.py`): GPU Production Mode needs an NVIDIA GPU with
≥ 8000 MiB; otherwise Standard Mode refuses image and video generation with a reason.

### 16a. ComfyUI lifecycle
`app/ai/comfyui_runtime.py`, started from the application lifespan (`autostart()`, background thread) and stopped
in its shutdown (`shutdown()`). An instance already answering `/system_stats` is reused and marked external; otherwise
the configured ComfyUI folder is launched with its own Python environment (configured, `python_embeded`, venv, or
the named conda environment — never conda base) as `main.py --listen 127.0.0.1 --port <port>`, created suspended and
placed in a Windows Job Object (KILL_ON_JOB_CLOSE) before it runs. States starting / online / offline / failed are
served at `GET /api/ai/comfyui` and merged into the image provider's health. `gpu.acquire("image")` calls
`ensure_ready()` before refusing an offline ComfyUI. Shutdown stops only the managed instance (interrupt, `/free`,
terminate the job). Details: [release/COMFYUI_LIFECYCLE.md](release/COMFYUI_LIFECYCLE.md).

## 17. Model registry
`config/ai_providers.json` (providers, models with measured VRAM and default options, task routing) is copied to the
storage root's `config\` on first start and is user-editable; unedited defaults are refreshed on later versions (the
previous file is kept). `config/voice_engines.json` holds the voice engines and measured language matrix (override file
`voice_engines.override.json`). `GET /api/ai/...` reports providers, models and health.

## 18. Storage
```
<storage root>\
  database\cineforge.db
  data\       assets, audio, renders, incident_documents, voice_studio, logs\cineforge.log
  backups\    studio\, pre-upgrade database copies, upgrade_reports\
  config\     ai_providers.json, render.json, audio.json, voice_studio.json
  temp\       the app's own temporary files (removed after a day)
  runtime\    backend.lock (one service per root), runtime.json
  settings.json  mode, offline, port, models_dir
```
Root resolution (`cineforge_desktop.resolve_root`): `--home` → `CINEFORGE_HOME` → `portable.flag` beside the program
(`CineForgeData`) → the location saved by `relocate` (`%LOCALAPPDATA%\CineForgeStudio\location.json`) →
`%LOCALAPPDATA%\CineForgeStudio`. `relocate` copies every file, verifies SHA-256 and keeps the old folder. No drive
letter is assumed. Development uses environment variables and defaults under `backend\`.

## 19. Backup and restore
Studio backup (`app/production/service.py`): zip of the database (consistent copy), media and the voice data folder
(also when it is outside the data folder) with a SHA-256 manifest; verify on demand. Restore
(`app/tools/restore_backup.py`, `cineforge-backend restore <zip> [--apply]`): verifies every hash, keeps the replaced
database and data as `*_before_restore_*`, moves voice data to the configured voice folder. Project export writes a
single project with its assets.

## 20. Desktop packaging
- Backend frozen with PyInstaller (onedir, no UPX; `backend/packaging/cineforge-backend.spec`); the build checks that
  bundled DLLs match the packaging environment and smoke-tests the service. The voice worker sources and
  `voice_engines.json` are bundled; voice environments and models are not.
- Tauri 2 shell (`frontend/src-tauri`, Rust) with `tauri-plugin-single-instance`; NSIS installer, per user
  (`installMode: currentUser`), WebView2 not downloaded (`skip`). Portable zip with `portable.flag`.
- Version: `VERSION` → `scripts/release/set_version.py` → `version.py`, `tauri.conf.json`, `Cargo.toml/.lock`,
  `package.json`; a backend test fails if they differ. Build scripts: `scripts/windows/build/build-backend.ps1`,
  `build-desktop.ps1` → `release\<version>\` (setup.exe, portable.zip, SHA256SUMS.txt, RELEASE_MANIFEST.json,
  notices).

```mermaid
sequenceDiagram
    participant U as User
    participant T as Tauri shell
    participant B as cineforge-backend
    U->>T: start CineForge AI Studio
    T->>B: serve --watch-stdin --parent-pid <pid> (no console)
    B->>B: resolve storage root, instance lock, bind 127.0.0.1:38100-38149
    B->>B: safe migrations, recover interrupted jobs
    B-->>T: CINEFORGE_READY {"url": ...}
    T->>T: main window with window.__CINEFORGE_API__
    U->>T: close window
    T->>B: stdin "shutdown" (15 s, then kill)
```

## 21. Local networking
| Connection | Address |
|---|---|
| UI → service | `127.0.0.1:38100-38149` (desktop), `127.0.0.1:8000` (development) |
| service → Ollama / ComfyUI | `127.0.0.1:11434` / `127.0.0.1:8188` |
| service → Voice Studio worker | `127.0.0.1:<random>` with a per-start token |
| LM Studio / llama.cpp | `127.0.0.1:1234` / `:8080`, disabled |
The app makes no outbound internet connections. Downloads happen only in the separate model installer scripts.

## 22. Security and privacy
| Control | Implementation |
|---|---|
| Exposure | binds `127.0.0.1` only (`SO_EXCLUSIVEADDRUSE` on Windows) |
| DNS rebinding | `TrustedHostMiddleware`: only `127.0.0.1` / `localhost` Host headers in the desktop build |
| CORS / CSP | desktop origin and development ports only; CSP `default-src 'self'`, media and connections to `127.0.0.1` only |
| Logs | rotating `cineforge.log`; paths and safe error codes only — no prompts, scripts, document text, audio or transcripts |
| Uploads | size limits; PDF/DOCX by signature, images by decoding, audio by ffprobe |
| Paths | media and voice files resolved inside their folders; traversal refused; exports refuse the program folder |
| Consent | Voice Studio consent gate and audit (section 12) |
| Known limitation | other local processes can reach the loopback port (as with Ollama and ComfyUI); no per-session token yet |

## 23. Data flow
```mermaid
flowchart LR
    Brief --> Director --> Screenplay --> Storyboard
    Storyboard -- "approved shots + identities" --> Images
    Images -- "approved frames" --> Video
    Screenplay -- "lines" --> Audio
    VoiceStudio -- "authorised voices" --> Audio
    Video & Images & Audio -- "approved assets" --> Timeline --> Mix --> Render --> QA --> Approval --> Export
    Documents --> Search
    Documents -- "LFI" --> Evidence --> Narrative --> Screenplay
```

## 24. Component dependencies
| Component | Depends on |
|---|---|
| Director, screenplay, storyboard, LFI extraction, search re-rank | Ollama (text) |
| Images, video | ComfyUI + GPU Production Mode; approved storyboard |
| Clip review, document vision | Ollama (vision) |
| Voice Studio generation | voice runtime + NVIDIA GPU (Maya) |
| Narration | SAPI (built into Windows) or Piper or Voice Studio |
| Editing, rendering, QA, contact sheet, media checks | FFmpeg/ffprobe |
| Everything | SQLite + storage root |
The application starts and is usable (projects, briefs, documents, editing of drafts, backups) when the optional
runtimes are missing; features that need them report why they are unavailable.

## 25. Deployment architecture
```
%LOCALAPPDATA%\CineForge AI Studio\        program (per-user NSIS): cineforge-desktop.exe, backend\ (frozen service)
<storage root>                             data (section 18); default %LOCALAPPDATA%\CineForgeStudio or a saved location
Ollama, ComfyUI, voice runtime, FFmpeg     installed separately; models on a data drive
```
No Windows service, driver, scheduled task or firewall rule; only the installer's uninstall entry and shortcuts.

## 26. Extending
New workflow: a JSON definition (plus a domain module connected through hooks if needed). New model or provider:
an entry in `ai_providers.json` (and a provider class for a new kind). New voice engine: an engine module and an entry
in `voice_engines.json` with a measured language matrix. Schema change: an additive Alembic migration.
