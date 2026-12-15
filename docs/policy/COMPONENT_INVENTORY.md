# Component inventory: licences, cost and network use

Every component Cinesaturn needs, can use, or ships. Versions are the ones recorded for the 1.0.0 reference build
(`docs/credits/credits.json`, `docs/release/THIRD_PARTY_NOTICES.md`). Licence statements are technical information,
not legal advice; model and voice licences must be read on their model cards before commercial use.

**Classes:** **A** mandatory and free · **B** optional and free · **C** optional third-party service needing payment
or an account · **D** restricted model, voice or asset (use limits) · **E** unverified — not represented as approved.

Columns: *Pay* = payment required · *Acct* = account or API key required · *Net* = internet needed (DL = only to
download once) · *Local* = runs on this computer · *Ships* = bundled in the Cinesaturn installer.

## Application and bundled software

| Component | Version | Purpose | Source | Code licence | Pay | Acct | Net | Local | Ships | Size / hardware | Class |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Cinesaturn application | 1.0.0 | the studio | this repository | Apache-2.0 | no | no | no | yes | — | ≈80 MB | A |
| Tauri shell + WebView2 | Tauri 2.12.7; WebView2 part of Windows 11 | desktop window | tauri.app; Microsoft | Apache-2.0 OR MIT; Microsoft licence | no | no | no | yes | yes (WebView2: Windows) | — | A |
| Python runtime + backend libraries (FastAPI, SQLAlchemy, Alembic, Pydantic, Pillow, ReportLab, pypdf, python-docx, uharfbuzz, resvg-py …) | see notices | local service | PyPI | permissive (MIT/BSD/Apache/HPND/PSF) | no | no | no | yes | yes (frozen) | — | A |
| PyInstaller bootloader | 6.22.3 | packaging | PyPI | GPL-2.0+ **with bootloader exception** | no | no | no | yes | yes | — | A |
| React, Vite, TypeScript, Lucide, marked, DOMPurify, Mermaid | see notices | interface | npm | MIT / Apache-2.0 / ISC / MPL-2.0 OR Apache-2.0 | no | no | no | yes | yes | — | A |
| SQLite | with Python | database | sqlite.org | public domain | no | no | no | yes | yes | — | A |
| Fonts (Noto, Poppins, Bebas Neue, Anton, DM Sans, Space Grotesk) | see credits | interface and posters | Google Fonts / Fontsource | OFL-1.1 | no | no | no | yes | yes | 7.2 MB | A |

## Runtimes installed by the user

| Component | Tested version | Purpose | Source | Licence | Pay | Acct | Net | Local | Ships | Size / hardware | Alternatives | Class |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| FFmpeg + ffprobe | user's build (needs libx264, xfade, zoompan) | editing, rendering, QA | ffmpeg.org builds | LGPL-2.1+/GPL-2.0+ (x264 builds are GPL) | no | no | DL | yes | **no** | varies | any compliant build | **A** (required for editing and rendering) |
| Ollama | user's version | text and vision models | ollama.com | MIT | no | no | DL | yes | no | GPU recommended | llama.cpp / LM Studio providers exist in configuration but are disabled and unused in 1.0.0 | **A** (required for AI writing) |
| ComfyUI | 0.46.0 | image, video, upscaling | github.com/comfyanonymous/ComfyUI | GPL-3.0 | no | no | DL | yes | no | NVIDIA GPU ≥ 8000 MiB for GPU mode; tested 12 GB | — | **A** for image/video (GPU Production Mode) |
| ComfyUI_IPAdapter_plus | commit a0f451a | reference conditioning nodes | github.com/cubiq | GPL-3.0 | no | no | DL | yes | no | — | — | A (for images) |
| Piper engine (piper-tts) + embeddable Python | 1.9.0; Python 3.12.10 | offline TTS (CPU) | PyPI, python.org (installed from Settings, SHA-256 checked) | GPL-3.0-or-later; PSF-2.0 | no | no | DL | yes | no | ≈164 MB, CPU | Windows SAPI | B |
| Windows SAPI | part of Windows | basic narration | Windows | Microsoft licence | no | no | no | yes | Windows | — | Piper | B |
| Voice Studio runtime (Maya 2 Native + supporting models) | see credits | consent-based voice cloning | install script | Apache-2.0 / MIT; Mimi codec CC BY 4.0 | no | no | DL | yes | no | ≈35 GB, NVIDIA ≈7.6 GB VRAM | Piper, SAPI | B |

