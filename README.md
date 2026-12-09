# CineForge AI Studio

**Version 1.0.0** · Windows desktop application · local-first AI film studio

CineForge AI Studio turns an idea, a brief or a source document into a finished film on your own computer. Local AI
models draft the concept, screenplay, storyboard, images, motion, speech and edit; a person reviews and approves
every creative step. Nothing is sent to a cloud service.

- [Documentation index](docs/INDEX.md) · [Architecture](docs/ARCHITECTURE.md) · [Release notes](docs/release/RELEASE_NOTES.md)

---

## 1. Product introduction
CineForge is a studio, not a single generator. One shared set of engines (AI Director, screenplay, storyboard, image,
video, voice, audio, editing, rendering, quality checks) serves eight production workflows. Each workflow is a
configuration of stages with approval gates. Every generated item is stored with its fingerprint and provenance, and
only approved material reaches the final film.

## 2. Product vision
Professional-quality explainer, training, marketing and story films made by one person or a small team, on one
workstation, with the people in charge of every decision and the material never leaving the building.

## 3. Main capabilities
| Area | What it does |
|---|---|
| Projects and workflows | Eight workflows, stage pipeline with approval gates, versions of every creative document |
| AI Director | Concept options and a production plan from a creative brief |
| Screenplay | Scene-by-scene screenplay with revision notes and versions |
| Storyboard and shot planning | Shots with camera, lens, movement and duration; canonical characters, locations and props |
| Image generation | Storyboard frames (SDXL) with character and location reference conditioning; text cards |
| Video generation | Movement clips and lip-synced dialogue clips from approved frames (Wan 2.2) |
| Voice Studio | Speech in the voice of an authorised speaker; consent recorded before any cloning |
| Audio Studio | Narration and dialogue takes, music and effects with licence basis, mixdown |
| Editing Studio | Versioned timelines built from approved assets only |
| Final film | H.264/H.265 render, subtitles, cards, automatic QA, contact sheet, human approval |
| Documents and search | PDF/DOCX ingestion, keyword + meaning search with page citations |
| Production | Project export, studio backup and verified restore, diagnostics, storage clean-up |
| Help & Tutorial | Built-in interactive tutorial (header *Tutorial* button): guided lessons for all 14 modules with one example film, lifecycle view, search, highlights on the real controls, progress saved locally. Written form: [docs/user-guide/](docs/user-guide/README.md) |

## 4. The eight workflows
| Workflow | Typical use |
|---|---|
| AI Filmmaking | Short films and narrative pieces |
| Corporate Films | Internal communication, announcements |
| Product Explainer | How a product works and why it matters |
| Marketing & Promotional | Campaign and social videos |
| Education & Training | Learning modules with a learning design stage |
| Documentaries | Non-fiction built from sources |
| Creative Storytelling | Open-ended stories, animation-style pieces |
| Industrial Safety LFI | Learning-from-incident films built from an investigation report, with evidence verification and factual review |

Standard workflows have 11 stages (brief → story development → screenplay → characters & locations → storyboard →
images → video → audio → editing → quality review → export). Industrial Safety LFI has 15 stages and adds report
ingestion, incident extraction, discrepancy review, evidence verification and factual review.

## 5. Shared AI engines
All workflows use the same engines and the same local runtimes:

| Task | Default local model | Runtime |
|---|---|---|
| Director, screenplay, storyboard, LFI extraction, re-ranking | Qwen3 14B | Ollama |
| Image and document understanding, clip review | Qwen2.5-VL 7B | Ollama |
| Document search (meaning) | nomic-embed-text (optional) | Ollama |
| Storyboard frames | Juggernaut XL (SDXL) + IP-Adapter Plus / Plus-Face | ComfyUI |
| Movement clips | Wan 2.2 TI2V 5B | ComfyUI |
| Lip-synced dialogue | Wan 2.2 S2V 14B fp8 + lightx2v LoRA | ComfyUI |
| Speech in an authorised voice | Maya 2 Native | Voice Studio runtime |
| Basic narration | Windows SAPI; Piper (optional) | local process |
| Rendering and QA | FFmpeg (libx264 on the CPU by default) | local process |

Models and routing are configured in `config/ai_providers.json`; remote providers are refused unless explicitly
allowed.

## 6. Voice Studio
Voice profiles for authorised speakers only. Uploading audio is never treated as permission: cloning and generation
are blocked until the speaker's consent (who, scope, languages, uses) is recorded, and revoking it blocks the voice at
once. Quick Voice Clone, a Guided Voice Trainer with microphone recording and quality checks, Text-to-Voice for long
scripts with per-segment regeneration, an Audio Library, WAV/MP3 export, and use of studio voices for project
speakers in Audio Studio.

