# CineForge AI Studio

**Version 1.0.0** · Windows desktop application · local-first AI filmmaking and video-production studio

CineForge AI Studio takes a film from an idea, a brief or a source document to a finished, rendered and approved
film, on your own Windows PC. Local AI models draft the concept, screenplay, storyboard, images, motion and speech;
a person reviews and approves every creative step. Nothing is sent to a cloud service.

[Documentation index](docs/INDEX.md) · [Architecture](docs/ARCHITECTURE.md) · [Tutorial](docs/tutorial/README.md) ·
[Installation](docs/release/INSTALLATION_AND_DEPLOYMENT.md) · [Troubleshooting](docs/release/TROUBLESHOOTING.md) ·
[Image models](docs/release/MULTI_MODEL_IMAGE_GENERATION.md) · [Piper](docs/technical/PIPER.md) ·
[Themes](docs/technical/THEMES.md) · [Release notes](docs/release/RELEASE_NOTES.md)

---

## 1. What CineForge is

CineForge is a **studio**, not a single generator. One shared set of production engines — AI Director, screenplay,
storyboard, image, video, voice, audio, editing, rendering and quality checks — serves eight production workflows.

- **End to end.** Brief → concept → production plan → screenplay → storyboard → images → (video) → speech and music
  → edit → render → quality review → approved film → export.
- **Workflow-driven, not prompt-driven.** You do not write image prompts. A workflow decides what the brief asks
  for, which rules the AI must follow (for example "documentaries may only use facts from the listed sources") and
  where a person must sign off. Each stage works from the approved output of the stage before it.
- **AI assists, people decide.** Everything generated is a candidate. Images, clips, takes, mixes, timelines and the
  final film are approved one by one; the project's stages are approved in its Pipeline. Automatic checks are
  evidence for the reviewer and never approve anything.
- **Traceable.** Every generated item keeps its exact specification, model, settings and SHA-256 fingerprint; edits
  create new versions; the final-film approval records the exact file.
- **Local-first.** The interface talks to a service on `127.0.0.1`, which calls local runtimes (Ollama, ComfyUI, the
  Voice Studio worker, FFmpeg). No accounts, no telemetry, no update checks, no uploads.

```mermaid
flowchart LR
    Idea[Idea · brief · source document] --> CF[CineForge AI Studio<br/>workflow · stages · approvals]
    CF --> Film[Approved film<br/>MP4 + project package]
    CF <--> RT[Local AI on this PC<br/>Ollama · ComfyUI · Voice worker · FFmpeg]
    You((You)) -- review and approve --> CF
```

## 2. The eight workflows

All eight use the same studios. Seven share 11 stages; Industrial Safety LFI has 15. Stage names in brackets replace
"Story development" in that workflow. 🛡 = approval gate in the Pipeline.

| Workflow | Intended use | Typical inputs (brief) | Specialised behaviour | Output |
|---|---|---|---|---|
| **AI Filmmaking** | Original films and short films | story concept, genre, audience, duration, visual style, aspect ratio | small cast; no real people or existing franchises | a finished short film |
| **Industrial Safety LFI** | Learning From Incidents films | the incident investigation report (required) + incident details, anonymisation | report ingestion → incident extraction → discrepancy review 🛡 → evidence verification 🛡 before any creative work; learning narrative 🛡 from verified facts; factual review 🛡; no Characters & locations stage; no blame of individuals | an evidence-traceable safety learning film |
| **Product Explainer** | A product's features and benefits | product name and information, features, benefits, audience, call to action; **product images required** | [Key messaging]; only features and claims in the brief | a short explainer in the brand's identity |
| **Corporate Films** | Company overviews, leadership, culture, change, recruitment | organisation, purpose, approved key messages, tone, brand guidelines, sign-off | [Key messaging]; only approved messages and facts; no real executives depicted; subtitles required | an internal or external company film |
| **Education & Training** | Instruction with learning objectives | topic, objectives, learners, prior knowledge, approved sources, knowledge checks | [Learning design]; plain language; recaps and knowledge checks; subtitles burned in | a training film |
| **Documentaries** | Factual films from sources | subject, sources and the facts each supports, central question | only source-supported facts; no invented quotes; AI imagery labelled as illustration; subtitles required | a sourced factual film |
| **Marketing & Promotional** | Campaign and social films | offer, goal, single key message, approved claims, call to action, disclaimers, channels | [Key messaging]; mandatory disclaimers on screen; vertical 9:16 and burned subtitles by default | a short campaign film |
| **Creative Storytelling** | Narrated original stories (fables, fairy tales, myths retold) | story idea, form, audience, themes, visual style, duration | original or public-domain stories; at most three main characters; narrator-led | a narrated story film |

