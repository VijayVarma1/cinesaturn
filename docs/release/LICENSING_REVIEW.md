# Licensing review (B-30) — status 2026-11-28

Not legal advice. This records what is and is not redistributed in the CineForge package, and why.

| Component | Licence | Redistributed in the installer? | Decision |
|---|---|---|---|
| CineForge source | **Not yet chosen** | — | The owner must choose a licence before distributing outside the organisation |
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

Before any external release, review the model licences for the intended use (commercial and organisational), and
confirm the FFmpeg build licence with IT.
