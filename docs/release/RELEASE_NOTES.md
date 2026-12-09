# CineForge AI Studio — Release notes

## 1.0.1 — automatic ComfyUI lifecycle (release candidate)

- **ComfyUI starts with CineForge.** No PowerShell, batch file or manual start: when CineForge starts, a ComfyUI
  already running at the configured address is reused; otherwise CineForge launches the existing installation
  (`ai-engine\ComfyUI` in a development checkout; chosen once in *Settings → Image engine* in an installed or
  portable app) with its own Python environment (the `cineforge-ai` conda environment by default, never conda
  base) and waits for ComfyUI's readiness endpoint, with a configurable time-out. Start-up runs in the background:
  every other studio, Voice Studio included, is usable at once.
- **Visible state.** Image Studio, Video Studio and *Settings → Image engine* show *Starting*, *Online* (started by
  CineForge or external), *Offline* or *Failed*, with the reason and the last lines of `logs\comfyui.log`, and a
  *Start* / *Try again* button. API: `/api/ai/comfyui`.
- **Clean shutdown.** Closing CineForge stops ComfyUI only if CineForge started it (interrupt, free memory, end the
  process tree); an external ComfyUI keeps running. On Windows the managed ComfyUI runs in a Job Object, so it also
  ends if the CineForge service is killed: no orphaned Python processes.
- **GPU coordination unchanged**; an image or video job now waits for a starting ComfyUI (or restarts a stopped one
  when automatic start is on) before the usual measured handover.
- Nothing is downloaded or installed; ComfyUI, custom nodes and models are used as they are. No data migration.
Details: [COMFYUI_LIFECYCLE.md](COMFYUI_LIFECYCLE.md). Acceptance: [ACCEPTANCE_1.0.1.md](ACCEPTANCE_1.0.1.md).

## 1.0.0 — first official release

CineForge AI Studio 1.0.0 is the first official release and a clean installation: it starts with an empty project
library, an empty Voice Studio and no generated media.

### What is included
- **Eight workflows** on one set of shared engines: AI Filmmaking, Corporate Films, Product Explainer, Marketing &
  Promotional, Education & Training, Documentaries, Creative Storytelling and Industrial Safety LFI (learning from
  incidents, with evidence verification and factual review).
- **Stage pipeline with approval gates**; versions of briefs, concepts, screenplays, storyboards and timelines.
- **AI Director, screenplay and storyboard engines** on a local text model (Ollama, Qwen3 14B by default).
- **Image generation** (SDXL Juggernaut XL with IP-Adapter character and location references) and **video
  generation** (Wan 2.2 movement and lip-synced dialogue clips) in a local ComfyUI, with automatic clip checks that
  never approve anything.
- **Voice Studio**: authorised voice profiles with recorded consent, Quick Voice Clone, Guided Voice Trainer,
  Text-to-Voice for long scripts, Audio Library, WAV/MP3 export, studio voices in Audio Studio. Engine: Maya 2 Native
  in an isolated local runtime. English and Hindi *supported*, Gujarati *experimental*.
- **Audio Studio** (narration and dialogue takes, character voices, licensed music and effects, mixdown with
  ducking), **Editing Studio** (versioned timelines from approved assets), **final rendering** with QA, contact sheet
  and human approval.
- **Documents and search**: PDF/DOCX ingestion, keyword and meaning search with page citations.
- **Production tools**: studio backup with SHA-256 manifest and verified restore, project export, diagnostics,
  storage clean-up to a recycle folder, operating modes (GPU Production / Standard), offline mode.
- **Desktop application**: per-user installer without administrator rights, portable build, one storage root that
  can be placed on any drive, single instance, local-only networking.
- **One version source**: the repository `VERSION` file.

### Requirements
Windows 11 x64; FFmpeg (installed separately); optional Ollama, ComfyUI with the image/video models, and the Voice
Studio runtime; an NVIDIA GPU with ≥ 8 GB VRAM for images, video and Voice Studio. See
[INSTALLATION_AND_DEPLOYMENT.md](INSTALLATION_AND_DEPLOYMENT.md).

### Known limitations
- **Human listening validation of Voice Studio is pending** for English, Hindi and Gujarati; Gujarati stays
  *experimental* until a Gujarati-speaking listener validates naturalness, pronunciation and long-form output.
  Generated speech is never marked human-approved automatically.
- The Guided Voice Trainer has not yet been tested with a real microphone on the reference workstation.
- Voice Studio's Maya engine needs an NVIDIA GPU (no CPU mode); speed/emotion controls are not available with it.
- The installer is not code-signed; SmartScreen or application control may warn.
- A clean standard-user machine test (docs/release/CLEAN_MACHINE_ACCEPTANCE.md) has not been performed.
- The storage location is chosen with `relocate` or `CINEFORGE_HOME`; there is no first-run storage chooser in the
  window yet.
- Other local processes can reach the loopback service port (no per-session token).
- Models, ComfyUI, Ollama, the voice runtime and FFmpeg are not bundled and are installed separately.

Acceptance results for this release: [ACCEPTANCE_REPORT.md](ACCEPTANCE_REPORT.md).
