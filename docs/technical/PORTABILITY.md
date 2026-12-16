# Portability foundations (X1)

Cinesaturn 1.0.0 is validated on **Windows 10/11 x64 only**. Linux and macOS are long-term goals and are **not
supported** yet. Phase X1 adds the shared abstractions that later ports will build on, without changing how the
app behaves on Windows.

## Abstractions (`backend/app/portability/`)

| Module | What it covers | Behaviour in 1.0.0 |
|---|---|---|
| `paths.py` | App data folder, storage pointer (`location.json`), config / cache / runtime folders of a storage root | Windows: `%LOCALAPPDATA%\CineForgeStudio`. Without LOCALAPPDATA: `~/.local/share/CineForgeStudio` (unchanged fallback). The legacy folder name is kept on purpose. |
| `process.py` | Start a background child, track ownership, wait, stop, end the whole process tree | Windows: suspended start, Job Object with kill-on-close (the tree ends even if the app crashes), `taskkill /T /F` fallback. POSIX: new session, SIGTERM then SIGKILL to the process group; a crash of the app does not yet end the child. |
| `gpu.py` | GPU capability | NVIDIA via `nvidia-smi` only. Anything else reports `supported: false` with a reason; no AMD, Apple or Intel backend is claimed. |
| `system_tts.py` | The operating system's speech engine | Windows SAPI on Windows; none elsewhere. Piper stays available on its own. |

The ComfyUI lifecycle manager, the launcher's storage pointer, GPU status and the SAPI provider now use these modules.
Their start, stop and ownership behaviour is unchanged.

No new dependency was added. `platformdirs` was not used because it would move the storage pointer on macOS. That
change belongs to phase X4, together with a migration that keeps the old location as a fallback.

## Test categories

| Category | Where | Runs in CI |
|---|---|---|
| Backend unit and API tests (runtimes mocked) | `backend/tests/` | Windows job **and** Linux job. The Linux job checks portability; it is not a support claim. |
| Tests that need FFmpeg | marked `skipif` without FFmpeg | Yes: FFmpeg is installed on both runners |
| Windows-only integration and live acceptance (SAPI voices, installer, Job Object tree end, ComfyUI on GPU) | `scripts/windows/`, `backend/tools/` | No: maintainers run them on Windows hardware |
| GPU or runtime tests needing physical hardware (images, video, voice cloning) | `scripts/windows/`, `backend/tools/` | No |
| Not yet portable (product level) | installer, PowerShell build scripts, SAPI, ComfyUI launcher | See the portability matrix; phases X2–X5 |
