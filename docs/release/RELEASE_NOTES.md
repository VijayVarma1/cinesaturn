# CineForge AI Studio — Release notes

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
- **Automatic ComfyUI lifecycle**: ComfyUI starts with CineForge (no PowerShell or batch file). A ComfyUI already
  running is reused and never stopped; otherwise CineForge launches the existing installation with its own Python
  environment (the `cineforge-ai` conda environment by default, never conda base), in the background, with a
  configurable time-out. Image Studio, Video Studio and *Settings → Image engine* show Starting / Online / Offline /
  Failed with the reason and log lines. Closing CineForge stops only a ComfyUI it started, with its whole process tree
  (Windows Job Object: also when the service is killed). See [COMFYUI_LIFECYCLE.md](COMFYUI_LIFECYCLE.md).
- **Audio Studio** (narration and dialogue takes, character voices, licensed music and effects, mixdown with
  ducking), **Editing Studio** (versioned timelines from approved assets), **final rendering** with QA, contact sheet
  and human approval.
- **Documents and search**: PDF/DOCX ingestion, keyword and meaning search with page citations.
- **Production tools**: studio backup with SHA-256 manifest and verified restore, project export, diagnostics,
  storage clean-up to a recycle folder, operating modes (GPU Production / Standard), offline mode.
- **AI Director concept editing**: every concept card offers View, Edit (full-width editor for title, summary,
  narrative, tone, visual style, structure, key scenes, characters and risks), Improve with AI (the revision arrives
  as a proposal to accept or reject), Regenerate (one concept only), Duplicate and Versions (history with source and
  time, word-level comparison, restore). Approval approves one exact version; the production plan is written from it
  and is invalid for any other version. Every version, including the original AI output, is kept.
- **Final-film review and approval**: each final render is numbered and shows its state. Three separate, recorded
  activities — contact-sheet review, full-film review (playback tracked by the player: at least 95 % actually played,
  then an explicit statement) and *Approve Final Film* for that exact render (render id and version, file SHA-256,
  time, reviewer, QA result, timeline/mix provenance). A newer render never inherits an approval; earlier approvals
  stay in the history. *Complete Render & export stage* completes stage 11. Fixed: for animated films the spoken-line
  film review crashed at its start and stayed "running", which hid the approval; an interrupted or failed check is
  now reported and can be run again.
- **Storyboard Studio**: visual identity cards keep all buttons and images inside the card at every window width.
- **Image quality**: fixed the cause of shot images that got distorted and then turned into colour noise from batch
  to batch (IPAdapter patches stacking up in ComfyUI's cache; the cache is now reset whenever the reference set
  changes). Every image gets a technical integrity check; a corrupted image cannot be approved or satisfy a stage;
  failed or unfinished reference checks must be acknowledged by the person approving; approvals are bound to the exact
  file. Failure-aware *Regenerate* (say what is wrong; only related settings change), *Compare* and *Details* in Image
  Studio, and three GPU-tested quality profiles (Standard, GPU Production, High Quality). See
  `IMAGE_QUALITY_CALIBRATION.md`.
- **Multi-model image generation**: RealVisXL V5.0 is installed beside Juggernaut XL (which stays the default).
  Every storyboard shot has its own image model and quality profile, saved with the shot; *Regenerate* can switch
  model, with the new model's own calibrated settings, and every version keeps the model that made it. Image models
  are discovered automatically in ComfyUI's checkpoint folders (Settings → Image engine → Image models: Refresh,
  Validate, Set as default); a model is selectable only after a real test generation on the GPU has passed. See
  `MULTI_MODEL_IMAGE_GENERATION.md`.
- **Help & Tutorial**: a *Tutorial* button at the top right of every screen opens an interactive guide inside the app —
  57 lessons in five groups: Start here, a 19-module learning path through one example film ("The Last Sunrise",
  Creative Storytelling), every screen of the left pane in sidebar order, Settings & system, and Troubleshooting; 27
  diagrams and 8 charts from measured data; search, quick reference, highlights on the real controls, "Open …" links,
  and progress saved on this computer (separate from projects; works offline). Written form:
  [../tutorial/README.md](../tutorial/README.md). (Earlier 1.0.0 builds had 16 lessons.)
- **Piper text-to-speech (optional)**: install the maintained Piper (piper-tts 1.9.0) and its voices from Settings →
  Piper text-to-speech — pinned, checksum-verified downloads, no administrator rights; voice library with search,
  language and quality filters, per-voice licence details, validation before use; Piper as an engine in Voice Studio's
  Text-to-Voice (CPU only, offline after installation) and in Audio Studio. Not voice cloning.
- **Theme & Colour Palette Studio**: a palette button beside *Tutorial*; 200 curated themes in 20 categories plus the
  default CineForge Violet (unchanged), Dark / Light / AMOLED, live preview on the whole app, favourites, compare,
  custom themes with WCAG 2.2 AA contrast checks; kept on this computer.
- **Poster & Banner Studio**: posters, banners and social designs from a plain request, standalone or in any workflow. AI brief with a fact guard (no invented dates, prices or contacts); text-free artwork from the image models with SD, HD, Super HD and Ultra HD (Real-ESRGAN x4plus upscaling, labelled as such); every word drawn by CineForge with HarfBuzz shaping and bundled OFL fonts (English and nine Indian scripts); layers, checks (overflow, bleed, contrast, DPI), versions with approval and compare, PNG/JPEG/WebP/PDF export with verification, Asset Library. Brand kits, templates and CMYK are not in this version.
- **Documentation**: README.md and docs/ARCHITECTURE.md rewritten from a code audit, with Mermaid diagrams.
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