Standard stages: Creative brief 🛡 → Story development 🛡 → Screenplay 🛡 → Characters & locations → Storyboard & shot
plan 🛡 → Image generation → Video generation *(optional)* → Audio production → Editing & assembly → Quality review 🛡 →
Render & export. Workflow definitions: `backend/app/workflows/definitions/*.json`.

## 3. The production lifecycle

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
stages "needs revision". The project label is "Completed" when every stage is done and returns to "In production" if
a stage is reopened. Details: [tutorial](docs/tutorial/README.md), [architecture §4](docs/ARCHITECTURE.md#4-workflow-architecture).

## 4. Major features

| Area | What it does |
|---|---|
| Workflow Library | The eight workflows with their stages, gates and required inputs; *Start project* |
| Project management | My Projects; per-project Pipeline, Creative brief (versioned) and Documents; Production overview, export package, duplicate setup, archive/restore |
| Creative Brief | Workflow-specific questions; every save a version |
| AI Director | Concepts (three by default) from the approved brief; full editing, *Improve with AI* (a proposal you accept or reject), regenerate one concept, duplicate, compare and restore versions; approve one exact version |
| Production planning | A stage-by-stage plan written from the approved concept version; a plan made from another version cannot be approved |
| Screenplay | One scene per request; revise with notes or edit; every change a version; Fountain export |
| Storyboard and shot planning | Shots per scene (type, lens, movement, duration, characters, location, text on screen); image specs pinned per storyboard |
| Character and location consistency | Visual identities (characters, locations, props) with reference images, locked before shots are drawn; every character needs an approved reference portrait |
| Image Studio | One frame per shot; **per-shot model and quality profile**; versions with technical and reference checks; compare; failure-aware regeneration; text cards |
| Multi-model image generation | Model registry with automatic discovery and GPU validation; Juggernaut XL, RealVisXL V5.0 and other validated SDXL checkpoints |
| Video Studio | Movement clips and lip-synced dialogue from approved frames (Wan 2.2); automatic clip review; optional |
| Voice Studio | Speech in an authorised speaker's voice, consent first |
| Audio Studio | Speakers' voices, speech takes, licensed music and effects, the mix |
| Editing Studio | Versioned timelines from approved assets; preview; Final film panel |
| **Poster & Banner Studio** | Posters, banners and social designs from a plain request: AI brief with a fact guard, text-free artwork from your image models (SD to Ultra HD), exact editable text in English and nine Indian scripts, checks, versions, PNG/JPEG/WebP/PDF export, Asset Library; standalone or in any workflow |
| Final Film | Render (H.264/H.265), Production QA, contact sheet, full-film review, exact-file approval |
| Production QA | Black frames, freezes, silence, loudness, duration, frame rate, text fit; critical problems block approval |
| Asset Library | Every image, clip and audio file with provenance and integrity check |
| Backup and restore | Verified studio backups (SHA-256 per file); verified restore; automatic backup before database upgrades |
| Voice engines | Maya 2 Native (consent-based voice cloning, GPU), **Piper** (optional pre-trained voices, CPU, installed from Settings), Windows SAPI (built in) |
| Settings | Engines, GPU, operating mode, image engine and **image models**, **Piper text-to-speech**, renderer, storage, network and privacy, backups, clean-up, diagnostics |
| Theme & Colour Palette Studio | Palette button beside Tutorial: 200 curated themes in 20 categories plus the default, Dark / Light / AMOLED, preview on the whole app, favourites, compare, custom themes, WCAG 2.2 AA checks |
| Help & Tutorial | Built-in, offline, 73 lessons in six groups — a 19-module learning path, every left-pane screen, Settings & system, troubleshooting, and the 15-topic Poster & Banner Studio module — with 28 diagrams and 9 measured charts ([written form](docs/tutorial/README.md)) |

## 5. Multi-model image generation

| Model | Role | Settings | Measured on RTX 3060 (1344×768, with references) |
|---|---|---|---|
| **Juggernaut XL** (Ragnarok) | default | dpmpp_2m karras, 30 steps, CFG 4.5 (unchanged) | 33.7–43.1 s per image |
| **RealVisXL V5.0** (fp16) | alternative | calibrated: dpmpp_sde karras, 30 steps, CFG 5 | 59.4–71.4 s per image |
| **SDXL 1.0 Base** | discovered on this studio PC (used to prove discovery) | generic SDXL settings, labelled *not calibrated* | 30.4 s (one live image) |

- **Per shot.** Every storyboard shot has its own model and quality profile (Standard, GPU Production, High Quality),
  saved with the shot. "Default" follows the studio default (Juggernaut XL unless changed in Settings); changing the
  default never changes shots that have their own choice or existing images.
- **Model-specific configuration.** Each model brings its own validated sampler, steps and CFG
  (`config/image_models.json`); Juggernaut XL keeps its settings in `config/ai_providers.json`.
- **Regeneration with model switching.** *Regenerate* asks what is wrong and lets you keep the model or switch to
  another Ready model. The new model's own settings are used (the previous model's are not transferred, and the version
  says so); references and weights are carried over; a new seed is used. Every regeneration is a new version.
