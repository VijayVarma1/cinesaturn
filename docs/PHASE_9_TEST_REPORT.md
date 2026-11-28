# Phase 9 — Windows desktop deployment: test report

Machine verification only unless marked otherwise. Workstation: Windows 11 (build 26300), RTX 3060 12 GB, FFmpeg 8.1,
Ollama 0.40.16. This is the development workstation, **not** a clean machine (see "Still to test").

## Build (2026-11-22, v0.15.0)
| Check | Result |
|---|---|
| Packaging environment + Rust toolchain on G:\toolchains, no PATH/registry changes | ✅ Rust 1.100.0, PyInstaller 6.22.3, MSVC from Visual Studio 18 |
| Packaged service: bundled DLLs identical to the packaging environment | ✅ 93 binaries (after fixing DLL resolution: a foreign libexpat 2.8.2 and per-user numpy/websockets had been bundled) |
| Packaged service smoke test | ✅ `127.0.0.1:38100`, healthy, schema 0011, 8 workflows, clean stop (exit 0) |
| Desktop shell + NSIS per-user installer + portable zip | ✅ installer 31.6 MB, portable 40.5 MB, SHA256SUMS |

## Installed app, v0.15.0 (2026-11-28, tested by Claude with the operator's approval)
| Check | Result |
|---|---|
| Per-user install location | ✅ `%LOCALAPPDATA%\CineForge AI Studio\` (program), `%LOCALAPPDATA%\CineForgeStudio\` (data) |
| Launch: splash → studio | ✅ about 10 s; service ready in 2.3 s on `127.0.0.1:38100`, storage root "default" |
| Settings: operating mode | ✅ GPU Production Mode, RTX 3060 12288 MiB; image generation shown unavailable (ComfyUI not running) |
| Settings: storage, renderer, network, diagnostics | ✅ all locations listed with free space; system-drive warning shown; FFmpeg 8.1 found automatically; all connections local, telemetry none |
| Create project | ✅ `[ACCEPTANCE] Desktop smoke` (#1); log line `POST /api/projects -> 201` without the title (privacy) |
| Studio backup + verify in the app | ✅ 265 KB zip; "2 files match, database integrity ok, 1 project" |
| Second launch | ✅ focused the running app; same service (single instance) |
| Close window | ✅ service logged "stopping", removed `runtime.json`; relaunch bound the same port 38100 with a new process (nothing left running) |
| Relaunch keeps data | ✅ 1 project |
| Defects found | 5 user-facing defects (Title Case on helper text incl. the relocate command; developer restore command; developer wording for Piper/ComfyUI; Settings cut off on 1080p; duplicated unmet condition) → fixed in 0.15.1 |

## Uninstall and reinstall (operator, 2026-11-28, 0.15.0 → uninstall → install 0.15.1)
| Check | Result |
|---|---|
| Uninstall keeps user data | ✅ database (project #1), studio backup, settings and config all still present after uninstall |
| Reinstall uses existing data | ✅ 0.15.1 started on the same storage root (log 11:16:57), schema 0011, 1 project |
| 0.15.1 fixes visible | ✅ version shown as v0.15.1; helper text in normal case; `cineforge-backend relocate --to …` correct; desktop restore command shown; Settings visible in the sidebar |
| Finding | Unedited `config\ai_providers.json` kept the 0.15.0 descriptions (settings are never overwritten) → 0.15.2 refreshes a settings file only when it is byte-identical to an earlier shipped default, keeping the old copy |

## Restore (dev VM, packaged launcher code, real backup file)
| Check | Result |
|---|---|
| Dry run | ✅ "every file matches its SHA-256", nothing changed |
| Apply | ✅ project #1 restored; previous state kept as `*_before_restore_*` |

## In-place upgrade (operator installed 0.15.2 over 0.15.1, 2026-11-28)
| Check | Result |
|---|---|
| Upgrade without uninstalling | ✅ 0.15.2 started 11:31:54 on the same storage root, port 38100, schema 0011 |
| Data kept | ✅ project #1 and the studio backup |
| Unedited settings refreshed | ✅ `ai_providers.json` updated (new descriptions); old file kept as `ai_providers.before-0.15.2.json` |
| Clean shutdown | ✅ "stopping" logged, runtime file removed |

## Portable zip (operator unzipped to G:\CineForge-portable-test and started it, 2026-11-28)
| Check | Result |
|---|---|
| Data beside the program | ✅ `CineForgeData\` created next to the program (database, data, backups, config, temp, runtime); root passed by the shell |
| Independent of the installed copy | ✅ fresh database (0 projects); installed app's data and log untouched |
| First start on G: | ✅ ready in 9.5 s (new database + migrations) |
| Clean shutdown | ✅ "stopping" logged, runtime file removed |

## RC1 (0.16.0) build and checks (operator, 2026-11-28)
| Check | Result |
|---|---|
| Build | ✅ DLL check 93/93; smoke test healthy; installer 30.15 MiB; notices: 33 Python, 6 npm, 246 Rust (Windows graph) |
| Upgrade 0.15.2 → 0.16.0 over the top | ✅ installed program reports 0.16.0 on the same storage root |
| Packaged restore (dry run) on Windows | ✅ "Verified: every file matches its SHA-256. Dry run: nothing changed." |
| Packaged service with PATH = `System32;Windows` only (no Python/conda/Node) | ✅ runs; mode, storage, network report correctly; Ollama reachable |
| Finding: FFmpeg | Expected: not found without PATH; clear message to set it in Settings (as on a clean machine) |
| Finding: Windows SAPI unavailable | **Defect:** PowerShell was looked up on PATH. Fixed in 0.16.1: fixed system location first (also prevents a PATH-planted powershell.exe from being used) + test |

## RC2 (0.16.1) build and checks (operator, 2026-11-28)
| Check | Result |
|---|---|
| Build | ✅ DLL check 93/93; smoke test healthy (schema 0011, 8 workflows, exit 0); installer 30.15 MiB |
| SHA-256 | setup `dbe8d8f1dcd2ebeb5c89eca76c1ab9ab17cbc88ca2d28ad7c53aac73ecab6457`; portable `bb2129e1c21bccc262e88dd809e12cfb94b1655ffbffc2a744b5a105283a2adb` |
| Upgrade 0.16.0 → 0.16.1 over the top | ✅ installed program reports `"version": "0.16.1"` |
| PATH = `System32;Windows` only | ✅ Narration (speech synthesis) `"available": true` via Windows SAPI — RC1 defect closed |

## Phase 9 result
Phase 9 is **CLOSED** on the workstation with 0.16.1.

Not verified:
- Clean Windows 11 machine (standard user, no development tools): BLOCKED, as no admin rights are available for
  Windows Sandbox and no second computer has been arranged. Procedure: docs/release/CLEAN_MACHINE_ACCEPTANCE.md
- `relocate` and `restore --apply` run on Windows (both covered by automated tests; restore dry run passed on Windows)
