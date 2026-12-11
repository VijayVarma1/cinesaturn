# CineForge AI Studio — User guide

CineForge takes a film from idea to finished video on your own computer. The AI drafts; **you approve** every step.

> New to CineForge? Click **Tutorial** at the top right of any screen for the interactive guide, or read
> [../user-guide/README.md](../user-guide/README.md).

## 1. First start
1. Start **CineForge AI Studio**. A small window appears while the local studio service starts (a few seconds;
   longer after an update).
2. Open **Settings** (bottom of the left sidebar) and check:
   - **Operating mode:** *GPU Production Mode* (NVIDIA GPU) or *Standard Mode*. The list shows which features are
     available and what each needs.
   - **Renderer (FFmpeg):** must say *Ready*. If not, paste the path of your approved `ffmpeg.exe` and click *Save*.
   - **Storage locations:** where your projects are kept. If media is on a nearly full system drive, move it (see the
     installation guide).

## 2. Create a project
*My Projects → New Project*: choose a **workflow** (AI Filmmaking, Corporate Films, Product Explainer, Marketing &
Promotional, Education & Training, Documentaries, Creative Storytelling, Industrial Safety LFI), a title and a
description. The project opens on its **pipeline**: the list of stages, each with its conditions and an *Approval*
badge where your sign-off is required.

## 3. Work through the stages

| Stage | Where | What you do |
|---|---|---|
| Creative brief | Project → *Creative brief* tab | Fill in goals, audience, tone, length, format (16:9, 9:16, 1:1). Attach source documents in *Documents*. Submit, then approve. |
| Story development / key messaging / learning design | *AI Director* | Generate concept options, pick one, review the production plan, approve. |
| Screenplay | *Screenplay Studio* | Generate scenes, revise with notes, approve the version you want. |
| Characters & locations | *Storyboards* | Review each visual identity, optionally give it a reference image, lock it. |
| Storyboard | *Storyboards* | Generate shots (camera, lens, movement, duration), edit, approve. |
| Image generation | *Image Studio* | Generate frames (GPU mode). Each shot has its own image model (Juggernaut XL by default, RealVisXL V5.0, or any validated model you add) and quality profile (Standard, GPU Production, High Quality); compare versions, also across models, and approve one per shot. *Regenerate* can switch to another model. Each image shows its state (technical check → reference check → your review). An image that fails the technical check cannot be approved: use *Regenerate* and say what is wrong — only the related settings change and the old version stays in history. *Check consistency* compares frames with references; it is advice, but a failed or unfinished check must be acknowledged before approving. Text cards are drawn automatically. |
| Video generation | *Video Studio* | Optional (GPU mode with the Wan2.2 video models in ComfyUI). Animate approved frames with an editable motion description, or make a lip-sync clip from an approved narration take; approve one clip per shot. Shots without an approved clip stay still frames with camera motion; untick *Animated clip* in the Editing Studio to keep the still. |
| Voices (any time) | *Voice Studio* | Optional. Create a profile for an authorised speaker, record their consent, add recordings (Quick Voice Clone or Guided Voice Trainer), prepare a reference, then generate speech or pick the studio voice for a speaker in Audio Studio. See `docs/voice-studio/USER_GUIDE.md`. |
| Audio production | *Audio Studio* | Generate narration takes and approve one per line; import music and sound with their licence; mix. |
| Editing | *Editing Studio* | Generate the timeline from approved assets, adjust it, preview scenes or the whole film. |
| Quality review | *Editing Studio → Final render* | Render (H.264/H.265, subtitles, intro/outro cards). Read the QA report, watch the film, approve or reject. |
| Final export | *Production* | Export the project; make a studio backup. |

Nothing moves forward until you approve it. If you reopen an approved stage, later stages that had started are marked
*needs revision*.

### Industrial Safety LFI
LFI projects start with *report ingestion*, *incident extraction*, *discrepancy review* and *evidence verification*
in the **LFI workspace**, and end with a **factual review** before quality review. Every finding is tied to its
evidence in the source report. Use synthetic material for training and testing.

## 4. Assets, production and housekeeping
- **Asset Library:** every image and audio take, with status and provenance.
- **Production:** overview of all projects, history, export.
- **Settings → Backups:** *Back up now* and *Verify*. Keep copies of backups on another drive.
- **Settings → Storage clean-up:** finds superseded renders and duplicate files and moves the ones you select to a
  recycle folder. Nothing is deleted.
- **Settings → Diagnostics:** engines, GPU, disk, recent failures.

## 5. Good practice
- Keep the data folder on a drive with plenty of space.
- Close CineForge before moving data or restoring a backup.
- Do not edit files inside the data folder by hand. CineForge checks every file's fingerprint and will refuse
  changed files.

### Adding an image model

Copy a compatible SDXL checkpoint (`.safetensors`) into ComfyUI's `models/checkpoints` folder (or a checkpoints folder
listed in ComfyUI's `extra_model_paths.yaml`), then open *Settings → Image engine → Image models* and press *Refresh
models*. CineForge reads the file's header, checks its architecture and dependencies, and shows it as *Available*.
Press *Validate*: a real test image (plain and with a reference) is generated on the GPU; only then is the model
*Ready* and selectable in Image Studio. Models that CineForge has no calibrated settings for use generic SDXL settings,
shown as "not calibrated". CineForge never downloads or deletes model files itself.