- **Version history and comparison.** All versions stay; each records its model, settings, seed and file hash.
  *Compare* shows two versions side by side with model, seed, size, quality, time and checks.
- **Automatic discovery — not downloading.** CineForge scans ComfyUI's checkpoint folders (`models/checkpoints` and
  every `checkpoints` entry in `extra_model_paths.yaml`) at start-up, every 60 s for changes, when Image Studio or
  Settings opens and on *Refresh models*. It reads only the safetensors header. It never downloads or deletes models.
- **Validation before use.** A discovered model is *Available* until *Validate* runs a real test image (plain and with
  a reference) on the GPU and checks its SHA-256 against a published checksum when one is known; only then is it
  *Ready* and selectable. Statuses: Ready, Available – not validated yet, Validating, Missing dependencies, Unsupported
  architecture, Incompatible configuration, Failed to load, Temporarily unavailable, File not found.
- **Limits.** Only SDXL checkpoints with built-in VAE and text encoders are supported (the reference workflow is SDXL
  IPAdapter Plus). SD 1.x, SD 3, FLUX and UNet-only files are listed but not selectable.

Measurements and licences: [MULTI_MODEL_IMAGE_GENERATION.md](docs/release/MULTI_MODEL_IMAGE_GENERATION.md).

## 6. Image quality and approval

| Layer | What it is | Effect |
|---|---|---|
| Technical integrity | Measured from the file: decodes, not blank, not fragmented colour noise | *failed* blocks approval; *warning* needs "I looked at it — approve" |
| Reference consistency | Local vision model (Qwen2.5-VL) compares the frame with each identity's reference | advisory; failed or unfinished checks must be acknowledged |
| Human review | You look at the image (enlarge, compare, details) | the only way an image is approved |
| Approval | One version per shot; records the file's SHA-256 and the reviewer | approving another version returns the earlier one to candidate |
| Rejection / regeneration | Rejected versions stay in history; regeneration is a new version | never overwrites |

A technically valid image is only a sound picture file: it can still have a wrong face, a sixth finger or the wrong
mood. The checks catch broken files; the cinematic judgement is yours. Approvals made before these checks existed are
kept as they were and labelled. Root cause and calibration: [IMAGE_QUALITY_CALIBRATION.md](docs/release/IMAGE_QUALITY_CALIBRATION.md).

## 7. Video generation

- **Movement clips**: Wan 2.2 TI2V 5B in ComfyUI animates an approved frame from a motion description; about 4–6 minutes
  per clip on an RTX 3060.
- **Lip sync**: Wan 2.2 S2V 14B (fp8) makes the character in an approved frame speak an approved speech take.
- **Review**: an automatic check of the start, middle and end frames rejects clips with an extra person or a changed
  face (with the reason); a person can still watch and approve. Every clip is approved by a person.