## Models

| Model | Purpose | Source | Licence | Pay | Acct | Net | Local | Ships | Size | Class |
|---|---|---|---|---|---|---|---|---|---|---|
| Qwen3 14B (`qwen3:14b`) | writing | Ollama library | Apache-2.0 | no | no | DL | yes | no | 9.3 GB | A (AI writing) |
| Qwen2.5-VL 7B (`qwen2.5vl:7b`) | vision checks | Ollama library | Apache-2.0 (7B release; other sizes differ) | no | no | DL | yes | no | 6.0 GB | A (reference checks) |
| nomic-embed-text | document search | Ollama library | Apache-2.0 | no | no | DL | yes | no | 274 MB | B |
| Juggernaut XL (Ragnarok) | default image model | model page | CreativeML Open RAIL++-M (use-based restrictions) | no | depends on download site | DL | yes | no | 7.1 GB | **D** |
| RealVisXL V5.0 | alternative image model | Hugging Face | CreativeML Open RAIL++-M | no | no | DL | yes | no | 6.9 GB | **D** |
| SDXL 1.0 Base | generic SDXL | Hugging Face | CreativeML Open RAIL++-M | no | no | DL | yes | no | 6.9 GB | **D** |
| IP-Adapter Plus (SDXL, ViT-H; face) | references | Hugging Face h94 | Apache-2.0 | no | no | DL | yes | no | 0.85 GB each | B / A for images |
| CLIP ViT-H/14 LAION-2B | image encoder | Hugging Face | MIT | no | no | DL | yes | no | 2.5 GB | A for images |
| Real-ESRGAN x4plus | poster upscaling | GitHub release v0.1.0 | BSD-3-Clause | no | no | DL | yes | no | 67 MB | B |
| Wan 2.2 TI2V-5B, S2V-14B, VAEs, UMT5 encoder, lightx2v LoRA, wav2vec2 | video, lip sync | Hugging Face (Comfy-Org repackaged) | Apache-2.0 (as original Wan models); repackage terms **not separately verified** | no | no | DL | yes | no | ≈36 GB | B (Wan) / **E** (repackage provenance) |
| DINOv2 small (ONNX) | optional image encoder | Hugging Face | Apache-2.0 | no | no | DL | yes | no | small | B |
| Piper voices | narration | rhasspy/piper-voices (Hugging Face) | **per voice**: e.g. CC BY 4.0 (commercial use allowed with credit), CC BY-NC-SA 4.0 (**no commercial use**) | no | no | DL | yes | no | 20–120 MB each | **D** where NC; B otherwise; **E** where Cinesaturn shows "not verified" |
| Other SDXL checkpoints you add | image generation | your choice | their own licence | — | — | — | yes | no | ≈7 GB | **E** until you verify the licence |

## Hosting services (only for downloads you start)

| Service | Used for | Pay | Acct | Class |
|---|---|---|---|---|
| python.org, PyPI | Piper runtime download | no | no | B |
| Hugging Face | Piper voices, models (scripts) | no | **some models are gated and need a free account** | B |
| GitHub | Real-ESRGAN release, ComfyUI source | no | no | B |
| Civitai | some community checkpoints | no | some downloads need a free account | B |

## Category C (optional paid services)

**None.** Cinesaturn 1.0.0 contains no paid API, subscription, credit system or hosted inference. The disabled
`lmstudio` and `llamacpp` provider entries point to **local** OpenAI-compatible servers and are unused.

## Rules

- Nothing in category C may become mandatory; Cinesaturn never switches you from a local engine to a paid service.
- Category D components are never bundled or presented as commercially approved defaults; per-voice and per-model
  licence warnings stay in the application.
- Category E components are shown as "not verified" and must not be described as approved.
