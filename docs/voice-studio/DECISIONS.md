# Voice Studio — decisions

| # | Date | Decision | Why |
|---|---|---|---|
| D-1 | 2026-12-09 | Voice Studio is a shared service (`app/voice/`), not a workflow | every workflow, Audio Studio and Editing Studio need the same voices |
| D-2 | 2026-12-09 | New tables are prefixed `voice_studio_` | `voice_profiles` already exists (Audio Studio speaker voices, migration 0012); additive migration, no renames |
| D-3 | 2026-12-09 | Each engine runs in its own conda environment under the voice runtime folder, as a separate worker process (127.0.0.1, token) | Maya pins transformers 5.6.2, Qwen3-TTS pins 4.57.3; neither may touch `cineforge` / `cineforge-ai`; the backend stays free of torch |
| D-4 | 2026-12-09 | Python 3.12 from conda-forge, torch 2.8.0+cu128 (Maya's measured pin) | driver 610.88 supports CUDA 12.8; system Python 3.14 is never used |
| D-5 | 2026-12-09 | Every cache (conda pkgs, pip, Hugging Face, torch, Triton, TEMP) under the voice runtime folder | the system drive has 28 GB free |
| D-6 | 2026-12-09 | Model revisions pinned at first install; every LFS file verified against Hugging Face's published SHA-256; manifest kept | reproducibility and integrity; Hugging Face is not reachable from the dev VM, so pinning happens on the workstation |
| D-7 | 2026-12-09 | GPU coordinator gets a third owner, `voice`; releasing voice = stopping the worker process, then measuring free VRAM | a stopped process provably holds no memory (same rule as an exited ComfyUI); no second scheduler |
| D-8 | 2026-12-09 | "Cloning" = reference conditioning; no fine-tuning; UI never says "training" the model | both candidate engines are zero-shot; claiming training would be false |
| D-9 | 2026-12-09 | Benchmark references come from Maya 2 Native's built-in synthetic voices (Apache-2.0) | no authorised human recordings exist yet; synthetic voices carry no consent issue; the bias for Maya is recorded |
| D-10 | 2026-12-09 | Indic Parler-TTS not installed | gated on Hugging Face (needs the owner to accept terms with an account) and has no reference cloning, so it cannot speak in a profile's voice; can be added later as a descriptive engine |
| D-11 | 2026-12-09 | Intelligibility scored with Whisper large-v3 (faster-whisper, CPU int8); identity with SpeechBrain ECAPA | local, MIT / Apache-2.0, cover EN/HI/GU; numbers rank engines, human listening decides |
| D-12 | 2026-12-09 | Voice data folder is configurable and defaults to `<data dir>\voice_studio`; it is included in studio backups even on another drive | storage must not be forced onto C:; recordings must survive backup/restore |