- **Limits**: clips are a few seconds long; faces can drift; lip sync is approximate and depends on the frame. Video is
  optional — shots without an approved clip are rendered as stills with camera motion.

## 8. Voice Studio

Voice profiles for authorised speakers only. **Consent first**: preparing references and generating are refused until
the speaker's consent (who, scope, languages, uses) is recorded; uploading a recording is never consent; *Revoke*
blocks the voice at once; consents, blocks, generations, exports and deletions are audited (without audio or text).

Tabs: Voice Profiles · Quick Voice Clone (one 3–15 s clip with its transcript) · Guided Voice Trainer (read prompts
into a microphone) · Text-to-Voice (long scripts in segments, single-segment regeneration) · Audio Library (export
WAV/MP3, save to a project) · Model & Runtime. Studio voices can be used as speakers in Audio Studio.

Languages measured by CineForge: **English** and **Hindi** supported, **Gujarati** experimental; no other language is
offered. Engine: Maya 2 Native (NVIDIA GPU, about 7.6 GB). Qwen3-TTS is evaluated (English, experimental, manual
only). The voice runtime is optional and installed separately (~35 GB). See [docs/voice-studio](docs/voice-studio/README.md).

### Speech engines compared

| | Maya 2 Native (Voice Studio profile) | Piper | Windows SAPI |
|---|---|---|---|
| What it is | voice cloning of an authorised speaker | conventional TTS with pre-trained voices | Windows' built-in speech |
| Consent record | required | not applicable (dataset voices) | not applicable |
| Runs on | NVIDIA GPU (~7.6 GB) | CPU (onnxruntime) | CPU |
| Languages | en, hi; gu experimental | per voice (the catalogue lists 64 language/region codes) | the voices installed in Windows |
| Install | optional voice runtime (~35 GB, script) | optional, from Settings → Piper text-to-speech | none |
| Used in | Voice Studio, Audio Studio | Voice Studio (Text-to-Voice → Piper), Audio Studio | Audio Studio |

## 8a. Piper text-to-speech (optional)

- **Runtime manager** (Settings → Piper text-to-speech): *Install Piper* downloads the official Python 3.12.10
  embeddable package (python.org) and piper-tts 1.9.0 with its packages (PyPI) — about 72 MB, every file checked
  against its published SHA-256 — into `<storage root>\data\piper\runtime` (about 164 MB installed). No
  administrator rights. *Validate*, *Repair*, *Update*, *Uninstall runtime* (voices are kept), version, folder, size
  and problems are shown. piper-tts is GPL-3.0-or-later; it is downloaded by you, not bundled in the installer.
- **Voice library**: *Refresh catalogue* downloads the official `voices.json` (rhasspy/piper-voices on Hugging Face) and
  caches it. Search, language and quality filters; metadata comes from the catalogue and the voice's own config, never
  from file names. *Install* downloads one chosen voice (size and MD5 checked, SHA-256 recorded), parses its config and
  synthesises a test phrase; only then is the voice **Ready** and selectable. *Test*, *Validate*, *Remove*.
- **Licences per voice** are read from the voice's MODEL_CARD and shown as commercial use, attribution, share-alike,
  redistribution, licence URL and verification status; unrecognised terms are marked "not verified". Several voices
  are non-commercial (measured examples: en_GB-alba-medium CC BY; hi_IN-pratham-medium and en_US-ryan-medium
  CC BY-NC-SA 4.0). CineForge does not give legal advice.
- **Generation**: Voice Studio → Text-to-Voice → *Piper*: voice, speaker (multi-speaker voices), speed, variation,
  rhythm variation, volume. Long text is split at sentence ends, synthesised in batches in a separate CPU process and
  stitched in order; takes go to the Audio Library (play, export WAV/MP3, *Save to project* → Audio Studio and Editing
  Studio). Audio Studio can also use Piper voices for screenplay lines.
- **Measured** (i9-12900K, CPU only): 0.02 s of processing per second of speech after a 0.34–0.56 s model load; peak
  RAM 223–252 MB per process; the GPU is never used (the installed onnxruntime has no GPU provider).