Language status measured by CineForge (no other languages are offered): **English** and **Hindi** supported,
**Gujarati experimental** until a Gujarati-speaking listener has validated it. Human listening validation of all three
languages is still pending. See [docs/voice-studio](docs/voice-studio/README.md).

## 7. Image and video generation
Frames are generated per storyboard shot with the project's visual identities as references, offered as variants,
and approved one per shot. Approved frames can be animated (movement) or lip-synced to an approved speech take. An
automatic clip check flags new people or changed faces; it never approves anything. Shots without an approved clip
are rendered as stills with camera motion.

## 8. Storyboard and shot planning
The storyboard engine writes shots per scene (framing, lens, camera movement, duration, characters, location, text
on screen) and maintains canonical visual identities. Prompt assembly is pinned per storyboard so a project keeps
its look.

## 9. AI Director and screenplay
From the approved brief the Director proposes concepts; each concept can be edited in full, improved with AI (the
revision is a proposal you accept or reject), regenerated on its own, duplicated, compared with any earlier version
and restored. You approve one exact version, and the stage-by-stage production plan is written from that version. The screenplay engine
writes one scene per request with structured output, supports revision notes, and keeps every version.

## 10. Audio Studio
Narration and dialogue lines from the screenplay, each with takes from SAPI, Piper or a Voice Studio voice; character
voices; imported music and effects with their licence basis; mixdown with loudness control. Takes made with a voice
that has since changed are flagged, never regenerated automatically.

## 11. Editing Studio
Timelines are generated from approved images, clips and audio, then adjusted (order, durations, transitions, motion).
Every edit creates a new version. Validation refuses missing, unapproved or changed files.

## 12. Final film rendering
FFmpeg renders previews and the final film (H.264 or H.265, 16:9, 9:16 or 1:1), with cards, labels and soft or
burned-in subtitles. Automatic QA checks black frames, freezes, silence, loudness, duration, frame rate and text fit;
a contact sheet shows one frame per second with the moments worth a look marked. A person approves the final film.

## 13. Local-first architecture
A Tauri desktop window talks to a FastAPI service on `127.0.0.1`, which uses SQLite and a media folder and calls
local runtimes (Ollama, ComfyUI, the Voice Studio worker, FFmpeg). No telemetry, no accounts, no update checks, no
uploads. See [ARCHITECTURE.md](docs/ARCHITECTURE.md).

## 14. GPU and CPU operating modes
| Mode | When | Available |
|---|---|---|
| GPU Production Mode | NVIDIA GPU with ≥ 8000 MiB VRAM (`mode: auto` or `gpu`) | Everything |
| Standard Mode | No suitable GPU, or `mode: standard` | Everything except image and video generation; text features need Ollama (CPU works, slower). Voice Studio's Maya engine needs an NVIDIA GPU in any mode |

One GPU owner at a time: a coordinator moves the GPU between text (Ollama), image/video (ComfyUI) and voice, and
measures that memory was released.

## 15. Supported Windows environment
| | |
|---|---|
| Operating system | Windows 11 x64 (tested). Windows 10 22H2 x64 is untested. |
| Rights | Standard user; no administrator rights needed |
| WebView2 | Part of Windows 11 (not downloaded by the installer) |
| GPU (optional) | NVIDIA, ≥ 8 GB VRAM; tested on GeForce RTX 3060 12 GB, driver 610.88 |
| Disk | ~80 MB for the program; projects need tens of GB; models ~70 GB on a data drive |

## 16. Installation
1. Check the installer against `SHA256SUMS.txt` (`Get-FileHash .\CineForge-AI-Studio_1.0.0_x64-setup.exe`).
2. Run `CineForge-AI-Studio_1.0.0_x64-setup.exe` as the user (no UAC prompt; the installer is not code-signed, so
   SmartScreen may ask once).
3. Start **CineForge AI Studio** from the Start menu.

A portable build is also provided: unzip `CineForge-AI-Studio_1.0.0_x64-portable.zip` anywhere and run
`CineForge AI Studio.exe`; its data stays in `CineForgeData` beside the program. Details:
[docs/release/INSTALLATION_AND_DEPLOYMENT.md](docs/release/INSTALLATION_AND_DEPLOYMENT.md).

## 17. First-run configuration
Open **Settings**:
- **Operating mode** — shows GPU Production Mode or Standard Mode and what each feature needs.
- **Renderer (FFmpeg)** — must say *Ready*. FFmpeg is not bundled: install an approved build and set its path, or
  put it on PATH.
- **Storage locations** — where data is kept (see section 19).
- **Voice Studio → Model & Runtime** — set the voice runtime folder if you installed it.
- **Image engine (ComfyUI)** — CineForge starts ComfyUI automatically and stops it when it closes (only if it
  started it; a ComfyUI you started yourself is reused and left running). In an installed or portable app choose the
  ComfyUI folder once here. See [docs/release/COMFYUI_LIFECYCLE.md](docs/release/COMFYUI_LIFECYCLE.md).
