# Phase 11 — Animated video (owner-approved 2026-11-28)

Goal: real motion in CineForge films (moving water, walking characters, lip-synced dialogue) from local models,
behind the existing optional **Video Generation** stage. Still-image films stay the fallback (Standard Mode, or
any shot without an approved clip).

## 11.1 Feasibility test (in progress; models downloaded 2026-11-28, 7 files, Apache-2.0)
| Item | Choice | Licence | Notes |
|---|---|---|---|
| Movement (image-to-video) | Wan2.2 TI2V-5B (`wan2.2_ti2v_5B_fp16`, ~10 GB) | Apache-2.0 | ComfyUI native; documented to fit 8 GB VRAM with offloading; 720p/24 fps native |
| Lip sync (speech-to-video) | Wan2.2 S2V-14B fp8 (`wan2.2_s2v_14B_fp8_scaled`, ~16 GB) | Apache-2.0 | ComfyUI native; 14B on 12 GB relies on offloading to the 64 GB system RAM — the main thing to measure |
| Speed-up for lip sync | lightx2v 4-step LoRA (Comfy-Org repackaged) | Apache-2.0 (lightx2v) | 4 sampling steps instead of ~20 |
| Shared | UMT5-XXL fp8 text encoder, Wan 2.1/2.2 VAEs, wav2vec2-large English audio encoder | Apache-2.0 (Wan; Facebook wav2vec2-large English models) | |

Files come from the Comfy-Org repackaged repositories on Hugging Face, into `ai-engine\models` on G: (audio encoder
into `ai-engine\ComfyUI\models\audio_encoders`). No ComfyUI, CUDA or PyTorch setting is changed.

Steps (operator, Windows):
1. `.\scripts\windows\download-video-models.ps1` (about 35 GB, resumable), then restart ComfyUI.
2. `.\scripts\windows\run-video-feasibility.ps1 -Check` (verifies nodes and files, queues nothing).
3. `.\scripts\windows\run-video-feasibility.ps1` — a ~3 s movement clip from the lighthouse film's storm shot and a
   ~5 s lip-sync clip of the keeper saying "Every night, love. Every night." (inputs copied from project #9 into
   ComfyUI's input folder). Report in `backend\data\test_output\video_feasibility\`, clips in
   `ai-engine\ComfyUI\output\cineforge_feasibility\`.

Decision 11.2 (owner): go / no-go after watching both clips, with the measured minutes and GPU memory.

## 11.3–11.7 (after a "go")
Video engine connection (storyboard frame as first frame, AI-written motion description, clip assets and a Video
Studio screen) · lip sync for dialogue shots · per-clip approval and timeline use with still fallback · GPU
coordinator (video runs alone), Standard Mode, cancellation · acceptance of one animated film in the installed app.