- **Offline**: after the runtime and a voice are installed, speech generation makes no network request.

## 8b. Theme & Colour Palette Studio

- Palette icon immediately left of **Tutorial** in the toolbar, on every screen; it opens beside the current page and
  never navigates away or discards edits.
- **201 themes**: the default CineForge Violet (the original palette, unchanged) plus 200 curated themes in 20
  categories of 10 (Premium Dark, Modern Light, Luxury, Minimalist, Professional Corporate, Cinematic, Futuristic, Neon,
  AMOLED Black, Nature Inspired, Ocean & Coastal, Earth & Organic, Warm & Sunset, Cool & Arctic, Royal & Elegant,
  Monochromatic, Pastel, Vibrant, Industrial, Creative Studio); dark, light and true-black AMOLED.
- Cards show each theme's real backgrounds, surfaces, text, button, status and chart colours. Search by name,
  category, colour family or mode; Recommended, Favourites, Recently used, Custom; *Shuffle* previews without applying.
- *Preview* recolours the whole application immediately; *Apply* saves the choice on this computer (kept after a
  restart); *Cancel preview*, *Restore previous*, *Restore default*. *Compare* up to four themes with their contrast
  ratios. *Follow Windows light/dark* is optional.
- **Custom themes**: *Customise* any theme, edit 24 principal colours with a picker or HEX, live preview, *Save*,
  *Save as new*, *Duplicate*, *Delete*; built-in themes cannot be deleted.
- **Accessibility**: every built-in theme meets WCAG 2.2 AA (4.5:1) for the checked text and control pairs; for custom
  themes each failing pair is listed with its ratio and a suggested colour, applied only if you choose it. Status
  colours keep their meaning in every theme and statuses also carry words and icons.
- Technically: every stylesheet colour is a semantic token `var(--cf-…, original)`; a theme sets the `--cf-*`
  properties on the page — no reload, no network, no images. Details: [docs/technical/THEMES.md](docs/technical/THEMES.md).

## 8c. Poster & Banner Studio

- Sidebar item between Editing Studio and Asset Library. A design stands alone or belongs to a project of any of the eight workflows.
- **Brief**: describe the poster; the local text model drafts a structured brief. Dates, numbers, prices and contact details that are not in your request are removed and listed — never invented. *Write it myself* works without the AI.
- **Artwork** from the Image Studio engine (your Ready image models, quality profiles, GPU coordination), always **without text**. Quality levels: SD (native, about 1 MP), HD, Super HD and Ultra HD (2×, 3×, 4× with Real-ESRGAN x4plus, labelled “upscaled”). Measured on the RTX 3060: 77 s for an 832 × 1248 artwork from a cold start, 14 s for the 4× upscale. Or use your own picture and logo.
- **Text** is drawn by CineForge (HarfBuzz shaping, bundled OFL fonts: Poppins, Noto Sans/Serif, Bebas Neue, Anton, Noto for Devanagari, Gujarati, Bengali, Tamil, Telugu, Kannada, Malayalam, Gurmukhi, Odia), so spelling is exactly what you type. Characters no font has are reported, never dropped.
- **Formats**: A4–A0 with DPI, bleed and safe margin; digital posters; banners (roll-up, exhibition, stage, web, e-mail); social sizes; custom pixel sizes. Editable layers, gradient shades and panels, guides.
- **Checks** (overflow, missing letters, bleed and safe margin, overlap, contrast measured from pixels, effective DPI, stretched images), **versions** with approval, compare and restore, **export** PNG/JPEG/WebP/PDF with metadata and verification, and *Add to Asset Library*.
- Not in this version: brand kits, templates, CMYK, crop marks, vector-text PDF, right-to-left scripts. Details: [docs/technical/POSTER_STUDIO.md](docs/technical/POSTER_STUDIO.md).

## 9. Local AI engines and GPU management

