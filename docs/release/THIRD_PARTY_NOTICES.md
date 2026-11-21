# CineForge AI Studio - third-party notices

Generated 2026-11-21 by scripts/release/make_notices.py from the components that ship in the package. Licence identifiers are as declared by each component; full licence texts are in each component's distribution (for Python packages, in the bundled *.dist-info folders).

## Not bundled (installed separately, under their own licences)

| Component | Licence | Why not bundled |
|---|---|---|
| FFmpeg | LGPL-2.1+ / GPL-2.0+ (builds with libx264/libx265 are GPL) | Use the copy approved by IT; GPL redistribution not reviewed (operator decision 2026-11-22) |
| Ollama | MIT | Optional local text runtime, installed by the user/IT |
| ComfyUI | GPL-3.0 | Optional image runtime; GPL-3.0 (B-30): not redistributed |
| ComfyUI_IPAdapter_plus | GPL-3.0 | Optional custom node; GPL-3.0 (B-30): not redistributed |
| AI model weights (Qwen, SDXL checkpoints, IP-Adapter, CLIP-ViT-H) | Their own model licences | Large, separately licensed; never bundled |
| Piper voices | Per-voice licences | Optional; placed by the user/IT |
| Microsoft Edge WebView2 Runtime | Microsoft software licence | Part of Windows 11; not redistributed (installer uses `skip`) |

## Build tools (used to build the package, not shipped)

PyInstaller 6.22.3 (GPL-2.0-or-later **with the bootloader exception**, which permits distributing the built executable under any terms), Rust/Cargo (MIT/Apache-2.0), Tauri CLI (MIT/Apache-2.0), Vite, TypeScript, ESLint, Vitest (MIT/Apache-2.0 family).

## Python packages in the local service (33)

The Python runtime itself is distributed under the PSF License.

| Component | Version | Licence (as declared) |
|---|---|---|
| alembic | 1.20.1 | MIT |
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| certifi | 2026.10.23 | Mozilla Public License 2.0 (MPL 2.0) |
| charset-normalizer | 3.5.2 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| colorama | 0.4.6 | BSD License |
| fastapi | 0.165.0 | MIT |
| h11 | 0.16.0 | MIT License |
| httpcore | 1.0.9 | BSD-3-Clause |
| httpx | 0.28.1 | BSD License |
| idna | 3.20 | BSD-3-Clause |
| lxml | 6.1.3 | BSD-3-Clause |
| Mako | 1.4.3 | MIT |
| MarkupSafe | 3.0.4 | BSD-3-Clause |
| opentelemetry-api | 1.45.2 | Apache-2.0 |
| pillow | 13.0.0 | MIT-CMU |
| pydantic | 2.14.4 | MIT |
| pydantic-settings | 2.16.3 | MIT |
| pydantic_core | 2.50.5 | MIT |
| Pygments | 2.21.0 | BSD-2-Clause |
| pypdf | 7.1.1 | BSD-3-Clause |
| python-docx | 1.2.0 | MIT License |
| python-dotenv | 1.2.4 | BSD-3-Clause |
| python-multipart | 0.0.34 | Apache-2.0 |
| reportlab | 5.1.0 | BSD License |
| SQLAlchemy | 2.1.9 | MIT |
| starlette | 1.10.0 | BSD-3-Clause |
| typing-inspection | 0.4.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| tzdata | 2026.6 | Apache-2.0 |
| uvicorn | 0.54.0 | BSD-3-Clause |

## JavaScript packages compiled into the user interface (6)

| Component | Version | Licence (as declared) |
|---|---|---|
| @fontsource/dm-sans | 5.3.0 | OFL-1.1 |
| @fontsource/space-grotesk | 5.3.0 | OFL-1.1 |
| lucide-react | 1.76.0 | ISC |
| react | 19.3.1 | MIT |
| react-dom | 19.3.1 | MIT |
| scheduler | 0.28.0 | MIT |

Fonts: DM Sans and Space Grotesk via @fontsource (SIL Open Font License 1.1).

## Rust crates in the desktop shell

Listed at build time (scripts/windows/build/build-desktop.ps1 regenerates this file with `cargo metadata`). Direct dependencies: tauri, tauri-build, tauri-plugin-single-instance (MIT OR Apache-2.0), serde_json (MIT OR Apache-2.0).
