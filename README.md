# Cinesaturn

**A local-first AI filmmaking and production studio for Windows — from a brief to an approved film, with a person
signing off every creative step.**

Making a short film with AI usually means stitching together a chat model, an image tool, a video tool, a voice tool
and an editor — with prompts, files and approvals scattered between them. **Cinesaturn puts that whole production in
one desktop application on your own computer.** Local models draft the concept, screenplay, storyboard, images,
motion clips and narration; you review and approve each step; Cinesaturn assembles, renders and checks the film and
records exactly which file was approved.

- **Version 1.0.0** · **Apache License 2.0** · **Windows 10/11 x64** (validated on Windows 11)
- No account, no subscription, no paid API, no telemetry. Models and runtimes run on your machine.
- Eight production workflows — from original short films to training, documentary and incident-learning films —
  on one shared production engine.

> Cinesaturn was developed under the working name *CineForge AI Studio*. Version 1.0.0 still uses that name for its
> installer, Start-menu entry, program folder, executables and storage folders, so existing installations keep
> working. The user manual further down this page is the same one the application shows under **About → README**.

**Jump to:** [Capabilities](#key-capabilities) · [Workflows](#eight-workflows-one-engine) ·
[How it works](#how-it-works) · [Architecture](#architecture) · [Privacy](#local-first-and-privacy) ·
[Requirements](#system-requirements) · [Getting started](#getting-started) · [Project structure](#project-structure) ·
[Testing](#testing-and-quality) · [Limitations](#known-limitations-and-roadmap) · [Contributing](#contributing) ·
[User manual](#user-manual)

## Key capabilities

Everything listed here is implemented in 1.0.0. Items marked *optional* need extra models or a suitable GPU; items
marked *experimental* or *limited* are described honestly in [Known limitations](#known-limitations-and-roadmap).

| Area | What Cinesaturn does |
|---|---|
| **Creative development** | Versioned creative briefs per workflow; uploaded source documents (PDF/DOCX with a text layer) with passage search. |
| **AI Director** | Drafts several film concepts and a production plan from the brief; edit, refine, regenerate and approve an exact concept version. |
| **Screenplay** | Scene-by-scene screenplay generation and revision, editable text, Fountain export, approval gate. |
| **Storyboard and shot planning** | Shot lists with camera, transitions and timing; locked character and location identities; per-scene retry. |
| **Visual consistency** | Reference images per character and location (IP-Adapter), face references, identity checks before approval. |
| **AI image generation** | SDXL checkpoints through ComfyUI, several models side by side with per-shot model choice, seeds and settings recorded, automatic quality checks as evidence for the reviewer. |
| **AI video (image-to-video)** — *optional, limited* | Wan 2.2 TI2V 5B animates an approved frame into a short clip; Wan 2.2 S2V 14B lip-syncs an approved speech take. Clips are a few seconds long. Shots without a clip are rendered as stills with camera motion. |
| **Voice Studio** — *optional* | Consent-based voice profiles for authorised speakers only (Maya 2, NVIDIA GPU), quick clone and guided trainer, long-script Text-to-Voice, audited consent and revocation. English and Hindi measured; Gujarati *experimental*. |
| **Text-to-speech** | Piper voices (CPU, installed from Settings) and Windows SAPI. |
| **Audio production** | Narration and dialogue takes, imported music and effects, versioned mixes, loudness and silence checks, subtitles. |
| **Editing and timeline** | Versioned timelines built from approved shots and clips, preview renders, history of every version. |
| **Rendering and final film** | FFmpeg render with stages and measured progress, production QA (black frames, freezes, silence, loudness), contact sheet, exact-file final-film approval by SHA-256. |
| **Poster & Banner Studio** | Print and digital posters, banners and social sizes; AI artwork without text; text drawn with bundled fonts (English and nine Indian scripts); technical checks; PNG/JPEG/WebP/PDF export. |
| **Asset Library** | Every image, clip and audio file with provenance (project, stage, model, settings, seed) and an SHA-256 integrity check. |
| **Storage Manager** | Measured disk use per category with file-level inventories, previews, search and filters; protected files (approved, referenced, in use) explain why they stay. |
| **Trash and restore** | Deleting moves items to Trash with their records; restore puts them back without overwriting; permanent deletion and Empty Trash ask for confirmation. |
| **Models and runtimes** | Image-model discovery and validation, automatic ComfyUI start/stop, GPU hand-over between Ollama, ComfyUI and the voice worker, Piper runtime and voice manager, task routing between text models. |
| **Backup and recovery** | Studio backups (database snapshot + data, SHA-256 manifest), verification, automatic backup before every database upgrade, command-line restore; project export packages. |
| **Processing tray** | One place for running and finished jobs across studios, with real progress only where it is measured. |
| **Help and appearance** | Built-in interactive tutorial with diagrams, in-app README and architecture viewer, global search, notifications, Theme Studio and a glass appearance. |

## Eight workflows, one engine

All eight workflows use the same studios, data model and approval pipeline. A workflow defines what its brief asks
for, which rules the AI must follow and where a person must sign off — not a separate application.

| Workflow | What it is for |
|---|---|
| **AI Filmmaking** | Original films and short films from a story concept, with a small cast and no real people or franchises. |
| **Industrial Safety LFI** | Learning-from-incidents films built from an incident investigation report: facts are extracted and verified by a person before any creative work, and individuals are never blamed. |
| **Product Explainer** | A product's features and benefits, using only the claims in the brief and the product images supplied. |
| **Corporate Films** | Company overviews, culture, change and recruitment films limited to approved messages; real executives are not depicted. |
| **Education & Training** | Instructional films with learning objectives, plain language, recaps, knowledge checks and burned-in subtitles. |
| **Documentaries** | Factual films from sources: only source-supported facts, no invented quotes, AI imagery labelled as illustration. |
| **Marketing & Promotional** | Campaign and social films with approved claims, on-screen disclaimers and vertical 9:16 output by default. |
| **Creative Storytelling** | Narrated original or public-domain stories with at most three main characters. |

Seven workflows share 11 stages; Industrial Safety LFI has 15. Definitions live in
[`backend/app/workflows/definitions/`](backend/app/workflows/definitions).

## How it works

```mermaid
flowchart TD
    B["Creative brief"] --> D["AI Director<br/>concepts and plan"]
    D --> S["Screenplay"]
    S --> SB["Storyboard<br/>and shot plan"]
    SB --> A["Characters, locations<br/>and reference assets"]
    A --> IV["Image generation<br/>and optional video clips"]
    IV --> VA["Voice and<br/>audio mix"]
    VA --> E["Editing<br/>timeline"]
    E --> R["Render and<br/>production QA"]
    R --> F["Approved<br/>final film"]
```

Every creative stage ends with a human decision: drafts can be edited, regenerated or rejected, and nothing moves on
until it is approved. Automatic checks (identity, image quality, clip consistency, audio levels, black frames and
freezes) are evidence for the reviewer — they never approve anything themselves. Each generated item records its
model, settings, seed and SHA-256, and the final approval names the exact film file.

## Architecture

```mermaid
flowchart TB
    subgraph Desktop["Desktop application (Windows)"]
        UI["React 19 + TypeScript interface"]
        Shell["Tauri 2 shell (Rust)"]
    end
    subgraph Service["Local service (Python 3.12, FastAPI)"]
        Engines["Shared engines: director, screenplay, storyboard,<br/>images, video, voice, audio, editing, render, QA"]
        GPU["GPU coordinator and job runner"]
        DB[("SQLite database<br/>Alembic migrations")]
        Files[("Local storage root:<br/>data, backups, config")]
    end
    subgraph Runtimes["Local runtimes (installed separately)"]
        Ollama["Ollama<br/>text and vision models"]
        Comfy["ComfyUI<br/>image and video models"]
        Voice["Voice Studio worker"]
        Piper["Piper (CPU)"]
        FFmpeg["FFmpeg"]
    end
    Shell -- "starts and stops" --> Service
    UI -- "HTTP on 127.0.0.1" --> Engines
    Engines --> GPU
    GPU --> Ollama
    GPU --> Comfy
    GPU --> Voice
    Engines --> Piper
    Engines --> FFmpeg
    Engines --> DB
    Engines --> Files
```

| Layer | Technology |
|---|---|
| Desktop shell and installer | Tauri 2 (Rust, WebView2), per-user NSIS installer, single-instance window that starts and stops the local service |
| Interface | React 19, TypeScript, Vite; Mermaid for tutorial diagrams |
| Local service | Python 3.12, FastAPI, SQLAlchemy 2, Pydantic, packaged with PyInstaller; listens on the loopback address only |
| Data | SQLite with additive Alembic migrations (`0001`–`0018`); a verified backup is taken before every upgrade |
| Text and vision AI | Ollama (for example `qwen3:14b`, `qwen2.5vl:7b`) with task routing between models |
| Images and video | ComfyUI with IPAdapter Plus; Cinesaturn starts ComfyUI when needed and stops only the instance it started |
| Voice | Isolated Voice Studio worker (Maya 2), Piper in a separate CPU process, Windows SAPI |
| GPU | One owner at a time: the coordinator hands the GPU between Ollama, ComfyUI and the voice worker |
| Rendering | FFmpeg / ffprobe for previews, final films, QA and contact sheets |
| Storage | One storage root (data, backups, config) that can live on any drive; models and runtimes stay in their own folders |

The full technical description — data model, API, GPU orchestration, storage, security and testing — is in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Local-first and privacy

- **Runs on your computer.** Text, image, video and voice generation, editing and rendering use local runtimes. No
  cloud service, account, API key or subscription is required.
- **No automatic uploads, telemetry, accounts or update checks.** Projects, documents, media and voice recordings
  stay in your storage folder. The internet is used only for downloads you start (model scripts, `ollama pull`,
  Piper runtime and voices); generating text, images, video, speech and films works offline. The service listens on
  the loopback address only.
- **Remote AI services are off.** Every provider talks to `127.0.0.1` or a local process. A remote API would have to
  be enabled deliberately (`allow_remote_providers` in the provider settings file), and offline mode blocks it
  regardless. Settings → Network and privacy lists every connection with its address and purpose.
- **Voice cloning is consent-gated.** A voice profile cannot be prepared or used until the speaker's consent is
  recorded; revocation blocks it at once, and consent events are audited.
- **Know the limits.** Backups are not encrypted, the local service has no per-session token, and the installer is
  not code-signed. Models and voices you download keep their own licences, some of them non-commercial — see the
  [component inventory](docs/policy/COMPONENT_INVENTORY.md).

## System requirements

The development and test machine is a Windows 11 PC with an **NVIDIA RTX 3060 12 GB**. That is the tested example,
not a minimum.

| | Standard Mode | GPU Production Mode |
|---|---|---|
| What works | Everything except image and video generation: briefs, AI Director, screenplay, storyboard, Piper and SAPI speech, audio, editing, rendering, Storage Manager | All of Standard Mode plus image generation, video clips and Voice Studio cloning |
| Operating system | Windows 11 x64 (validated); Windows 10 22H2 x64 expected to work but untested | same |
| GPU | Not needed (text generation on the CPU is slower) | NVIDIA GPU with at least 8000 MiB of video memory enables the mode; tested on an RTX 3060 12 GB; cards under 12 GB are untested for SDXL with references |
| CPU and RAM | Not measured; the test PC has a Core i9-12900K and 64 GB RAM | same |
| Rights | Standard user, no administrator rights | same |

| Component | Needed for | Approximate size |
|---|---|---|
| Cinesaturn application | everything | about 80 MB |
| Ollama + text and vision models | AI Director, screenplay, storyboard, reviews | several GB per model |
| ComfyUI + SDXL checkpoints and adapters | image generation | several GB per checkpoint, plus the ComfyUI runtime |
| Wan 2.2 video models | *optional* video clips and lip sync | large; see the component matrix |
| Voice Studio runtime | *optional* voice cloning (NVIDIA GPU, about 7.6 GB of video memory) | about 35 GB |
| Piper runtime and voices | *optional* CPU narration | about 164 MB plus voices |
| FFmpeg | rendering | separate download |

The complete measured set of models and runtimes is about **110 GB**, plus the ComfyUI runtime. Exact sources,
sizes and storage advice are in the [component download matrix](#5-component-download-matrix) and
[recommended storage architecture](#6-recommended-storage-architecture).

## Getting started

**No installer has been published on GitHub yet.** Installers will be published only after acceptance on a clean
computer. Until then, Cinesaturn is built from source on Windows.

### Developer setup (from source)

Prerequisites: Git, Python 3.12 (conda or venv), Node.js 22 and npm.

```powershell
git clone https://github.com/VijayVarma1/cinesaturn.git
cd cinesaturn
conda create -n cineforge python=3.12 ; conda activate cineforge   # the helper scripts expect this env name
pip install -r backend\requirements.txt
cd frontend ; npm ci ; cd ..
.\scripts\windows\start-backend.ps1      # local service on http://127.0.0.1:8000
.\scripts\windows\start-frontend.ps1     # interface on http://localhost:5173
# without conda: (in a Python 3.12 venv) cd backend ; python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

### Building the desktop application

The Windows installer and portable package are built locally with the scripts in `scripts\windows\build\`
(PyInstaller for the service, Tauri for the shell). Build-tool setup and the release process are described in
[CONTRIBUTING.md](CONTRIBUTING.md) and [INSTALLATION_AND_DEPLOYMENT.md](docs/release/INSTALLATION_AND_DEPLOYMENT.md).

### AI models and runtimes (set up separately)

Cinesaturn does not ship models. For a working studio:

1. **FFmpeg** — set its location in Settings → Renderer.
2. **Ollama** — install it and pull `qwen3:14b` and `qwen2.5vl:7b`.
3. **ComfyUI** with the IPAdapter Plus nodes and at least one SDXL checkpoint — for images.
4. *Optional:* Wan 2.2 models for video clips, the Voice Studio runtime for voice cloning, Piper for CPU narration.

The [first-time setup](#4-first-time-setup) and [component matrix](#5-component-download-matrix) in the manual below
list every download, its licence and where to store it.

## Screenshots and demonstrations

Screenshots and a short demonstration film are being prepared and will be added here. Until then, the
[tutorial in written form](docs/tutorial/README.md) walks through every screen with diagrams.

## Project structure

```text
cinesaturn/
├── backend/            Local service: FastAPI app, engines, migrations, tests, packaging
│   ├── app/            API routers and engines (director, screenplay, storyboard, images, video, voice,
│   │                   audio, editing, quality, lfi, storage, progress, workflows, ...)
│   ├── migrations/     Alembic migrations 0001–0018
│   └── tests/          Backend test suite (pytest)
├── frontend/           Desktop interface: React + TypeScript (src/), Tauri shell (src-tauri/)
├── scripts/
│   ├── ci/             Repository checks: privacy, links, licences, migrations, .gitignore
│   ├── release/        Notices, credits, tutorial export, version tools
│   └── windows/        Start, build, test and runtime set-up scripts
├── docs/               Architecture, tutorial, user guide, technical notes, policies, release records
├── VERSION             1.0.0
└── LICENSE, NOTICE, CONTRIBUTING.md, CODE_OF_CONDUCT.md, SECURITY.md, CHANGELOG.md
```

## Testing and quality

| Check | Command |
|---|---|
| Backend tests (pytest; runtimes are mocked, data goes to a temporary folder) | `.\scripts\windows\run-tests.ps1` or `cd backend ; python -m pytest` |
| Frontend tests (Vitest), type check, lint, build | `cd frontend ; npm test ; npx tsc -b ; npm run lint ; npm run build` |
| Tutorial consistency | `python scripts/release/export_tutorial_docs.py --check` |
| Repository checks | `python scripts/ci/privacy_scan.py`, `check_links.py`, `check_license.py`, `check_migrations.py`, `check_gitignore.py` |

At the time of writing the backend suite has more than 500 tests and the frontend suite about 190. Live checks with
real models (image calibration, video feasibility, voice acceptance) are scripts under `scripts/windows/` and run on
a GPU workstation. Acceptance records for the reference workstation are in [docs/release/](docs/release). 1.0.0 has
not yet been accepted on a separate, clean Windows computer.

## Known limitations and roadmap

**Limitations in 1.0.0**

- Windows only. Linux and macOS desktop builds are not supported; groundwork for portability exists in the backend.
- No published installer yet, and the installer is not code-signed (Windows SmartScreen may ask once).
- Image generation is validated on one GPU (RTX 3060 12 GB); other GPUs are untested. Only SDXL checkpoints are
  supported for multi-model generation.
- Video clips are a few seconds long; faces can drift; lip sync is approximate.
- Voice cloning needs an NVIDIA GPU and is measured for English and Hindi; Gujarati is experimental.
- No OCR: scanned documents need a text layer.
- Backups are not encrypted; the local service has no per-session token.

The complete list is in [Known limitations](#47-known-limitations) in the manual.

**Roadmap** (no dates promised): a published, verified Windows installer after clean-machine acceptance;
screenshots and a demonstration film; broader GPU validation; continued portability work.

## Contributing

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) for development setup, tests, the Developer
Certificate of Origin sign-off ([DCO](DCO)) and licence rules, and follow the [Code of Conduct](CODE_OF_CONDUCT.md).

- Bugs and ideas: open a GitHub issue with steps to reproduce, your Windows version and GPU.
- Code: fork, create a branch, keep the backend and frontend tests passing, and open a pull request.
- Security problems: report privately as described in [SECURITY.md](SECURITY.md), not in a public issue.

Changes are recorded in [CHANGELOG.md](CHANGELOG.md).

## Licence and acknowledgements

Cinesaturn's own code is licensed under the [Apache License 2.0](LICENSE) (see [NOTICE](NOTICE)) and is free to use,
study, modify and redistribute, including commercially — see the
[free and open-source policy](docs/policy/FREE_AND_OPEN_SOURCE_POLICY.md). Models, voices and runtimes are not part
of Cinesaturn and keep their own licences.

Cinesaturn is built on many open-source projects, model authors and dataset contributors. The categorised inventory
is in the application (**About → Acknowledgements & Credits**) and in
[ACKNOWLEDGEMENTS.md](docs/release/ACKNOWLEDGEMENTS.md); licence texts are in
[THIRD_PARTY_NOTICES.md](docs/release/THIRD_PARTY_NOTICES.md).

Project home: [github.com/VijayVarma1/cinesaturn](https://github.com/VijayVarma1/cinesaturn).

---

# User manual

This user manual is also available inside the application: **About (ⓘ in the toolbar) → README**. The technical
description is [ARCHITECTURE](docs/ARCHITECTURE.md); the interactive tutorial (toolbar → Tutorial) teaches the same
material step by step.

> **How to read this manual.** Part A gets Cinesaturn installed and tells you exactly what to download. Part B walks
> through making a film. Part C covers appearance and help. Part D explains every Settings section in detail. Part E
> is reference: troubleshooting, limitations, credits.

## Contents

**Part A — Getting started**
[1. Product overview](#1-product-overview) ·
[2. System requirements](#2-system-requirements) ·
[3. Installation](#3-installation) ·
[4. First-time setup](#4-first-time-setup) ·
[5. Component download matrix](#5-component-download-matrix) ·
[6. Recommended storage architecture](#6-recommended-storage-architecture)

**Part B — Making films**
[7. Workflow Library](#7-workflow-library) ·
[8. Complete project lifecycle](#8-complete-project-lifecycle) ·
[9. The eight workflows](#9-the-eight-workflows) ·
[10. AI Director](#10-ai-director) ·
[11. Screenplay Studio](#11-screenplay-studio) ·
[12. Storyboards](#12-storyboards) ·
[13. Image Studio](#13-image-studio) ·
[14. Video Studio](#14-video-studio) ·
[15. Voice Studio](#15-voice-studio) ·
[16. Piper in Voice Studio](#16-piper-in-voice-studio) ·
[17. Audio Studio](#17-audio-studio) ·
[18. Editing Studio](#18-editing-studio) ·
[19. Final Film](#19-final-film) ·
[20. Production](#20-production) ·
[21. Asset Library](#21-asset-library) ·
[22. Poster & Banner Studio](#22-poster--banner-studio)

**Part C — Appearance and help**
[23. Theme Studio](#23-theme-studio) ·
[24. Glassmorphism appearance](#24-glassmorphism-appearance) ·
[25. About menu](#25-about-menu) ·
[26. Tutorial and help](#26-tutorial-and-help)

**Part D — Settings guide**
[27. Settings overview](#27-settings-overview) ·
[28. Providers](#28-providers) ·
[29. GPU](#29-gpu) ·
[30. Loaded models](#30-loaded-models) ·
[31. Diagnostics](#31-diagnostics) ·
[32. Operating mode](#32-operating-mode) ·
[33. Storage locations](#33-storage-locations) ·
[34. Storage recommendations](#34-storage-recommendations) ·
[35. Image engine (ComfyUI)](#35-image-engine-comfyui) ·
[36. Image models](#36-image-models) ·
[37. Piper text-to-speech](#37-piper-text-to-speech) ·
[38. Installed voices](#38-installed-voices) ·
[39. Voice library](#39-voice-library) ·
[40. Renderer (FFmpeg)](#40-renderer-ffmpeg) ·
[41. Network and privacy](#41-network-and-privacy) ·
[42. Backups](#42-backups) ·
[43. Storage clean-up](#43-storage-clean-up) ·
[44. Models and task routing](#44-models-and-task-routing) ·
[45. Test text generation](#45-test-text-generation)

**Part E — Reference**
[46. Troubleshooting](#46-troubleshooting) ·
[47. Known limitations](#47-known-limitations) ·
[48. Acknowledgements](#48-acknowledgements) ·
[49. Third-party notices](#49-third-party-notices) ·
[50. Documentation index](#50-documentation-index) ·
[51. Development, testing and release](#51-development-testing-and-release)

---

# Part A — Getting started

## 1. Product overview

Cinesaturn is a **studio**, not a single generator. One shared set of production engines — AI Director, screenplay,
storyboard, image, video, voice, audio, editing, rendering and quality checks — serves eight production workflows.

- **End to end.** Brief → concept → production plan → screenplay → storyboard → images → (video) → speech and music
  → edit → render → quality review → approved film → export.
- **Workflow-driven, not prompt-driven.** You do not write image prompts. A workflow decides what the brief asks
  for, which rules the AI must follow (for example "documentaries may only use facts from the listed sources") and
  where a person must sign off. Each stage works from the approved output of the stage before it.
- **AI assists, people decide.** Everything generated is a candidate. Images, clips, takes, mixes, timelines and the
  final film are approved one by one. Automatic checks are evidence for the reviewer and never approve anything.
- **Traceable.** Every generated item keeps its exact specification, model, settings and SHA-256 fingerprint; edits
  create new versions; the final-film approval records the exact file.
- **Local-first.** The interface talks to a service on `127.0.0.1`, which calls local runtimes (Ollama, ComfyUI, the
  Voice Studio worker, Piper, FFmpeg). No accounts, no telemetry, no update checks, no uploads.

```mermaid
flowchart LR
    Idea[Idea · brief · source document] --> CF[Cinesaturn<br/>workflow · stages · approvals]
    CF --> Film[Approved film<br/>MP4 + project package]
    CF <--> RT[Local AI on this PC<br/>Ollama · ComfyUI · Voice worker · Piper · FFmpeg]
    You((You)) -- review and approve --> CF
```

### What you get with the installer, and what you add

The installer contains **only the application** (about 80 MB): the desktop window, the local service, the database
and the bundled fonts and documents. AI models and runtimes are separate downloads that you choose (§5). Without any
of them Cinesaturn still runs: projects, briefs, storyboard editing, timelines, subtitles, backups and the asset
library work immediately; each AI feature tells you which component it needs.

## 2. System requirements

| | Tested / recommended | Minimum or untested |
|---|---|---|
| Operating system | Windows 11 x64 (tested) | Windows 10 22H2 x64 is untested |
| Rights | standard user, no administrator rights | |
| GPU (GPU Production Mode) | NVIDIA GeForce RTX 3060 12 GB (tested; image generation peaks at about 11.5 GB of the card) | an NVIDIA GPU with ≥ 8000 MiB enables image and video generation; less than 12 GB is **untested** for SDXL with references |
| CPU / RAM | Intel i9-12900K, 64 GB RAM (the studio PC used for all measurements) | not measured |
| Disk | see §6 — the full set of image, video, voice and text models measured about 110 GB, plus the ComfyUI runtime (not measured) | the application alone: about 80 MB |
| Standard Mode | no suitable GPU: everything except image and video generation (text needs Ollama, slower on CPU; Voice Studio's engine needs an NVIDIA GPU; Piper and Windows SAPI run on the CPU) | |

The RTX 3060 12 GB is the **tested example, not a requirement**. On that card the 14B text model (about 9.4 GB) and
an SDXL checkpoint with references (about 7 GB plus working memory) do not fit together, so Cinesaturn gives the GPU
to one engine at a time (§29). Expect model hand-overs of a few seconds between writing and image generation.

## 3. Installation

No installer has been published on GitHub yet; until one is, build Cinesaturn from source (see
[Getting started](#getting-started)). For an installer built locally or provided to you:

**To install Cinesaturn:**

1. Download `CineForge-AI-Studio_1.0.0_x64-setup.exe` and `SHA256SUMS.txt` from the same release folder.
2. Open PowerShell in that folder and run `Get-FileHash .\CineForge-AI-Studio_1.0.0_x64-setup.exe`. The hash must
   equal the line for the installer in `SHA256SUMS.txt`. If it does not, do not run it.
3. Run the installer as yourself. It installs per user, needs no administrator rights and shows no UAC prompt. It is
   not code-signed, so Windows SmartScreen may ask once (*More info → Run anyway*).
4. Start the application from the Start menu or the desktop shortcut. In 1.0.0 the entry is still named
   **CineForge AI Studio** (the installer identity is unchanged so that existing installations upgrade in place).

**Portable alternative:** unzip the portable build and run `CineForge AI Studio.exe`. Its data is kept in a
`CineForgeData` folder beside the program (a `portable.flag` file switches this on).

**Where data goes by default:** `%LOCALAPPDATA%\CineForgeStudio`. You can choose another drive on first start
(§34) or later. Full guide: [INSTALLATION_AND_DEPLOYMENT.md](docs/release/INSTALLATION_AND_DEPLOYMENT.md).

## 4. First-time setup

1. **Storage.** A new installation shows *Where should Cinesaturn keep your work?* on the Dashboard (§34). Accept the
   recommendation, choose your own folder, keep the default, or skip. Existing installations are never asked.
2. **Renderer.** Settings → *Renderer (FFmpeg)*: point Cinesaturn at an approved `ffmpeg.exe` (§40) until it says
   *Ready*. Without it you cannot edit, render or check films.
3. **Text AI.** Install Ollama, start it, then run `ollama pull qwen3:14b` and `ollama pull qwen2.5vl:7b` (§5 B).
   Settings → *Test text generation* → *Run test* must return a sentence (§45).
4. **Operating mode.** Settings → *Operating mode* says whether GPU Production Mode is available on your PC (§32).
5. **Images (GPU Production Mode).** Install ComfyUI with the IPAdapter Plus nodes and models (§5 C), then Settings →
   *Image engine (ComfyUI)* → choose the ComfyUI folder once; it should become *Online* (§35). Settings → *Image
   models* → *Validate* a model until it is *Ready* (§36).
6. **Optional:** video models (§5 D), Voice Studio runtime, Piper (§37), the upscaler for posters.
7. **Diagnostics.** Settings → *Diagnostics* should say *ok* or list only things you deliberately left out (§31).
8. **Backup.** Settings → *Backups* → *Create backup* once your first project exists (§42).

## 5. Component download matrix

The Cinesaturn installer is **not** the AI. Everything below except row A1 is optional for starting Cinesaturn, but
each enables features. Sizes are file sizes measured on the reference studio PC unless marked "as listed" (taken from
the publisher's page). Download sources are the official repositories the Cinesaturn scripts use; the scripts check
SHA-256 where a published checksum exists.

| # | Component | Mandatory or optional | Purpose | Download source | Approx. size | Recommended storage | Required for |
|---|---|---|---|---|---|---|---|
| **A. Core application** | | | | | | | |
| A1 | Cinesaturn (desktop shell, local service, frontend, SQLite database, fonts) | **mandatory** | the application | Cinesaturn release folder (installer or portable zip + `SHA256SUMS.txt`) | about 80 MB | default program folder (SSD) | everything |
| **B. Text and reasoning AI** | | | | | | | |
| B1 | Ollama | mandatory for AI writing | runs the text and vision models on `127.0.0.1:11434` | [ollama.com/download](https://ollama.com/download) | installer, size varies by version | default (its models: see B2) | AI Director, screenplay, storyboard, LFI, poster brief, checks |
| B2 | `qwen3:14b` (Qwen3 14B, Apache-2.0) | mandatory for AI writing | writing, structured output | `ollama pull qwen3:14b` | 9.3 GB (as listed) | Ollama models folder on SSD | concepts, plan, screenplay, storyboard |
| B3 | `qwen2.5vl:7b` (Qwen2.5-VL 7B) | mandatory for reference checks and document images | vision | `ollama pull qwen2.5vl:7b` | 6.0 GB (as listed) | Ollama models folder on SSD | reference consistency, document understanding |
| B4 | `nomic-embed-text` (Apache-2.0) | optional | document search embeddings (CPU) | `ollama pull nomic-embed-text` | 274 MB (as listed, third-party list) | Ollama models folder | semantic document search (keyword search works without it) |
| **C. Image generation** | | | | | | | |
| C1 | ComfyUI (with its own Python environment) | mandatory for images | image and video engine on `127.0.0.1:8188` | [github.com/comfyanonymous/ComfyUI](https://github.com/comfyanonymous/ComfyUI) | runtime size varies; not measured | SSD | Image Studio, posters, video |
| C2 | `ComfyUI_IPAdapter_plus` custom nodes | mandatory for images | reference-image consistency nodes | [github.com/cubiq/ComfyUI_IPAdapter_plus](https://github.com/cubiq/ComfyUI_IPAdapter_plus) into `ComfyUI\custom_nodes` | small | inside ComfyUI | every image (the workflow uses IPAdapter Plus) |
| C3 | Juggernaut XL (Ragnarok) `juggernautXL_ragnarok.safetensors` | mandatory: at least one SDXL checkpoint | default image model | Hugging Face / the model's official page (`scripts\windows\images\download-model.ps1`) | 7.1 GB | `models\checkpoints` on SSD | Image Studio |
| C4 | RealVisXL V5.0 `RealVisXL_V5.0_fp16.safetensors` | optional | alternative image model | Hugging Face `SG161222/RealVisXL_V5.0` (`download-model.ps1`) | 6.9 GB | `models\checkpoints` | per-shot model choice |
| C5 | IP-Adapter Plus SDXL `ip-adapter-plus_sdxl_vit-h.safetensors` (Apache-2.0) | mandatory for images | reference conditioning | Hugging Face `h94/IP-Adapter` | 0.85 GB | `models\ipadapter` | references |
| C6 | IP-Adapter Plus Face SDXL `ip-adapter-plus-face_sdxl_vit-h.safetensors` (Apache-2.0) | optional | face references | `scripts\windows\download-face-adapter.ps1` (h94/IP-Adapter) | 0.85 GB | `models\ipadapter` | character faces |
| C7 | CLIP-ViT-H-14 `CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors` (MIT) | mandatory for images | image encoder used by IP-Adapter | Hugging Face (laion CLIP-ViT-H-14) | 2.5 GB | `models\clip_vision` | references |
| C8 | Real-ESRGAN x4plus `RealESRGAN_x4plus.pth` (BSD-3-Clause) | optional | 2×–4× upscaling | [github.com/xinntao/Real-ESRGAN v0.1.0](https://github.com/xinntao/Real-ESRGAN/releases/tag/v0.1.0) | 67 MB | `models\upscale_models` | Poster & Banner Studio HD, Super HD, Ultra HD |
| **D. Video generation** (all via `scripts\windows\download-video-models.ps1`, Hugging Face Comfy-Org repackaged files) | | | | | | | |
| D1 | Wan 2.2 TI2V 5B `wan2.2_ti2v_5B_fp16.safetensors` (Apache-2.0) | optional | movement clips | Comfy-Org Wan 2.2 repackaged | 10.0 GB | `models\diffusion_models` | Video Studio movement |
| D2 | Wan 2.2 VAE `wan2.2_vae.safetensors` | required with D1 | VAE for the 5B model | same | 1.4 GB | `models\vae` | movement |
| D3 | UMT5-XXL fp8 `umt5_xxl_fp8_e4m3fn_scaled.safetensors` | required with D1 or D4 | text encoder (both video models) | same | 6.7 GB | `models\text_encoders` | movement, lip sync |
| D4 | Wan 2.2 S2V 14B fp8 `wan2.2_s2v_14B_fp8_scaled.safetensors` (Apache-2.0) | optional | lip sync | same | 16.4 GB | `models\diffusion_models` | lip sync |
| D5 | Wan 2.1 VAE `wan_2.1_vae.safetensors` | required with D4 | VAE for lip sync | same | 0.25 GB | `models\vae` | lip sync |
| D6 | wav2vec2 large English fp16 `wav2vec2_large_english_fp16.safetensors` | required with D4 | speech encoder | same | not measured separately | `ComfyUI\models\audio_encoders` | lip sync |
| D7 | lightx2v 4-step LoRA `wan2.2_t2v_lightx2v_4steps_lora_v1.1_high_noise.safetensors` | required with D4 | 4-step speed-up | same | 1.2 GB | `models\loras` | lip sync |
| **E. Voice and audio** | | | | | | | |
| E1 | Windows SAPI | built in | narration with Windows voices | part of Windows | — | — | basic narration |
| E2 | Voice Studio runtime (Maya 2 Native) | optional | consent-based voice cloning (NVIDIA GPU, about 7.6 GB VRAM) | `scripts\windows\voice\install-voice-runtime.ps1` | about 35 GB | SSD, its own folder | Voice Studio profiles |
| E3 | Piper runtime (Python 3.12.10 embeddable + piper-tts 1.9.0, GPL-3.0-or-later) | optional | pre-trained voices on the CPU | Settings → Piper text-to-speech → *Install* (python.org, PyPI; SHA-256 checked) | about 72 MB download, 164 MB installed | inside studio data (`data\piper\runtime`) | Piper narration |
| E4 | Piper voices | optional | one voice model each | Settings → Piper → Voice library (rhasspy/piper-voices on Hugging Face) | about 20–120 MB each | inside studio data (`data\piper\voices`) | Piper narration |
| **F. Rendering** | | | | | | | |
| F1 | FFmpeg + ffprobe (a build with libx264, `xfade`, `zoompan`) | **mandatory for editing and rendering** | editing, rendering, QA | an approved FFmpeg build of your choice (FFmpeg is **not bundled**) | varies by build | any folder; set the path in Settings | Editing Studio, Final Film |
| **G. Optional utilities** | | | | | | | |
| G1 | `nomic-embed-text` | optional | semantic search | see B4 | | | document search |
| G2 | OCR | not provided | — | Cinesaturn 1.0.0 has no OCR engine; scanned PDFs without a text layer are not read | | | |

**Licences and commercial use.** Model licences differ and some forbid commercial use or attach conditions. The
licences Cinesaturn could verify are listed in *About → Acknowledgements & Credits* and in
[THIRD_PARTY_NOTICES](docs/release/THIRD_PARTY_NOTICES.md). Check each model's licence on its official page before
professional work; Cinesaturn does not give legal advice.

**Verifying a download.** `download-model.ps1` installs a checkpoint only if its SHA-256 matches; Settings → Image
models → *Validate* runs a real test image. Piper checks every file against the published SHA-256 or MD5. For files
you download yourself, compare `Get-FileHash <file>` with the publisher's checksum when one is published.

**Updating.** Ollama models: `ollama pull <name>` again. Image models: download the new file, then *Refresh models*
and *Validate*. Piper: Settings → Piper → *Update*. FFmpeg: replace the files and press *Check* in Settings →
Renderer. Video models: re-run the download script (it skips files that are already correct).

## 6. Recommended storage architecture

Cinesaturn does **not** require particular drive letters. The layout below is a recommendation for a typical Windows
PC with one fast system SSD and a second drive; adapt it to your drives.

| Category | Recommended | Why |
|---|---|---|
| Application | default install folder on the system drive | small (about 80 MB) and read-only |
| Studio data (projects, media, database, settings, Piper) | a **second SSD**, e.g. `E:\CineForgeData` | grows with every project; fast access for previews and renders |
| Image and video models (ComfyUI `models`) | an SSD | a 7 GB checkpoint loads in seconds from an SSD, much slower from an HDD |
| Ollama models | an SSD (set `OLLAMA_MODELS` in Windows if not on C:) | text models load on every hand-over |
| Voice Studio runtime | an SSD | about 35 GB, loaded per session |
| Temporary files | inside the studio data folder (`temp`) — automatic | removed by Cinesaturn after a day |
| Backups | an **HDD or external disk** in addition to the studio folder | large, written rarely; a backup on the same disk does not protect against a disk failure |

**SSD versus HDD.** Use SSDs where loading speed matters (models, runtimes, active projects). Use an HDD for archives
and backup copies. Keep at least 20 GB free on every drive Cinesaturn writes to: Settings warns below that.

**Example — the reference studio PC (an illustration, not a recommendation for your PC).** Studio data on a
second drive (for example `D:\CinesaturnData`); ComfyUI models on the same drive (checkpoints 20 GB for three SDXL
files, diffusion models 25 GB, text encoders 6.3 GB, CLIP vision 2.4 GB, IP-Adapter 1.6 GB, VAE 1.6 GB, LoRA 1.2 GB,
upscaler 64 MB). A studio with one finished short film used about 1.2 GB of studio data.

```mermaid
flowchart TB
    subgraph SSD1[System SSD]
      APP[Cinesaturn program]
    end
    subgraph SSD2[Data SSD]
      ROOT[Studio data folder<br/>database · data · config · backups · temp · runtime]
      MODELS[ComfyUI models]
      OLL[Ollama models]
      VOICE[Voice runtime]
    end
    subgraph HDD[HDD or external disk]
      COPY[Copies of studio backups]
    end
    APP --> ROOT
    ROOT -. backups copied by you .-> COPY
```

---

# Part B — Making films

## 7. Workflow Library

The Workflow Library lists the eight workflows with their stages, approval gates and required inputs.

**To start a project:**
1. Open **Workflow Library** in the sidebar.
2. Read each workflow's intended use and required inputs (§9).
3. Press **Start project** on the workflow you want, give the project a title and genre.
4. Cinesaturn opens the project in **My Projects** with its Pipeline and Creative brief.

The workflow cannot be changed later; *Duplicate setup* in Production copies a project's brief into a new project.

## 8. Complete project lifecycle

```mermaid
flowchart TD
    WL[Workflow Library] --> P[Project creation] --> B[Creative brief 🛡]
    B --> AD[AI Director: concepts → approve one exact version]
    AD --> PL[Production plan → Story development 🛡]
    PL --> S[Screenplay 🛡]
    S --> VI[Visual identities locked<br/>reference images]
    VI --> SB[Storyboard & shot plan 🛡]
    SB --> IMG[Image generation<br/>one approved frame per shot]
    IMG --> VID[Video generation · optional]
    VID --> AU[Voice and audio<br/>approved takes]
    AU --> ED[Editing: approved timeline]
    ED --> MIX[Approved mix]
    MIX --> R[Final render]
    R --> QA[Production QA]
    QA --> FR[Contact-sheet + full-film review]
    FR --> FA[Final-film approval<br/>exact render file]
    FA --> X[Render & export · project Completed]
    X --> AR[Export package · backup · archive]
```

Only these gates exist. A stage can start when the stages before it are done; reopening a stage marks later started
stages "needs revision". The project label is *Completed* when every stage is done and returns to *In production* if
a stage is reopened.

**My Projects** shows every project; open one to see its **Pipeline** (stages and approval gates), **Creative brief**
(workflow-specific questions; every save is a version) and **Documents** (source files you attach, read locally).

## 9. The eight workflows

All eight use the same studios. Seven share 11 stages; Industrial Safety LFI has 15. Stage names in brackets replace
"Story development" in that workflow. 🛡 = approval gate in the Pipeline.

| Workflow | Intended use | Typical inputs (brief) | Specialised behaviour | Output |
|---|---|---|---|---|
| **AI Filmmaking** | Original films and short films | story concept, genre, audience, duration, visual style, aspect ratio | small cast; no real people or existing franchises | a finished short film |
| **Industrial Safety LFI** | Learning From Incidents films | the incident investigation report (required) + incident details, anonymisation | report ingestion → incident extraction → discrepancy review 🛡 → evidence verification 🛡 before any creative work; learning narrative 🛡 from verified facts; factual review 🛡; no blame of individuals | an evidence-traceable safety learning film |
| **Product Explainer** | A product's features and benefits | product information, features, benefits, audience, call to action; **product images required** | [Key messaging]; only features and claims in the brief | a short explainer |
| **Corporate Films** | Company overviews, culture, change, recruitment | organisation, purpose, approved key messages, tone, brand guidelines, sign-off | [Key messaging]; only approved messages and facts; no real executives depicted; subtitles required | an internal or external company film |
| **Education & Training** | Instruction with learning objectives | topic, objectives, learners, prior knowledge, approved sources, knowledge checks | [Learning design]; plain language; recaps and knowledge checks; subtitles burned in | a training film |
| **Documentaries** | Factual films from sources | subject, sources and the facts each supports, central question | only source-supported facts; no invented quotes; AI imagery labelled as illustration; subtitles required | a sourced factual film |
| **Marketing & Promotional** | Campaign and social films | offer, goal, key message, approved claims, call to action, disclaimers, channels | [Key messaging]; mandatory disclaimers on screen; vertical 9:16 and burned subtitles by default | a short campaign film |
| **Creative Storytelling** | Narrated original stories | story idea, form, audience, themes, visual style, duration | original or public-domain stories; at most three main characters; narrator-led | a narrated story film |

Standard stages: Creative brief 🛡 → Story development 🛡 → Screenplay 🛡 → Characters & locations → Storyboard & shot
plan 🛡 → Image generation → Video generation *(optional)* → Audio production → Editing & assembly → Quality review 🛡 →
Render & export. Workflow definitions: `backend/app/workflows/definitions/*.json`.

## 10. AI Director

Needs: an approved Creative brief and Ollama with `qwen3:14b` (§28).

**To choose a concept:**
1. Open **AI Director** with the project selected.
2. Press **Generate concepts** (three by default) — each is written from the approved brief only.
3. Edit any concept directly, or use **Improve with AI** (a proposal you accept or reject), **Regenerate** one
   concept, **Duplicate**, **Compare** versions and **Restore** an earlier one.
4. **Approve** one exact version. The production plan is then written from that version; a plan made from another
   version cannot be approved.
5. Review and approve the **Production plan**; this completes *Story development*.

## 11. Screenplay Studio

1. Open **Screenplay Studio**; the approved plan lists the scenes.
2. **Write** scene by scene (one scene per request); narration and dialogue lines are separate.
3. **Revise with notes** or edit by hand; every change is a version.
4. **Approve** the screenplay. *Export Fountain* writes the standard screenplay text format.

## 12. Storyboards

1. **Visual identities**: characters, locations and props get reference images; every character needs an approved
   reference portrait. **Lock** the identities before shots are drawn.
2. **Shot plan**: for each scene, shots with type, lens, movement, duration, characters, location and on-screen text.
3. Each shot has its own **image model** and **quality profile** (§13) — "Default" follows the studio default.
4. **Approve** the storyboard; image specifications are pinned per storyboard version.

## 13. Image Studio

Needs: GPU Production Mode, ComfyUI online and at least one *Ready* image model.

**To get an approved frame for a shot:**
1. Open **Image Studio**; shots appear in storyboard order.
2. Check the shot's model and quality profile (Standard, GPU Production, High Quality); change them if you want.
3. Press **Generate**. The ComfyUI status badge shows *Starting* while the engine loads (first image after start-up).
4. Inspect the version: enlarge, check technical result and reference consistency.
5. If it is wrong, **Regenerate**: say what is wrong, keep the model or switch to another *Ready* model (its own
   settings are used; references and weights carry over; a new seed is used).
6. **Approve** one version per shot (records the file's SHA-256 and the reviewer). Text cards are made here too.

| Layer | What it is | Effect |
|---|---|---|
| Technical integrity | measured from the file: decodes, not blank, not colour noise | *failed* blocks approval; *warning* needs "I looked at it — approve" |
| Reference consistency | the local vision model compares the frame with each identity's reference | advisory; must be acknowledged if failed |
| Human review | you look at the image | the only way an image is approved |

A technically valid image is only a sound picture file: it can still have a wrong face, a sixth finger or the wrong
mood. The checks catch broken files; the cinematic judgement is yours.

Measured on the RTX 3060 at 1344 × 768 with references: Juggernaut XL 33.7–43.1 s per image; RealVisXL V5.0
59.4–71.4 s. Details: [MULTI_MODEL_IMAGE_GENERATION.md](docs/release/MULTI_MODEL_IMAGE_GENERATION.md),
[IMAGE_QUALITY.md](docs/release/IMAGE_QUALITY.md).

## 14. Video Studio

Optional. Needs GPU Production Mode, ComfyUI and the Wan 2.2 models (§5 D).

1. Select a shot with an approved frame; describe the motion.
2. **Animate** (Wan 2.2 TI2V 5B): about 4–6 minutes per clip on an RTX 3060.
3. For dialogue, **Lip sync** an approved speech take (Wan 2.2 S2V 14B fp8).
4. An automatic check of start, middle and end frames rejects clips with an extra person or a changed face (with the
   reason). Watch and **approve** each clip. Shots without an approved clip are rendered as stills with camera motion.

Limits: clips are a few seconds long; faces can drift; lip sync is approximate.

## 15. Voice Studio

Voice profiles for **authorised speakers only**. Consent first: preparing references and generating are refused until
the speaker's consent (who, scope, languages, uses) is recorded; uploading a recording is never consent; *Revoke*
blocks the voice at once; consents, blocks, generations, exports and deletions are audited (without audio or text).

Tabs: Voice Profiles · Quick Voice Clone (one 3–15 s clip with its transcript) · Guided Voice Trainer · Text-to-Voice
(long scripts in segments, single-segment regeneration; engine Maya 2 or Piper) · Audio Library (export WAV/MP3, save
to a project) · Model & Runtime. Languages measured: **English** and **Hindi** supported, **Gujarati** experimental.

| | Maya 2 Native (Voice Studio profile) | Piper | Windows SAPI |
|---|---|---|---|
| What it is | voice cloning of an authorised speaker | conventional TTS with pre-trained voices | Windows' built-in speech |
| Consent record | required | not applicable (dataset voices) | not applicable |
| Runs on | NVIDIA GPU (about 7.6 GB) | CPU (onnxruntime) | CPU |
| Install | optional voice runtime (about 35 GB, script) | optional, Settings → Piper text-to-speech | none |
| Used in | Voice Studio, Audio Studio | Voice Studio (Text-to-Voice → Piper), Audio Studio | Audio Studio |

## 16. Piper in Voice Studio

**To narrate with Piper:**
1. Install the Piper runtime and at least one voice (§37–§39).
2. Open **Voice Studio → Text-to-Voice** and select the **Piper** engine.
3. Choose the voice (and the speaker for multi-speaker voices), speed, variation, rhythm variation and volume.
4. Paste the text and **Generate**. Long text is split at sentence ends, synthesised in a separate CPU process and
   stitched in order.
5. The take appears in the **Audio Library**: play, export WAV/MP3, or **Save to project** for Audio Studio and Editing.

## 17. Audio Studio

1. Assign a **speaker** to each screenplay voice: Windows SAPI, a Piper voice, or an authorised Voice Studio profile.
2. **Generate speech takes** line by line; listen and **approve** the take for each line.
3. Add licensed **music and effects** (your files; record their licence).
4. After the timeline exists, make and approve the **mix**.

## 18. Editing Studio

Needs FFmpeg *Ready* (§40).

1. **Generate timeline** from approved frames, clips and takes; every timeline is a version.
2. **Preview**, adjust durations, transitions and subtitles.
3. **Approve** the timeline; the *Final film* panel opens.

## 19. Final Film

1. **Render** (H.264, or H.265 where the FFmpeg build has it).
2. **Production QA** runs automatically: black frames, freezes, silence, loudness, duration, frame rate, text fit.
   Critical problems block approval.
3. Review the **contact sheet** and watch the **full film**.
4. **Approve** the exact render file (its SHA-256 is recorded). The project's last stage completes.

## 20. Production

Overview of every stage, deliverables, completion and archive. **Sync stages** updates stage status from the studios;
**Export package** writes a zip of the project's approved deliverables and records; **Duplicate setup** starts a new
project from this brief; **Archive** makes a project read-only (restorable).

**Processing progress.** The **Processing** button in the top bar (after the bell) lists every running and recently
finished operation — AI generation (batches as "item 3 of 10"), renders (stages: preparing timeline, resolving media,
encoding, writing, verifying), Voice Studio speech, poster artwork, backups, Piper installs, image-model validation and
ComfyUI start-up — with its studio, project, stage, elapsed time and, when measured, a percentage and remaining time.
Statuses: Queued, Starting, Preparing, Processing, Validating, Finalising, Completed, Failed, Cancelled. A percentage
appears only for counted work; otherwise the bar is indeterminate. Cancel appears only where the operation can stop
safely (renders, Voice Studio speech) and asks first. The tray reads the studio's job records, so it survives
navigation and reloads; **Clear finished** hides entries without changing their history.

## 21. Asset Library

Every image, clip and audio file with its provenance (project, stage, model, settings, seed) and an integrity check
against the recorded SHA-256. Filter, preview, open the source shot, or download.

## 22. Poster & Banner Studio

Sidebar item between Editing Studio and Asset Library; a design stands alone or belongs to any project.

1. **Brief**: describe the poster; the local text model drafts a structured brief. Dates, numbers, prices and contact
   details that are not in your request are removed and listed — never invented. *Write it myself* works without AI.
2. **Size**: A4–A0 with DPI, bleed and safe margin; digital posters; banners; social sizes; custom pixel sizes.
3. **Artwork** from your *Ready* image models, always **without text**: SD (native), HD, Super HD, Ultra HD
   (2×, 3×, 4× with Real-ESRGAN, labelled "upscaled"). Or use your own picture and logo.
4. **Text** is drawn by Cinesaturn with bundled OFL fonts (English and nine Indian scripts), so spelling is exact.
5. **Checks** (overflow, missing letters, bleed, overlap, measured contrast, effective DPI) must pass; **Approve** a
   version; **Export** PNG/JPEG/WebP/PDF; *Add to Asset Library*.

Details: [POSTER_STUDIO.md](docs/technical/POSTER_STUDIO.md).

---

# Part C — Appearance and help

## 23. Theme Studio

Palette icon in the toolbar, on every screen. 201 themes (Cinesaturn Violet default + 200 curated themes in 20
categories); dark, light and AMOLED. *Preview* recolours the whole app; *Apply* saves it on this computer; *Cancel
preview*, *Restore previous*, *Restore default*; *Compare* up to four themes with contrast ratios; *Customise* to
make custom themes. Every built-in theme meets WCAG 2.2 AA (4.5:1) for the checked pairs; custom themes list failing
pairs with suggestions. Details: [THEMES.md](docs/technical/THEMES.md).

## 24. Glassmorphism appearance

Since this release Cinesaturn's surfaces are **frosted glass** by default: the sidebar, the floating toolbar, cards,
panels and dialogs are translucent and blur a soft glow drawn from your theme's accent colours. The look is separate
from the colour theme — every one of the 201 themes (and your custom themes) gets its own glass, derived from its
colours.

**To change the appearance:**
1. Press the **palette** icon in the toolbar.
2. Under **Interface appearance** choose **Glassmorphism (recommended)** or **Classic** (the original solid surfaces).
3. With Glassmorphism, choose **Glass intensity**: **Subtle** (most opaque, calmest), **Balanced** (default) or
   **Strong** (most translucent, strongest glow).
4. The choice applies immediately and is remembered on this computer. Changing the theme or Dark/Light/AMOLED keeps it.

**Readability is protected.** For each theme and intensity Cinesaturn raises the opacity of a surface until every
checked text and control colour still meets 4.5:1 over the brightest backdrop it can sit on — so some themes look
less transparent than others at the same intensity. Image, video and timeline previews are never placed under glass
tint; reading panels (documents, the tutorial, Theme Studio) use nearly solid glass.

**Performance and accessibility.** Blur is applied only to a handful of large surfaces (sidebar, toolbar, panels,
dialogs). If Windows asks apps to reduce transparency, Cinesaturn draws solid surfaces; if the system has *reduce
motion* on, the glow does not animate. On a computer where the blur is slow, choose **Classic**.

## 25. About menu

The **ⓘ About** button sits in the toolbar after the palette: *[Theme] [About] [Tutorial] [Search] [Notifications]
[Profile]*. It opens a menu with exactly three entries:

| Entry | Opens |
|---|---|
| **README** | this manual, in a document window |
| **Architecture** | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), with its diagrams drawn |
| **Acknowledgements & Credits** | every open-source component, model and service Cinesaturn uses, by category, with licence, source and verification status |

**Keyboard:** Tab to the button, Enter or Space opens the menu, arrow keys and Home/End move, Enter opens, Escape
closes and returns focus to the button.

**The document window** opens beside your work; your current project and page are untouched. Only one document
window is open at a time (opening another document replaces it).

- **Contents** on the left (headings), **Search** with *n of m* and next/previous, **Back** after following a link.
- Drag the title bar to move it; drag the corner to **resize**; **Minimise** to a small chip, **Maximise**, **Close**.
- **Copy** copies the selected text; **Print** prints the document only.
- Links inside the documents open in the same window. Web links are never opened automatically: Cinesaturn shows the
  address with a *Copy* button so you can open it yourself.
- Mermaid diagrams are drawn in the current theme's colours.

**Acknowledgements & Credits** lists 55 components in 12 categories. Each entry says whether its licence was
*verified* (checked against the official source), *recorded* (taken from a manifest Cinesaturn ships) or *unverified*.
The appreciation text is separate from the factual inventory. The same list is in
[ACKNOWLEDGEMENTS.md](docs/release/ACKNOWLEDGEMENTS.md).

## 26. Tutorial and help

Toolbar → **Tutorial**: 96 lessons in seven groups — the 19-module learning path, every left-pane screen, Settings &
system, troubleshooting, the Poster & Banner Studio topics, and the **Settings manual** (23 lessons that follow
Part C and Part D of this manual). *Show me* highlights the real control; *Open* links switch to the screen. Progress
is stored on this computer and kept when lessons are added. Written form: [docs/tutorial/](docs/tutorial/README.md).

---

# Part D — Settings guide

## 27. Settings overview

Open **Settings** in the sidebar. The page is read-mostly: almost every section shows live readings, and the few
buttons that change something say exactly what they change. In order:

| Section | Changes anything? |
|---|---|
| Providers | no (configuration file `ai_providers.json`) |
| GPU · Loaded models · GPU owner | *Free GPU memory* unloads text models; *Recover GPU* only when *recovery required* |
| Diagnostics | no |
| Operating mode | no (set in `settings.json`, §32) |
| Storage locations | no |
| Storage recommendations | records your choice; never moves files |
| Image engine (ComfyUI) | folder, automatic start, start/stop |
| Image models | validate, set as default, refresh |
| Piper text-to-speech | install/repair/update/uninstall runtime; install/remove voices |
| Renderer (FFmpeg) | FFmpeg path |
| Network and privacy | no |
| Backups | create, verify |
| Storage clean-up | moves chosen redundant files to a recycle folder after you type MOVE |
| Models & task routing | no |
| Test text generation | runs one test job |

## 28. Providers

A **provider** is a local AI runtime that Cinesaturn talks to over `127.0.0.1` or by starting a local process.
Cinesaturn does not contain the AI itself: providers let you install, update and replace each engine independently, and
let one engine fail without stopping the rest of the studio.

| Provider id | Kind | Default | Address | Used for |
|---|---|---|---|---|
| `ollama` | Ollama | **enabled** | `http://127.0.0.1:11434` | writing, vision checks, embeddings |
| `comfyui` | ComfyUI | **enabled** | `http://127.0.0.1:8188` | images, video, upscaling |
| `windows_sapi` | Windows SAPI | **enabled** | local process | built-in narration |
| `piper` | Piper | **enabled** (offline until installed) | local process | pre-trained voices |
| `voice_studio` | Voice Studio worker (Maya 2) | **enabled** (offline until the runtime is installed) | local process | voice cloning |
| `lmstudio` | OpenAI-compatible | **disabled** | `http://127.0.0.1:1234/v1` | not used by any task in 1.0.0 |
| `llamacpp` | OpenAI-compatible | **disabled** | `http://127.0.0.1:8080/v1` | not used by any task in 1.0.0 |

LM Studio and llama.cpp are present in the configuration but disabled and not assigned to any task; they are **not
offered as ready for use** in 1.0.0.

**Statuses.**

| Status | Meaning | What to do |
|---|---|---|
| **Online** (with version) | the provider answered its health check | nothing |
| **Offline** | enabled but not answering (not started, not installed, wrong address); the reason is shown under the card | start or install it (Ollama: start the Ollama app; Piper/Voice: install the runtime) |
| **Disabled** | switched off in `ai_providers.json` | nothing; it is not used |
| **Starting** | (ComfyUI only) Cinesaturn launched it and is waiting for it to answer (up to 240 s by default) | wait |
| **Failed** | (ComfyUI only) the launch did not come up; the reason and log lines are shown | fix the folder or Python in §35, then *Try again* |

**To check provider status:** Settings → *Providers* (cards), or Settings → *Diagnostics* (all engines in one list).

**To configure a provider:** providers are defined in `ai_providers.json` in your settings folder
(`<storage root>\config`). Change an address only if you run the engine on another port; keep it on `127.0.0.1`.
Cinesaturn never overwrites a file you edited; restart Cinesaturn after editing. ComfyUI's folder and automatic start
are set in the UI (§35); Piper is managed entirely in the UI (§37).

**To validate a provider:** Ollama — *Test text generation* (§45). ComfyUI — *Image models → Validate* (§36). Piper —
*Validate* runtime and voices (§37). Voice Studio — *Model & Runtime* tab in Voice Studio.

## 29. GPU

**Detection.** Cinesaturn reads the GPU through `nvidia-smi` (installed with the NVIDIA driver). Settings → *GPU*
shows each NVIDIA card with memory used / total (MiB), utilisation and temperature. If `nvidia-smi` is not available
the card says so and Cinesaturn runs in Standard Mode. Only NVIDIA GPUs are supported for image, video and voice
cloning; AMD and Intel GPUs are not used.

**Ownership.** Only **one engine owns the GPU at a time**: *text* (Ollama), *image* (ComfyUI, also video) or *voice*
(the Voice Studio worker). The owner line shows *idle*, *text*, *image*, *voice*, *releasing* or *recovery required*.

**How a hand-over works.** Before a job, the coordinator asks the current owner to release memory and **measures**
that it came back: Ollama is released when it reports no loaded models; ComfyUI when free VRAM returns to the level
recorded before it took the GPU; the voice worker when its process has exited. Only then does the next engine start.
Measured hand-overs on the RTX 3060 took 0.2–2.8 s. Competing jobs wait in turn; an image job also checks that free
VRAM covers the checkpoint plus a margin.

**When VRAM is insufficient or a release cannot be confirmed**, the state becomes **recovery required** and no engine
takes the GPU. **To recover:** close other programs that use the GPU (games, other AI tools), then press **Recover
GPU** under the owner line. *Free GPU memory* unloads Ollama's models at any time.

**Standard Mode versus GPU Production Mode** — see §32.

**Practical recommendations (only what was measured):**
- **12 GB (RTX 3060, tested):** everything in this manual works, one engine at a time. Keep `num_ctx` at 4096 for
  the 14B text model (larger contexts spill to the CPU). Close other GPU programs before long image or video runs.
- **8–11 GB:** GPU Production Mode is enabled from 8000 MiB, but SDXL with references, Wan 2.2 lip sync and the
  14B text model were **not tested** below 12 GB. Expect out-of-memory failures on the larger tasks.
- **16 GB and more:** not tested. Coordination still gives the GPU to one engine at a time.

## 30. Loaded models

*Installed* means the model file is on disk (Ollama has pulled it; a checkpoint sits in ComfyUI's folder). *Loaded*
means it is in GPU memory right now. Settings → GPU → **Loaded models** lists Ollama's loaded models with their VRAM
and context length; "None — GPU memory is free for other work" means none.

- Ollama unloads a model after 5 minutes of inactivity (`keep_alive`), or at once with **Free GPU memory**, or when
  the coordinator hands the GPU to ComfyUI or the voice worker.
- ComfyUI's checkpoint stays loaded until the coordinator frees it; a different checkpoint is loaded only after the
  previous one is unloaded.
- **Why VRAM can stay occupied briefly:** drivers return memory a moment after an unload; the coordinator waits and
  measures rather than trusting the unload reply.
- **Recovering from a load failure:** read the error on the job (usually out of memory or a missing file), press
  *Free GPU memory*, close other GPU programs, and retry; if the owner shows *recovery required*, use *Recover GPU*.

## 31. Diagnostics

Settings → **Diagnostics** checks, on request and when the page opens:

| Check | Source | Problem raised when |
|---|---|---|
| Engines | health of every enabled provider + FFmpeg | Ollama, ComfyUI or the renderer is not online (Piper, SAPI and Voice Studio are optional and never raise a problem) |
| GPU | coordinator state and readings | *recovery required* |
| Disk | free and total space on the studio data drive; studio size | less than 20 GB free |
| Recent failures | failed AI jobs and renders in the last 24 hours; ERROR lines in the current log | any |
| Database | reached through every count above; a database error makes the page fail with the message | — |

The status is **ok** or **attention** with the list of problems. **To troubleshoot:** follow each problem to its
section (§28 engines, §29 GPU, §43 disk, §46 failures); the log is `<storage root>\data\logs\cineforge.log` (paths and
error codes only, never your text or media).

## 32. Operating mode

Cinesaturn has exactly **two** operating modes and an automatic choice between them:

| Setting (`mode` in `<storage root>\settings.json`) | Effect |
|---|---|
| `auto` (default) | GPU Production Mode if an NVIDIA GPU with ≥ 8000 MiB is detected, otherwise Standard Mode |
| `standard` | always Standard Mode, even with a GPU |
| `gpu` | GPU Production Mode if possible; if no suitable GPU is found it falls back to Standard Mode and says why |

**Standard Mode** runs on any Windows PC: projects, workflows, approvals, documents, brief, storyboard editing,
timelines, text cards, subtitles, narration (SAPI or Piper), editing and rendering (with FFmpeg), backups. AI writing
works if Ollama runs (slower on a CPU). Image and video generation are off.

**GPU Production Mode** adds image generation (ComfyUI), video and lip sync (with the Wan models), and Voice Studio
cloning.

Settings → *Operating mode* lists every capability with *available* or the reason it is not. **Local-only:** both
modes are local; no remote provider is enabled by default. `offline: true` in `settings.json` additionally blocks
remote providers even if one is configured.

**To change the mode safely:** close Cinesaturn, edit `mode` in `<storage root>\settings.json` (`auto`, `standard` or
`gpu`), save, start Cinesaturn, and confirm in Settings → Operating mode. Nothing in your projects changes.

## 33. Storage locations

Settings → **Storage locations** shows where each part lives, whether it exists and is writable, free space, and
warnings (less than 20 GB free, not writable, media on the system drive). The **storage root** contains `database`,
`data`, `config`, `backups`, `temp`, `runtime` and `settings.json`.

| Category | Contains | Mandatory | Relocatable | Size (measured example) | SSD / HDD | In studio backup | User-selectable | If unavailable |
|---|---|---|---|---|---|---|---|---|
| Installation directory | program files, bundled docs and fonts | yes | reinstall elsewhere | about 80 MB | either | no | installer choice | Cinesaturn does not start |
| Configuration (`config`, `settings.json`) | `ai_providers.json`, `comfyui.json`, `image_models.json`, `render.json`, `voice_studio.json`, … | yes | with the root | under 1 MB | either | **no** — copy it yourself (§42) | with the root | missing defaults are recreated; your edits are lost unless you kept a copy |
| User data directory (`data`) | assets, audio, renders, designs, logs, Piper, voice studio files | yes | with the root (`relocate`) | grows: 1.2 GB on the reference PC | SSD | yes | yes | service refuses to start ("storage unavailable") |
| Database (`database\cineforge.db`) | every project, version, approval | yes | with the root | 3 MB on the reference PC | SSD | yes (consistent snapshot) | with the root | service refuses to start |
| AI models — checkpoints | SDXL files for ComfyUI | for images | in ComfyUI (`extra_model_paths.yaml`) | about 7 GB each | SSD | **no** | in ComfyUI | models show *File not found*; images unavailable |
| ComfyUI runtime + custom nodes | ComfyUI, its Python, `custom_nodes\ComfyUI_IPAdapter_plus` | for images | choose the folder in §35 | not measured | SSD | **no** | yes | ComfyUI *Failed* / *Offline* |
| Voice runtime (Maya 2) | Python environment + model | optional | choose in Voice Studio → Model & Runtime | about 35 GB | SSD | **no** | yes | voice cloning unavailable |
| Piper runtime and voices | `data\piper\runtime`, `data\piper\voices` | optional | with the root | 346 MB with several voices | either | yes (inside `data`) | with the root | Piper *Offline*; Repair |
| Ollama models | Ollama's own folder | for AI writing | `OLLAMA_MODELS` (Windows) | 15.6 GB for B2+B3+B4 (as listed) | SSD | **no** | in Ollama | text AI unavailable |
| FFmpeg | `ffmpeg.exe`, `ffprobe.exe` | for editing | any folder | varies | either | **no** | yes (§40) | Renderer *not found*; editing blocked |
| Generated images / videos / audio | `data\assets`, `data\audio` | produced | with the root | 299 MB + 42 MB example | SSD | yes | with the root | shown as missing; integrity check fails |
| Exported films / renders | `data\renders` | produced | with the root | 515 MB example | SSD; archive to HDD | yes | with the root | Final film reports the file missing |
| Project files / documents | inside `data` and the database | yes | with the root | — | SSD | yes | with the root | as above |
| Temporary files | `temp` (process TMP/TEMP) | automatic | with the root | small | SSD | **no** | no | recreated |
| Cache | ComfyUI output copies, Piper catalogue cache | automatic | — | small | either | partly | no | rebuilt |
| Backups | `backups` | recommended | copy the zip anywhere | 211 MB example | **HDD / external** | — | copy manually | new backups fail; existing ones are files you can copy |
| Logs | `data\logs\cineforge.log` (rotated) | automatic | with the root | under 1 MB | either | yes | no | logging stops; app continues |

**To move all studio data to another drive:** use §34 (recommended), which shows the full migration plan; the move
itself is `cineforge-backend relocate --to <folder>` with Cinesaturn closed. Every file is copied and verified by
SHA-256; the old folder is kept.

## 34. Storage recommendations

A **new installation** (no projects, default location, no earlier choice) shows a card on the Dashboard: *Where
should Cinesaturn keep your work?* An **existing installation** is detected (projects in the database, a location
chosen earlier, portable mode or `CINEFORGE_HOME`) and is **never asked** — its paths are kept exactly as they are.
Everyone can review the same choices later in **Settings → Storage recommendations**.

The card shows the current folder and how it was chosen, the recommended folder with the reason (the non-system
drive with the most free space, if it has at least 100 GB free), every drive found with free space, and what each
storage category needs (SSD or HDD, who sets it).

| Choice | What happens |
|---|---|
| **Accept recommended** | if the recommended folder differs from the current one, the migration plan opens (below) |
| **Custom folder** → *Check custom location* | the migration plan for your folder |
| **Keep current locations** | records *keep*; nothing changes |
| **Skip for now** | records *skip*; nothing changes; the Dashboard card no longer appears |

**Recording a choice never moves, copies or deletes a file.** The migration plan lists: source, destination, number
of files and size (the `runtime` and `temp` folders are not copied), free space at the destination, an estimated
duration (labelled as an estimate), the backup recommendation, the validation (SHA-256 of every file) and the
rollback. Checks must pass — the destination exists or can be created on an available drive, has enough space, is not
inside the current folder, and is empty. Only then can you *Record this choice*.

**To move after recording:**
1. Settings → Backups → *Create backup*, and copy the backup to another disk.
2. Close Cinesaturn.
3. Open a Command Prompt in the Cinesaturn installation folder.
4. Run the command shown, e.g. `cineforge-backend relocate --to "E:\CineForgeData"`.
5. When it prints *Done*, start Cinesaturn and check Settings → Storage locations.
6. Delete the old folder yourself only after checking your projects.

**Rollback:** with Cinesaturn closed, run `cineforge-backend rollback-location`. Cinesaturn uses the previous folder again
(which was never deleted); nothing is copied or deleted.

## 35. Image engine (ComfyUI)

**What it does.** ComfyUI runs the image and video models on your GPU. Cinesaturn sends it fixed, versioned workflows
(SDXL + IPAdapter Plus for images; Wan 2.2 for video; Real-ESRGAN for upscaling) and reads the results back. You
never edit ComfyUI graphs.

**Installation.**
1. Install ComfyUI (portable or from source) with its own Python environment (C1).
2. Put `ComfyUI_IPAdapter_plus` into `ComfyUI\custom_nodes` (C2).
3. Put the models into ComfyUI's model folders (or any folder listed in `extra_model_paths.yaml`):
   `checkpoints` (C3/C4 — **at least one mandatory**), `ipadapter` (C5 mandatory, C6 optional), `clip_vision` (C7
   mandatory), `upscale_models` (C8 optional), and the video folders (D, optional).
4. Settings → **Image engine (ComfyUI)** → choose the ComfyUI folder (saved in `comfyui.json`).

**Lifecycle.** With *automatic start* on (default), Cinesaturn reuses a ComfyUI that already answers on port 8188 (an
*external* instance — left running when Cinesaturn closes) or launches the configured one and stops it again on exit.
Status: *Starting* / *Online* / *Offline* / *Failed* (with reason and log lines). *Start* and *Stop* are available.
The GPU hand-over (§29) frees ComfyUI's memory before text or voice jobs.

**Troubleshooting.** *Failed* with "folder not found" → choose the folder again. *Failed* with a Python error → repair
ComfyUI's own Python environment. Stays *Starting* → the first start can take minutes (time-out 240 s). Images fail
with "node not found" → IPAdapter Plus is missing. [COMFYUI_LIFECYCLE.md](docs/release/COMFYUI_LIFECYCLE.md).

## 36. Image models

| Model | Role | Settings | Measured on RTX 3060 (1344×768, references) | Licence caution |
|---|---|---|---|---|
| **Juggernaut XL** (Ragnarok) | default | dpmpp_2m karras, 30 steps, CFG 4.5 | 33.7–43.1 s | check the model page's licence before commercial use |
| **RealVisXL V5.0** (fp16) | alternative | dpmpp_sde karras, 30 steps, CFG 5 (calibrated) | 59.4–71.4 s | check the model page's licence |
| **SDXL 1.0 Base** | discovered example | generic SDXL settings, labelled *not calibrated* | 30.4 s (one image) | CreativeML Open RAIL++-M use restrictions |

- **Discovery, not downloading.** Cinesaturn scans ComfyUI's `checkpoints` folders at start-up, every 60 s, when Image
  Studio or Settings opens and on **Refresh models**. It reads only the file header. It never downloads or deletes.
- **Validation.** A discovered model is *Available* until **Validate** runs a real test image (plain and with a
  reference) and checks the SHA-256 against a published checksum when one is known; then it is **Ready** and
  selectable. Other statuses: Validating, Missing dependencies, Unsupported architecture, Incompatible configuration,
  Failed to load, Temporarily unavailable, File not found.
- **Per-shot selection and regeneration** — §12, §13. **Quality profiles**: Standard, GPU Production, High Quality.
- **Model-specific settings** live in `image_models.json` (Juggernaut XL's in `ai_providers.json`).
- **To add a compatible model:** copy an SDXL `.safetensors` checkpoint with built-in VAE and text encoders into a
  checkpoints folder (or use `download-model.ps1`), press *Refresh models*, then *Validate*.
- **To stop using or remove a model:** first make another *Ready* model the default (*Set as default*) and change
  any shots that chose it. Cinesaturn has no delete button and never deletes model files: remove the file yourself in
  Windows; the model then shows *File not found* and cannot be selected, while existing images keep their record.
  Only SDXL checkpoints are supported; SD 1.x, SD 3, FLUX and UNet-only files are listed but not selectable.

**Technical validation does not guarantee aesthetic quality.** *Ready* means the model loads and produces a sound
image on your GPU; whether its style suits your film is your judgement.

## 37. Piper text-to-speech

**What Piper is.** A fast, offline text-to-speech engine with **pre-trained voices** (from public datasets), running
on the CPU. Unlike Voice Studio cloning, it does not imitate a specific person and needs no consent record — but each
voice has its own licence.

**To install Piper:**
1. Settings → **Piper text-to-speech** → **Install Piper**. Cinesaturn downloads the official Python 3.12.10
   embeddable package (python.org) and piper-tts 1.9.0 with its packages (PyPI) — about 72 MB, each file checked
   against its published SHA-256 — into `<storage root>\data\piper\runtime` (about 164 MB). No administrator rights.
2. The runtime card shows version, folder, size and problems. **Validate** checks it; **Repair** reinstalls damaged
   files; **Update** installs a newer verified version; **Uninstall runtime** removes it (voices are kept).
3. Install at least one voice (§39).

**Generation** — §16. Parameters: voice, speaker (multi-speaker voices), speed, variation, rhythm variation, volume.
Output is **WAV**, stored in the Audio Library (export WAV/MP3; *Save to project*). After installation everything is
**offline**. Measured (i9-12900K): 0.02 s of processing per second of speech after a 0.34–0.56 s model load; peak RAM
223–252 MB; the GPU is never used.

**Licences — CC BY versus CC BY-NC-SA.**

| Licence | Commercial use | Conditions |
|---|---|---|
| **CC BY 4.0** (e.g. `en_GB-alba-medium`) | **allowed** | you must credit the voice/dataset as the licence requires |
| **CC BY-NC-SA 4.0** (e.g. `hi_IN-pratham-medium`, `en_US-ryan-medium`) | ⛔ **NOT ALLOWED** — no commercial use | credit required; derivative works must use the same licence |

> ⛔ **A film narrated with a non-commercial (NC) voice must not be used commercially** — not for clients, paid
> products, advertising or monetised channels. Check the licence on the voice card before any professional
> production. Cinesaturn shows the licence it read from the voice's model card and marks unrecognised terms "not
> verified"; it does not give legal advice.

**Troubleshooting.** *Not installed* → Install (needs internet once). *Damaged* → Repair. A Visual C++ runtime message
→ install Microsoft "Visual C++ Redistributable 2015-2022 (x64)", then Repair. A voice not selectable → Validate it.

## 38. Installed voices

**Installed** voices are on this computer and listed under the runtime; **available** voices are the catalogue
entries you could install. The catalogue lists many voices; only the ones you installed are on disk.

Each installed voice has a model file (`.onnx`) and a configuration file (`.onnx.json`) in `data\piper\voices`, and
shows language, locale (e.g. `en_GB`), quality (x_low, low, medium, high), sample rate (read from its configuration),
number of speakers, size, licence and validation status. A voice is **Ready** only after its files passed the size and
checksum checks and a test phrase was synthesised.

**To remove a voice:** *Remove* on its card. Takes already generated stay in the Audio Library.
**To update a voice:** remove it and install it again from the refreshed catalogue.

## 39. Voice library

**To install a Piper voice:**
1. Open **Settings**.
2. Open **Piper text-to-speech**.
3. Open the **Voice library** and press **Refresh catalogue** (downloads the official `voices.json`, cached).
4. **Search** or **filter by language** and quality.
5. Open the voice and **inspect the licence** (commercial use, attribution, share-alike, redistribution, licence URL,
   verification status).
6. **Install** the chosen voice (size and MD5 checked, SHA-256 recorded).
7. **Validate** it (or wait for the automatic test phrase) until it is **Ready**.
8. Open **Voice Studio**.
9. Select **Piper** in Text-to-Voice.
10. Generate a **test** sample and listen.

Why check the licence first: the licence travels with every film you make with that voice; a non-commercial voice in
a commercial production is a licence breach that you would have to fix by re-recording.

## 40. Renderer (FFmpeg)

**What it does.** FFmpeg cuts, encodes and mixes the film; ffprobe measures it for QA. Cinesaturn requires a build with
the `libx264` encoder and the `xfade` and `zoompan` filters; `libx265`, `h264_nvenc`, `hevc_nvenc` are used when
present. **FFmpeg is not bundled in any packaging mode** (installer, portable or development): Cinesaturn uses the path
you set, or `ffmpeg` on PATH if no path is set.

**To set it up:**
1. Download an FFmpeg build you trust and unzip it (for example to `D:\Tools\ffmpeg`).
2. Settings → **Renderer (FFmpeg)** → enter the full path to `ffmpeg.exe` (or its folder) → *Save* (*Clear* removes it). It is stored as `ffmpeg_path` in
   `render.json`. `ffprobe.exe` must be in the same folder or on PATH.
3. The card must say **Ready** with the version and encoders. "Missing: …" lists exactly what the build lacks.

**What it controls.** H.264 (and H.265 where available) MP4 in 16:9 (1920×1080), 9:16 (1080×1920) or 1:1 (1080×1080) at 24, 25 or 30 fps (set on the timeline), audio mix and loudness, burned or separate subtitles, export.
**Troubleshooting:** *not found* → path wrong or not set; *did not run* → the file is blocked or not an FFmpeg
executable; render failures show the FFmpeg error on the render.

## 41. Network and privacy

- **Local-first.** The service listens on `127.0.0.1` only and accepts only local host names; one backend per storage
  root.
- **Connections** (Settings → Network and privacy lists every one with address, locality and purpose): Ollama
  `127.0.0.1:11434`, ComfyUI `127.0.0.1:8188`, local processes for SAPI, Piper and the voice worker.
- **No telemetry, no accounts, no update checks, no external resources in the interface** (fonts are bundled).
- **What needs the internet:** only actions you start — the model download scripts, `ollama pull`, and in Settings →
  Piper the *Install*, *Repair*, *Update*, *Refresh catalogue* and voice *Install* buttons (python.org, PyPI, Hugging
  Face; checksums verified). Generating text, images, video, speech and films is offline.
- **Remote APIs:** none enabled. `allow_remote_providers` in `ai_providers.json` would be needed to enable one, and
  offline mode blocks it regardless.
- **Firewall:** Cinesaturn needs no inbound rule. Other programs on the same PC can reach the loopback port (as with
  Ollama and ComfyUI); there is no per-session token.
- **Content and documents** stay in your storage root. **Logs** contain paths and error codes, never prompts, scripts,
  document text, audio or transcripts. **Voice recordings** need a recorded consent (§15).
- **Theme, appearance and tutorial progress** are stored in the app's local storage on this computer.

## 42. Backups

| Included | Excluded |
|---|---|
| the database (consistent snapshot via SQLite's online backup) | AI models, ComfyUI, Ollama models, the voice runtime |
| every file under `data` (assets, audio, renders, designs, Piper runtime and voices, voice studio files and consent records, logs) | `temp`, `runtime` |
| a manifest with each file's SHA-256 and size | FFmpeg, the program |

Settings files in `config` are outside `data` and are not inside the studio zip; keep a copy of `config` if you edited
it. Backups are written to `<storage root>\backups` as `cineforge_studio_<date>_<id>.zip`. **Backups do not contain
models or runtimes** — after a restore on a new PC, install them again (§5).

- **Create:** Settings → Backups → *Create backup* (optional note). It refuses to start without enough free space.
- **Frequency:** backups are made when you press the button, and automatically before every database upgrade. There
  is no schedule; make one after each important approval.
- **Verify:** *Verify* re-reads the zip and checks every SHA-256. A backup that fails verification must not be used.
- **Restore:** close Cinesaturn; `cineforge-backend restore <backup.zip>` checks it; add `--apply` to restore. The
  replaced data is kept, not deleted.
- **Limits:** zip files are **not encrypted**. A backup on the same disk does not protect against disk failure — copy
  it elsewhere. [BACKUP_AND_RESTORE.md](docs/release/BACKUP_AND_RESTORE.md).

## 43. Storage clean-up

Settings → **Storage clean-up** → *Scan storage* lists only files that are **provably redundant**:

| Kind | What it is | Safe? |
|---|---|---|
| Superseded render | a final render never approved, in a project with a later approved final render | yes |
| ComfyUI duplicate | a file in ComfyUI's `output\cineforge` byte-identical (SHA-256) to a stored asset | yes |
| Render work folder | a leftover `work_*` folder of a render that is no longer running | yes |

Select items, type **MOVE**, and press *Move*. Files are **moved**, not deleted, to `data\recycle\<timestamp>` with a
manifest (original path, size, SHA-256, reason); moving them back restores them. The database is not changed. Nothing
runs automatically. **Never** removed by clean-up: projects, approved deliverables, models, backups. To free space
yourself: delete old recycle folders after checking, copy old backups to an HDD, remove unused models from ComfyUI
(change the default first, §36), or remove unused Piper voices (§38).

### Storage Manager, Trash and deletion

Click the **storage meter** at the bottom of the sidebar to open **Storage Manager**:

- **Overview**: drive capacity, used and free space, the space Cinesaturn uses (data and backups) and where it lives,
  with measured sizes for projects, images, video clips, audio, renders, posters and banners, voice data, documents,
  backups, Trash and temporary files. Models and runtimes (ComfyUI models, Ollama models, Piper, the Voice Studio
  runtime) are listed separately and are never deleted here.
- **Category inventories**: click any category row to see every file in it — name, type, size on disk, created and
  modified dates, project, workflow, status (approved, referenced, shared, in use, not reviewed, rejected, unused,
  missing) and location. Search by name, sort by name, size, date or type, filter by project, workflow or status,
  select files (or **Select all eligible**) and see the selected size; **Move selected to Trash** or the bin on a row
  uses the same safe Trash as the studios. Click a name for details and a preview (images, video, audio, PDF) or to
  download the file. A breadcrumb leads back to the overview. Counts and sizes are the same figures the overview shows;
  each physical file is counted once.
- **Projects** opens a project explorer: each project with its workflow, file count and size; expand it to see its
  documents, images, video, audio, preview renders, final films, posters and other files, delete single files, or
  delete the whole project (the dialog lists its contents and warns about approved assets).
- **Protected files** have no checkbox and show why: approved, used by a timeline, audio mix, identity, render,
  storyboard or another asset, shared by several records, named in a record (QA frames, references), part of an
  active job, or cited as investigation evidence. A file in a project folder that no record owns or names can be moved
  to Trash. Voice data is listed but deleted only in **Voice Studio** (consent rules). In **Backups** the newest and the
  only backup of each kind always stay and upgrade reports are audit records; deleting a trashed backup for good needs
  a second confirmation.
- **Delete**: a Delete button next to Reject in Image, Video and Audio Studio; on preview renders, older unapproved
  film renders and older timeline versions in Editing Studio; on designs and exports in Poster & Banner Studio; the bin
  icon on a project in My Projects; multi-select with **Delete selected** in the Asset Library. A dialog shows what
  moves, what is kept and why (approved, used by a timeline, audio mix, identity, render or another asset, shared file,
  running job) and the space involved. Deleting a project lists its images, clips, audio, documents and renders; files
  other projects use and linked designs stay.
- **Trash**: deleted items move to `data\trash\` with their records. Restore puts them back with their project,
  approvals and history (a name clash restores as `name (restored 2).ext`, never overwriting). **Delete permanently**
  and **Empty Trash** (type EMPTY) remove the files; a short audit record stays.
- **Unused assets**: unapproved assets that nothing uses, in active and archived projects. *Safe* = rejected, or a
  spare variant of a shot that has an approved one. *Uncertain* = not reviewed yet, or a file with no record — review
  first; never recommended for deletion. Nothing is deleted automatically.
- **Temporary files**: render working folders, Cinesaturn and Voice Studio temporary files and incomplete downloads.
  Files a running job or ComfyUI could be using, or that changed in the last hour, are shown as *in use* and cannot be
  removed.
  Removal is permanent and asks first.

The old `DELETE /api/projects/{id}` route now moves the project to Trash as well; a project in Trash is hidden from
every project route until it is restored.

Voice recordings and generated speech are deleted in Voice Studio, where the consent rules apply (§15).

## 44. Models and task routing

Cinesaturn keeps a **model registry** (what each model can do, which provider runs it, its VRAM) and a **task
registry** (which model each task uses). Settings → *Models & task routing* shows both, and whether each Ollama model
is installed (hover *No* for the `ollama pull` command).

| Task | Model | Capability |
|---|---|---|
| creative concept, production plan, screenplay, storyboard, visual identity, LFI evidence and narrative, search rerank | `qwen3-14b` (Ollama) | structured output |
| diagnostic (the test in §45) | `qwen3-14b` | text generation |
| image understanding, document understanding | `qwen2.5vl-7b` (Ollama) | vision |
| storyboard image | `juggernaut-xl` (ComfyUI; per-shot model overrides it) | image generation |
| shot video | `wan22-ti2v-5b` (ComfyUI) | video generation |
| shot lip sync | `wan22-s2v-14b` (ComfyUI) | lip sync |
| speech | `sapi` (Windows), **fallback `piper`** | speech synthesis |
| text embedding | `nomic-embed-text` (Ollama) | embeddings |

- **Provider selection** follows the task's model; a disabled or offline provider makes the task fail with its
  reason (no silent switch), except speech, which falls back from SAPI to Piper.
- **Resources:** every GPU task goes through the coordinator (§29).
- **Unsupported tasks** (for example image generation in Standard Mode) are refused with the reason shown in
  Operating mode. Image models are discovered and validated in §36; Ollama models are installed with `ollama pull`.

## 45. Test text generation

Purpose: prove that the local text engine works end to end.

1. Settings → **Test text generation**.
2. Keep the default prompt ("Write a one-sentence logline for a science-fiction short film.") or type your own (up to
   2,000 characters).
3. Press **Run test**. It runs the `diagnostic` task: Ollama, `qwen3-14b`, at most 300 output tokens.
4. Read the result: model and provider, status (*queued*, *running*, *succeeded*, *failed*), duration, tokens,
   tokens per second and model load time.

**Interpreting it.** *succeeded* with a sentence = text AI works. A long *model load* the first time is normal (the
model is copied to the GPU). *failed* with "connection refused" → Ollama is not running; "model not found" → `ollama
pull qwen3:14b`; out of memory → Free GPU memory / close other GPU programs; very low tokens/s → the model runs on the
CPU (no GPU, or VRAM taken by another program).

---

# Part E — Reference

## 46. Troubleshooting

| Problem | What to do |
|---|---|
| ComfyUI offline / failed | §35; wait while *Starting*; if *Failed*, read the reason, fix folder/Python, *Try again* |
| Model not discovered | `.safetensors` SDXL file in a checkpoints folder ComfyUI reads (not `.partial`); *Refresh models* |
| Model validation failed | Details → Validation: checksum mismatch = not the published file; out of memory = close other GPU programs |
| Insufficient VRAM | §29: *Free GPU memory*, *Recover GPU*, close other GPU programs |
| Image generation failed | the error is shown on the shot; usually ComfyUI offline, VRAM, a missing model, or a reference changed on disk |
| Voice runtime unavailable | Voice Studio → Model & Runtime; active consent; NVIDIA GPU |
| Ollama unavailable | start Ollama; §28, §45 |
| Render failed | §40 must say Ready; "changed or missing file" = restore or re-approve; *Retry* |
| Storage errors | §33, §34, §43 |
| Backup / restore | §42 |
| Piper not installed / voice not Ready | §37–§39 |
| Theme or glass hard to read | palette → *Restore default*, or Interface appearance → *Classic* or *Subtle* |
| A document window is off-screen | close it and open it again from About; it opens in its default place |

More: [TROUBLESHOOTING.md](docs/release/TROUBLESHOOTING.md) · [tutorial troubleshooting](docs/tutorial/05-trouble.md) ·
log `<storage root>\data\logs\cineforge.log` · Settings → Diagnostics.

## 47. Known limitations

- Image generation is validated on an RTX 3060 12 GB; smaller and larger GPUs are untested. Only SDXL checkpoints
  are supported for multi-model generation; SDXL 1.0 Base is not calibrated.
- Video clips are a few seconds long; faces can drift; lip sync is approximate.
- Voice cloning is measured for English and Hindi; Gujarati is experimental.
- Piper voices speak only their own language; some are non-commercial; the first install needs internet.
- Storage recommendations record your choice; the move itself is a command run with Cinesaturn closed (no in-app
  move button). Rollback is a command too.
- Glassmorphism blur cost was not measured on low-end integrated graphics; use *Classic* if the interface feels slow.
- Theme Studio and glass recolour the interface, not generated media.
- Poster & Banner Studio: sRGB only; PDF holds the rendered image; no brand kits or templates; no right-to-left scripts.
- No OCR engine; scanned documents need a text layer.
- Backups are not encrypted; the local service has no per-session token. Not code-signed. No clean-machine test on a
  separate computer has been recorded for 1.0.0.

## 48. Acknowledgements

Cinesaturn is built on the work of many open-source projects, model authors and dataset contributors. The full,
categorised inventory with licences and verification status is in the application (*About → Acknowledgements &
Credits*) and in [ACKNOWLEDGEMENTS.md](docs/release/ACKNOWLEDGEMENTS.md).

## 49. Third-party notices

Licence texts and notices: [THIRD_PARTY_NOTICES.md](docs/release/THIRD_PARTY_NOTICES.md) ·
[LICENSING_REVIEW.md](docs/release/LICENSING_REVIEW.md).

## 50. Documentation index

| Document | For |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | developers: components, data, GPU, storage, appearance, API, security, testing |
| [docs/tutorial/](docs/tutorial/README.md) | the in-app tutorial in written form |
| [docs/diagrams/](docs/diagrams/README.md) | Mermaid sources of the tutorial diagrams |
| [docs/user-guide/](docs/user-guide/README.md) | lifecycle and troubleshooting while producing |
| [docs/technical/](docs/technical/README.md) | [Piper](docs/technical/PIPER.md), [themes](docs/technical/THEMES.md), [Poster & Banner Studio](docs/technical/POSTER_STUDIO.md) |
| [INSTALLATION_AND_DEPLOYMENT.md](docs/release/INSTALLATION_AND_DEPLOYMENT.md) | installation, portable, storage, command line |
| [MULTI_MODEL_IMAGE_GENERATION.md](docs/release/MULTI_MODEL_IMAGE_GENERATION.md) | image models |
| [COMFYUI_LIFECYCLE.md](docs/release/COMFYUI_LIFECYCLE.md) | automatic ComfyUI start/stop |
| [BACKUP_AND_RESTORE.md](docs/release/BACKUP_AND_RESTORE.md) | backups and restore |
| [docs/voice-studio/](docs/voice-studio/README.md) | Voice Studio |
| [RELEASE_NOTES.md](docs/release/RELEASE_NOTES.md), [TEST_SUMMARY.md](docs/release/TEST_SUMMARY.md), [docs/INDEX.md](docs/INDEX.md) | release and acceptance records |

## 51. Development, testing and release

```powershell
conda create -n cineforge python=3.12 ; conda activate cineforge
pip install -r backend\requirements.txt
.\scripts\windows\start-backend.ps1          # FastAPI on http://127.0.0.1:8000
cd frontend ; npm ci ; cd .. ; .\scripts\windows\start-frontend.ps1
.\scripts\windows\run-tests.ps1               # backend; -Frontend for Vitest
# desktop build: scripts\windows\build\build-backend.ps1, build-desktop.ps1 → release\<version>\
```

Automated tests: backend pytest suite (`backend/tests`, runtimes mocked), frontend Vitest suite, tutorial consistency
checks (`export_tutorial_docs.py --check`), credits check (`make_credits.py --check`), plus live checks on the studio
PC (`scripts/windows/images/*`, `scripts/windows/voice/*`). The version lives in `VERSION` (1.0.0). Database schema:
Alembic migrations `0001`–`0018` (additive only).
