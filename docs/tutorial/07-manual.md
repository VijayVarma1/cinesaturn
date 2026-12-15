# Settings manual & appearance (topics 1–23)

<!-- Generated from frontend/src/tutorial/content.json by scripts/release/export_tutorial_docs.py. Do not edit by hand. -->

Glass appearance, the About menu, every Settings section, components and storage — with steps and troubleshooting.

[← Tutorial contents](README.md)

<a id="lesson-man-glass"></a>

## 73. Topic 1 — Glassmorphism and appearance settings

*About 4 minutes.* Choose between the frosted-glass look and the classic solid look, and set the glass intensity.

### 73.1 What it is and why it matters

Cinesaturn's surfaces — sidebar, floating toolbar, cards, panels and dialogs — are frosted glass by default. They blur a soft glow made from the current theme's accent colours.

The appearance is separate from the colour theme: every built-in and custom theme gets its own glass, derived from its colours. Choices: Glassmorphism (recommended) or Classic; intensity Subtle, Balanced (default) or Strong.

Why it matters: readability comes first. For each theme and intensity Cinesaturn raises a surface's opacity until every checked text colour still meets 4.5:1 contrast, so the glass never makes text hard to read.

**Theme, appearance and glass tokens**

```mermaid
flowchart LR
    TH[Theme<br/>61 colour tokens] --> AP{Appearance}
    AP -- Classic --> SOL[Solid surfaces<br/>original tokens]
    AP -- Glassmorphism --> GL[glassFor theme, intensity]
    GL --> GUARD[Contrast guard<br/>raise opacity until 4.5:1]
    GUARD --> TOK[Translucent surface tokens<br/>+ glow from accents]
    TOK --> UI[Sidebar · toolbar · cards · panels · dialogs]
    SOL --> UI
```

*The theme gives the colours; the appearance turns surfaces into glass with a contrast guard.*

*Next:* open **Theme Studio** in the app.

### 73.2 Step by step

1. Press the palette icon in the toolbar.

2. Under Interface appearance choose Glassmorphism (recommended) or Classic.

3. With Glassmorphism, choose Glass intensity: Subtle, Balanced or Strong.

4. Look at the sidebar and cards: the change is immediate and is remembered on this computer.

5. Change the theme or Dark/Light/AMOLED: the appearance choice stays.

**You should see:** The Interface appearance control shows your choice and the surfaces changed.

### 73.3 Common errors and troubleshooting

Some themes look less transparent than others at the same intensity: this is the contrast protection, not a fault.

The interface feels slow on a weak graphics chip: choose Classic (no blur).

Windows 'reduce transparency' is on: Cinesaturn draws solid surfaces even in Glassmorphism.

Text hard to read: choose Subtle or Classic, or Restore default in Theme Studio.

