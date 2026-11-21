# CineForge continuation audit — 2026-11-21 (before Phase 3)

Read-only audit performed before any change in this session.

| Area | Finding |
|---|---|
| Git | branch `master`, clean working tree, HEAD `c1089f6` (Phase 2B). No staged or uncommitted work. |
| Schema | Alembic `0008_timelines_renders`; 16 tables. Pre-migration backups exist for every migration incl. 0008. |
| Projects | 4 (ids 1–4); project 4 "Live check – AI Director" is the live test project. |
| Assets | images: 66 approved, 10 rejected, 1 candidate (S06-06 v4 — human decision H-2). No audio assets. |
| Timelines | project 4: v1 (blocked by short-last-shot fade, kept as history), v2 valid draft (66 clips, 271.75 s). |
| Renders | 3 jobs: scene-1 preview OK, film preview OK, 1 failed (concat/xfade timebase — fixed in 974ae1e). |
| Screenplay | project 4 screenplay v2 approved: 10 scenes, 25 spoken lines (16 NARRATOR, 9 Lighthouse Keeper), 251 words. |
| Workflows | ai_filmmaking, industrial_safety_lfi, product_explainer (JSON definitions). `audio_production` and `video_generation` stages have no exit conditions/engines. |
| AI registry | providers ollama, lmstudio, llamacpp, comfyui. `Capability.SPEECH_SYNTHESIS` exists but no provider implements it. |
| FFmpeg | Windows: FFmpeg 8.1 essentials (gyan.dev, C:\ffmpeg) — libx264/libx265/NVENC/aac. Dev VM: FFmpeg 4.4. |
| ComfyUI / Ollama | Both reachable during Phases 1–2 live checks; GPU coordinator state persisted with measured release. |
| Storage | backend/data 108 MB on G:, G: 2.5 TB free. Sidebar "Studio storage" card is a placeholder (backlog B-14). |
| Tests | 140 backend tests passing at HEAD; frontend tsc clean, eslint 0 errors. |
| Documents | PROJECT_COMPLETION_MASTER.md matches the code; backlog items B-02, B-07..B-16 open; human gates H-1..H-4 open. |

## Local TTS assessment (RTX 3060 12 GB, corporate Windows target)
| Option | Fit | Decision |
|---|---|---|
| Windows SAPI (System.Speech) | Built into Windows, no install, no admin, CPU, works offline on corporate laptops. Robotic quality. | **Implemented first** — the always-available baseline. |
| Piper (rhasspy, MIT, ONNX) | CPU real-time, ~60 MB per voice, natural quality, portable exe, no admin. | **Implemented** as a provider; needs user/IT to place piper.exe + voices (not downloaded silently). |
| Kokoro-82M (Apache-2.0) | Better quality, ~330 MB, CPU or GPU. | Backlog: add via the same interface; GPU use must go through the coordinator. |
| XTTS-v2 / F5-TTS | Voice cloning, 2–4 GB VRAM; XTTS licence is non-commercial. | Not adopted (licence + consent issues with cloning). |
CPU providers never take the GPU, so they cannot conflict with Ollama/ComfyUI.
