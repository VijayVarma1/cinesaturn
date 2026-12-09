# CineForge AI Studio — Installation and deployment guide

For end users and IT administrators. Version 1.0.1.

## 1. What gets installed

| Item | Location | Notes |
|---|---|---|
| Program (desktop app + local service) | `%LOCALAPPDATA%\CineForge AI Studio\` | Per-user install; no administrator rights |
| Your data | `%LOCALAPPDATA%\CineForgeStudio\` unless another location is saved (section 4) | Database, media, voice data, backups, settings. Can be on any drive. |
| Start menu shortcut, uninstall entry | current user only | — |

Nothing else is installed: no Windows service, no driver, no system-wide registry changes, no scheduled tasks, no
firewall rules. The local service listens on `127.0.0.1` only, so Windows Firewall does not need to prompt.

## 2. Requirements

| Requirement | Detail |
|---|---|
| Windows | Windows 11 x64 (Home, Pro or Enterprise). Windows 10 22H2 x64 should work, but it is not tested. |
| WebView2 runtime | Part of Windows 11. The installer does **not** download it. |
| Disk | About 80 MB for the program, plus your projects (images, clips and renders grow quickly; allow 20 GB or more for active work). Models need about 70 GB more on a data drive. |
| FFmpeg | **Required for editing, rendering and QA.** It is not bundled: install the copy your IT department approves, then set its path in *Settings → Renderer (FFmpeg)*. It is found automatically if it is on PATH. |
| Optional: Ollama | Local text and vision models for AI Director, screenplay, storyboard and LFI extraction. Models: `qwen3:14b`, `qwen2.5vl:7b`. |
| Optional: ComfyUI + NVIDIA GPU (≥ 8 GB VRAM) | Image generation (SDXL Juggernaut XL, IP-Adapter Plus/Plus-Face) and video (Wan 2.2 TI2V 5B, S2V 14B; `download-video-models.ps1`) in GPU Production Mode. Not bundled; it includes GPL-3.0 components. |
| Optional: Voice Studio runtime | Speech in authorised voices (Maya 2 Native, ~35 GB). Installed with `scripts\windows\voice\install-voice-runtime.ps1`; then set the runtime folder in Voice Studio → Model & Runtime. See `docs/voice-studio/INSTALLATION.md`. |
| Optional: Piper | Neural voices. Windows SAPI works without it. |

No Python, Node.js, conda, Git or development tools are needed on the user's computer.

## 3. Deployment options

### 3.1 Per-user installer (recommended)
1. Check the installer's SHA-256 against `SHA256SUMS.txt` (`Get-FileHash .\CineForge-AI-Studio_<version>_x64-setup.exe`).
2. Run `CineForge-AI-Studio_<version>_x64-setup.exe` as the user. There is no UAC prompt. The installer is not
   code-signed, so on a computer that downloaded it Windows SmartScreen may say "Windows protected your PC": choose
   *More info → Run anyway* once the hash matches.
3. Start **CineForge AI Studio** from the Start menu.

**Later versions.** Install a newer version over this one. Projects and settings are kept. A settings file you never
edited is updated to the new default (the old copy is kept beside it); a file you edited is never changed. Before any
database change, the database is backed up and verified automatically.

**Uninstall.** Use *Settings → Apps → Installed apps → CineForge AI Studio → Uninstall*. Only the program is removed;
your data folder is kept. Reinstalling picks it up again.

### 3.2 Portable copy
Unzip `CineForge-AI-Studio_<version>_x64-portable.zip` to any folder you can write to (for example a project drive)
and run `CineForge AI Studio.exe`. The `portable.flag` file keeps all data in `CineForgeData` beside the program. A
portable copy and an installed copy do not share data. Run only one copy of CineForge at a time.

### 3.3 IT-managed deployment
- The NSIS installer supports silent install for the current user: `CineForge-AI-Studio_<version>_x64-setup.exe /S`.
  Deploy it in the user's context (for example with Intune or SCCM "install for user").
- **Application control.** The program is not code-signed yet. AppLocker or WDAC policies, and SmartScreen, may
  block or warn. Either sign the files with the organisation's certificate or allow them by publisher path or hash
  (`SHA256SUMS.txt`). Files: `cineforge-desktop.exe` and `backend\cineforge-backend.exe`, plus its `_internal` folder.
- **Data location policy.** To place data on a managed drive, set the environment variable `CINEFORGE_HOME` for the
  user (for example `D:\CineForgeData`), or run `cineforge-backend relocate --to <folder>` once per user.
- **Network.** The app makes no outbound connections of its own. Local runtimes are reached on loopback:
  Ollama on `127.0.0.1:11434`, ComfyUI on `127.0.0.1:8188`; the app's own service uses `127.0.0.1:38100-38149`.
  See SECURITY_AND_PRIVACY.md.

## 4. Storage configuration

| Folder | Contents |
|---|---|
| `database\cineforge.db` | All project records (SQLite) |
| `data\` | Images, audio, renders, documents; `data\logs\cineforge.log` |
| `backups\` | Automatic pre-upgrade backups, studio backups, upgrade reports |
| `config\` | `ai_providers.json` (models and routing), `render.json` (FFmpeg path), `audio.json` (Piper) |
| `temp\` | Short-lived files; anything older than a day is removed at start |
| `settings.json` | `mode` (`auto` / `standard` / `gpu`), `offline`, preferred `port`, `models_dir` |
| `config\voice_studio.json` | Voice Studio runtime folder and voice data folder (set in Voice Studio → Model & Runtime) |

**Choosing the drive for your data.** Keep media off a nearly full system drive. On a new installation, before
creating projects, either set the user environment variable `CINEFORGE_HOME` (for example `G:\CineForgeData`), or
save a location once with `relocate` (below); the location is stored in `%LOCALAPPDATA%\CineForgeStudio\location.json`.
The reference workstation uses `G:\CineForgeData`. **Moving existing data:**
1. Close CineForge.
2. Open PowerShell and run
   `& "$env:LOCALAPPDATA\CineForge AI Studio\backend\cineforge-backend.exe" relocate --to "D:\CineForgeData"`.
3. Every file is copied and its SHA-256 verified. CineForge then uses the new folder, and the old folder is **kept**:
   delete it yourself once you have checked your projects.

Settings → Storage locations shows every folder, its free space, and a warning when media is on the system drive.

## 5. Operating modes and GPU compatibility

| Mode | When | What works |
|---|---|---|
| GPU Production Mode | An NVIDIA GPU with ≥ 8000 MiB VRAM is detected (`mode: auto` or `gpu`) | Everything, including image and video generation with ComfyUI |
| Standard Mode | No suitable GPU, or `mode: standard` | Everything except image and video generation. AI text features need Ollama (CPU works, more slowly). Voice Studio's Maya engine needs an NVIDIA GPU in any mode. |

Tested GPU: NVIDIA GeForce RTX 3060 12 GB. Image generation runs SDXL (Juggernaut XL) with IP-Adapter Plus and needs
about 7 GB of VRAM; Maya 2 Native about 7.5 GB. Text, image/video and voice engines never share the GPU; the GPU
coordinator switches between them and measures the release.
CineForge never installs drivers, CUDA or PyTorch. ComfyUI brings its own runtime. CineForge starts and stops
ComfyUI itself: in an installed or portable app choose the ComfyUI folder once in *Settings → Image engine*
(see COMFYUI_LIFECYCLE.md).

## 6. Command-line reference (`backend\cineforge-backend.exe`)

| Command | Purpose |
|---|---|
| `paths` | Show where data is kept, and whether CineForge is running |
| `check` | Mode, storage, network policy and FFmpeg status (JSON) |
| `relocate --to <folder>` | Move all data (verified copy; old folder kept). Close CineForge first. |
| `restore <backup.zip>` | Verify a studio backup (dry run) |
| `restore <backup.zip> --apply` | Restore it (close CineForge first; the current state is kept as `*_before_restore_*`) |
| `version` | Show the version |