- Start Ollama (text and vision models).

## 18. Model installation
Models are never inside the installer.
| Component | How |
|---|---|
| Ollama models | `ollama pull qwen3:14b`, `ollama pull qwen2.5vl:7b`, optional `ollama pull nomic-embed-text` |
| ComfyUI + image/video models | ComfyUI with `ComfyUI_IPAdapter_plus`; models in its model folders (see `extra_model_paths.yaml`); `scripts\windows\download-face-adapter.ps1`, `download-video-models.ps1` |
| Voice Studio runtime | `scripts\windows\voice\install-voice-runtime.ps1` (~35 GB, pinned, SHA-256 verified; refuses the system drive by default) — [installation](docs/voice-studio/INSTALLATION.md) |
| Image encoder for search/review (optional) | `scripts\windows\install-image-encoder.ps1` |

## 19. Data and storage configuration
All data lives under one storage root: `database\cineforge.db`, `data\` (media, documents, logs, voice data),
`backups\`, `config\`, `temp\`, `runtime\`, `settings.json`. The root is chosen in this order: `--home`,
`CINEFORGE_HOME`, a `portable.flag` beside the program, the location saved by `relocate`, then
`%LOCALAPPDATA%\CineForgeStudio`. To use another drive (recommended), close CineForge and run
`cineforge-backend.exe relocate --to D:\CineForgeData` (verified copy, old folder kept) or set `CINEFORGE_HOME`.
Nothing is tied to a particular drive letter.

## 20. Backup and restore
*Settings → Backups → Back up now* writes a zip of the database, media and Voice Studio data with a SHA-256 for every
file; *Verify* re-checks it. `cineforge-backend.exe restore <zip>` checks a backup; `--apply` restores it and keeps the
replaced state. Database upgrades are preceded by an automatic verified backup and roll back on failure.

## 21. Privacy and consent
Local-only processing; no telemetry; logs never contain prompts, scripts, document text, audio or transcripts.
Voice cloning requires recorded consent and is audited. Generated speech is never marked as human-approved
automatically. Use synthetic material for training and testing of the Industrial Safety workflow. See
[SECURITY_AND_PRIVACY.md](docs/release/SECURITY_AND_PRIVACY.md) and
[PRIVACY_AND_CONSENT.md](docs/voice-studio/PRIVACY_AND_CONSENT.md).

## 22. Troubleshooting
*Settings → Diagnostics* lists engines, GPU state, disk and recent failures; the log is
`<storage root>\data\logs\cineforge.log`. Common cases: [TROUBLESHOOTING.md](docs/release/TROUBLESHOOTING.md),
[Voice Studio troubleshooting](docs/voice-studio/TROUBLESHOOTING.md).

## 23. Testing
| Suite | Command | Scope |
|---|---|---|
| Backend | `scripts\windows\run-tests.ps1` (or `python -m pytest` in `backend\`) | engines, API, migrations, workflows and gates, LFI, real FFmpeg rendering, GPU coordination (faked engines), Voice Studio, packaged launcher |
| Frontend | `scripts\windows\run-tests.ps1 -Frontend` (or `npm test` in `frontend\`) | Vitest + Testing Library |
| Acceptance | `backend\tools\acceptance\`, `backend\tools\voice_*` | real engines end to end on dedicated test projects |

Tests use a temporary database and data folder.

## 24. Development setup
```powershell
conda create -n cineforge python=3.12 ; conda activate cineforge
pip install -r backend\requirements.txt
.\scripts\windows\start-backend.ps1          # FastAPI on http://127.0.0.1:8000 (uvicorn main:app)
cd frontend ; npm ci ; cd ..
.\scripts\windows\start-frontend.ps1         # Vite on http://localhost:5174
# desktop build (PyInstaller + Tauri/NSIS): scripts\windows\build\build-backend.ps1, build-desktop.ps1
```
The product version lives in the `VERSION` file; `python scripts\release\set_version.py` propagates it.

## 25. Version and release information
| | |
|---|---|
| Version | 1.0.0 — first official clean installation (includes the automatic ComfyUI lifecycle) |
| Database schema | `0014_voice_studio` (Alembic, additive migrations) |
| Distribution | `release\<version>\`: setup.exe, portable.zip, SHA256SUMS.txt, RELEASE_MANIFEST.json, notices, release notes |
| Third-party components | [THIRD_PARTY_NOTICES.md](docs/release/THIRD_PARTY_NOTICES.md), [LICENSING_REVIEW.md](docs/release/LICENSING_REVIEW.md) |
| Known limitations | [Release notes](docs/release/RELEASE_NOTES.md#known-limitations) |
