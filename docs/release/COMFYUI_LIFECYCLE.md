# ComfyUI lifecycle (automatic start and stop)

From 1.0.1 CineForge starts the local ComfyUI itself. Nobody needs to open PowerShell, run a batch file or start
ComfyUI by hand. Code: `backend/app/ai/comfyui_runtime.py`; API `GET /api/ai/comfyui`, `POST /api/ai/comfyui/start`,
`POST /api/ai/comfyui/stop`, `PUT /api/ai/comfyui/settings`; UI: Image Studio, Video Studio and
*Settings → Image engine (ComfyUI)*.

## What happens
| When | Behaviour |
|---|---|
| CineForge starts | In the background (the window and every other studio, Voice Studio included, are usable at once): if ComfyUI already answers at the configured address it is **reused** (marked *external*); otherwise, when automatic start is on and the installation is found, CineForge launches it as a **managed** child process and polls ComfyUI's readiness endpoint `/system_stats` until it answers or the start-up time-out expires. |
| States | **Starting**, **Online** (managed or external), **Offline** (not running / automatic start off / not set up), **Failed** (with the reason and the last lines of the ComfyUI log). |
| An image or video job while ComfyUI is starting or has stopped | The GPU coordinator waits for the start (or starts it again when automatic start is on), then hands the GPU over as before (Ollama, Maya and ComfyUI never hold the GPU together). |
| CineForge closes | A managed ComfyUI is interrupted, asked to free its memory and then ended with its whole process tree (ComfyUI has no shutdown command). An **external** ComfyUI is never stopped. |
| CineForge is killed or crashes | On Windows the managed ComfyUI runs in a Job Object that ends it when the CineForge service ends: no orphaned Python processes. |

## How ComfyUI is started
- Folder: the existing ComfyUI installation (the folder with `main.py`). Development checkout: `ai-engine\ComfyUI`
  by default. Installed or portable app: choose it once in *Settings → Image engine*. Nothing is downloaded,
  installed or updated; custom nodes and models are used as they are (`extra_model_paths.yaml` in that folder).
- Python, in this order: the configured Python; a portable ComfyUI's own `python_embeded`; a `venv`/`.venv` in the
  ComfyUI folder; the **named conda environment** (`cineforge-ai` by default) found from `CONDA_EXE` or the usual
  Miniconda/Anaconda locations. The conda base environment is never assumed. The environment is activated the way
  `conda activate` would (PATH, `CONDA_PREFIX`) without running conda or a shell.
- Command: `python main.py --listen 127.0.0.1 --port <port> --disable-auto-launch` in the ComfyUI folder, no console
  window. The address comes from the `comfyui` provider in `ai_providers.json` and must be on this computer
  (loopback); a remote address is refused.
- Output: `<data>\logs\comfyui.log` (previous run: `comfyui.previous.log`).

## Settings (`<settings folder>\comfyui.json`)
| Key | Default | Environment override |
|---|---|---|
| `auto_start` | true | `CINEFORGE_COMFYUI_AUTOSTART=0/1` |
| `comfyui_dir` | development: `<repo>\ai-engine\ComfyUI`; packaged: not set | `CINEFORGE_COMFYUI_DIR` |
| `python` | found automatically (above) | `CINEFORGE_COMFYUI_PYTHON` |
| `conda_env` | `cineforge-ai` | — |
| `startup_timeout_seconds` | 240 (20–1800) | — |

## Diagnostics
| Message | Meaning / fix |
|---|---|
| "The ComfyUI folder is not set" | Packaged app: choose the folder in Settings → Image engine. |
| "No Python environment for ComfyUI was found" | Set the Python (e.g. `...\miniconda3\envs\cineforge-ai\python.exe`) in Settings. |
| "ComfyUI exited during start-up (exit code N)" | See the log lines shown under the message (missing package, CUDA problem, broken custom node). |
| "did not become ready within N s" | Slow first start (custom nodes, model scan): raise the time-out. The half-started process is ended. |
| "Port 8188 is in use by a program that is not ComfyUI" | Another program holds the port; close it or change the ComfyUI address. |
| "ComfyUI stopped unexpectedly" | It crashed after starting; *Try again* restarts it. |

## Limitations
- ComfyUI has no graceful shutdown command; CineForge interrupts the current job, frees memory and then terminates
  the process tree. A job running at that moment is lost (as when closing ComfyUI's own window).
- With `uvicorn --reload` in development, every reload restarts ComfyUI (about 30–60 s). Set
  `CINEFORGE_COMFYUI_AUTOSTART=0` while editing code and start ComfyUI yourself; it is then reused.
- The test suite never starts the real ComfyUI (`CINEFORGE_COMFYUI_AUTOSTART=0` in `conftest.py`).
