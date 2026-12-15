# Voice Studio — installing the voice runtime

Cinesaturn works without the voice runtime: profiles, consent, recordings and the library are available; only speech
generation and local transcription need it. Nothing is installed into the backend (`cineforge`) or ComfyUI
(`cineforge-ai`) environments, and nothing is downloaded to the system drive.

## Requirements (measured on the reference workstation)
| | |
|---|---|
| GPU | NVIDIA, driver supporting CUDA 12.8 (driver 570 or newer). Measured: RTX 3060 12 GB, driver 610.88 |
| Free disk | about 35 GB on the target drive (environments ~16 GB incl. caches, models ~13 GB) |
| Software | Miniconda/Anaconda (`conda` on PATH), FFmpeg (already required by Cinesaturn), internet for the download only |
| Rights | standard user; no administrator rights |

## Install
```powershell
cd "<path to your Cinesaturn source folder>"
.\scripts\windows\voice\probe-voice-host.ps1          # optional: read-only check (driver, disk, conda)
.\scripts\windows\voice\install-voice-runtime.ps1      # default folder: <CineForge>\ai-engine\voice
# another drive:  .\scripts\windows\voice\install-voice-runtime.ps1 -VoiceDir "H:\CineForgeVoice"
```
The installer refuses the system drive unless `-AllowSystemDrive` is given. It creates three isolated conda
environments by prefix (`envs\tools`, `envs\maya`, `envs\qwen`, Python 3.12, conda-forge), installs pinned packages
(torch 2.8.0+cu128, triton-windows 3.4.0.post21, maya3 at commit `c6b37686…`, qwen-tts 0.1.1, faster-whisper 1.2.1,
speechbrain 1.1.2), and downloads the models with `fetch_models.py`:

| Model | Licence | Size | Purpose |
|---|---|---|---|
| maya-research/maya2-native | Apache-2.0 | 5.05 GB | speech engine (EN, HI, GU …) |
| kyutai/mimi | CC-BY-4.0 | 0.38 GB | audio codec used by Maya |
| speechbrain/spkrec-ecapa-voxceleb | Apache-2.0 | 0.08 GB | speaker embedding (Maya; benchmark identity check) |
| Qwen/Qwen3-TTS-12Hz-1.7B-Base | Apache-2.0 | 4.54 GB | evaluated engine (see MODEL_EVALUATION) |
| Systran/faster-whisper-large-v3 | MIT | 3.09 GB | local draft transcripts; benchmark scoring |

Each repository's revision is pinned at first install and recorded in `models\manifest.json`; every large file is
checked against the SHA-256 that Hugging Face publishes and refused on mismatch. Package lists with licences are
written to `envs\<name>.packages.json`. Re-running the installer resumes and re-verifies.

Then in Cinesaturn: **Voice Studio → Model & Runtime** shows the engines, revisions and the measured language list.
The desktop build has no default runtime folder: set it there (Runtime folder) to the folder you installed into.
Until it is set, Voice Studio stays usable (profiles, consent, recordings, library) and offers no generation; the
language table shows "engine not installed". Verified with the packaged backend and the unpacked portable build:
setting the folder discovers the engines and their pinned model revisions, and generation works without
administrator rights. **Voice data**: for an installed app it defaults to the Cinesaturn data folder under
`%LOCALAPPDATA%` (C:); move it to a data drive in Model & Runtime → Storage *before* creating the first profile
(afterwards, move it with a backup and restore).

## Offline use
After installation nothing needs the network: the worker runs with `HF_HUB_OFFLINE=1` and only listens on
127.0.0.1. Validated by the acceptance run (no non-local connection from the backend).

## Remove
Stop the engine (Model & Runtime → Stop and free the GPU), close Cinesaturn, then delete the runtime folder
(`ai-engine\voice` by default) yourself. Your voice profiles and generated audio are in the **voice data folder**
(shown on the same page) and are not affected.
