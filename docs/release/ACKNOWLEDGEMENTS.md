# Acknowledgements & Credits

*Generated from `docs/credits/credits.json` by `scripts/release/make_credits.py` (inventory updated 2026-12-15). The same inventory drives About → Acknowledgements & Credits in the app.*

Cinesaturn would not exist without the work of thousands of people we have never met.

Every film, poster, voice and diagram made in this studio passes through models, libraries and tools that other people imagined, researched, built, trained, documented and gave to the world. The diffusion models that paint a frame, the language models that help shape a story, the speech models that give a narrator a voice, the codecs that turn pictures into a film, the shaping engine that writes a Gujarati conjunct correctly, the database that keeps a project safe: each of them is the result of years of careful, often unpaid, human effort.

We are deeply grateful to the researchers who developed the underlying methods and published them openly; to the engineers who turned research into reliable software and keep maintaining it long after the first release; to the people and organisations who trained models at great cost and chose to release them; to the maintainers who answer issues, review patches and fix bugs at night and on weekends; and to the communities who write documentation, test on unusual hardware, translate, teach and help strangers get things working.

Cinesaturn's own contribution is the studio around these tools: the workflows, the approvals, the checks and the care for the person using it. The technologies themselves belong to their creators. Cinesaturn stands on their shoulders, and we try to honour that by using their work as they intended, respecting every licence, and giving credit clearly and accurately.

Thank you.

## Credits

Verification: **verified** = checked against the component's own licence file, model card or download manifest; **recorded** = taken from Cinesaturn's licensing records (THIRD_PARTY_NOTICES.md, LICENSING_REVIEW.md, lockfiles, model catalogue); **unverified** = not yet checked. Legal notices and full licence texts: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

### 1. AI model creators and researchers

