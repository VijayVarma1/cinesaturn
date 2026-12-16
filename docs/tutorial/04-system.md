# Settings & system

<!-- Generated from frontend/src/tutorial/content.json by scripts/release/export_tutorial_docs.py. Do not edit by hand. -->

Image models, engines, storage, GPU, backups — and what to leave alone.

[← Tutorial contents](README.md)

<a id="lesson-sys-models"></a>

## 37. Image models: discovery, validation and the default

*About 4 minutes.* Module: **Settings**. Settings → Image engine → Image models lists every model Cinesaturn found and lets you validate it and choose the default.

### 37.1 What you see

Each model shows its display name, family, version, size, file name, status and a one-line reason. Details: location, SHA-256 (and whether it matches a published checksum), licence, source, settings and whether they are calibrated, recommended resolution, reference support, GPU memory, dependencies and the last validation.

*Next:* open **Settings** in the app.

### 37.2 Statuses

Ready (selectable), Available – not validated yet, Validating, Missing dependencies, Unsupported architecture, Incompatible configuration, Failed to load, Temporarily unavailable, File not found.

Only SDXL checkpoints are supported: SD 1.x, SD3, FLUX and incomplete files are listed but never selectable.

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

### 37.3 Add a model (discovery, not download)

Copy a compatible SDXL .safetensors file into ComfyUI's models/checkpoints folder (or a checkpoints folder in extra_model_paths.yaml), press "Refresh models", then "Validate": a real test image (plain and with a reference) runs on the GPU. Cinesaturn never downloads or deletes model files.

A model the catalogue does not know uses generic SDXL settings, shown as "not calibrated for this model".

### 37.4 Default model

"Set as default" (Ready models only) decides the model for shots without their own choice. It never changes existing images or shots with a saved model. Juggernaut XL is the shipped default.

<a id="lesson-sys-comfyui"></a>

## 38. Image engine (ComfyUI) status and lifecycle

*About 2 minutes.* Module: **Settings**. How Cinesaturn starts, reuses and stops ComfyUI, and what you may change.

### 38.1 Status and controls

Settings → Image engine (ComfyUI) shows Starting / Online / Offline / Failed, the folder, its Python, the address and the start-up time-out; "Start ComfyUI automatically when Cinesaturn starts"; "Stop ComfyUI (started by Cinesaturn)".

*Next:* open **Settings** in the app.

### 38.2 Who owns the process

A ComfyUI that already answers is reused and left running when Cinesaturn closes. One that Cinesaturn started is stopped when Cinesaturn closes. Leave the folder and Python unchanged unless ComfyUI moved.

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

<a id="lesson-sys-ollama"></a>

## 39. Ollama and the AI providers

*About 2 minutes.* Module: **Settings**. Text, vision and embedding models run in Ollama; Settings shows their state.

### 39.1 Providers and routing

Settings → Providers lists Ollama, ComfyUI, Windows speech, Piper, Voice Studio and the disabled LM Studio / llama.cpp with Online/Offline. Models & task routing shows which model does which task (qwen3-14b for writing, qwen2.5vl-7b for vision, juggernaut-xl for storyboard frames by default). "Test text generation" checks Ollama.

*Next:* open **Settings** in the app.

### 39.2 Leave unchanged

Routing comes from ai_providers.json in the settings folder. Ordinary users should not edit it; remote providers are refused unless explicitly allowed.

<a id="lesson-sys-voice"></a>

## 40. Voice runtime

*About 2 minutes.* Module: **Voice Studio**. Voice Studio's engine runs as a separate worker; its settings are in Voice Studio, not in Settings.

### 40.1 Model & Runtime tab

Voice Studio → Model & Runtime shows the engines (Maya 2 Native; Qwen3-TTS evaluated, English experimental and manual only), their status, the measured language table, the runtime folder and the voice data folder.

Generation needs the optional voice runtime and an NVIDIA GPU; profiles and consent work without it.

*Next:* open **Voice Studio** in the app.

<a id="lesson-sys-storage"></a>

## 41. Storage locations and clean-up

*About 2 minutes.* Module: **Settings**. Where everything is kept and how to free space safely.

### 41.1 Storage locations

Shows the projects and media, database, backups and settings folders, their free space and a warning if media is on the system drive. All your data lives under one storage root.

*Next:* open **Settings** in the app.

### 41.2 Clean-up

Storage clean-up finds superseded renders and duplicates and moves what you select to a recycle folder; nothing is deleted. Never edit or move files in the data folder by hand.

<a id="lesson-sys-gpu"></a>

## 42. GPU and runtime health

*About 2 minutes.* Module: **Settings**. One engine owns the GPU at a time; Settings shows who, and how to recover.

### 42.1 GPU panel

Settings → GPU shows memory use, loaded models, "Free GPU memory" and "Recover GPU" when the coordinator reports that recovery is required. Diagnostics lists engines, GPU, disk and recent failures.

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

### 42.2 What a handover looks like

Measured on the studio's RTX 3060:

**GPU handover between engines** (MiB in use on the card (nvidia-smi))

| | Card memory in use |
|---|---|
| Image owner | 1,571 |
| After RealVisXL image | 8,993 |
| Ollama owner | 1,601 |
| Ollama model loaded | 8,894 |
| Voice owner | 1,601 |
| Image owner again | 1,601 |
| After Juggernaut image | 8,980 |
| Released | 1,556 |