| Runtime | Used for | Notes |
|---|---|---|
| Ollama (`127.0.0.1:11434`) | Qwen3 14B (writing), Qwen2.5-VL 7B (vision, checks), nomic-embed-text (optional search) | start it yourself |
| ComfyUI (`127.0.0.1:8188`) | images (SDXL + IPAdapter Plus), video (Wan 2.2) | started and stopped by CineForge |
| Voice worker | Maya 2 Native | separate process, started on demand, unloads after 10 idle minutes |
| Windows SAPI | narration with Windows voices | built in, CPU |
| Piper (piper-tts 1.9.0) | narration with pre-trained voices | optional, installed from Settings, CPU only, never takes the GPU |
| FFmpeg / ffprobe | editing, rendering, QA | not bundled; set in Settings → Renderer |

- **ComfyUI lifecycle.** At start-up CineForge reuses a ComfyUI that already answers (and leaves it running when it
  closes) or launches the configured ComfyUI and stops it again on exit. Status Starting / Online / Offline / Failed
  in Image Studio and Settings. [Details](docs/release/COMFYUI_LIFECYCLE.md).
- **One GPU owner at a time.** A coordinator hands the GPU between text (Ollama), image/video (ComfyUI) and voice,
  releasing the previous owner and measuring that memory came back (measured handovers 0.2–2.8 s). If a release fails
  the state is *recovery required* (Settings → GPU → Recover GPU).
- **Model switching.** A different image checkpoint is loaded only after the previous one is unloaded; ComfyUI's cache
  is also reset when the reference set changes (the fix for the earlier noise images).

## 10. System requirements