| Component | Author / organisation | Version | Licence | Attribution · commercial use · redistribution | Used for | Verification |
|---|---|---|---|---|---|---|
| [Qwen3 14B](https://ollama.com/library/qwen3:14b) | Qwen team, Alibaba Cloud | qwen3:14b (Ollama, Q4_K_M) | Apache-2.0 | Copyright 2024 Alibaba Cloud (licence file shipped with the model) · Allowed under Apache-2.0 · Not bundled; pulled by the user through Ollama | AI Director, screenplay, storyboard, LFI and design briefs | verified: Ollama library licence blob for qwen3:14b (Apache-2.0, Copyright 2024 Alibaba Cloud), checked 2026-12-15 |
| [Qwen2.5-VL 7B Instruct](https://ollama.com/library/qwen2.5vl:7b) | Qwen team, Alibaba Cloud | qwen2.5vl:7b (Ollama) | Apache-2.0 (the 7B release; the 3B and 72B Qwen2.5-VL models use the Qwen licence) | Keep the licence file shipped with the model · Allowed under Apache-2.0 for the 7B model · Not bundled; pulled by the user through Ollama | Image understanding and visual checks | verified: Ollama licence blob for qwen2.5vl:7b (Apache-2.0); Hugging Face discussion on the family's mixed licences; checked 2026-12-15 |
| [nomic-embed-text](https://ollama.com/library/nomic-embed-text) | Nomic AI | v1.5 (Ollama) | Apache-2.0 | Keep the licence file shipped with the model · Allowed under Apache-2.0 · Not bundled; pulled by the user through Ollama | Meaning search in project documents | verified: Ollama library page and licence blob, checked 2026-12-15 |
| [DINOv2 small (ONNX conversion)](https://huggingface.co/Xenova/dinov2-small) | Meta AI (DINOv2); ONNX conversion by Xenova (Hugging Face) | dinov2-small | Apache-2.0 (base model facebook/dinov2-small) | Keep the licence notice · Allowed under Apache-2.0 · Not bundled; installed by install-image-encoder.ps1 | Character and location consistency checks in Image Studio | verified: Hugging Face pages facebook/dinov2-small (licence apache-2.0) and the Xenova/onnx-community conversion (base model facebook/dinov2-small), checked 2026-12-15 |

### 3. Runtime and infrastructure maintainers

| Component | Author / organisation | Version | Licence | Attribution · commercial use · redistribution | Used for | Verification |
|---|---|---|---|---|---|---|
| [Ollama](https://ollama.com) | Ollama | installed by the user | MIT | Allowed under MIT · Not bundled | Runs the local text, vision and embedding models | recorded: docs/release/LICENSING_REVIEW.md |
| [ComfyUI](https://github.com/comfyanonymous/ComfyUI) | comfyanonymous and Comfy Org | 0.46.0 | GPL-3.0 | Allowed under the GPL's terms · Not bundled (GPL-3.0, decision B-30) | Image, upscaling and video generation engine | recorded: docs/release/LICENSING_REVIEW.md; version from the installed comfyui_version.py |
| [ComfyUI_IPAdapter_plus](https://github.com/cubiq/ComfyUI_IPAdapter_plus) | Matteo Spinelli (cubiq) | commit a0f451a (2025-04-14) | GPL-3.0 | Allowed under the GPL's terms · Not bundled | IP-Adapter nodes for reference images | recorded: LICENSE file in the installed custom node (GPL-3.0) and LICENSING_REVIEW.md; commit from its git history |
| [PyTorch](https://pytorch.org) | PyTorch Foundation / Meta and contributors | as installed in the AI environments | BSD-3-Clause | Keep the licence notice · Allowed · Not bundled | Runs ComfyUI and the voice models on the GPU | recorded: THIRD_PARTY_NOTICES.md (voice environments) |
| [Microsoft Edge WebView2](https://developer.microsoft.com/microsoft-edge/webview2/) | Microsoft | part of Windows 11 | Microsoft software licence | As licensed with Windows · Not redistributed | Displays the Cinesaturn interface | recorded: THIRD_PARTY_NOTICES.md |
| [Tauri](https://tauri.app) | The Tauri Programme within The Commons Conservancy | 2.12.7 (+ tauri-plugin-single-instance 2.5.5) | Apache-2.0 OR MIT | Keep the licence notice · Allowed · Bundled (desktop shell) | The Windows desktop application | recorded: frontend/src-tauri/Cargo.lock and THIRD_PARTY_NOTICES.md (Rust crates) |
| [Python](https://www.python.org) | Python Software Foundation | 3.12 | PSF-2.0 | Keep the licence notice · Allowed · Bundled (local service runtime) | The local service | recorded: THIRD_PARTY_NOTICES.md |
| [PyInstaller (bootloader)](https://pyinstaller.org) | PyInstaller Development Team | 6.22.3 | GPL-2.0-or-later with the bootloader exception | The exception permits distributing the built program under any terms · Bootloader only | Packaging the local service | recorded: docs/release/LICENSING_REVIEW.md |

### 4. Image-generation model creators

| Component | Author / organisation | Version | Licence | Attribution · commercial use · redistribution | Used for | Verification |
|---|---|---|---|---|---|---|
| [Juggernaut XL (Ragnarok)](https://civitai.com/models/133005) | RunDiffusion | Ragnarok | CreativeML Open RAIL++-M (SDXL base licence, use-based restrictions) | Follow the use-based restrictions of the licence · Commercial licensing of the checkpoint itself through RunDiffusion · Not bundled; placed in the model folder by the user | Default image model (Image Studio, Poster & Banner Studio) | recorded: backend/config/image_models.json and docs/release/MULTI_MODEL_IMAGE_GENERATION.md (from the model page) |
| [RealVisXL V5.0](https://huggingface.co/SG161222/RealVisXL_V5.0) | SG161222 | V5.0 fp16 (commit ac93e0dd) | CreativeML Open RAIL++-M (openrail++) | Follow the use-based restrictions of the licence · Permitted within the licence's use restrictions · Not bundled | Alternative photorealistic image model | recorded: backend/config/image_models.json (licence as published on the model page, SHA-256 recorded) |
| [Stable Diffusion XL 1.0 Base](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0) | Stability AI | 1.0 | CreativeML Open RAIL++-M | Follow the use-based restrictions of the licence · Permitted within the licence's use restrictions · Not bundled | The base architecture of every SDXL model; optional third image model | recorded: docs/release/MULTI_MODEL_IMAGE_GENERATION.md |
| [IP-Adapter (SDXL ViT-H plus and plus-face)](https://huggingface.co/h94/IP-Adapter) | Tencent AI Lab (h94) | ip-adapter-plus_sdxl_vit-h, ip-adapter-plus-face_sdxl_vit-h | Apache-2.0 | Keep the licence notice · Allowed under Apache-2.0 · Not bundled | Character, location and prop references in Image Studio | verified: Hugging Face model card h94/IP-Adapter (license: apache-2.0), checked 2026-12-15 |
| [CLIP ViT-H/14 LAION-2B](https://huggingface.co/laion/CLIP-ViT-H-14-laion2B-s32B-b79K) | LAION (training by Romain Beaumont; OpenCLIP) | laion2B-s32B-b79K | MIT | Keep the licence notice · Allowed under MIT; LAION notes the training dataset is for research · Not bundled | Image encoder for IP-Adapter | verified: Hugging Face model card (License: mit), checked 2026-12-15 |
| [Real-ESRGAN x4plus](https://github.com/xinntao/Real-ESRGAN/releases/tag/v0.1.0) | Xintao Wang | v0.1.0 (SHA-256 4fa0d389…d682f1) | BSD-3-Clause | Copyright (c) 2021, Xintao Wang · Allowed under BSD-3-Clause · Not bundled; placed in ComfyUI's upscale_models folder | HD, Super HD and Ultra HD artwork in Poster & Banner Studio | verified: LICENSE file of the repository, downloaded 2026-12-15 |

### 5. Video-generation model creators

| Component | Author / organisation | Version | Licence | Attribution · commercial use · redistribution | Used for | Verification |
|---|---|---|---|---|---|---|
| [Wan 2.2 TI2V-5B](https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B) | Wan team, Alibaba (Wan-AI) | TI2V-5B fp16 (Comfy-Org repackaged files) | Apache-2.0 | Keep the licence notice · Allowed under Apache-2.0 · Not bundled | Movement clips in Video Studio | verified: Wan-AI model page and Wan2.2 repository (Apache-2.0), checked 2026-12-15 |
| [Wan 2.2 S2V-14B](https://huggingface.co/Wan-AI/Wan2.2-S2V-14B) | Wan team, Alibaba (Wan-AI) | S2V-14B fp8 scaled (Comfy-Org repackaged files) | Apache-2.0 | Keep the licence notice · Allowed under Apache-2.0 · Not bundled | Lip-synced dialogue clips in Video Studio | verified: Hugging Face model card (license: apache-2.0), checked 2026-12-15 |

### 6. Voice and speech technology creators

| Component | Author / organisation | Version | Licence | Attribution · commercial use · redistribution | Used for | Verification |
|---|---|---|---|---|---|---|
| [Maya 2 Native](https://github.com/MayaResearch/maya2-native) | Maya Research | revision 87a83efd | Apache-2.0 | Keep the LICENSE file · Allowed under Apache-2.0; Cinesaturn additionally requires the speaker's recorded consent · Not bundled; installed by install-voice-runtime.ps1 | Consent-based voice cloning in Voice Studio | verified: Model manifest of the installed voice runtime (licence and revision recorded from the hub) and the model's LICENSE file |
| [Mimi audio codec](https://huggingface.co/kyutai/mimi) | Kyutai | revision 89091b3e | CC-BY-4.0 | Required: credit Kyutai · Allowed with attribution · Not bundled | Audio codec used by Maya 2 Native | verified: Model manifest of the installed voice runtime |
| [SpeechBrain ECAPA-TDNN (spkrec-ecapa-voxceleb)](https://huggingface.co/speechbrain/spkrec-ecapa-voxceleb) | SpeechBrain | revision 0f99f2d0 | Apache-2.0 | Keep the licence notice · Allowed under Apache-2.0 · Not bundled | Speaker similarity checks | verified: Model manifest of the installed voice runtime |
| [Qwen3-TTS 12Hz 1.7B Base](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-Base) | Qwen team, Alibaba Cloud | revision fd4b2543 | Apache-2.0 | Keep the licence notice · Allowed under Apache-2.0 · Not bundled | Evaluated speech engine | verified: Model manifest of the installed voice runtime and the model's README (license: apache-2.0) |
| [Whisper large-v3 (faster-whisper conversion)](https://huggingface.co/Systran/faster-whisper-large-v3) | OpenAI (Whisper); conversion by Systran | revision edaa852e | MIT | Keep the licence notice · Allowed under MIT · Not bundled | Local transcription and speech scoring | verified: Model manifest of the installed voice runtime and the model's README (license: mit) |
| [Piper (piper-tts)](https://github.com/OHF-Voice/piper1-gpl) | Open Home Foundation (OHF-Voice); originally Michael Hansen / Rhasspy | 1.9.0 | GPL-3.0-or-later | Keep the licence notice · Allowed under the GPL's terms · Not bundled; downloaded by the user from PyPI on request | Optional offline narration with pre-trained voices | recorded: docs/technical/PIPER.md and THIRD_PARTY_NOTICES.md |
| [Piper voices](https://huggingface.co/rhasspy/piper-voices) | Rhasspy community voice creators and their datasets (per voice) | per voice | Per voice, from each MODEL_CARD (some are non-commercial) | As each voice's MODEL_CARD requires; shown in Settings → Piper · Varies per voice; non-commercial voices are labelled · Not bundled; each downloaded only when installed | Piper speech | recorded: Licence classified per installed voice from its MODEL_CARD (Settings → Piper) |
| [Windows Speech API (SAPI)](https://learn.microsoft.com/windows/) | Microsoft | part of Windows | Microsoft Windows licence | As licensed with Windows · Not redistributed (part of Windows) | Basic built-in narration | recorded: docs/release/LICENSING_REVIEW.md |

### 7. Audio and video processing developers

| Component | Author / organisation | Version | Licence | Attribution · commercial use · redistribution | Used for | Verification |
|---|---|---|---|---|---|---|
| [FFmpeg](https://ffmpeg.org) | The FFmpeg developers | the copy approved by IT | LGPL-2.1+ / GPL-2.0+ (builds with x264/x265 are GPL) | Depends on the build · Not bundled (operator decision 2026-11-22) | Rendering, audio mixing, quality checks | recorded: docs/release/LICENSING_REVIEW.md |
| [Pillow](https://python-pillow.org) | Jeffrey A. Clark and contributors (PIL by Fredrik Lundh) | 13.0.0 | MIT-CMU (HPND) | Keep the licence notice · Allowed · Bundled | Image reading, checks, text cards and export encoding | recorded: backend/requirements.txt and THIRD_PARTY_NOTICES.md |
| [HarfBuzz (via uharfbuzz)](https://github.com/harfbuzz/uharfbuzz) | HarfBuzz developers (Behdad Esfahbod and contributors); uharfbuzz by the HarfBuzz Python bindings team | uharfbuzz 0.57.0 | Apache-2.0 (uharfbuzz); HarfBuzz: Old MIT | Keep the licence notices · Allowed · Bundled | Shaping poster text in every script | recorded: Package metadata (Apache License 2.0) in THIRD_PARTY_NOTICES.md |
| [resvg (via resvg-py)](https://github.com/linebender/resvg) | Yevhenii Reizner and the Linebender community (resvg); baseplate-admin (resvg-py) | resvg-py 0.5.0 | MIT (resvg-py); resvg: Apache-2.0 OR MIT | Keep the licence notices · Allowed · Bundled | Rendering posters and banners | verified: LICENSE file in the resvg-py wheel; resvg repository licence |
| [ReportLab](https://www.reportlab.com) | ReportLab Inc. | 5.1.0 | BSD | Keep the licence notice · Allowed · Bundled | PDF reports and poster PDFs | recorded: THIRD_PARTY_NOTICES.md |
| [pypdf](https://github.com/py-pdf/pypdf) | Mathieu Fenniak and the pypdf contributors | 7.1.1 | BSD-3-Clause | Keep the licence notice · Allowed · Bundled | Reading PDF documents; verifying exported PDFs | recorded: THIRD_PARTY_NOTICES.md |
| [python-docx](https://github.com/python-openxml/python-docx) | Steve Canny and contributors | 1.2.0 | MIT | Keep the licence notice · Allowed · Bundled | Reading Word documents | recorded: THIRD_PARTY_NOTICES.md |

### 8. UI framework and frontend contributors

| Component | Author / organisation | Version | Licence | Attribution · commercial use · redistribution | Used for | Verification |
|---|---|---|---|---|---|---|
| [React](https://react.dev) | Meta Platforms and contributors | 19.3.1 | MIT | Keep the licence notice · Allowed · Bundled | The user interface | recorded: frontend/package-lock.json |
| [Vite](https://github.com/vitejs/vite) | Evan You and Vite contributors | 8.3.8 | MIT | Allowed · Build tool (not shipped) | Building the interface | recorded: frontend/package-lock.json |
| [TypeScript](https://www.typescriptlang.org) | Microsoft | 6.0.3 | Apache-2.0 | Allowed · Build tool (not shipped) | Type-checked interface code | recorded: frontend/package-lock.json |
| [Lucide icons](https://lucide.dev) | Lucide contributors | lucide-react 1.76.0 | ISC | Keep the licence notice · Allowed · Bundled | Every icon in the interface | recorded: frontend/package-lock.json |
| [DM Sans and Space Grotesk (Fontsource)](https://fontsource.org) | Colophon Foundry / Google (DM Sans); Florian Karsten (Space Grotesk); packaged by Fontsource | 5.3.0 | OFL-1.1 | Keep the licence notice · Allowed · Bundled | Interface typography | recorded: frontend/package-lock.json (OFL-1.1) |
| [Noto fonts](https://github.com/notofonts) | The Noto Project Authors | 2022 releases (hinted TTF) | OFL-1.1 | Licence file shipped beside the fonts · Allowed · Bundled | Poster text in Latin and nine Indian scripts | verified: OFL licence file downloaded with the fonts (backend/app/design/fonts/OFL-Noto.txt) |
| [Poppins, Bebas Neue, Anton](https://github.com/google/fonts) | The Poppins Project Authors (Indian Type Foundry); Dharma Type; The Anton Project Authors | google/fonts main (2026-12-15) | OFL-1.1 | Licence files shipped beside the fonts · Allowed · Bundled | Poster display typography | verified: OFL files downloaded with the fonts (backend/app/design/fonts/OFL-*.txt) |

### 9. Backend and database technology contributors

| Component | Author / organisation | Version | Licence | Attribution · commercial use · redistribution | Used for | Verification |
|---|---|---|---|---|---|---|
| [FastAPI](https://fastapi.tiangolo.com) | Sebastián Ramírez and contributors | 0.165.0 | MIT | Keep the licence notice · Allowed · Bundled | The local service API | recorded: backend/requirements.txt and THIRD_PARTY_NOTICES.md |
| [Starlette and Uvicorn](https://www.encode.io) | Encode and contributors | starlette 1.10.0, uvicorn 0.54.0 | BSD-3-Clause | Keep the licence notices · Allowed · Bundled | Web framework and server of the local service | recorded: THIRD_PARTY_NOTICES.md |
| [Pydantic](https://docs.pydantic.dev) | Samuel Colvin and contributors | 2.14.4 | MIT | Keep the licence notice · Allowed · Bundled | Validating every request | recorded: THIRD_PARTY_NOTICES.md |
| [SQLAlchemy and Alembic](https://www.sqlalchemy.org) | Mike Bayer and contributors | SQLAlchemy 2.1.9, Alembic 1.20.1 | MIT | Keep the licence notices · Allowed · Bundled | Database access and safe upgrades | recorded: THIRD_PARTY_NOTICES.md |
| [SQLite](https://sqlite.org) | D. Richard Hipp and the SQLite developers | as included with Python | Public domain | Allowed · Bundled with Python | The studio database | unverified: Ships with the Python runtime; the bundled SQLite version is not recorded |
| [HTTPX](https://www.python-httpx.org) | Encode and contributors | 0.28.1 | BSD-3-Clause | Keep the licence notice · Allowed · Bundled | Talking to ComfyUI and Ollama | recorded: THIRD_PARTY_NOTICES.md |

### 10. Documentation and visualisation tools

| Component | Author / organisation | Version | Licence | Attribution · commercial use · redistribution | Used for | Verification |
|---|---|---|---|---|---|---|
| [marked](https://github.com/markedjs/marked) | Christopher Jeffrey and the marked contributors | 16.4.2 | MIT | Keep the licence notice · Allowed · Bundled | Showing README and Architecture inside the app | recorded: frontend/package-lock.json |
| [DOMPurify](https://github.com/cure53/DOMPurify) | Cure53 and contributors | 3.5.1 | MPL-2.0 OR Apache-2.0 | Keep the licence notice · Allowed · Bundled | Sanitising documents shown in the app | recorded: frontend/package-lock.json |
| [Mermaid](https://mermaid.js.org) | Knut Sveidqvist and the Mermaid contributors | 11.17.2 | MIT | Keep the licence notice · Allowed · Bundled | Diagrams in the tutorial and documents | recorded: frontend/package-lock.json |

### 11. Independent researchers and communities

| Component | Author / organisation | Version | Licence | Attribution · commercial use · redistribution | Used for | Verification |
|---|---|---|---|---|---|---|
| [Comfy-Org repackaged Wan files](https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged) | Comfy Org | split_files | As the original Wan models (Apache-2.0) | As the original models · Not bundled | ComfyUI-ready copies of the Wan weights, downloaded by download-video-models.ps1 | unverified: Download source recorded in scripts; licence of the repackaging repository not checked |
| [Hugging Face Hub](https://huggingface.co) | Hugging Face and its community | — | Hosting service (each model under its own licence) | — | Where most models used by Cinesaturn are published | recorded: Download sources recorded in scripts and documentation |
| [Civitai community](https://civitai.com) | Civitai and model creators | — | Hosting service (each model under its own licence) | — | Where Juggernaut XL is published | recorded: backend/config/image_models.json |

### 12. Other verified third-party contributors

| Component | Author / organisation | Version | Licence | Attribution · commercial use · redistribution | Used for | Verification |
|---|---|---|---|---|---|---|
| Python, npm and Rust package maintainers | The maintainers of every package listed in THIRD_PARTY_NOTICES.md | — | As listed per package in THIRD_PARTY_NOTICES.md | See THIRD_PARTY_NOTICES.md · Bundled packages are listed with their licences | Everything else the studio is built from | verified: Generated from the packaging environment at each build (make_notices.py) |