*Conditions:* Studio GPU coordinator: image (RealVisXL) → Ollama → voice-engine owner → image (Juggernaut XL) → released. Handover times: to Ollama 2.2 s, to voice 2.8 s, back to image 0.2 s. The Maya worker itself was not started.  
*Measured data:* `backend/data/test_output/imagecal/handover_20261211_145858 (11 Dec 2026)`

### 42.3 Operating mode

GPU Production Mode (NVIDIA GPU with at least 8000 MiB) allows image and video generation; Standard Mode refuses them with a reason. Leave the mode on automatic unless told otherwise.

<a id="lesson-sys-backup"></a>

## 43. Backup and restore

*About 2 minutes.* Module: **Settings**. Protect the whole studio and restore it if needed.

### 43.1 Back up and verify

Settings → Backups → "Back up now" writes a zip of the database, media and voice data with a SHA-256 for every file; "Verify" re-checks it. Copy backups to another drive.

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

### 43.2 Restore

Close Cinesaturn and run cineforge-backend.exe restore <zip> to check a backup; add --apply to restore it. What is replaced is kept beside it. Database upgrades are protected by an automatic verified backup.

<a id="lesson-sys-about"></a>

## 44. Application information and what to leave alone

*About 2 minutes.* Module: **Settings**. Version, privacy and the settings ordinary users should not change.

### 44.1 Version and privacy

This tutorial documents Cinesaturn 1.0.0 (the version is shown in Settings and at the top of the tutorial). Network and privacy lists every connection: all to this computer (127.0.0.1); no telemetry, no cloud.

*Next:* open **Settings** in the app.

### 44.2 Usually leave unchanged

ai_providers.json and image_models.json, the ComfyUI folder and Python, the operating mode, the storage root (move it only with the relocate command), and the voice runtime folder. Change them only when an engine moved or support asked you to.

<a id="lesson-sys-piper"></a>

## 45. Piper text-to-speech: install, voices, licences

*About 6 minutes.* Module: **Settings**. Install Piper and voices from Settings, understand what Piper is and is not, and check licences.

### 45.1 What Piper is

Piper is optional, offline text-to-speech with pre-trained voices, running on the CPU (onnxruntime). It complements Maya 2 Native (consent-based voice cloning, GPU) and Windows SAPI (built into Windows). It is not voice cloning.

**Which speech engine?**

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

*Piper and Windows SAPI are conventional text-to-speech with ready-made voices. Only Maya 2 Native, in a consent-gated Voice Studio profile, speaks in a particular person's voice.*

*Next:* open **Settings** in the app.

### 45.2 Install the runtime

Settings → Piper text-to-speech → Install Piper. Cinesaturn downloads the official Python 3.12.10 embeddable package (python.org) and piper-tts 1.9.0 with its packages (PyPI), checks every SHA-256 and installs them in the data folder (data\piper) — no administrator rights. Validate, Repair, Update and Uninstall runtime are on the same card; uninstalling keeps the voices.

The engine (piper-tts) is GPL-3.0-or-later and is downloaded by you, not bundled.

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

### 45.3 Voices

Refresh catalogue downloads the official voice list once (cached for offline use). Search, filter by language and quality, and Install only the voices you want. Cinesaturn checks size and MD5, records SHA-256, reads the voice's config and synthesises a test phrase; only then is the voice Ready. Test, Validate and Remove are on each voice.

Languages, regions, quality and speaker counts come from the catalogue and the voice's own configuration.

### 45.4 Licences

Each voice has its own dataset licence, read from its MODEL_CARD: commercial use, attribution, share-alike, redistribution and the licence URL are shown, with "Not verified" when Cinesaturn does not recognise the terms. Some voices are non-commercial (for example CC BY-NC-SA or research-only datasets). Cinesaturn does not give legal advice: read the licence before publishing.

### 45.5 Speed and resources

Measured on this studio PC: see the chart. Piper uses the CPU and some RAM while it speaks and releases them when it finishes; it never occupies the GPU, so image, video and Maya work are not affected.

**Piper: processing time per second of speech** (seconds of processing per second of speech (real-time factor; lower is faster))

| | real-time factor (median of 3) |
|---|---|
| English GB · alba (medium) | 0.02 |
| Hindi · pratham (medium) | 0.023 |
| English US · ryan (medium) | 0.022 |

*Conditions:* Intel Core i9-12900K, 64 GB RAM, Windows 11, CPU only (onnxruntime CPUExecutionProvider), piper-tts 1.9.0; one paragraph per voice (English about 12 s of speech, Hindi about 6.7 s), 3 runs each, model load excluded (0.34-0.56 s per process). Peak RAM of the Piper process 223-252 MB.  
*Measured data:* `backend/data/test_output/backend/data/test_output/piper_live/piper_live_report.json (11 Dec 2026)`

### 45.6 Offline

After the runtime and a voice are installed, generating speech needs no internet. Only Install, Repair, Update and Refresh catalogue download, and only when you press them.

**Piper: download and disk size** (MB)

| | MB |
|---|---|
| runtime download | 72.4 |
| English GB · alba (medium) | 60.3 |
| Hindi · pratham (medium) | 60.6 |
| English US · ryan (medium) | 60.3 |
| runtime installed | 164 |

*Conditions:* Sizes of the pinned runtime downloads and of each installed voice (model + config + model card).  
*Measured data:* `backend/data/test_output/backend/data/test_output/piper_live/piper_live_report.json (11 Dec 2026)`