| | Tested / recommended | Minimum |
|---|---|---|
| Operating system | Windows 11 x64 (tested) | Windows 10 22H2 x64 is untested |
| Rights | standard user, no administrator rights | |
| GPU (GPU Production Mode) | NVIDIA GeForce RTX 3060 12 GB (tested; image generation peaks at ~11.5 GB of the card) | NVIDIA with ≥ 8000 MiB enables image/video generation; less than 12 GB is untested for SDXL with references |
| CPU / RAM | Intel i9-12900K, 64 GB RAM (studio PC) | not measured |
| Disk | program ~80 MB; models ~70 GB+ (each SDXL checkpoint ~7 GB); projects tens of GB | on a data drive, not the system drive |
| Standard Mode | no suitable GPU: everything except image and video generation (text needs Ollama, slower on CPU; Voice Studio's engine needs an NVIDIA GPU) | |
| Development | Python 3.12 (conda env `cineforge`), Node.js 22.13+ | |

## 11. Installation and first launch

1. Check the installer: `Get-FileHash .\CineForge-AI-Studio_1.0.0_x64-setup.exe` against `SHA256SUMS.txt`.
2. Run the installer as yourself (per-user install, no UAC prompt; it is not code-signed, so SmartScreen may ask once).
   Or unzip the portable build and run `CineForge AI Studio.exe` (data in `CineForgeData` beside it).
3. First launch — open **Settings**: *Operating mode* (GPU Production Mode?), *Renderer (FFmpeg)* must say Ready,
   *Storage locations*, *Image engine (ComfyUI)* (choose the ComfyUI folder once in an installed or portable app),
   *Image models* (models are validated on first use), *Diagnostics*. Start Ollama.
4. Models are never in the installer: `ollama pull qwen3:14b`, `ollama pull qwen2.5vl:7b`; ComfyUI with
   `ComfyUI_IPAdapter_plus` and its models; optional voice runtime (`scripts\windows\voice\install-voice-runtime.ps1`).
   `scripts\windows\images\download-model.ps1` downloads one model from its official Hugging Face repository and
   installs it only if its SHA-256 matches. Piper (optional) is installed from Settings → Piper text-to-speech.

| Component | Required? | Needed for |
|---|---|---|
| CineForge AI Studio (installer or portable) | required | everything |
| FFmpeg / ffprobe | required for editing, rendering and QA | Editing Studio, final film |
| Ollama + Qwen3 14B, Qwen2.5-VL 7B | required for AI writing and checks | AI Director, screenplay, storyboard, LFI, checks |
| ComfyUI + IPAdapter Plus + an SDXL checkpoint | required for image generation (GPU Production Mode) | Image Studio, references |
| Wan 2.2 models in ComfyUI | optional | Video Studio |
| Real-ESRGAN x4plus (`RealESRGAN_x4plus.pth`, 67 MB, BSD-3-Clause, [github.com/xinntao/Real-ESRGAN v0.1.0](https://github.com/xinntao/Real-ESRGAN/releases/tag/v0.1.0)) in `ai-engine\models\upscale_models` | optional | Poster & Banner Studio HD, Super HD and Ultra HD artwork (SD works without it) |
| Voice Studio runtime (Maya 2 Native) | optional | voice profiles, cloning |
| Piper runtime and voices | optional | offline narration with pre-trained voices |
| Windows SAPI | built in | basic narration |

Data root: `%LOCALAPPDATA%\CineForgeStudio` by default, or `CINEFORGE_HOME`, a portable flag, or a location moved with
`cineforge-backend.exe relocate --to D:\CineForgeData` (verified copy). Full guide:
[INSTALLATION_AND_DEPLOYMENT.md](docs/release/INSTALLATION_AND_DEPLOYMENT.md).

## 12. Privacy and security

- All processing on this computer; the service binds `127.0.0.1` only; desktop requests are limited to local host
  names and the app's own origin.
- No telemetry, accounts, update checks or uploads. CineForge makes no internet connections by itself. Downloads
  happen only when you start them: the separate model scripts, and in Settings → Piper text-to-speech the *Install*,
  *Repair*, *Update*, *Refresh catalogue* and voice *Install* buttons (python.org, PyPI, Hugging Face; checksums
  verified). Generating speech, images and films is offline.
- Themes and tutorial progress are stored in the app's local web storage on this computer, never in projects.
- Logs contain paths and error codes, never prompts, scripts, document text, audio or transcripts.
- Voice consent and revocation as above; Industrial Safety projects should use synthetic material for tests.
- Backups are plain zip files with checksums: they are **not encrypted** — store them like the originals.
- Known limitation: other programs on the same PC can reach the loopback port (as with Ollama and ComfyUI); there is
  no per-session token. [SECURITY_AND_PRIVACY.md](docs/release/SECURITY_AND_PRIVACY.md).

## 13. Troubleshooting

| Problem | What to do |
|---|---|
| ComfyUI offline / failed | wait while *Starting* (time-out 240 s by default); if *Failed*, read the reason and log lines, fix folder/Python in Settings → Image engine, *Try again* |
| Model not discovered | `.safetensors` SDXL file in a checkpoints folder ComfyUI reads (not `.partial`); Settings → Image models → *Refresh models* |
| Model validation failed | Details → Validation: checksum mismatch = not the published file; out of memory = close other GPU programs |
| Insufficient VRAM | close other GPU programs; Settings → GPU → *Free GPU memory* / *Recover GPU* |
| Image generation failed | the error is shown on the shot; usually ComfyUI offline, VRAM, a missing model, or a reference changed on disk |
| Voice runtime unavailable | Voice Studio → Model & Runtime (runtime folder, engine), active consent, NVIDIA GPU |
| Ollama unavailable | start Ollama; Settings → Providers / *Test text generation* |
| Render failed | Settings → Renderer must say Ready; "changed or missing file" = restore or re-approve; *Retry* |
| Storage errors | Settings → Storage locations / Storage clean-up; move the root with `relocate` |
| Backup / restore | a backup that fails *Verify* must not be used; `cineforge-backend restore <zip>` checks, `--apply` restores and keeps the replaced data |
| Piper not installed / voice not Ready | Settings → Piper text-to-speech: Install (needs internet once), Repair if *Damaged*, Validate a voice; a Visual C++ runtime message means installing Microsoft's "Visual C++ Redistributable 2015-2022 (x64)", then Repair |
| Theme hard to read | palette → *Restore previous* or *Restore default*; custom themes list failing contrast pairs with suggestions |

More: [TROUBLESHOOTING.md](docs/release/TROUBLESHOOTING.md) · [tutorial troubleshooting lessons](docs/tutorial/05-trouble.md) ·
log `<storage root>\data\logs\cineforge.log` · Settings → Diagnostics.

## 14. Known limitations (1.0.0)

- Image generation is validated on an RTX 3060 12 GB; smaller GPUs are untested for SDXL with references. Only SDXL
  checkpoints are supported for multi-model generation; SDXL 1.0 Base is not calibrated.
- Video clips are a few seconds long; faces can drift; lip sync is approximate.
- Voice cloning (Maya 2 Native) is measured for English and Hindi; Gujarati is experimental.
- Piper voices speak only their own language; some voices are non-commercial; pitch and emotion controls are not
  available; the first install needs internet. A Visual C++ runtime may be needed on machines without it (not
  bundled).
- Theme Studio recolours CineForge's interface, not generated media; Mermaid diagrams are re-drawn in the theme's
  colours when they are next shown.
- Poster & Banner Studio: exports are sRGB (no CMYK or press profiles); PDF holds the rendered image; no brand kits or templates yet; Urdu and other right-to-left scripts are not laid out; upscaling enhances but does not add detail; social sizes must be checked against each platform.
- The toolbar Search and Notifications icons have no action yet; Dashboard tiles other than Total projects show 00.
- Backups are not encrypted; the local service has no per-session token. Not code-signed.
- No clean-machine test on a separate computer has been recorded for 1.0.0.

## 15. Documentation index

| Document | For |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | developers: components, data, GPU, storage, API, security, testing, deployment |
| [docs/tutorial/](docs/tutorial/README.md) | users: the in-app tutorial in written form (generated from it) |
| [docs/diagrams/](docs/diagrams/README.md) | Mermaid sources of every diagram |
| [docs/user-guide/](docs/user-guide/README.md) | lifecycle and troubleshooting while producing |
| [docs/technical/](docs/technical/README.md) | technical index, [Piper](docs/technical/PIPER.md), [themes](docs/technical/THEMES.md), [Poster & Banner Studio](docs/technical/POSTER_STUDIO.md) |
| [docs/release/INSTALLATION_AND_DEPLOYMENT.md](docs/release/INSTALLATION_AND_DEPLOYMENT.md) | installation, portable, storage, command line |
| [docs/release/MULTI_MODEL_IMAGE_GENERATION.md](docs/release/MULTI_MODEL_IMAGE_GENERATION.md) | image models: management, measurements, licences |
| [docs/release/IMAGE_QUALITY_CALIBRATION.md](docs/release/IMAGE_QUALITY_CALIBRATION.md) | image quality: root cause, validation thresholds, profiles |
| [docs/release/COMFYUI_LIFECYCLE.md](docs/release/COMFYUI_LIFECYCLE.md) | automatic ComfyUI start/stop |
| [docs/release/BACKUP_AND_RESTORE.md](docs/release/BACKUP_AND_RESTORE.md) | backups and restore |
| [docs/voice-studio/](docs/voice-studio/README.md) | Voice Studio |
| [docs/release/RELEASE_NOTES.md](docs/release/RELEASE_NOTES.md), [ACCEPTANCE_REPORT.md](docs/release/ACCEPTANCE_REPORT.md), [docs/INDEX.md](docs/INDEX.md) | release and acceptance records |

## 16. Development, testing and release

```powershell
conda create -n cineforge python=3.12 ; conda activate cineforge
pip install -r backend\requirements.txt
.\scripts\windows\start-backend.ps1          # FastAPI on http://127.0.0.1:8000
cd frontend ; npm ci ; cd .. ; .\scripts\windows\start-frontend.ps1
.\scripts\windows\run-tests.ps1               # backend; -Frontend for Vitest
# desktop build: scripts\windows\build\build-backend.ps1, build-desktop.ps1 → release\<version>\
```

Automated tests: backend pytest suite (`backend/tests`, runtimes mocked; Piper tested with real WAV files from a
fake worker), frontend Vitest suite (studios, tutorial, Theme Studio, Piper panel), tutorial consistency checks
(`export_tutorial_docs.py --check`), plus live checks on the studio PC (`scripts/windows/images/*`,
`scripts/windows/voice/piper-live-check.ps1`). Acceptance records: [docs/release/](docs/release/ACCEPTANCE_REPORT.md).

The version lives in `VERSION` (1.0.0). Database schema: Alembic migrations `0001`–`0016` (additive only).
Third-party components: [THIRD_PARTY_NOTICES.md](docs/release/THIRD_PARTY_NOTICES.md),
[LICENSING_REVIEW.md](docs/release/LICENSING_REVIEW.md).