*Next:* read [Module 18 — Theme & Colour Palette Studio](02-path.md#lesson-m18-theme); read [Theme looks wrong or text is hard to read](05-trouble.md#lesson-t-theme).

<a id="lesson-man-about"></a>

## 74. Topic 2 — The About menu

*About 2 minutes.* Find the README, the architecture and the credits from any screen.

### 74.1 What it is and why it matters

The ⓘ About button sits in the toolbar after the palette: Theme, About, Tutorial, Search, Notifications, Profile. Its menu has exactly three entries: README, Architecture, Acknowledgements & Credits.

Each opens in a document window beside your work; the current project and page are not touched.

Why it matters: the user manual and the credits are always one click away, offline, inside the application.

**About menu and document viewer**

```mermaid
flowchart LR
    B[ⓘ About] --> M{Menu}
    M --> R[README]
    M --> A[Architecture]
    M --> C[Acknowledgements & Credits]
    R & A --> V[Document window<br/>contents · search · back · print]
    C --> CV[Credits view<br/>categories · licence · status]
    V -- relative link --> V
    V -- web link --> CP[Address shown with Copy]
```

*Three entries, one document window, links stay inside the viewer.*

### 74.2 Step by step

1. Press ⓘ About in the toolbar (or Tab to it and press Enter).

2. Use the arrow keys or the mouse to choose an entry.

3. Press Enter or click to open it.

4. Press Escape to close the menu without opening anything; focus returns to the button.

### 74.3 Common errors and troubleshooting

The menu closes when you click elsewhere: open it again.

Only one document window exists: opening another document replaces the one that is open.

<a id="lesson-man-readme"></a>

## 75. Topic 3 — The README viewer

*About 4 minutes.* Read and search the user manual inside Cinesaturn.

### 75.1 What it is and why it matters

About → README opens this release's README — the complete user manual — in a movable, resizable window with contents, search, back, copy and print.

Why it matters: every Settings section, every component to download and every storage location is explained there with steps.

### 75.2 Step by step

1. Open About → README.

2. Use Contents on the left to jump to a section (for example 'Storage locations').

3. Type in Search; use the arrows to move through the matches ('n of m').

4. Follow a link to another document; press Back to return.

5. Drag the title bar to move the window, the corner to resize it; Minimise, Maximise or Close it.

6. Select text and press Copy, or press Print to print only the document.

### 75.3 Common errors and troubleshooting

Web links are not opened automatically: Cinesaturn shows the address with Copy so you can open it in your browser.

The window went off-screen: close it and open it again; it reopens in its default place.

Search finds nothing: search matches the words as written in the document.

<a id="lesson-man-architecture"></a>

## 76. Topic 4 — The Architecture viewer

*About 3 minutes.* Open the technical architecture with its diagrams drawn.

### 76.1 What it is and why it matters

About → Architecture opens docs/ARCHITECTURE.md in the same document window. Mermaid diagrams are drawn in the current theme's colours.

Why it matters: the architecture shows how the studios, engines, storage, GPU coordination, appearance and storage setup fit together, with diagrams that match the implementation.

### 76.2 Step by step

1. Open About → Architecture.

2. Use Contents to find a chapter (for example 'Appearance and glass tokens').

3. Scroll to a diagram; it is drawn as you see it.

4. Use Search for a term such as 'GPU owner'.

### 76.3 Common errors and troubleshooting

A diagram shows an error box: the diagram text could not be drawn; the rest of the document still works. Report it with the section name.

<a id="lesson-man-credits"></a>

## 77. Topic 5 — Acknowledgements and third-party credits

*About 3 minutes.* See every open-source component, model and service Cinesaturn uses, with licence and verification status.

### 77.1 What it is and why it matters

About → Acknowledgements & Credits lists the components in 12 categories (application framework, AI runtimes, models, voices, fonts, media tools and others).

Each entry shows its licence, source and a status: verified (checked against the official source), recorded (from a manifest Cinesaturn ships) or unverified. The appreciation text is kept separate from the facts.

Why it matters: licences decide what you may do with your films — some models and voices are non-commercial. The credits tell you where to check.

### 77.2 Step by step

1. Open About → Acknowledgements & Credits.

2. Filter by category, for example 'Models'.

3. Read the licence and status of each item you use.

4. Open the full third-party notices from the links at the bottom.

### 77.3 Common errors and troubleshooting

An item is 'unverified': Cinesaturn could not confirm its licence; check the official source yourself before commercial use.

Cinesaturn does not give legal advice.

<a id="lesson-man-providers"></a>

## 78. Topic 6 — Providers

*About 4 minutes.* Module: **Settings**. Understand each AI provider, its status and what to do when it is offline.

### 78.1 What it is and why it matters

A provider is a local AI runtime that Cinesaturn talks to: Ollama (text and vision), ComfyUI (images and video), Windows SAPI, Piper and the Voice Studio worker. LM Studio and llama.cpp are present but disabled and not used by any task in 1.0.0.

Statuses: Online (answered), Offline (enabled but not answering — the reason is shown), Disabled (switched off), and for ComfyUI also Starting and Failed.

Why it matters: every AI feature depends on a provider; the status tells you exactly which engine is missing.

*Next:* open **Settings** in the app.

### 78.2 Step by step

1. Open Settings; the Providers cards are at the top.

2. Read each card: status, address (always 127.0.0.1 or a local process) and the reason when Offline.

3. Start or install what is Offline (Ollama: start the Ollama app; Piper: Settings → Piper → Install).

4. Validate: Test text generation for Ollama, Image models → Validate for ComfyUI, Piper → Validate.

### 78.3 Common errors and troubleshooting

Ollama Offline: Ollama is not running — start it from the Start menu.

Piper or Voice Studio Offline: the optional runtime is not installed; this is not an error.

An address was changed in ai_providers.json: restart Cinesaturn; keep addresses on 127.0.0.1.

*Next:* read [Ollama and the AI providers](04-system.md#lesson-sys-ollama); read [Topic 21 — Test text generation](07-manual.md#lesson-man-test-text).

<a id="lesson-man-gpu"></a>

## 79. Topic 7 — GPU and loaded models

*About 5 minutes.* Module: **Settings**. Read the GPU card, the owner line and loaded models, and free or recover the GPU.

### 79.1 What it is and why it matters

Cinesaturn reads NVIDIA GPUs with nvidia-smi: memory used / total, utilisation and temperature.

One engine owns the GPU at a time: text (Ollama), image (ComfyUI) or voice. A hand-over releases the previous owner and measures that memory came back (0.2–2.8 s measured on an RTX 3060).

Installed models are on disk; loaded models are in GPU memory now. Ollama unloads after 5 minutes idle, or at once with Free GPU memory.

Why it matters: a 12 GB card cannot hold the 14B text model and an SDXL model together; coordination prevents out-of-memory failures.

**GPU orchestration and runtime handover**

```mermaid
flowchart TD
    JOB[GPU job requested<br/>text · image · voice] --> LOCK[GPU_LOCK: one job at a time<br/>others wait in order]
    LOCK --> REC{State recovery_required?}
    REC -- yes --> ERR[Refused: Settings → GPU → Recover GPU]
    REC -- no --> OWN{Current owner}
    OWN -- voice --> RV[stop the voice worker]
    OWN -- text --> RT[unload Ollama models]
    OWN -- image --> RI[ComfyUI /free]
    RV & RT & RI --> MEAS{VRAM released?<br/>nvidia-smi + runtime reports}
    OWN -- same engine / idle --> SET
    MEAS -- yes --> SET[New owner recorded in gpu_state]
    MEAS -- no --> RR[recovery_required]
    SET --> RUN[Run the job]
```

*One GPU owner at a time. Every handover releases the previous owner and measures that the memory came back.*

*Next:* open **Settings** in the app.

### 79.2 Step by step

1. Open Settings → GPU.

2. Read memory used / total and the owner (idle, text, image, voice, releasing or recovery required).

3. Under Loaded models, see which Ollama model occupies memory.

4. Press Free GPU memory to unload text models.

5. If the owner shows recovery required: close other GPU programs, then press Recover GPU.

### 79.3 Common errors and troubleshooting

'nvidia-smi is not available': no NVIDIA driver/GPU — Cinesaturn runs in Standard Mode.

VRAM still occupied for a moment after unloading: drivers release memory slightly later; the coordinator waits and measures.

recovery required keeps coming back: another program (a game, another AI tool) holds GPU memory.

*Next:* read [Not enough GPU memory](05-trouble.md#lesson-t-vram); read [GPU and runtime health](04-system.md#lesson-sys-gpu).

<a id="lesson-man-diagnostics"></a>

## 80. Topic 8 — Diagnostics

*About 3 minutes.* Module: **Settings**. Run diagnostics and act on each problem.

### 80.1 What it is and why it matters

Diagnostics checks engines (every enabled provider and FFmpeg), the GPU coordinator, disk space on the studio drive, failed jobs and renders in the last 24 hours, and ERROR lines in the log. The result is ok or attention with a list of problems.

Only Ollama, ComfyUI and the renderer are required; optional engines never raise a problem.

Why it matters: one place tells you whether the studio is ready before a long production session.

*Next:* open **Settings** in the app.

### 80.2 Step by step

1. Open Settings → Diagnostics.

2. Press Check again for fresh readings.

3. Read the status and each problem.

4. Follow each problem to its section: engines → Providers, GPU → GPU, low disk → Storage clean-up.

### 80.3 Common errors and troubleshooting

'Low disk space': less than 20 GB free on the studio drive — clean up or move the studio (Topic 23).

'failed job(s) in the last 24 hours': open the job's screen for the error; the log is data\logs\cineforge.log.

<a id="lesson-man-mode"></a>

## 81. Topic 9 — Operating modes

*About 3 minutes.* Module: **Settings**. Understand Standard Mode and GPU Production Mode and change the mode safely.

### 81.1 What it is and why it matters

There are exactly two modes. Standard Mode runs on any PC: everything except image and video generation. GPU Production Mode adds images, video, lip sync and Voice Studio cloning; it needs an NVIDIA GPU with at least 8000 MiB.

The setting 'mode' in settings.json is auto (default), standard or gpu. Both modes are local-only.

Why it matters: the mode decides which studios can generate; the panel lists every capability with the reason when it is unavailable.

*Next:* open **Settings** in the app.

### 81.2 Step by step

1. Open Settings → Operating mode and read the configured and effective mode.

2. To change it: close Cinesaturn.

3. Edit 'mode' in <storage root>\settings.json (auto, standard or gpu) and save.

4. Start Cinesaturn and confirm in Settings → Operating mode.

### 81.3 Common errors and troubleshooting

gpu requested but Standard shown: no suitable NVIDIA GPU was found — the reason is shown.

Image generation unavailable in GPU mode: ComfyUI is not running (Topic 11).

<a id="lesson-man-storage"></a>

## 82. Topic 10 — Storage locations

*About 4 minutes.* Module: **Settings**. Know what is stored where, what is backed up and what happens if a drive is missing.

### 82.1 What it is and why it matters

The storage root holds database, data (assets, audio, renders, designs, Piper, logs), config, backups, temp and runtime. Models (ComfyUI, Ollama), the voice runtime and FFmpeg live outside it.

Settings → Storage locations shows each location, free space and warnings (under 20 GB free, not writable, media on the system drive).

Why it matters: studio data grows with every project; keeping it on a data SSD and backups on another disk protects both speed and your work.

**Storage locations**

```mermaid
flowchart TB
    ROOT[Storage root] --> DB[database<br/>cineforge.db]
    ROOT --> DATA[data<br/>assets · audio · renders · designs · piper · logs]
    ROOT --> CFG[config + settings.json]
    ROOT --> BK[backups]
    ROOT --> TMP[temp · runtime]
    OUT[Outside the root] --> MOD[ComfyUI models]
    OUT --> OLL[Ollama models]
    OUT --> VR[Voice runtime]
    OUT --> FF[FFmpeg]
```

*What Cinesaturn keeps in its storage root, and what lives outside it.*

*Next:* open **Settings** in the app.

### 82.2 Step by step

1. Open Settings → Storage locations.

2. Check the free space and warnings for each location.

3. Read the README section 'Storage locations' for each category: mandatory, relocatable, SSD or HDD, backed up or not.

4. To move the studio, use Storage recommendations (Topic 23).

### 82.3 Common errors and troubleshooting

'Not writable': the folder is read-only or the drive was removed.

Service does not start after a drive letter changed: reconnect the drive, or use rollback-location / CINEFORGE_HOME.

Models are not in studio backups: keep their download sources (README component matrix).

*Next:* read [Topic 23 — Accepting, skipping or customising storage recommendations](07-manual.md#lesson-man-storage-setup); read [Storage locations and clean-up](04-system.md#lesson-sys-storage).

<a id="lesson-man-comfyui"></a>

## 83. Topic 11 — Image engine and ComfyUI

*About 4 minutes.* Module: **Settings**. Set up ComfyUI, its nodes and models, and understand automatic start and stop.

### 83.1 What it is and why it matters

ComfyUI runs the image and video models on your GPU. Cinesaturn sends it fixed workflows (SDXL + IPAdapter Plus, Wan 2.2, Real-ESRGAN).

Mandatory for images: ComfyUI with its Python, ComfyUI_IPAdapter_plus in custom_nodes, one SDXL checkpoint, the IP-Adapter Plus SDXL model and CLIP-ViT-H. Optional: the face IP-Adapter, Real-ESRGAN, the Wan 2.2 video models.

Why it matters: without ComfyUI there is no image or video generation; with automatic start Cinesaturn starts and stops it for you and reuses an instance you already run.

**ComfyUI startup and shutdown**

```mermaid
sequenceDiagram
    participant App as Cinesaturn backend
    participant C as ComfyUI 127.0.0.1:8188
    App->>App: start-up (lifespan) → autostart() in background
    App->>C: GET /system_stats
    alt already answering
        C-->>App: online → reuse, marked external
    else not running and auto-start on
        App->>C: launch main.py --listen 127.0.0.1 (own Python, Windows Job Object)
        loop until online or time-out (default 240 s)
            App->>C: GET /system_stats
        end
    end
    Note over App,C: Starting · Online · Offline · Failed shown in Image Studio and Settings
    App->>C: image job: gpu.acquire("image") → ensure_ready()
    App->>App: shutdown
    alt started by CineForge
        App->>C: interrupt, /free, terminate the job object
    else external
        App-->>C: left running
    end
```

*Cinesaturn reuses a ComfyUI that is already running (and leaves it running); it only stops a ComfyUI it started itself.*

*Next:* open **Settings** in the app.

### 83.2 Step by step

1. Install ComfyUI and the IPAdapter Plus nodes; place the models in its model folders.

2. Open Settings → Image engine (ComfyUI).

3. Choose the ComfyUI folder and Save.

4. Leave 'Start ComfyUI automatically' on, or use Start and Stop.

5. Wait for Online (Starting can take minutes the first time).

### 83.3 Common errors and troubleshooting

Failed with 'folder not found': choose the folder again.

Failed with a Python error: repair ComfyUI's own Python environment, then Try again.

'node not found' on images: ComfyUI_IPAdapter_plus is missing.

*Next:* read [ComfyUI offline or failed](05-trouble.md#lesson-t-comfyui); read [Image engine (ComfyUI) status and lifecycle](04-system.md#lesson-sys-comfyui).

<a id="lesson-man-image-models"></a>

## 84. Topic 12 — Image models

*About 4 minutes.* Module: **Settings**. Discover, validate and choose image models, and understand their limits.

### 84.1 What it is and why it matters

Juggernaut XL is the default; RealVisXL V5.0 is the calibrated alternative; other SDXL checkpoints are discovered automatically. Discovery reads only file headers and never downloads or deletes.

A model is Available until Validate runs a real test image on your GPU; then it is Ready and selectable per shot.

Why it matters: each model has its own validated settings; validation proves it works on your GPU — not that its style suits your film.

**Automatic model discovery and validation**

```mermaid
flowchart TD
    T[Startup · folder change watcher 60 s ·<br/>Refresh models · opening Image Studio] --> SCAN[Scan ComfyUI checkpoint folders<br/>models/checkpoints + extra_model_paths.yaml]
    SCAN --> HDR[Read safetensors header only<br/>cached by size + date]
    HDR --> ARCH{SDXL?}
    ARCH -- "SD 1.x · SD3 · FLUX · unknown" --> UNS[Unsupported architecture]
    ARCH -- yes --> FULL{UNet + text encoders?}
    FULL -- no --> INC[Incompatible configuration]
    FULL -- yes --> DEP{VAE, IPAdapter and<br/>CLIP vision present?}
    DEP -- no --> MD[Missing dependencies]
    DEP -- yes --> VAL{Validated for this<br/>exact file?}
    VAL -- yes --> READY[Ready · selectable]
    VAL -- no --> AV[Available - not validated yet]
    AV --> RUN[Validate: SHA-256 + test image<br/>plain and with a reference]
    RUN -- passes --> READY
    RUN -- fails --> FL[Failed to load]
    SCAN --> GONE[File gone → File not found]
```

*Discovery finds files that are already in ComfyUI's checkpoint folders; Cinesaturn never downloads models. A model becomes selectable only after a real test generation passes.*

*Next:* open **Settings** in the app.

### 84.2 Step by step

1. Copy an SDXL .safetensors checkpoint into a checkpoints folder (or use download-model.ps1).

2. Open Settings → Image models and press Refresh models.

3. Press Validate on the new model and wait for Ready.

4. Optionally press Set as default (shots with their own choice keep it).

5. Check the model's licence on its official page before commercial use.

### 84.3 Common errors and troubleshooting

Unsupported architecture: SD 1.x, SD 3, FLUX and UNet-only files are listed but not selectable.

Checksum mismatch: the file is not the published one — download it again.

File not found: the file was moved or deleted; existing images keep their record.

*Next:* read [Image models: discovery, validation and the default](04-system.md#lesson-sys-models); read [Model validation failed](05-trouble.md#lesson-t-validation).

<a id="lesson-man-piper"></a>

## 85. Topic 13 — Piper installation

*About 4 minutes.* Module: **Settings**. Install, validate, repair and update the Piper runtime.

### 85.1 What it is and why it matters

Piper is optional offline text-to-speech with pre-trained voices on the CPU. Install downloads Python 3.12.10 (python.org) and piper-tts 1.9.0 (PyPI), about 72 MB, each file checked by SHA-256, into data\piper\runtime (about 164 MB). No administrator rights.

Why it matters: Piper gives narration without a GPU and without a consent record, but each voice has its own licence.

**Piper: installation and voices**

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

*Downloads happen only when you press Install or Refresh. Every file is checked before use; a voice becomes selectable only after a real test phrase.*

*Next:* open **Settings** in the app.

### 85.2 Step by step

1. Open Settings → Piper text-to-speech.

2. Press Install Piper (needs internet once).

3. Wait for the runtime card to show the version and Ready.

4. Press Validate to check it at any time; Repair reinstalls damaged files; Update installs a newer verified version.

5. Uninstall runtime removes it and keeps the voices.

### 85.3 Common errors and troubleshooting

A Visual C++ runtime message: install Microsoft 'Visual C++ Redistributable 2015-2022 (x64)', then Repair.

Damaged: press Repair.

Install fails offline: the first install needs internet.

*Next:* read [Piper text-to-speech: install, voices, licences](04-system.md#lesson-sys-piper); read [Piper offline or a voice not selectable](05-trouble.md#lesson-t-piper).

<a id="lesson-man-voices"></a>

## 86. Topic 14 — Installed voices

*About 3 minutes.* Module: **Settings**. Read an installed voice's details and remove or update it.

### 86.1 What it is and why it matters

Installed voices are on this computer; available voices are catalogue entries you could install. Each voice is a model file (.onnx) and a configuration file (.onnx.json) in data\piper\voices.

The card shows language, locale, quality, sample rate, speakers, size, licence and validation.

Why it matters: only Ready voices can be selected, and the licence shown decides whether you may use the narration commercially.

*Next:* open **Settings** in the app.

### 86.2 Step by step

1. Open Settings → Piper text-to-speech → Installed voices.

2. Open a voice's Details and read its licence.

3. Press Test to hear it, Validate to re-check it.

4. Press Remove to delete it; takes already generated stay in the Audio Library.

5. To update, remove it and install it again from the refreshed catalogue.

### 86.3 Common errors and troubleshooting

A voice is not selectable in Voice Studio: it is not Ready — Validate it.

A voice speaks only its own language.

<a id="lesson-man-voice-library"></a>

## 87. Topic 15 — Voice library

*About 4 minutes.* Module: **Settings**. Find, check the licence of, install and test a Piper voice.

### 87.1 What it is and why it matters

The voice library is the official Piper voice catalogue (rhasspy/piper-voices). Refresh catalogue downloads it once and caches it.

Why it matters: checking the licence before production avoids re-recording a film that used a non-commercial voice. CC BY allows commercial use with credit; CC BY-NC-SA forbids commercial use.

*Next:* open **Settings** in the app; open **Voice Studio** in the app.

### 87.2 Step by step

1. Open Settings.

2. Open Piper text-to-speech.

3. Open the Voice library and press Refresh catalogue.

4. Select a language (and quality).

5. Inspect the licence: commercial use, attribution, share-alike.

6. Install the chosen voice.

7. Validate it until it is Ready.

8. Open Voice Studio.

9. Select Piper in Text-to-Voice.

10. Generate a test sample and listen.

### 87.3 Common errors and troubleshooting

NC (non-commercial) voice: do not use it for client, paid or monetised work.

'not verified' licence: Cinesaturn did not recognise the terms; read the model card yourself.

Install failed: check the internet connection and free space, then try again.

<a id="lesson-man-ffmpeg"></a>

## 88. Topic 16 — FFmpeg renderer

*About 3 minutes.* Module: **Settings**. Point Cinesaturn at FFmpeg and read its readiness.

### 88.1 What it is and why it matters

FFmpeg cuts, encodes and mixes the film; ffprobe measures it for QA. FFmpeg is not bundled in any packaging mode: Cinesaturn uses the path you set, or ffmpeg on PATH.

Required: libx264 and the xfade and zoompan filters. Used when present: libx265, h264_nvenc, hevc_nvenc. Output: MP4 in 16:9, 9:16 or 1:1 at 24, 25 or 30 fps.

Why it matters: without a Ready renderer you cannot build timelines into films, render or run Production QA.

*Next:* open **Settings** in the app.

### 88.2 Step by step

1. Download an FFmpeg build you trust and unzip it.

2. Open Settings → Renderer (FFmpeg).

3. Enter the path to ffmpeg.exe (or its folder) and press Save.

4. Check that it says Ready with the version and encoders.

### 88.3 Common errors and troubleshooting

'not found': the path is wrong or empty.

'Missing: libx264 encoder' or a filter: the build lacks it — use a full build.

ffprobe missing: put ffprobe.exe in the same folder.

*Next:* read [Render failure](05-trouble.md#lesson-t-render).

<a id="lesson-man-network"></a>

## 89. Topic 17 — Network and privacy

*About 3 minutes.* Module: **Settings**. Know which connections exist and what needs the internet.

### 89.1 What it is and why it matters

The service listens on 127.0.0.1 only. Settings → Network and privacy lists every connection: Ollama 127.0.0.1:11434, ComfyUI 127.0.0.1:8188 and local processes. No telemetry, accounts or update checks; fonts are bundled.

Only actions you start reach the internet: model download scripts, ollama pull, and Piper's Install, Repair, Update, Refresh catalogue and voice Install.

Why it matters: your scripts, documents, voices and films never leave the computer.

*Next:* open **Settings** in the app.

### 89.2 Step by step

1. Open Settings → Network and privacy.

2. Read the summary and every connection's address and purpose.

3. Confirm Telemetry: none and Updates: none.

### 89.3 Common errors and troubleshooting

A firewall prompt: Cinesaturn needs no inbound rule; it only listens on the local loopback address.

Other programs on the same PC can reach the loopback port (as with Ollama and ComfyUI).

<a id="lesson-man-backups"></a>

## 90. Topic 18 — Backups

*About 3 minutes.* Module: **Settings**. Create, verify and restore studio backups and know what they contain.

### 90.1 What it is and why it matters

A studio backup is a zip with a consistent database snapshot and every file under data (assets, audio, renders, designs, Piper, voice studio files and consent records, logs), with a SHA-256 manifest.

Not included: models, ComfyUI, Ollama, the voice runtime, FFmpeg, temp, runtime, and the config folder.

Why it matters: a verified backup on another disk is the only protection against a failed drive or a mistake.

**Backup and restore**

```mermaid
flowchart TD
    BN[Settings → Backups → Back up now] --> Z[Zip: database consistent copy<br/>+ media + voice data<br/>+ SHA-256 for every file]
    Z --> VF[Verify: re-check every hash]
    Z --> CP[Copy to another drive yourself]
    CP --> RS[cineforge-backend restore zip<br/>checks every hash]
    RS --> AP[--apply: restore<br/>replaced data kept as *_before_restore_*]
    UP[New version starts] --> MB[automatic verified backup<br/>before a database migration]
    MB --> MG{Migration ok?}
    MG -- no --> RB[automatic restore]
```

*Backups are verified zips; a restore keeps what it replaces. Database upgrades are always preceded by an automatic verified backup.*

*Next:* open **Settings** in the app.

### 90.2 Step by step

1. Open Settings → Backups.

2. Press Create backup (add a note).

3. Press Verify on the new backup.

4. Copy the zip to another disk.

5. To restore: close Cinesaturn and run cineforge-backend restore <zip>, then add --apply.

### 90.3 Common errors and troubleshooting

Not enough free disk space: free space or move the studio.

Verify fails: do not use that backup.

After restoring on a new PC: install the models and runtimes again (README component matrix).

*Next:* read [Backup and restore](04-system.md#lesson-sys-backup).

<a id="lesson-man-cleanup"></a>

## 91. Topic 19 — Storage clean-up

*About 3 minutes.* Module: **Settings**. Recover disk space safely.

### 91.1 What it is and why it matters

Clean-up lists only provably redundant files: superseded unapproved renders, ComfyUI output duplicates identical to stored assets, and leftover render work folders.

Chosen files are moved (not deleted) to data\recycle\<time> with a manifest; moving them back restores them. Projects, approved deliverables, models and backups are never touched.

Why it matters: renders and generated media grow quickly; clean-up frees space without risking approved work.

*Next:* open **Settings** in the app.

### 91.2 Step by step

1. Open Settings → Storage clean-up.

2. Press Scan storage.

3. Select the items to move.

4. Type MOVE in Confirmation.

5. Press Move.

6. Delete old recycle folders yourself once you are sure.

### 91.3 Common errors and troubleshooting

Nothing listed: there are no provably redundant files.

Need more space: copy old backups to an HDD or remove unused models and Piper voices.

<a id="lesson-man-routing"></a>

## 92. Topic 20 — Models and task routing

*About 3 minutes.* Module: **Settings**. See which model each task uses and what happens when it is unavailable.

### 92.1 What it is and why it matters

The model registry says what each model can do and where it runs; the task registry assigns a model to each task: qwen3-14b for writing, qwen2.5vl-7b for vision, Juggernaut XL for storyboard images (per-shot choice overrides), Wan 2.2 for video and lip sync, SAPI for speech with Piper as fallback, nomic-embed-text for embeddings.

Why it matters: when a feature fails, this table tells you which model and provider it needed.

*Next:* open **Settings** in the app.

### 92.2 Step by step

1. Open Settings → Models & task routing.

2. Read 'Used for' under each model.

3. Check Installed: hover No to see the ollama pull command.

4. Install missing models, then reopen Settings.

### 92.3 Common errors and troubleshooting

A task fails with 'No enabled provider': its provider is disabled.

Image generation refused: Standard Mode or ComfyUI offline (Topic 9, 11).

<a id="lesson-man-test-text"></a>

## 93. Topic 21 — Test text generation

*About 2 minutes.* Module: **Settings**. Confirm that the local text engine works.

### 93.1 What it is and why it matters

Run test sends your prompt through the diagnostic task: Ollama, qwen3-14b, at most 300 output tokens. It reports status, duration, tokens, tokens per second and model load time.

Why it matters: AI Director, screenplay, storyboard and checks all depend on this engine.

*Next:* open **Settings** in the app.

### 93.2 Step by step

1. Open Settings → Test text generation.

2. Keep the default prompt or type your own.

3. Press Run test.

4. Read the answer and the speed figures.

**You should see:** Status 'succeeded' with a sentence.

### 93.3 Common errors and troubleshooting

Connection refused: start Ollama.

Model not found: ollama pull qwen3:14b.

Very slow: the model runs on the CPU — check GPU memory (Topic 7).

A long model load the first time is normal.

<a id="lesson-man-components"></a>

## 94. Topic 22 — Downloading and installing optional components

*About 5 minutes.* Module: **Settings**. Know what to download for each feature and where to put it.

### 94.1 What it is and why it matters

The installer contains only the application. Text AI needs Ollama with qwen3:14b and qwen2.5vl:7b. Images need ComfyUI, IPAdapter Plus, one SDXL checkpoint, the IP-Adapter SDXL model and CLIP-ViT-H. Video needs the Wan 2.2 set. Voice cloning needs the Voice Studio runtime; Piper installs from Settings. Rendering needs FFmpeg.

The README component download matrix lists each component as mandatory or optional, its source, size and recommended storage.

Why it matters: installing only what you need saves tens of gigabytes; installing it in the right place keeps loading fast.

**Components and what they enable**

```mermaid
flowchart LR
    APP[Cinesaturn application] --> BASIC[Projects · briefs · timelines · backups]
    OL[Ollama + Qwen3 14B + Qwen2.5-VL] --> TXT[AI Director · screenplay · storyboard · checks]
    CU[ComfyUI + IPAdapter + SDXL + CLIP-ViT-H] --> IMG[Image Studio · posters]
    WAN[Wan 2.2 models] --> VID[Video Studio]
    VS[Voice Studio runtime] --> CLONE[Voice cloning]
    PI[Piper + voices] --> NAR[Offline narration]
    FF[FFmpeg] --> FILM[Editing · render · QA]
```

*The installer is only the application; each component adds features.*

*Next:* open **Settings** in the app.

### 94.2 Step by step

1. Open About → README → Component download matrix.

2. Decide which features you need (A to G).

3. Install Ollama and pull the models; install ComfyUI and its models on an SSD.

4. Use the Cinesaturn scripts where listed (download-model.ps1, download-video-models.ps1, install-voice-runtime.ps1); they check SHA-256.

5. Validate each component in Settings: Test text generation, Image models → Validate, Piper → Validate, Renderer Ready.

### 94.3 Common errors and troubleshooting

A model file is ignored: it is in a folder ComfyUI does not read, or still a .partial download.

A licence forbids commercial use: choose another model or voice for professional work.

*Next:* read [Topic 11 — Image engine and ComfyUI](07-manual.md#lesson-man-comfyui); read [Topic 13 — Piper installation](07-manual.md#lesson-man-piper); read [Topic 16 — FFmpeg renderer](07-manual.md#lesson-man-ffmpeg).

<a id="lesson-man-storage-setup"></a>

## 95. Topic 23 — Accepting, skipping or customising storage recommendations

*About 5 minutes.* Module: **Settings**. Choose where a new installation keeps its work, and move the studio safely later.

### 95.1 What it is and why it matters

A new installation sees 'Where should Cinesaturn keep your work?' on the Dashboard. Existing installations are detected (projects, a chosen location, portable mode or CINEFORGE_HOME) and are never asked; their paths are kept.

Choices: Accept recommended, Custom folder, Keep current locations, Skip for now. Recording a choice never moves a file. A move shows a migration plan: source, destination, files, size, free space, an estimate, backup advice, SHA-256 validation and rollback.

Why it matters: a studio on the system drive can fill it; moving it is safe only with a verified copy and a way back.

**Storage recommendations**

```mermaid
flowchart TD
    S[Start] --> E{Existing installation?}
    E -- yes --> K[Keep paths · no prompt<br/>review later in Settings]
    E -- no --> P[Dashboard card: recommendation]
    P --> C{Choice}
    C -- Keep / Skip --> R[Choice recorded · nothing moves]
    C -- Accept / Custom --> PL[Migration plan + checks]
    PL -- checks pass --> REC[Choice recorded · nothing moves yet]
    REC --> MV[relocate with Cinesaturn closed<br/>copy + SHA-256 verify]
    MV --> NEW[New folder in use · old kept]
    NEW -. rollback-location .-> OLD[Previous folder in use]
```

*Existing installations are kept; a move is a separate, verified step with a rollback.*

*Next:* open **Settings** in the app.

### 95.2 Step by step

1. Open the Dashboard card (new installations) or Settings → Storage recommendations.

2. Read the recommended folder and the reason.

3. Choose Keep or Skip to leave everything as it is — or Accept / Check custom location.

4. Read the migration plan; all checks must pass; press Record this choice.

5. Create a backup, close Cinesaturn, run the relocate command shown, start Cinesaturn again.

6. To go back: close Cinesaturn and run cineforge-backend rollback-location.

### 95.3 Common errors and troubleshooting

'not empty' check failed: choose a new or empty folder.

'drive is not available': connect the drive or choose another.

Not enough space: the plan shows what is needed.

The old folder is never deleted: remove it yourself after checking your projects.

*Next:* read [Topic 10 — Storage locations](07-manual.md#lesson-man-storage).
