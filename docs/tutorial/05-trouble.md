# Troubleshooting

<!-- Generated from frontend/src/tutorial/content.json by scripts/release/export_tutorial_docs.py. Do not edit by hand. -->

What to do when something is offline, refused or fails.

[← Tutorial contents](README.md)

<a id="lesson-t-comfyui"></a>

## 46. ComfyUI offline or failed

*About 2 minutes.* Module: **Image Studio**. Image Studio says ComfyUI is Offline or Failed.

### 46.1 What to do

Wait while it says Starting (up to the start-up time-out, 240 s by default). If Failed, read the reason and the log lines shown, fix the cause (wrong folder or Python, port in use) in Settings → Image engine and click Try again. A ComfyUI started outside Cinesaturn must be running and reachable at 127.0.0.1:8188.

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

<a id="lesson-t-model-missing"></a>

## 47. Image model unavailable or not discovered

*About 2 minutes.* Module: **Settings**. A model is missing from the selector or is not Ready.

### 47.1 What to do

Check the file is a .safetensors SDXL checkpoint in a checkpoints folder ComfyUI reads (not a .partial download), then Settings → Image models → Refresh models. Read the status line: Unsupported architecture and Incompatible configuration cannot be fixed by settings; Missing dependencies names the missing IPAdapter, CLIP vision or VAE file; File not found means the file moved (images made with it keep their record).

*Next:* open **Settings** in the app.

<a id="lesson-t-validation"></a>

## 48. Model validation failed

*About 2 minutes.* Module: **Settings**. Validate ended with Failed to load.

### 48.1 What to do

Open Details → Validation for the error. Checksum mismatch: the file is not the published one (download it again from its official source). Out of memory: close other GPU programs, then Validate again. A corrupted test image means the model is not usable with Cinesaturn's settings.

<a id="lesson-t-vram"></a>

## 49. Not enough GPU memory

*About 2 minutes.* Module: **Settings**. A job says there is not enough VRAM, or the GPU needs recovery.

### 49.1 What to do

Close other programs using the GPU (games, browsers with hardware video), use Settings → GPU → Free GPU memory, and Recover GPU if it says recovery required. SDXL image generation peaks at about 11.5 GB of the 12 GB card.

**Peak GPU memory while generating** (MiB (whole card, including about 1.5 GB used by Windows))

| | Juggernaut XL | RealVisXL V5.0 |
|---|---|---|
| A portrait | 11,514 | 11,282 |
| B full body | 11,589 | 11,405 |
| C control room | 11,609 | 11,156 |
| D walkway | 11,449 | 11,475 |
| E prop | 10,766 | 11,181 |
| F char+loc+prop | 11,537 | 11,596 |
| G sunrise | 11,636 | 11,307 |
| H close-up | 11,453 | 11,466 |
| I char+loc | 11,429 | 11,462 |

*Conditions:* Same runs as the time chart; nvidia-smi sampled every 0.5 s; the card has 12,288 MiB.  
*Measured data:* `backend/data/test_output/imagecal/compare_20261211_143202 (11 Dec 2026)`

*Next:* open **Settings** in the app.

<a id="lesson-t-image-quality"></a>

## 50. Image quality problems

*About 2 minutes.* Module: **Image Studio**. Distorted, noisy or low-quality images.

### 50.1 What to do

