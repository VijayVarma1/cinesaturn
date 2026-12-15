# Licensing review (B-30) — status 2026-11-28

Not legal advice. This records what is and is not redistributed in the Cinesaturn package, and why.

| Component | Licence | Redistributed in the installer? | Decision |
|---|---|---|---|
| Cinesaturn itself | Proprietary, all rights reserved | — | Owner decision 2026-11-28: no open-source licence; used inside and outside the organisation |
| Python packages in the service | MIT / BSD / Apache-2.0 / PSF / MPL-2.0 (certifi) / MIT-CMU (Pillow) | Yes | Permissive; notices in THIRD_PARTY_NOTICES.md |
| psycopg / psycopg-binary | LGPL-3.0 | **No** (excluded from the bundle; the app never imports it) | — |
| PyInstaller bootloader | GPL-2.0+ with the bootloader exception | Yes (bootloader only) | The exception allows any licence for the built program |
| npm packages in the UI | MIT / ISC / OFL-1.1 (fonts) | Yes | Permissive; notices included |
| Rust crates in the shell (Tauri etc.) | MIT / Apache-2.0 family | Yes | Generated list from the Windows dependency graph |
| FFmpeg | LGPL-2.1+ / GPL-2.0+ (x264/x265 builds are GPL) | **No** | Operator decision 2026-11-22: use an IT-approved copy |
| ComfyUI | GPL-3.0 | **No** | Optional external runtime |
| ComfyUI_IPAdapter_plus | GPL-3.0 | **No** | Optional external runtime (B-30 closed by not bundling) |
| Ollama | MIT | No | Optional external runtime |
| Model weights (Qwen, Juggernaut XL, IP-Adapter, CLIP-ViT-H) | Their own model licences | **No** | Users or IT obtain them under their terms |
| Microsoft WebView2 | Microsoft | No (part of Windows 11) | — |
| Voice Studio runtime: Maya 2 Native (Apache-2.0), Mimi (CC-BY-4.0), ECAPA (Apache-2.0), Qwen3-TTS (Apache-2.0), Whisper large-v3 (MIT), torch (BSD) | permissive | **No** (optional download by `install-voice-runtime.ps1`; licences recorded per environment) | 0.20.0. Mimi needs attribution to Kyutai (in THIRD_PARTY_NOTICES). Generated voices must have the speaker's consent (enforced in the app). |

Because Cinesaturn is also used **outside** the organisation:
- Every copy includes `docs\THIRD_PARTY_NOTICES.md` (required by the MIT, BSD, Apache-2.0, MPL-2.0 and OFL licences).
- Nothing GPL is redistributed (FFmpeg, ComfyUI and the IPAdapter node stay external), so Cinesaturn's own code can
  stay proprietary.
- Users must obtain FFmpeg, Ollama, ComfyUI and model weights themselves, under those licences. Model licences
  (Qwen, Juggernaut XL, IP-Adapter, CLIP) can restrict commercial use, so each user is responsible for their own use.
