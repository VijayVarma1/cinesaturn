# Cinesaturn — Architecture

Version 1.0.0 · describes the implementation in this repository (checked against the source on 2026-12-16) ·
audience: developers, IT and reviewers. Use and installation: [README](../README.md). Every diagram's source is also
in [docs/diagrams/](diagrams/README.md).

Contents: [1 High level](#1-high-level-architecture) · [2 Start-up and shutdown](#2-start-up-and-shutdown) ·
[3 Frontend](#3-frontend) · [4 Workflows](#4-workflow-architecture) · [5 AI Director](#5-ai-director) ·
[6 Screenplay and storyboard](#6-screenplay-and-storyboard) · [7 Multi-model images](#7-multi-model-image-architecture) ·
[8 Cache isolation](#8-comfyui-cache-isolation) · [9 Image quality](#9-image-quality-pipeline) · [10 Video](#10-video) ·
[11 Voice and audio](#11-voice-and-audio) · [12 Editing and rendering](#12-editing-rendering-and-final-film-approval) ·
[13 GPU](#13-gpu-orchestration) · [14 Database](#14-database) · [15 API](#15-api) · [16 Storage](#16-storage-backup-and-restore) ·
[17 Privacy and security](#17-privacy-and-security) · [18 Testing](#18-testing) · [19 Deployment](#19-deployment-and-packaging) ·
[20 AI task routing](#20-ai-task-routing) · [21 Piper](#21-piper-runtime-and-voice-management) ·
[22 Themes](#22-theme-token-architecture-and-persistence) · [23 Logging and diagnostics](#23-logging-and-diagnostics) ·
[24 Poster & Banner Studio](#24-poster--banner-studio) · [25 Appearance and glass](#25-appearance-glassmorphism-and-design-tokens) ·
[26 About menu and documents](#26-about-menu-in-app-documents-and-credits) ·
[27 Components and storage setup](#27-components-storage-locations-and-storage-recommendations) ·
[28 Trash, storage and progress](#28-trash-storage-management-and-shared-progress)

---

## 1. High-level architecture

```mermaid
flowchart TD
    subgraph Desktop["Desktop application (Windows)"]
        UI["React 19 + TypeScript UI<br/>Tauri 2 window (WebView2)"]
        Shell["Tauri shell (Rust)<br/>starts and stops the service"]
    end
    subgraph Service["cineforge-backend · FastAPI on 127.0.0.1:38100-38149 (dev :8000)"]
        API["HTTP API · 218 routes"]
        WF["Workflow registry<br/>stage engine · exit conditions"]
        Eng["Shared engines<br/>director · screenplay · storyboard · images · video<br/>voice · audio · editing · render · quality · search"]
        LFI["Industrial Safety LFI module"]
        REG["Image model registry"]
        GPU["GPU coordinator + job runner"]
        DB[("SQLite · 31 tables")]
        FS[("Storage root<br/>data · backups · config")]
    end
    subgraph RT["Local runtimes (installed separately)"]
        OL["Ollama :11434"]
        CU["ComfyUI :8188"]
        VW["Voice Studio worker"]
        PP["Piper worker (CPU)<br/>data\\piper\\runtime"]
        FF["FFmpeg / ffprobe"]
        SP["Windows SAPI / Piper"]
    end
    Shell -- "spawn · stdin shutdown · parent-PID watch" --> Service
    UI -- "HTTP on loopback" --> API
    API --> WF --> Eng
    WF -. "named hooks" .-> LFI
    Eng --> REG
    Eng --> GPU
    GPU --> OL
    GPU --> CU
    GPU --> VW
    Eng --> PP
    Eng --> FF
    Eng --> SP
    Eng --> DB
    Eng --> FS
```

Principles visible in the code: one set of shared engines for all workflows; local-only runtimes; each creative stage
ends with a human approval; generated material is versioned and fingerprinted (SHA-256); one GPU owner at a time;
automatic checks are evidence for a reviewer and never approve anything.

| Layer | Technology | Location |
|---|---|---|
| UI | React 19, TypeScript, Vite 8, lucide icons, bundled fonts, mermaid 11 (tutorial diagrams), semantic colour tokens (`src/theme`) | `frontend/src` |
| Shell | Tauri 2 (Rust), `tauri-plugin-single-instance`, NSIS installer | `frontend/src-tauri` |
| Service | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic; frozen with PyInstaller | `backend/` |
| Runtimes | Ollama, ComfyUI (+ `ComfyUI_IPAdapter_plus`), voice worker (isolated conda envs), Piper (embeddable Python, installed from Settings), FFmpeg | installed separately |

Backend packages: `app/api` (routers), `app/core` (config, paths, database, safe migrations, logging, version),
`app/models` and `app/schemas`, `app/workflows`, `app/ai` (providers, task routing, jobs, GPU, ComfyUI lifecycle),
`app/creative_briefs`, `app/director`, `app/screenplay`, `app/storyboard`, `app/images`, `app/video`, `app/voice`,
`app/audio`, `app/editing`, `app/quality`, `app/search`, `app/lfi` + `app/services` (incident parsing),
`app/production` (mode, diagnostics, backups, clean-up), `app/tools/restore_backup.py`.

## 2. Start-up and shutdown

```mermaid
sequenceDiagram
    participant U as User
    participant T as Tauri shell
    participant B as cineforge-backend
    participant C as ComfyUI
    U->>T: start CineForge AI Studio
    T->>B: serve --watch-stdin --parent-pid (no console)
    B->>B: resolve storage root, instance lock, bind 127.0.0.1:38100-38149
    B->>B: safe migrations, recover interrupted jobs
    B-->>T: CINEFORGE_READY {"url": ...}
    T->>T: main window with window.__CINEFORGE_API__
    B->>C: background thread: GET /system_stats
    alt ComfyUI already answers
        B->>B: reuse it, mark external (never stopped by CineForge)
    else not running and a ComfyUI folder is configured
        B->>C: launch main.py --listen 127.0.0.1 in a Job Object
        C-->>B: online (or failed with reason after the time-out)
    end
    U->>T: close window
    T->>B: stdin "shutdown" (15 s, then kill)
    B->>C: managed instance only: interrupt, /free, terminate the job
```

- **CineForge-managed ComfyUI** (`app/ai/comfyui_runtime.py`): launched with its own Python (configured,
  `python_embeded`, venv or the named conda environment — never conda base), created suspended and placed in a Windows
  Job Object (KILL_ON_JOB_CLOSE) before it runs, so it cannot outlive Cinesaturn. States starting / online / offline /
  failed at `GET /api/ai/comfyui`; `POST /api/ai/comfyui/start|stop`, `PUT /api/ai/comfyui/settings`.
- **User-started ComfyUI**: any instance answering `/system_stats` is reused, marked external and left running.
- `gpu.acquire("image")` calls `ensure_ready()` before refusing an offline ComfyUI.
- The model registry watcher (`model_registry.start_watcher`, every 60 s) starts with the service.
- Details: [release/COMFYUI_LIFECYCLE.md](release/COMFYUI_LIFECYCLE.md).

## 3. Frontend

| Area | Files |
|---|---|
| Shell and navigation | `src/App.tsx`: sidebar (Dashboard, My Projects, Workflow Library, AI Director, Screenplay Studio, Storyboards, Image Studio, Video Studio, Audio Studio, Voice Studio, Editing Studio, Asset Library, Production, LFI workspace when an LFI project exists; Settings at the bottom), top bar (Tutorial button), project view, About line from `__APP_VERSION__` (from `VERSION` via `vite.config.ts`) |
| API client | `src/api/client.ts`, `api/voice.ts`; base URL `window.__CINEFORGE_API__` (desktop) or `VITE_API_URL` / `http://localhost:8000` |
| Studios | `src/pages/*`, `src/AIDirector.tsx` |
| Shared components | `src/components/`: StagePipeline, BriefEditor, DocumentPanel, DocumentSearch, FinalRenderPanel, ContactSheet, ImageModelsPanel, ComfyUIStatus, PiperPanel, StudioPanels |
| Theme Studio | `src/theme/`: `theme.ts` (registry, apply, persistence, contrast, search), `ThemeStudio.tsx` (drawer), `themes.json` (generated); `src/styles/theme.css` |
| Help & Tutorial | `src/tutorial/` — see below |

**Tutorial architecture.** `content.json` (schema 2) is the single registry: `app_version`, five lesson groups
(Getting started; Learning path Modules 1–19; Every screen in the left pane, in sidebar order; Settings and system;
Troubleshooting), 57 lessons / 177 steps, 27 Mermaid diagrams and 8 measured charts (each with unit, conditions and
source), FAQ, workflow guidance and the example project. `lessons.ts` (types, search, page↔lesson mapping),
`progress.ts` (progress in the WebView's `localStorage` key `cineforge.tutorial.v1`, never in the database),
`TutorialPanel.tsx` (drawer from the top bar; home, groups, lesson, search, progress, widen), `TutorialVisuals.tsx`
(mermaid loaded lazily from the bundle, `securityLevel: strict`, dark theme, *Enlarge diagram*; SVG charts with a
"Measured values" table), `Spotlight.tsx` (outlines real controls marked `data-tutorial="…"`). It is read-only towards
the backend and works offline. `scripts/release/export_tutorial_docs.py` writes `docs/tutorial/*.md` and
`docs/diagrams/*.mmd` from the registry; `--check` and `backend/tests/test_tutorial_content.py` keep them in step and
check every page, target, link, diagram, chart and the version against the code.

## 4. Workflow architecture

`app/workflows/definitions/*.json` defines eight workflows (id, name, category, brief fields, required inputs, stages
with exit conditions and approval flags, director settings). `registry.py` loads and validates them; `stages.py` runs
the state machine (`not_started → in_progress → in_review → approved | completed | skipped`; reopening marks later
started stages `needs_revision`); `conditions.py` computes exit conditions from real artefacts; `hooks.py` connects
domain modules by name, imported lazily.

```mermaid
flowchart TD
    DEF[workflow definition JSON<br/>stages · conditions · approval flags] --> REG[registry: load and validate]
    REG --> P[project created → project_stages rows]
    P --> ST{stage state}
    ST -->|start| IP[in progress]
    IP --> EC{exit conditions met?<br/>computed from artefacts}
    EC -- no --> IP
    EC -- yes, approval stage --> AR[in review → person approves 🛡]
    EC -- yes, no approval --> DONE[completed]
    AR --> DONE
    DONE --> NEXT[next stage can start]
    DONE -. reopened .-> NR[later started stages: needs revision]
    P -. hooks by name .-> LFI[LFI ingestion · extraction · evidence · narrative]
```

Exit conditions (from the definitions): `brief_complete`, `concept_selected` + `production_plan_approved`,
`screenplay_approved`, `identities_locked`, `storyboard_approved`, `images_approved`, `audio_approved`,
`timeline_approved`, `final_render_qa_passed`, `final_film_approved`; LFI adds `source_document_ingested`,
`lfi_documents_ingested`, `lfi_evidence_extracted`, `lfi_discrepancies_resolved`, `lfi_evidence_reviewed`,
`lfi_intelligence_approved`, `lfi_narrative_approved`, `lfi_screenplay_consistent`. Video generation has none
(optional). Industrial Safety LFI prepends report ingestion, incident extraction, discrepancy review and evidence
verification, replaces story development with a learning narrative, has no Characters & locations stage and adds a
factual review before quality review. The project status label follows the pipeline (`refresh_project_status`).

## 5. AI Director

```mermaid
flowchart TD
    B[approved brief version] --> G[concept set · 3 by default<br/>Qwen3 14B, bounded JSON]
    G --> V1[each concept: version 1 ai_generated]
    V1 --> E[edit → user_edited]
    V1 --> I[Improve with AI → proposed ai_refined]
    I --> AC{accept?}
    AC -- yes --> CUR[current version]
    AC -- no --> REJ[kept as rejected]
    V1 --> RG[Regenerate one concept → ai_regenerated]
    E --> CUR
    RG --> CUR
    CUR --> AP[approve exact version<br/>selected_concept_version_id]
    AP --> PL[production plan records concept.version_id]
    PL --> PA{plan from the approved version?}
    PA -- yes --> OK[plan can be approved 🛡]
    PA -- no --> NO[not current, cannot be approved]
```

`app/director/` and `concepts.py`; tables `director_outputs`, `director_concept_versions`. The model's original
output is never changed; saving refuses a concept changed since the editor opened; *Restore* and *Duplicate* copy a
version. `selected_concept()` returns the approved version to every consumer (plan, screenplay, storyboard, stage
conditions). Traceability: brief version → concept set → concept versions (`based_on_version_id`, source, instruction,
model) → approved version → plan.

## 6. Screenplay and storyboard

- **Screenplay** (`app/screenplay/`): one scene per request (bounded JSON), revise with notes or edit, every change a
  version, a failed revision keeps the previous version, *regenerate failed* scenes, Fountain export. Dialogue lines
  carry speakers used by Audio Studio and lip sync.
- **Storyboard** (`app/storyboard/`): visual identities (character, location, prop) with reference images (upload or
  generate), locked before shots are made; shots per scene (framing, lens, movement, duration, characters, location,
  text on screen). Image-spec assembly is pinned per storyboard (`spec_assembly`) so existing storyboards keep their
  look; `image-specs.json` and `shot-list.csv` exports. `app/quality/checks.py` flags shots an image model cannot draw.

```mermaid
flowchart TD
    SP[approved screenplay version] --> ID[visual identities proposed]
    ID --> REF[reference images · approved portrait per character]
    REF --> LK[identities locked]
    LK --> SH[shots per scene · bounded JSON]
    SH --> SPEC[pinned image specs per shot<br/>prompt · identities · references · weights]
    SPEC --> AP[storyboard approved 🛡]
    AP --> IMG[Image Studio]
```

## 7. Multi-model image architecture

```mermaid
flowchart TD
    DIR[ComfyUI checkpoint folders<br/>models/checkpoints + extra_model_paths.yaml] --> SCAN[registry scan<br/>start-up · every 60 s · Image Studio/Settings open · Refresh models]
    SCAN --> HDR[read safetensors header only<br/>architecture · size · mtime]
    HDR --> ST{supported SDXL checkpoint?}
    ST -- no --> UNS[Unsupported architecture<br/>listed, not selectable]
    ST -- yes --> AV[Available – not validated yet]
    CAT[config/image_models.json<br/>calibrated settings · published SHA-256] --> AV
    AV --> VAL[Validate: SHA-256 vs published checksum<br/>+ plain and reference test images on the GPU]
    VAL -- pass --> RDY[Ready · selectable]
    VAL -- fail --> FL[Failed to load / Incompatible configuration / Missing dependencies]
    RDY --> SHOT[per-shot setting<br/>shot_image_settings: model + profile]
    DEF[studio default<br/>Juggernaut XL unless changed] --> SHOT
    SHOT --> GEN[generation with the model's own settings]
```

- **Registry** (`app/images/model_registry.py`): discovery, status, validation, default, per-model settings. Juggernaut
  XL keeps its configuration in `config/ai_providers.json` (model `juggernaut-xl`, task `storyboard_image`);
  RealVisXL V5.0 has calibrated settings in `config/image_models.json`; other valid SDXL checkpoints get generic SDXL
  settings and are labelled *not calibrated*. The registry never downloads, moves or deletes model files.
- **Per-shot settings** (`shot_image_settings`, migration 0016): model and quality profile per storyboard shot; the
  default follows the studio default at generation time. `PUT /api/projects/{id}/images/shots/{shot_id}/settings`.
- **Profiles** (`app/images/profiles.py`): Standard, GPU Production, High Quality.
- **Metadata** stored with every version: model id and file, checkpoint SHA-256 (when validated), sampler, scheduler,
  steps, CFG, seed, profile, size, references and weights, the exact ComfyUI workflow, cache reset record, timings,
  validation result.

```mermaid
sequenceDiagram
    participant U as User
    participant UI as Image Studio
    participant BE as Image service
    participant R as Model registry
    participant G as GPU coordinator
    participant C as ComfyUI
    U->>UI: 1. select a shot
    U->>UI: 2. choose model and profile (or Default)
    UI->>BE: 3. PUT shot settings, then POST images/generate
    BE->>R: 4. resolve model: Ready? own sampler/steps/CFG
    BE->>G: 5. acquire image owner (release text/voice)
    BE->>C: 6. cache reset if references or checkpoint changed
    BE->>C: 7. SDXL + IPAdapter graph with the model's settings
    C-->>BE: 8. image + exact workflow
    BE->>BE: 9. technical check, save new version with metadata
    BE->>BE: 10. reference consistency check (Qwen2.5-VL)
    U->>UI: 11. review, compare, approve one version (SHA-256 recorded)
```

**Regeneration with model switching** (`app/images/regeneration.py`, `POST /api/assets/{id}/regenerate`): the
reason (corrupted, anatomy, identity, composition, lighting, other) adjusts settings and reference weights within
limits; a different Ready model may be chosen, in which case that model's own settings replace the previous ones
(recorded in the version's notes); a new seed is used; the result is always a new version.

## 8. ComfyUI cache isolation

**Defect.** `ComfyUI_IPAdapter_plus` patches the model by appending attention replacements to an object shared with
the cached output of upstream nodes. When a later IPAdapter node ran again (different reference, weight or mask) while
an upstream one was served from ComfyUI's node cache, the new patch was appended to the cached one: adapters stacked
from shot to shot, memory grew 2464 → 12160 MiB and images turned into colour noise from the 5th image.

**Fix** (`backend/app/ai/providers/comfyui.py`, `prepare_reference_graph` / `reset_cache`). Cinesaturn computes a
signature of each graph's reference (IPAdapter) part. Before a graph whose signature differs from the previous one, or
whose checkpoint differs from the previous checkpoint, it sends `POST /free` (unload models, free memory) and waits
until ComfyUI is idle and memory came back (bounded; a reset that never settles fails the image rather than running it
on a stale cache). Seed-only and prompt-only changes keep the cache. The third-party plugin was **not** modified.

| Measured (RTX 3060, `replay` experiments) | Without fix | With fix |
|---|---|---|
| ComfyUI torch memory over the run | 2464 → 12160 MiB | 64–2464 MiB |
| Image quality | distorted from the 5th image | all clean |
| Time per image | 31 s → 70 s | 22.7–41.2 s |

Cost: 7–17 s extra on an image whose reference set or checkpoint differs from the previous image (the checkpoint is
reloaded). Regression tests: `backend/tests/test_comfyui_reference_cache.py` (signature ignores seed and prompt;
reset only before a different reference graph; graphs without references never reset; a free elsewhere forces a clean
start; the reset waits while ComfyUI is busy; a reset that never settles fails) and `test_image_models.py` (model
switch unloads the previous checkpoint). Evidence: [release/IMAGE_QUALITY.md](release/IMAGE_QUALITY.md).

## 9. Image quality pipeline

```mermaid
stateDiagram-v2
    [*] --> Generated
    Generated --> TechnicalFailed: integrity check failed
    Generated --> TechnicalWarning: measurements in the overlap range
    Generated --> TechnicallyValid: passed
    TechnicalFailed --> Regenerated: Regenerate (new version)
    TechnicalWarning --> Candidate: shown with warning
    TechnicallyValid --> Candidate
    Candidate --> ReferenceChecked: consistency check (advisory)
    ReferenceChecked --> Candidate
    Candidate --> Rejected: person rejects
    Candidate --> Approved: person approves (warning needs explicit acknowledgement)
    Rejected --> Regenerated
    Regenerated --> Generated
    Approved --> Candidate: another version approved
    Approved --> [*]
```

- `app/images/validation.py` + `integrity.py`: decodes, expected size, not blank, not fragmented colour noise
  (chroma-noise thresholds calibrated on known good and corrupted images). *Failed* blocks approval; *warning* requires
  the reviewer's explicit acknowledgement. Checks never approve.
- `app/images/references.py`, `drift.py`: reference consistency with Qwen2.5-VL, advisory.
- `app/images/service.py`: approval stores the file's SHA-256 and the reviewer; one approved version per shot.
  Approvals made before validation existed are kept and labelled.

## 10. Video

```mermaid
flowchart TD
    F[approved frame] --> M{type}
    M -- movement --> TI[Wan 2.2 TI2V 5B<br/>motion description]
    M -- dialogue --> S2V[Wan 2.2 S2V 14B fp8<br/>+ approved speech take]
    TI --> CL[clip · candidate asset<br/>input hashes stored]
    S2V --> CL
    CL --> RV[automatic review<br/>start · middle · end frames, Qwen2.5-VL]
    RV -- extra person / changed face --> RJ[rejected with reason<br/>person may reinstate]
    RV -- passed --> C[candidate]
    C --> AP[person approves]
    AP --> TL[timeline]
```

`app/video/` (`POST /api/projects/{id}/video/generate`, `/lipsync`, `/lipsync-all`). Runs as the GPU's image owner
under the GPU lock. Optional: shots without an approved clip are rendered as stills with camera motion.

## 11. Voice and audio

```mermaid
flowchart TD
    subgraph BE["backend (no torch)"]
        V["app/voice/<br/>profiles · consent · recordings · references<br/>generation · segments · library · trainer · transcripts"]
        R["app/voice/runtime.py"]
        G["app/ai/gpu.py (owner: voice)"]
        A["app/audio/<br/>speakers · takes · music/effects · mix"]
    end
    subgraph VR["voice runtime folder (optional)"]
        W["voice_runtime/worker.py<br/>127.0.0.1, random port, per-start token"]
        M["envs/maya · Maya 2 Native"]
        Q["envs/qwen · Qwen3-TTS"]
        T["envs/tools · faster-whisper, ECAPA (CPU)"]
    end
    V --> R
    R -- "start / HTTP JSON / stop" --> W
    W --> M
    W --> Q
    W --> T
    R --> G
    V -- "studio voices as speech model voice-studio" --> A
```

- Consent gate (`consent.py`): preparing references and generating require an active consent covering the action and
  language; revocation blocks immediately; consents, blocks, generations, exports and deletions are written to
  `voice_studio_audit` (no audio, no text).
- `config/voice_engines.json`: measured language matrix (Maya 2 Native: English and Hindi supported, Gujarati
  experimental; Qwen3-TTS: English experimental, manual only). Only languages with a validated, installed engine are
  offered.
- Long text is segmented and stitched; one segment can be regenerated. The worker unloads after 10 idle minutes and
  stops with the backend.
- Audio Studio (`app/audio/service.py`, `mix.py`): lines from the approved screenplay; takes from SAPI, Piper or Voice
  Studio; one approved take per line; licensed music/effects; mix with timeline positions, ducking and loudness;
  subtitles (SRT/VTT); the mix is rendered and approved.

## 12. Editing, rendering and final-film approval

```mermaid
flowchart TD
    A[approved frames · clips · takes] --> TL[timeline generated<br/>from approved assets only]
    TL --> ED[edit: durations 0.5–60 s, transitions, motion<br/>every edit a version]
    ED --> VT{validation: approved, present, unchanged files}
    VT -- fail --> ED
    VT -- pass --> TA[timeline approved]
    TA --> MX[mix built and approved]
    MX --> FR[final render · FFmpeg<br/>libx264 default, libx265 / NVENC optional]
    FR --> QA[Production QA]
    QA --> CS[contact sheet]
```

```mermaid
sequenceDiagram
    participant U as Reviewer
    participant UI as Final film panel
    participant BE as editing/final.py
    participant FF as FFmpeg
    U->>UI: Render final film
    UI->>BE: POST timeline/{id}/final
    BE->>BE: validate timeline + approved mix + file hashes
    BE->>FF: build graph, encode
    FF-->>BE: MP4 (render version n)
    BE->>BE: QA: black frames, freezes, silence, loudness, duration, fps, text fit
    BE->>BE: contact sheet
    U->>UI: review contact sheet
    UI->>BE: POST renders/{id}/contact-sheet-review
    U->>UI: watch the full film
    UI->>BE: POST renders/{id}/full-review (played ≥ 95 % + statement)
    U->>UI: Approve final film
    UI->>BE: POST renders/{id}/approve
    BE->>BE: newest render? QA without critical problems? both reviews?
    BE->>BE: record approval: file, SHA-256, reviewer, QA, provenance
    BE->>BE: stage Render & export complete → project Completed
```

A newer render supersedes the old approval (kept, `superseded_by`); stage 11's condition requires the newest render to
be approved. The reviewer is the Windows account (no user accounts). FFmpeg is found from Settings → Renderer
(`render.json`) or PATH; it is not bundled.

## 13. GPU orchestration

```mermaid
flowchart TD
    REQ[job needs GPU owner X<br/>text · image · voice] --> LOCK[GPU_LOCK: one GPU job at a time]
    LOCK --> CUR{current owner}
    CUR -- X or idle --> RUN[run job]
    CUR -- other owner --> REL[state releasing]
    REL --> HOW{owner}
    HOW -- text --> O[Ollama: unload models]
    HOW -- image --> C[ComfyUI: POST /free]
    HOW -- voice --> V[stop the voice worker]
    O --> MEAS
    C --> MEAS
    V --> MEAS
    MEAS{memory back?<br/>nvidia-smi + runtime reports}
    MEAS -- yes --> SET[owner = X] --> RUN
    MEAS -- no --> RR[recovery_required<br/>Settings → GPU → Recover GPU]
```

`app/ai/gpu.py` keeps one owner state in `gpu_state` (`idle`, `text`, `image`, `voice`, `releasing`,
`recovery_required`); `GPU_LOCK` in `app/ai/jobs.py` serialises GPU jobs. Measured handovers on the RTX 3060:
2.2 s to Ollama, 2.8 s to voice, 0.2 s back to image (card memory 1556–1601 MiB between owners). Operating mode
(`app/production/environment.py`): GPU Production Mode needs an NVIDIA GPU with ≥ 8000 MiB; otherwise Standard Mode
refuses image and video generation with a reason. API: `GET /api/ai/gpu`, `POST /api/ai/gpu/release|recover|reconcile`.

## 14. Database

SQLite through SQLAlchemy 2; schema owned by Alembic migrations `0001`–`0018` (additive only). The desktop service
upgrades a database only through `app/core/migrations.py`: free-space check → verified backup → marker → migrate →
validate (revision, integrity, row counts) → automatic restore on failure; an upgrade report is written.

Creative chain:

```mermaid
erDiagram
    direction LR
    projects ||--o{ project_stages : has
    projects ||--o{ project_briefs : has
    projects ||--o{ project_documents : has
    projects ||--o{ document_chunks : indexes
    projects ||--o{ director_outputs : has
    director_outputs ||--o{ director_concept_versions : versions
    projects ||--o{ screenplays : has
    screenplays ||--o{ screenplay_scenes : has
    projects ||--o{ storyboards : has
    storyboards ||--o{ storyboard_scenes : has
    projects ||--o{ visual_identities : has
```

Media, production and Industrial Safety:

```mermaid
erDiagram
    direction LR
    projects ||--o{ shot_image_settings : has
    projects ||--o{ assets : has
    projects ||--o{ generation_jobs : runs
    projects ||--o{ timelines : has
    projects ||--o{ render_jobs : has
    projects ||--o{ audio_mixes : has
    projects ||--o{ voice_profiles : has
    projects ||--o{ dialogue_assignments : has
    storyboards ||--o{ dialogue_assignments : has
    projects ||--o{ lfi_evidence : has
    projects ||--o{ lfi_discrepancies : has
    projects ||--o{ lfi_outputs : has
```

Voice Studio:

```mermaid
erDiagram
    direction LR
    voice_studio_profiles ||--o{ voice_studio_consents : has
    voice_studio_profiles ||--o{ voice_studio_recordings : has
    voice_studio_profiles ||--o{ voice_studio_references : has
    voice_studio_profiles ||--o{ voice_studio_profile_versions : has
    voice_studio_profiles ||--o{ voice_studio_assets : has
    projects ||--o{ voice_studio_assets : "saved to"
```

`director_concept_versions` also references `projects`.

Not shown (no foreign keys): `gpu_state` (single owner row), `voice_studio_audit` (append-only audit). 31 tables in
total; `document_chunks` also has the FTS5 index `document_chunks_fts`.

| Migration | Tables / change |
|---|---|
| 0001–0002 | `projects`, `project_stages` |
| 0003 | `project_briefs`, `project_documents`, `generation_jobs` |
| 0004 | `director_outputs` |
| 0005 | `screenplays`, `screenplay_scenes` |
| 0006, 0011 | `storyboards`, `storyboard_scenes`, `visual_identities` (+ pinned `spec_assembly`) |
| 0007 | `gpu_state`, `assets` |
| 0008 | `timelines`, `render_jobs` |
| 0009, 0012 | `voice_profiles`, `audio_mixes`, `dialogue_assignments` |
| 0010 | `lfi_evidence`, `lfi_discrepancies`, `lfi_outputs` |
| 0013 | `document_chunks` + FTS5 |
| 0014 | `voice_studio_profiles`, `_consents`, `_recordings`, `_references`, `_profile_versions`, `_assets`, `_audit` |
| 0015 | `director_concept_versions` (+ `director_outputs.selected_concept_version_id`) |
| 0016 | `shot_image_settings` |
| 0017 | `design_documents`, `design_versions`, `design_artworks`, `design_exports` (Poster & Banner Studio) |
| 0018 | `trash_items` (+ `projects.deleted_at`) — Trash and storage management (section 28) |

## 15. API

262 routes (OpenAPI at `/docs` in development; the in-app document API is `/api/docs`). Groups as tagged in the routers:

| Group | Routes | Main paths |
|---|---|---|
| Projects (+ untagged core) | 3 + 6 | `/api/projects`, `/api/projects/{id}` (get, patch, delete, archive, unarchive), `/api/health`, `/` |
| Workflows | 4 | `/api/workflows`, `/api/projects/{id}/stages` |
| Creative Briefs | 3 | `/api/projects/{id}/brief`, `/brief/versions` |
| Project Documents · Incident Documents | 2 · 1 | `/api/projects/{id}/documents`, `/api/incidents/upload` |
| AI Director | 13 | `/api/projects/{id}/director/concepts…` (select, edit, refine, regenerate, accept/reject revision, restore, duplicate, compare), `/director/plan…` |
| Screenplay | 7 | `/api/projects/{id}/screenplay…` (generate, revise, edit, regenerate-failed, approve, `export.fountain`) |
| Storyboard | 16 | `/api/projects/{id}/storyboard…` (identities, references, lock/unlock, generate, revise, approve, `image-specs.json`, `shot-list.csv`) |
| Images & GPU | 20 | `/api/projects/{id}/images…` (generate, shot settings, consistency, text-cards), `/api/images/models` (+ rescan, validate, default), `/api/images/profiles`, `/api/images/regeneration-reasons`, `/api/assets…` (regenerate, approve/reject, file), `/api/ai/gpu…` |
| Animated video | 6 | `/api/projects/{id}/video…` (generate, lipsync, lipsync-all, dialogue) |
| Audio | 15 | `/api/projects/{id}/audio…` (voices, speech, import, mix, render, approve, subtitles) |
| Voice Studio | 39 | `/api/voice/…` (profiles, consent, recordings, references, trainer, generation — also `engine_id: "piper"` — library, runtime) |
| Poster & Banner Studio | 22 | `/api/design` (options, list, create, get, patch), `/brief`, `/brief/{job}`, `/brief-quick`, `/{id}/layout`, `/artwork`, `/upload`, `/preview`, `/qa`, `/versions` (+ restore, review), `/compare`, `/export`, `/exports/{e}/asset`, `/files/…`, `/text/check`, `/fonts/{family}/preview.svg` |
| Piper | 14 | `/api/piper` (status), `/runtime/install\|repair\|update\|validate`, `DELETE /runtime`, `/catalogue`, `/catalogue/refresh`, `/voices`, `/voices/{key}/install\|validate\|test`, `DELETE /voices/{key}`, `/previews/{file}` |
| Editing & rendering | 21 | `/api/projects/{id}/timeline…`, `/renders/{job}/…` (final, retry, approve, reviews, contact sheet), `/api/render/…` |
| Production management | 12 | overview, stages sync, duplicate, export, `/api/system/cleanup`, `/diagnostics`, `/summary` (Dashboard figures), `/storage`, `/backups` |
| Industrial Safety LFI | 19 | `/api/projects/{id}/lfi…` (documents, extract, discrepancies, evidence, record, narrative, plan, audit) |
| AI Runtime | 12 | `/api/ai/comfyui…`, `/api/ai/providers`, `/models`, `/tasks`, `/runtime`, `/jobs` |
| Quality & search | 3 | quality-checks, search, `/api/ai/embeddings` |
| system | 6 | `/api/system/mode`, `/paths`, `/network`, `/storage-setup` (+ `/plan`, `/decision`; section 27) |
| Documentation | 4 | `/api/docs` (index), `/file?path=`, `/named/{readme\|architecture\|notices\|acknowledgements}`, `/credits` (section 26) |
| Storage | 12 | `/api/storage/report`, `/inventory/{category}`, `/file`, `/preview`, `/trash` (move, list), `/trash/restore`, `/trash/purge`, `/trash/empty`, `/unused`, `/temporary` (+ `/clean`) (section 28) |
| Progress | 2 | `/api/jobs`, `/api/jobs/{id}/cancel` (section 28) |

## 16. Storage, backup and restore

```
<storage root>\
  database\cineforge.db
  data\       assets, audio, renders, incident_documents, voice_studio, logs\cineforge.log
  backups\    studio\, pre-upgrade database copies, upgrade_reports\
  config\     ai_providers.json, comfyui.json, image_models.json, render.json, audio.json, voice_studio.json,
              storage_setup.json (storage recommendation choice, section 27)
  temp\       the app's own temporary files (removed after a day)
  runtime\    backend.lock (one service per root), runtime.json
  settings.json  mode, offline, port, models_dir
```

Root resolution (`cineforge_desktop.resolve_root`): `--home` → `CINEFORGE_HOME` → `portable.flag` beside the program
(`CineForgeData`) → the location saved by `relocate` → `%LOCALAPPDATA%\CineForgeStudio`. `relocate` copies every file,
verifies SHA-256 and keeps the old folder; `rollback-location` points back to the recorded previous folder. Model files live in ComfyUI's / Ollama's / the voice runtime's own folders,
never in the storage root.

```mermaid
flowchart TD
    B[Settings → Backups · Create backup] --> Z[zip: consistent DB copy + media + voice data<br/>SHA-256 manifest]
    Z --> V[Verify: every hash checked]
    V --> K[keep on another drive]
    K --> R[cineforge-backend restore zip]
    R --> C{all hashes match?}
    C -- no --> STOP[refused, nothing changed]
    C -- yes --> A[--apply: replaced DB and data kept as *_before_restore_*]
    U[database upgrade] --> PB[automatic verified backup first]
```

Backups are plain zip files (not encrypted). Project export (`GET /api/projects/{id}/export`) writes one project with
its assets.

## 17. Privacy and security

| Control | Implementation |
|---|---|
| Exposure | binds `127.0.0.1` only (`SO_EXCLUSIVEADDRUSE` on Windows) |
| DNS rebinding | `TrustedHostMiddleware`: only `127.0.0.1` / `localhost` Host headers in the desktop build |
| CORS / CSP | desktop origin and development ports only; Tauri CSP `default-src 'self'`, `script-src 'self'`, `style-src 'self' 'unsafe-inline'`, media and connections to `127.0.0.1` only (the tutorial's mermaid is bundled, so diagrams render under this CSP offline) |
| Outbound network | none by itself; downloads only on explicit actions: the separate model scripts, and Piper's Install / Repair / Update / Refresh catalogue / voice Install (python.org, PyPI, huggingface.co; SHA-256 or MD5 verified, `.partial` files discarded on mismatch) |
| Logs | rotating `cineforge.log`; paths and safe error codes only — no prompts, scripts, document text, audio or transcripts |
| Uploads | size limits; PDF/DOCX by signature, images by decoding, audio by ffprobe |
| Paths | media and voice files resolved inside their folders; traversal refused; exports refuse the program folder |
| Integrity | SHA-256 per asset, per approval and per backup entry; renders refuse a file changed after approval; Piper runtime files pinned to published SHA-256, voice files checked against the catalogue and re-hashed on Validate |
| Consent | Voice Studio consent gate and audit |
| Known limitation | other local processes can reach the loopback port (as with Ollama and ComfyUI); no per-session token |

## 18. Testing

| Suite | Location | Runs |
|---|---|---|
| Backend unit/integration | `backend/tests/` (pytest; runtimes mocked; `CINEFORGE_COMFYUI_AUTOSTART=0`) | `scripts\windows\run-tests.ps1` |
| Frontend | `frontend/src/**/*.test.tsx` (Vitest, Testing Library, jsdom; mermaid mocked) | `npm test` / `run-tests.ps1 -Frontend` |
| Tutorial consistency | `backend/tests/test_tutorial_content.py`, `TutorialPanel.test.tsx`, `AppTutorial.test.tsx`, `export_tutorial_docs.py --check` | with the suites |
| Live GPU checks | `scripts/windows/images/*`, `scripts/windows/voice/*` (real ComfyUI / Maya on the studio PC; reports in `backend/data/test_output/`, not committed) | manual |
| Packaged checks | `scripts/windows/run-installed-checks.ps1`, `check-health.ps1` | after install |

Piper: `test_piper.py` (licence classification, hash refusal, network failure, damaged runtime and repair,
uninstall keeps voices, catalogue metadata, corrupt and missing voice files, crashed worker, offline synthesis,
provider, Voice Studio long-text generation on the CPU, library save) with a fake worker writing real WAV files;
live: `scripts/windows/voice/piper-live-check.ps1`. Themes: `theme.test.ts`, `ThemeStudio.test.tsx`,
`AppTheme.test.tsx` (≥200 themes, unique ids, all tokens, AA contrast for every built-in theme, status hues, chart
colours, preview / apply / cancel / persistence / favourites / compare / custom / toolbar position).

Image-specific regression tests: `test_comfyui_reference_cache.py`, `test_image_models.py`,
`test_image_regeneration.py`, `test_image_validation.py`, `test_images_gpu.py`, `test_references.py`.
Results of the current release: [release/TEST_SUMMARY.md](release/TEST_SUMMARY.md).

## 19. Deployment and packaging

- Backend frozen with PyInstaller (onedir, no UPX; `backend/packaging/cineforge-backend.spec`); the build checks bundled
  DLLs and smoke-tests the service. Voice worker sources and config files are bundled; models and runtimes are not.
- Tauri 2 shell with single-instance plugin; NSIS installer per user (`installMode: currentUser`), WebView2 not
  downloaded; portable zip with `portable.flag`.
- Version: `VERSION` → `scripts/release/set_version.py` → `version.py`, `tauri.conf.json`, `Cargo.toml/.lock`,
  `package.json`; a backend test fails if they differ (the tutorial's `app_version` is checked too).
- Build: `scripts/windows/build/build-backend.ps1`, `build-desktop.ps1` → `release\<version>\` (setup.exe,
  portable.zip, SHA256SUMS.txt, RELEASE_MANIFEST.json, notices).

```
%LOCALAPPDATA%\CineForge AI Studio\     program (per-user NSIS): cineforge-desktop.exe, backend\ (frozen service)
<storage root>                          data (section 16)
Ollama, ComfyUI, voice runtime, FFmpeg  installed separately; models on a data drive
```

No Windows service, driver, scheduled task or firewall rule. Extending: a new workflow is a JSON definition (plus a
domain module through hooks); a new image model is a validated SDXL checkpoint in ComfyUI's folder (optionally a
calibrated entry in `image_models.json`); a new voice engine needs an engine module and a measured language matrix; a
schema change is an additive Alembic migration.

## 20. AI task routing

`config/ai_providers.json` → `tasks` maps each task to a model; `app/ai/registry.py` resolves the provider and
`app/ai/jobs.py` runs it (GPU tasks under `GPU_LOCK`). Locality is enforced: a `local` provider must use a loopback
address.

```mermaid
flowchart TD
    T[task] --> R{config tasks}
    R -->|creative_concept · production_plan · screenplay · storyboard · visual_identity · lfi_* · search_rerank · diagnostic| Q3[qwen3-14b · Ollama]
    R -->|image_understanding · document_understanding| QV[qwen2.5vl-7b · Ollama]
    R -->|storyboard_image| IMG[image model registry → ComfyUI<br/>per-shot model]
    R -->|shot_video| TI[wan22-ti2v-5b · ComfyUI]
    R -->|shot_lipsync| S2V[wan22-s2v-14b · ComfyUI]
    R -->|speech| SP[Windows SAPI, fallback Piper<br/>per speaker: SAPI · Piper · voice-studio]
    R -->|text_embedding| EMB[nomic-embed-text · Ollama, optional]
    Q3 & QV & IMG & TI & S2V --> GPU[GPU coordinator]
    SP --> CPU[CPU processes · no GPU]
```

## 21. Piper runtime and voice management

`app/voice/piper.py`, `app/api/piper.py`, `frontend/src/components/PiperPanel.tsx`. Piper is conventional TTS with
pre-trained voices, separate from Voice Studio's consent-gated cloning.

```mermaid
flowchart TD
    Q{What do you need?} -->|a particular person's voice| MAYA[Voice Studio profile<br/>Maya 2 Native · consent required<br/>NVIDIA GPU · en / hi · gu experimental]
    Q -->|good offline narration, many languages| PIPER[Piper<br/>pre-trained voices · CPU · offline after install<br/>licence per voice]
    Q -->|nothing to install| SAPI[Windows SAPI<br/>voices built into Windows · CPU]
    MAYA --> VS[Voice Studio Text-to-Voice]
    PIPER --> VS
    PIPER --> AU[Audio Studio speaker voice]
    SAPI --> AU
    MAYA --> AU
    VS --> LIB[Audio Library → Save to project → Audio Studio / Editing]
```

- **Runtime** (`<storage root>\data\piper\runtime`, or `piper_root` in `audio.json`): the official Python 3.12.10
  embeddable package (python.org, SHA-256 from python.org's `windows-3.12.10.json`) plus pinned wheels from PyPI —
  piper-tts 1.9.0 (GPL-3.0-or-later, github.com/OHF-Voice/piper1-gpl; the original rhasspy/piper was archived in
  October 2025), onnxruntime 1.32.0 (MIT, CPU build), numpy 2.5.5, protobuf 7.37.0, flatbuffers, packaging,
  pathvalidate — each with its published SHA-256. Wheels are unpacked into `site-packages` (paths confined), the
  `._pth` file adds it, and `worker.py` is written. The install is staged, self-tested (`selftest`: imports piper-tts
  and onnxruntime) and swapped in atomically; `runtime.json` records versions, hashes and the validation. Repair
  reuses verified downloads; Uninstall removes the runtime only. `runtime_status()` detects missing interpreter,
  worker or packages (*damaged*). A manually configured `piper_path` (older setups) is still honoured.
- **Catalogue**: `voices.json` from huggingface.co/rhasspy/piper-voices, downloaded on *Refresh catalogue*, cached
  in `catalogue.json` (with fetch time and SHA-256). Metadata (language, region, quality, speakers, sizes) from the
  catalogue; sample rate, speakers and inference defaults from the voice's `.onnx.json`.
- **Voice install** (`voices/<key>/`): `.onnx`, `.onnx.json`, `MODEL_CARD` downloaded into a staging folder, size and
  MD5 compared with the catalogue, SHA-256 recorded in `voice.json`, licence classified from the MODEL_CARD
  (`classify_licence`: recognised identifiers only — CC BY, CC BY-SA, CC BY-NC(-SA), CC0, MIT, Apache, research-only),
  then validation synthesises a test phrase (non-silent, ≥0.3 s, sample rate as configured). Only validated voices
  with all files present are `selectable`.
- **Synthesis**: `synthesize_items()` runs `python.exe worker.py` with one JSON request (voice loaded once, several
  texts), `CREATE_NO_WINDOW`, one process at a time (`_SYNTH_LOCK`), CPU only; the worker reports load time, CPU
  time and peak working set. Voice Studio (`generation._create_piper/_run_piper`) stores Piper takes as
  `voice_studio_assets` with `engine_id="piper"`, `profile_id=NULL` (no consent step), segments in batches of 12,
  stitched by the shared `_stitch`; `library.save_to_project` records the voice licence in the asset spec.
  `PiperProvider` (`app/ai/providers/tts.py`) exposes validated voices to Audio Studio.
- **Background tasks**: install, repair, update, catalogue refresh and voice install run in a thread; one at a time;
  `GET /api/piper` reports `task` (step, bytes done/total, error).

```mermaid
flowchart TD
    S[Settings → Piper text-to-speech] --> I[Install Piper]
    I --> D1[download Python 3.12.10 embeddable + piper-tts 1.9.0 wheels<br/>python.org · PyPI]
    D1 --> H{SHA-256 matches the published value?}
    H -- no --> X[discarded · error shown]
    H -- yes --> RT[runtime in data\piper\runtime<br/>self-test: piper-tts, onnxruntime CPU]
    S --> RC[Refresh catalogue<br/>official voices.json]
    RC --> CAT[search · language · quality]
    CAT --> IV[Install one voice]
    IV --> V{size + MD5 match the catalogue?}
    V -- no --> X
    V -- yes --> CFG[config parsed · licence read from MODEL_CARD · SHA-256 recorded]
    CFG --> T[test phrase synthesised]
    T -- sound --> READY[Ready · selectable]
    T -- silence / error --> F[Validation failed · not selectable]
```

```mermaid
flowchart TD
    TXT[Text in Voice Studio → Text-to-Voice → Piper] --> SEG[split at sentence ends<br/>order kept]
    SEG --> P[Piper process · CPU · voice loaded once per batch]
    P --> W[one WAV per segment, measured]
    W --> ST[stitched in order with pauses]
    ST --> LIB[Audio Library: play · export WAV/MP3]
    LIB --> PRJ[Save to project → project audio asset]
    PRJ --> AS[Audio Studio mix]
    AS --> ED[Editing Studio timeline → final film]
```

## 22. Theme token architecture and persistence

```mermaid
flowchart TD
    TH[Theme: one value per token] --> T[semantic tokens --cf-*<br/>backgrounds · text · accents · status · borders · charts]
    T --> CSS[every stylesheet colour:<br/>var token, original colour]
    T --> SVG[tutorial charts and diagrams]
    T --> CAN[voice waveform]
    STAT[status hues fixed:<br/>green success · amber warning · red error · blue info] --> T
    A11Y[WCAG 2.2 AA check of text and controls] -.-> TH
```

- **Tokens**: 61 semantic tokens (`TOKENS` in `themes.json`): backgrounds (app, sidebar, header, surface ladder,
  modal, input), borders and dividers, text ladder (primary, secondary, muted, faint, disabled, headings, links),
  accents (primary, hover, active, deep, tint, border, soft, text, secondary, tertiary, selected), focus ring,
  scrollbar, selection, status (success, warning, error, info with background and border; pending, in progress,
  completed, rejected) and eight chart colours.
- **Stylesheets**: every colour literal in `App.css`, `index.css` and `styles/*.css` was converted to
  `var(--cf-<token>, <original value>)` (translucent colours to `color-mix(…)` of a token). With no theme applied the
  original values render, so the default theme is exactly the 1.0.0 palette. SVG charts, Mermaid diagrams and the
  voice waveform read the tokens at draw time and re-render on the `cineforge-theme` event.
- **Registry**: `scripts/release/make_themes.py` + `theme_seeds.txt` (one hand-picked background, accent and secondary
  accent per theme) generate `frontend/src/theme/themes.json`: surface and text ladders in OKLCH from the seed, fixed
  status hues, eight spaced chart hues, contrast enforced at design time, and the WCAG results stored per theme.
- **Applying**: `applyTokens()` sets the `--cf-*` properties on `<html>` (`removeProperty` for the default) and
  `data-cf-mode`/`color-scheme`; no reload, no request.
- **Persistence**: `localStorage["cineforge.theme.v1"]` — active theme, follow-system flag, favourites, recently used
  (12), custom themes (validated on load; damaged storage falls back to the default). `initTheme()` in `main.tsx`
  applies it before the first render.

```mermaid
flowchart TD
    O[Palette icon in the toolbar] --> B[browse 200+ themes<br/>search · category · Dark / Light / AMOLED]
    B --> P[Preview: the whole app changes]
    P -->|Apply| A[active theme saved on this computer]
    P -->|Cancel preview| R[back to the active theme]
    B --> SH[Shuffle: preview a random theme]
    B --> FAV[star favourites · compare up to 4]
    A --> RS[Restore previous · Restore default]
    A --> RESTART[still active after restart]
```

```mermaid
flowchart TD
    B[any theme → Customise] --> E[edit colours: picker or HEX]
    E --> PV[live preview on the whole app]
    PV --> AC{contrast check}
    AC -- issues --> SUG[failing token + suggested colour<br/>Use suggestion is your choice]
    SUG --> E
    AC -- ok --> SV[Save / Save as new]
    SV --> AP[Apply]
    SV --> DUP[Duplicate · rename · delete]
    AP --> DEF[Restore default any time]
```

## 23. Logging and diagnostics

- Rotating log `<storage root>\data\logs\cineforge.log` (paths and error codes only). Settings → Diagnostics shows
  versions, paths, engines, GPU, disk and the last errors; `GET /api/system/diagnostics`.
- Engine health: `GET /api/ai/providers` (Ollama, ComfyUI, SAPI, Piper, Voice Studio), `GET /api/ai/comfyui`,
  `GET /api/piper`, `GET /api/voice/status`, `GET /api/ai/gpu`.
- Live check reports (not committed): `backend/data/test_output/` (image calibration, voice benchmarks,
  `piper_live/piper_live_report.json`).

## 24. Poster & Banner Studio

A shared creative studio (sidebar *Poster & Banner Studio*), standalone or linked to a project of any workflow. It
adds no image engine: artwork goes through the Image Studio path (image task `storyboard_image`, model registry,
quality profiles, `ComfyUIProvider` with its cache isolation, `gpu.acquire(db, "image")` under `GPU_LOCK`, technical
validation). Full reference: [technical/POSTER_STUDIO.md](technical/POSTER_STUDIO.md).

```mermaid
flowchart LR
    REQ[Request] --> BR["Brief<br/>creative_concept task + fact guard"]
    BR --> ART["Artwork job<br/>Image Studio engine, no text"]
    ART --> UP{"quality > SD?"}
    UP -->|yes| ESR["ComfyUI UpscaleModelLoader<br/>Real-ESRGAN x4plus"]
    UP -->|no| DOC
    ESR --> DOC["Design document (JSON)"]
    BR --> TXT["Text layers<br/>uharfbuzz shaping → outlines"]
    TXT --> DOC
    DOC --> SVG["document.to_svg()"]
    SVG --> ED["Editor preview<br/>(same SVG, API image links)"]
    SVG --> RV["resvg-py raster"]
    RV --> QA["Checks (contrast from pixels)"]
    RV --> EX["Export PNG/JPEG/WebP/PDF + verify"]
    EX --> AS["assets (Asset Library)"]
```

- **Single source of truth.** The design is a JSON document (canvas, image/text/shape layers). `document.to_svg()`
  produces the SVG the editor shows and every export rasterises, so preview and output cannot diverge. Text layers
  are vector outlines produced by `textlayout.py` (HarfBuzz via uharfbuzz), never SVG `<text>`, because the Phase 0
  test showed resvg's own text engine breaks Bengali conjuncts and does not fall back per character.
- **Fonts** are bundled (OFL, `app/design/fonts`), with per-script Noto fallback chains; no system font is used.
- **Storage**: `DATA_DIR/design/design_<id>/{artwork,previews,exports}`; exports added to a project are copied to
  `assets/project_<id>/designs/` and get an `assets` row (candidate).
- **Data**: migration `0017` (`design_documents`, `design_versions`, `design_artworks`, `design_exports`); approval
  belongs to a version and is bound to its SHA-256 digest; check errors need an explicit acknowledgement.
- **Limits**: 80 layers, 20 000 px per side, 200 MP per export; Ultra HD = native × 4 (about 16 MP).
- **Packaging**: `uharfbuzz` and `resvg_py` are hidden imports; `app/design/fonts` and `presets.json` are data files
  in `cineforge-backend.spec`. Real-ESRGAN weights are not bundled.

## 25. Appearance: glassmorphism and design tokens

The glass look is a **second layer on top of the theme**, not a set of new themes. A theme (section 22) defines the
61 `--cf-*` colour tokens; the appearance decides whether the surface tokens stay opaque (*Classic*) or become
translucent (*Glassmorphism*, default) at one of three intensities. Both are applied by the same `applyTokens()` call,
so changing either recolours the whole interface without a reload.

```mermaid
flowchart TB
    subgraph Shell[Application shell · App.tsx]
      SB[Sidebar<br/>frosted, blur]
      TB[Floating toolbar<br/>palette · About · Tutorial · Search · Notifications · Profile]
      MAIN[Page content<br/>cards · tables · studios]
      OV[Overlays<br/>Theme Studio · Tutorial · About menu · document window · dialogs]
    end
    BG[".studio::before<br/>fixed atmospheric gradients from accent + accent-2"] --> SB & MAIN
    MAIN --> MEDIA[Image · video · timeline previews<br/>never tinted]
    CSS[glass.css · about.css] --> SB & TB & MAIN & OV
    TOK[":root --cf-* tokens<br/>applyTokens()"] --> CSS
```

```mermaid
flowchart LR
    TH["Theme (themes.json or custom)<br/>61 tokens · mode dark/light/amoled"] --> AT["applyTokens(theme)"]
    AP["Appearance (localStorage<br/>cineforge.appearance.v1)<br/>glass | classic · subtle | balanced | strong"] --> AT
    AT -->|classic| SOLID["--cf-surface… = theme values<br/>GLASS_VARS removed"]
    AT -->|glass| GF["glassFor(theme, intensity)"]
    GF --> BD["backdrops: bg-app,<br/>mix(bg, accent, glow), mix(bg, accent-2, glow)"]
    GF --> SA["safeAlpha(): raise alpha until every<br/>CONTRAST_PAIRS ratio ≥ its minimum over each backdrop"]
    SA --> GT["--cf-surface, -2, -3, -modal, -input,<br/>bg-sidebar, bg-header, selected, accent-bg → rgba()"]
    AT --> SV["--cf-solid-&lt;token&gt; = opaque value<br/>(read by tokenValue() for Mermaid and canvas)"]
    AT --> GV["--cf-glass-* (blur, glow, border, sheen)"]
    AT --> DS["html[data-cf-appearance][data-cf-intensity]"]
```

- **Code**: `frontend/src/theme/appearance.ts` (`loadAppearance`, `saveAppearance`, `LEVELS`, `glassFor`, `safeAlpha`,
  `GLASS_VARS`), `theme.ts` (`applyTokens`, `tokenValue`), `ThemeStudio.tsx` (Interface appearance and Glass intensity
  controls), `styles/glass.css`.
- **Levels**: glow strength subtle 0.16, balanced 0.26, strong 0.34; lower alphas for stronger intensities, each
  raised by `safeAlpha` where a theme needs it. Tested for all 201 themes × 3 intensities in `appearance.test.ts`.
- **Persistence**: `cineforge.appearance.v1` is independent of `cineforge.theme.v1`; custom themes need no change and
  the Rainforest-style custom themes the user made are untouched (only derived values are computed at run time).
- **Performance**: `backdrop-filter` is used only on the sidebar, toolbar, panels and dialogs (not on every card). The
  standard property is written without a `-webkit-` duplicate because the build minifier dropped the standard one
  when both were present. `@supports not (backdrop-filter)` falls back to opaque surfaces;
  `prefers-reduced-transparency` switches to solid; `prefers-reduced-motion` stops the glow animation.
- **Reading surfaces** (Theme Studio, Tutorial, About menu, document window) use 95 % of the solid modal colour plus
  blur so long text never sits on a busy background.

## 26. About menu, in-app documents and credits

```mermaid
flowchart LR
    BTN["AboutMenu.tsx<br/>ⓘ button · aria-haspopup=menu"] -->|Enter · Space · click| MENU["role=menu<br/>3 menuitems · arrows · Home/End · Escape"]
    MENU -->|README| REQ1["openAbout('readme')"]
    MENU -->|Architecture| REQ2["openAbout('architecture')"]
    MENU -->|Acknowledgements & Credits| REQ3["openAbout('credits')"]
    REQ1 & REQ2 & REQ3 --> APP["App.tsx docRequest {seq, req}"]
    APP --> DV["&lt;DocViewer key=seq&gt;<br/>one window; a new request remounts it"]
```

```mermaid
sequenceDiagram
    participant U as User
    participant DV as DocViewer
    participant API as /api/docs (docs.py)
    participant FS as docs_bundle or repository
    U->>DV: About → README
    DV->>API: GET /api/docs/file?path=README.md
    API->>API: resolve(): README.md or docs/*.md|.json only, no ".." or ":"
    API->>FS: read from sys._MEIPASS/docs_bundle, else repository root
    FS-->>API: markdown
    API-->>DV: {path, text}
    DV->>DV: renderMarkdown(): marked + heading ids (GitHub slug)<br/>DOMPurify (no style/form/input/iframe)<br/>split out mermaid blocks
    DV-->>U: contents (h2/h3) · search with marks · back · copy · print
    U->>DV: click a relative .md link
    DV->>API: GET /api/docs/file?path=docs/…md (history kept for Back)
    U->>DV: click an https link
    DV-->>U: address shown with Copy (never opened automatically)
```

```mermaid
sequenceDiagram
    participant U as User
    participant DV as DocViewer
    participant MD as markdown.ts
    participant MM as MermaidDiagram (TutorialVisuals)
    participant T as theme tokens
    U->>DV: About → Architecture
    DV->>MD: renderMarkdown(docs/ARCHITECTURE.md)
    MD-->>DV: HTML segments + mermaid sources
    loop each mermaid segment
        DV->>MM: source
        MM->>T: tokenValue() reads --cf-solid-* colours
        MM-->>DV: SVG (strict security level), or an error box for that diagram only
    end
    U->>DV: Minimise / Maximise / drag / resize / Close
    Note over DV: window state is local to the component<br/>the current page and project are untouched
```

```mermaid
flowchart TB
    J["docs/credits/credits.json<br/>55 components · 12 categories<br/>licence · source · status · appreciation"] --> MK["scripts/release/make_credits.py<br/>validate · render · --check"]
    MK --> ACK["docs/release/ACKNOWLEDGEMENTS.md"]
    J --> API["GET /api/docs/credits"]
    API --> CV["CreditsView<br/>category filter · verification badges"]
    VM["voice runtime manifest"] -->|recorded| J
    HF["official model/repository pages"] -->|verified| J
    UNK["no official source found"] -->|unverified, labelled| J
    TN["THIRD_PARTY_NOTICES.md<br/>(make_notices.py)"] -. linked from .-> CV
```

- **Backend**: `app/api/docs.py` — `/api/docs` (index), `/file?path=`, `/named/{readme|architecture|notices|acknowledgements}`,
  `/credits`. Read-only; the allow-list is `README.md` and `docs/**/*.md|.json`. In the packaged build the files come
  from `docs_bundle` (PyInstaller datas in `cineforge-backend.spec`), so the viewer works offline in the installed app.
- **Frontend**: `components/AboutMenu.tsx`, `DocViewer.tsx`, `markdown.ts`, `styles/about.css`. Printing adds
  `html.cf-printing-doc`, whose print stylesheet hides everything except the document.
- **Credits provenance**: each entry carries `status` (`verified` — licence read on the official page or repository;
  `recorded` — taken from a manifest Cinesaturn ships; `unverified` — shown with that label) and the source it was
  checked against. Appreciation paragraphs are separate fields and never mixed into facts. `make_credits.py --check`
  and `backend/tests/test_about_docs.py` fail if the JSON and the Markdown drift apart.
- **Dashboard figures** come from `GET /api/system/summary` (`production.service.workspace_summary`: projects,
  scenes, approved images, clips, audio, succeeded AI jobs, final renders, designs) and `/api/system/storage`; no
  figure is estimated.

## 27. Components, storage locations and storage recommendations

```mermaid
flowchart LR
    subgraph Installer[CineForge installer / portable zip]
      SHELL[Tauri desktop shell] --> BE[cineforge-backend.exe<br/>FastAPI + SQLite + bundled docs/fonts]
    end
    subgraph User[Installed by the user]
      OL[Ollama + models<br/>ollama pull]
      CU[ComfyUI + custom nodes + models<br/>download-model.ps1 · download-video-models.ps1<br/>download-face-adapter.ps1]
      VR[Voice Studio runtime<br/>install-voice-runtime.ps1]
      FF[FFmpeg build]
    end
    subgraph InApp[Installed from Settings]
      PI[Piper runtime + voices<br/>python.org · PyPI · Hugging Face<br/>SHA-256 / MD5 checked]
    end
    BE -->|HTTP 127.0.0.1:11434| OL
    BE -->|HTTP 127.0.0.1:8188 · start/stop| CU
    BE -->|worker process| VR
    BE -->|subprocess, path in render.json| FF
    BE -->|subprocess| PI
```

```mermaid
flowchart TB
    RES["resolve_root()<br/>--home › CINEFORGE_HOME › portable.flag ›<br/>location.json (relocate) › %LOCALAPPDATA%\\CineForgeStudio"] --> ROOT[Storage root]
    ROOT --> DBF["database\\cineforge.db"]
    ROOT --> DATA["data\\ assets · audio · renders · design · piper · voice_studio · logs · recycle"]
    ROOT --> CFG["config\\ ai_providers · comfyui · image_models · render · voice_studio · storage_setup.json"]
    ROOT --> SET["settings.json<br/>mode · offline · port · models_dir"]
    ROOT --> BAK["backups\\"]
    ROOT --> TMP["temp\\ (TMP/TEMP) · runtime\\ (lock, runtime.json)"]
    CFG -->|comfyui_dir| CUI["ComfyUI folder + extra_model_paths.yaml → model folders"]
    CFG -->|runtime_dir| VRT["Voice runtime folder"]
    CFG -->|ffmpeg_path| FFP["FFmpeg"]
    OLM["Ollama models (OLLAMA_MODELS)"]:::ext
    classDef ext stroke-dasharray: 4 3
```

```mermaid
flowchart TD
    START["Dashboard renders &lt;StorageSetup mode=prompt&gt;"] --> GET["GET /api/system/storage-setup"]
    GET --> DET["detect_existing(db)"]
    DET --> NEW{"existing?"}
    NEW -- no, and no decision --> CARD["Card: current root + source,<br/>recommendation() + reason, drives, categories"]
    NEW -- yes --> HIDE["Nothing shown on the Dashboard"]
    CARD --> CH{"Choice"}
    CH -- Keep / Skip --> DEC["POST …/decision {keep|skip}<br/>storage_setup.json written · no file touched"]
    CH -- Accept / Custom --> PLAN["POST …/plan {target} (read-only)"]
    PLAN --> CONF["Migration confirmation dialog<br/>checks must pass"]
    CONF -- Record this choice --> DEC2["POST …/decision {accept|custom, target}<br/>returns plan + relocate command"]
    CONF -- Cancel --> CARD
    SETTINGS["Settings → Storage recommendations<br/>(always available)"] --> GET
```

```mermaid
flowchart LR
    A["CINEFORGE_HOME_SOURCE<br/>(set by serve from resolve_root)"] --> E{detect_existing}
    B["projects in database > 0"] --> E
    C["source = saved location · portable ·<br/>CINEFORGE_HOME · command line · development"] --> E
    D["storage_setup.json has a decision"] --> E
    E -- any true --> KEEP["existing = true<br/>show_prompt = false<br/>paths unchanged; defaults never applied"]
    E -- all false --> OFFER["new installation<br/>show_prompt = true"]
```

```mermaid
sequenceDiagram
    participant U as User
    participant UI as StorageSetup.tsx
    participant API as storage_setup.py
    participant CLI as cineforge-backend (app closed)
    participant FS as Disk
    U->>UI: Accept recommended / Check custom location
    UI->>API: POST /api/system/storage-setup/plan
    API->>FS: measure source (skip runtime, temp), free space at destination
    API-->>UI: source · destination · files · GB · free · estimate · checks · backup · validation · rollback · command
    U->>UI: Record this choice
    UI->>API: POST /api/system/storage-setup/decision (moved = false)
    U->>CLI: relocate --to <folder>
    CLI->>CLI: refuse if running, if target is inside source, not empty, or too little space
    CLI->>FS: copy every file, compare SHA-256 of each
    alt any file differs
        CLI-->>U: REFUSED, still using the old root, partial copy left for inspection
    else all verified
        CLI->>FS: write location.json {root, previous_root}
        CLI-->>U: Done, old folder NOT deleted
    end
    U->>CLI: rollback-location (optional)
    CLI->>FS: location.json root = previous_root (if its database folder exists)
```

```mermaid
flowchart LR
    S[Settings page] --> PROV["Providers<br/>GET /api/ai/providers"]
    S --> GPU["GPU · Loaded models · owner<br/>GET /api/ai/runtime · POST /api/ai/providers/ollama/unload ·<br/>/api/ai/gpu · POST /api/ai/gpu/recover"]
    S --> DIAG["Diagnostics<br/>GET /api/system/diagnostics"]
    S --> MODE["Operating mode<br/>GET /api/system/mode"]
    S --> LOC["Storage locations<br/>GET /api/system/paths"]
    S --> REC["Storage recommendations<br/>/api/system/storage-setup"]
    S --> CUI["Image engine<br/>/api/ai/comfyui · start · stop · settings"]
    S --> IMM["Image models<br/>/api/images/models · rescan · validate · default"]
    S --> PIP["Piper text-to-speech<br/>/api/piper"]
    S --> REN["Renderer<br/>/api/render/health · ffmpeg-path"]
    S --> NET["Network and privacy<br/>GET /api/system/network"]
    S --> BKP["Backups<br/>/api/system/backups"]
    S --> CLN["Storage clean-up<br/>/api/system/cleanup"]
    S --> RT["Models & task routing<br/>GET /api/ai/models · /tasks"]
    S --> TT["Test text generation<br/>POST /api/ai/jobs (task diagnostic)"]
    PROV & GPU & RT & TT --> REG["AI registry<br/>config/ai_providers.json"]
    GPU --> CO["GPU coordinator (app/ai/gpu.py)"]
    CUI & IMM --> CO
    PIP --> PR["piper provider (CPU)"]
```

- **Backend**: `app/production/storage_setup.py` (`detect_existing`, `recommendation`, `migration_plan`, `decide`),
  routes in `app/api/system.py`; the decision is `<config>/storage_setup.json`. The module never moves, copies or
  deletes; measuring is read-only. `cineforge_desktop.py` sets `CINEFORGE_HOME_SOURCE` when serving and adds
  `rollback-location`, which only rewrites `location.json` to the recorded `previous_root`.
- **Recommendation rule**: the non-system drive with the most free space if it has at least 100 GB free, as
  `<drive>\CineForgeData`; otherwise keep the current root. The duration is an estimate at an assumed 100 MB/s for copy
  and verification and is labelled as such.
- **Tests**: `backend/tests/test_storage_setup.py` (isolated temporary root and config: new vs existing detection,
  keep/skip/custom never touch files, unsafe destinations, insufficient space, unavailable drive, relative paths,
  rollback) and `frontend/src/components/StorageSetup.test.tsx`.

## 28. Trash, storage management and shared progress

**Trash** (`app/storage/trash.py`, table `trash_items`, migration 0018). Deletable kinds: asset, render, timeline
version, design, design export, document (with its search passages; refused while cited as evidence), file (a file in
a project folder that no record owns or names), backup (never the newest or the only one of its kind; upgrade reports
are kept), project. Each item is planned first (`/api/storage/preview`): references are found by a
deep scan of every JSON field whose key contains `asset_id` (timelines of all versions, audio mixes, identity
references, renders, storyboards, other assets' specs — `app/storage/references.py`), plus approval state, files
shared with another asset row and running jobs. Eligible items move their files into `data/trash/<token>/<original
path>` (every path is resolved and checked against the data folder) and their rows into the trash record; files are
moved before the commit and moved back if the commit fails. A project in Trash keeps its rows (`projects.deleted_at`)
and is hidden from lists, search, notifications and dashboard counts; restore clears the flag. Restore re-inserts rows
(a new id if the old one was taken) and moves files back without overwriting (`name (restored N).ext`, rows updated).
Permanent deletion removes the files (a project's rows cascade) and keeps the record as `purged`. Trashed backups wait
in `<backups>/.trash` (same drive) and need `confirm_backups` to be purged. `DELETE /api/projects/{id}` goes through
the same Trash; a middleware answers 404 for every `/api/projects/{id}/…` route of a project in Trash. Voice Studio data is
not a Trash kind: its own deletion keeps consent and audit records and removes personal recordings immediately.

**Storage Manager** (`app/storage/usage.py`, `inventory.py`, `review.py`). `inventory.collect` walks the studio
folders (assets, audio, renders without `work_*`, design, incident_documents), the Voice Studio folder (without
`Temporary`) and the backup folder, and classifies each physical file once: its owner (asset row, render and its
contact sheet, design or design export, project document, or none), project, workflow and measured size and dates.
`inventory.inventory(category)` adds status and eligibility from the owner's Trash plan (one deletion engine), and for
`projects` a per-project summary with sections. Files without an asset row are checked against every file name stored
anywhere in the database (`references.file_mentions`); named files stay protected. The overview's counts and sizes
come from the same collection. `/api/storage/file` serves a listed file inline (images, video, audio, PDF) or as a
download, only under the studio folders, backups or voice data, never from Trash, runtimes, models or logs. Models and
runtimes are reported apart. Unused assets: not approved, unreferenced, no running job, project not in Trash; *safe* (rejected,
or a spare variant of a shot with an approved one) versus *uncertain* (unreviewed, or a file with no record).
Temporary files: render `work_*` folders, the app `temp` folder, Voice Studio `Temporary` and partial Piper downloads;
an item is `in_use` (listed, never removed) while a render, the voice worker or a Piper download runs, while ComfyUI
or a generation job runs (for the app `temp` folder, which holds PyTorch's compile cache), or when it changed in the
last hour.

**Shared progress** (`app/progress/service.py`, `GET /api/jobs`): a read-only view over existing records — AI jobs
(grouped per project and task into batches by creation time; percentage = finished items / items), render jobs
(stage recorded in `output.stage` at preparing / resolving / encoding / writing / verifying; percentage from encoded
time, capped below 100 until the job succeeds), Voice Studio assets (segments), design artworks, the studio backup
(`BACKUP_PROGRESS`: bytes written), the Piper task, image-model validation and ComfyUI start-up. Common statuses:
queued, starting, preparing, processing, validating, finalising, completed, failed, cancelled. Percentages exist only
for counted units; remaining time only from a measured rate (at least 5 % or two finished items); a running job with no
update for 15 minutes is flagged, never failed. Cancel (`POST /api/jobs/{id}/cancel`) calls the existing render and
voice-generation cancel functions only. Frontend: `ActiveJobs` (top-bar tray, polls every 2 s while something runs,
15 s otherwise), `ProgressBar`, `DeleteDialog`/`DeleteButton`, `pages/StorageManager.tsx`, `components/StorageInventory.tsx` (category
inventories, project explorer, file details and preview).