Regenerate with the matching reason (Corrupted, Distorted face/hands, Framing, Lighting); try the other model or the High Quality profile for close-ups. A noise image is blocked by the technical check. The cause of the earlier noise images (stacked references in ComfyUI's cache) is fixed:

**ComfyUI memory shot after shot: before and after the cache-isolation fix** (MiB held by ComfyUI (torch) after each image)

| | Without the fix | With the fix |
|---|---|---|
| #1 | 2,464 | 2,464 |
| #2 | 4,064 | 2,464 |
| #3 | 4,864 | 1,632 |
| #4 | 6,496 | 2,464 |
| #5 | 8,128 | 2,464 |
| #6 | 8,128 | 2,464 |
| #7 | 8,928 | 2,464 |
| #8 | 9,728 | 1,632 |
| #9 | 9,728 | 1,632 |
| #10 | 11,360 | 2,464 |
| #11 | 12,160 | 1,632 |
| #12 | 12,160 | 1,632 |

*Conditions:* The studio's own Sunrise requests replayed on a freshly freed ComfyUI, same seeds and references. Without the fix the run was stopped after 12 images; images were distorted from the 5th on.  
*Measured data:* `backend/data/test_output/imagecal/replay_20261211_101814 (without fix), replay_20261211_103248 (with fix)`

*Next:* open **Image Studio** in the app.

<a id="lesson-t-reference"></a>

## 51. Reference mismatch

*About 2 minutes.* Module: **Image Studio**. A character, location or prop does not look like its reference.

### 51.1 What to do

Check the identity's reference image in Storyboards (it must be locked and the right one). Regenerate with "Doesn't match a reference" and choose that identity: its weight rises by 0.1 up to 0.9. Profile and three-quarter views weaken a face reference; prefer frontal framing for key shots.

*Next:* open **Storyboards** in the app.

<a id="lesson-t-video"></a>

## 52. Video generation failed

*About 2 minutes.* Module: **Video Studio**. A clip failed or is unavailable.

### 52.1 What to do

"Animated video is not available" names what is missing (GPU mode, ComfyUI, Wan 2.2 models). Lip sync needs an approved speech take. Clips take minutes; other GPU work waits. A clip rejected by the automatic check can still be watched and approved.

*Next:* open **Video Studio** in the app.

<a id="lesson-t-voice"></a>

## 53. Voice runtime failure

*About 2 minutes.* Module: **Voice Studio**. Voice Studio cannot generate.

### 53.1 What to do

Model & Runtime shows whether the runtime folder is set and the engine installed. Generation also needs active consent for the action and language, and the GPU (another engine is released automatically).

*Next:* open **Voice Studio** in the app.

<a id="lesson-t-render"></a>

## 54. Render failure

*About 2 minutes.* Module: **Editing Studio**. The preview or final render failed.

### 54.1 What to do

Editing Studio shows the reason. FFmpeg must say Ready in Settings → Renderer. "Changed or missing file" means an approved file was altered or moved: restore it or regenerate and approve again. Use Retry after fixing.

*Next:* open **Editing Studio** in the app.

<a id="lesson-t-storage"></a>

## 55. Storage and backup issues

*About 2 minutes.* Module: **Settings**. Low disk space, storage errors, or a backup that does not verify.

### 55.1 What to do

Free space with Storage clean-up or move the storage root with the relocate command (verified copy). A backup that fails Verify must not be used; make a new one. Restore always keeps the replaced data.

*Next:* open **Settings** in the app.

<a id="lesson-t-piper"></a>

## 56. Piper offline or a voice not selectable

*About 2 minutes.* Module: **Settings**. What to do when Piper does not install, a voice is not Ready or speech fails.

### 56.1 Runtime

"Not installed": Install Piper (needs internet once). "Damaged": Repair (re-verifies and reinstalls). A message about a Visual C++ runtime library: install Microsoft's "Visual C++ Redistributable 2015-2022 (x64)", then Repair. Download refused because of a checksum: the file was not the published one — try again later.

*Next:* open **Settings** in the app.

### 56.2 Voices

"Not validated": install the runtime first, then Validate. "Validation failed" or "Files missing": Remove and Install the voice again. A voice speaks only its own language: write the text in that language.

Not enough space: free space on the data drive or move the storage root (Settings → Storage locations).

<a id="lesson-t-theme"></a>

## 57. Theme looks wrong or text is hard to read

*About 2 minutes.* Get back to a readable theme.

### 57.1 Undo a theme

Open the palette and use Restore previous or Restore default. A preview is never saved: Cancel preview, or close the Theme Studio, returns to the active theme.

*Next:* open **Theme Studio** in the app.

### 57.2 Custom themes

Open Customise: the accessibility list names every failing colour pair with a suggestion. Built-in themes all pass WCAG 2.2 AA for the checked pairs.
