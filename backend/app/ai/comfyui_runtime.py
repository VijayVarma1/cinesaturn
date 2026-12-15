"""
ComfyUI lifecycle: Cinesaturn starts the local ComfyUI itself and stops only what it started.

On backend start-up (`autostart()`, called from the application lifespan, never blocking it):
  * ComfyUI already answering at the configured loopback address -> it is REUSED and marked external; Cinesaturn
    never stops an instance it did not start.
  * otherwise, when auto-start is on and an installation is found, ComfyUI is launched as a managed child process
    (its own Python environment, its own folder, `main.py --listen 127.0.0.1 --port <port>`), and the readiness
    endpoint `/system_stats` is polled until it answers or the start-up timeout expires.
States: starting, online, offline, failed (+ `managed`: started by Cinesaturn). Failures keep a readable reason and
the last lines of `<data>/logs/comfyui.log`.

On backend shutdown (`shutdown()`) a managed ComfyUI is interrupted, asked to free its memory and then terminated
with its whole process tree. ComfyUI has no shutdown endpoint, so termination is the only way to end it. On Windows
the child runs in a Job Object with KILL_ON_JOB_CLOSE, so it also ends if the backend itself is killed: no orphaned
Python processes. External instances are never touched.

Configuration (`<config>/comfyui.json`, editable in Settings -> Image engine; environment variables override):
  auto_start (true)                 CINEFORGE_COMFYUI_AUTOSTART=0|1
  comfyui_dir                       CINEFORGE_COMFYUI_DIR   (default in development: <repo>/ai-engine/ComfyUI)
  python                            CINEFORGE_COMFYUI_PYTHON
  conda_env ("cineforge-ai")        used to find the Python environment when `python` is not set
  startup_timeout_seconds (240)
The address comes from the `comfyui` provider in ai_providers.json and must be a loopback address.
Nothing is downloaded, installed or updated; the existing installation, custom nodes and models are used as they are.
"""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx

from app.core import config as cfg
from app.core.logging import get_logger

_log = get_logger("comfyui.runtime")
SETTINGS_FILE = "comfyui.json"
DEFAULTS = {"auto_start": True, "comfyui_dir": None, "python": None, "conda_env": "cineforge-ai",
            "startup_timeout_seconds": 240}
STARTING, ONLINE, OFFLINE, FAILED = "starting", "online", "offline", "failed"
_IS_WIN = os.name == "nt"
_LOCK = threading.RLock()
_STATE: dict = {"state": OFFLINE, "managed": False, "detail": "Not started yet.", "error": None}
_PROC: dict = {}            # proc, job (Windows), log handle
_READY = threading.Condition(_LOCK)
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


class ComfyUIStartError(Exception):
    pass


# ------------------------------------------------------------------ settings

def _settings_path() -> Path:
    return cfg.CONFIG_DIR / SETTINGS_FILE


def settings() -> dict:
    try:
        stored = json.loads(_settings_path().read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        stored = {}
    out = {**DEFAULTS, **{k: v for k, v in stored.items() if k in DEFAULTS}}
    env = os.environ
    if env.get("CINEFORGE_COMFYUI_AUTOSTART"):
        out["auto_start"] = env["CINEFORGE_COMFYUI_AUTOSTART"].lower() in ("1", "true", "yes")
    if env.get("CINEFORGE_COMFYUI_DIR"):
        out["comfyui_dir"] = env["CINEFORGE_COMFYUI_DIR"]
    if env.get("CINEFORGE_COMFYUI_PYTHON"):
        out["python"] = env["CINEFORGE_COMFYUI_PYTHON"]
    return out


def save_settings(data: dict) -> dict:
    """Validate and store user settings (only known keys; paths must be absolute and exist)."""
    clean = {}
    for key in ("comfyui_dir", "python"):
        if key in data:
            v = data[key]
            if v in (None, ""):
                clean[key] = None
                continue
            p = Path(str(v)).expanduser()
            if not p.is_absolute():
                raise ValueError(f"{key}: give the full path.")
            if key == "comfyui_dir" and not (p / "main.py").is_file():
                raise ValueError("This folder does not contain ComfyUI's main.py.")
            if key == "python" and not p.is_file():
                raise ValueError("The Python executable was not found.")
            clean[key] = str(p)
    if "auto_start" in data:
        clean["auto_start"] = bool(data["auto_start"])
    if "conda_env" in data and data["conda_env"]:
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", str(data["conda_env"])):
            raise ValueError("conda_env: letters, digits, '.', '_' and '-' only.")
        clean["conda_env"] = str(data["conda_env"])
    if "startup_timeout_seconds" in data:
        t = int(data["startup_timeout_seconds"])
        if not 20 <= t <= 1800:
            raise ValueError("startup_timeout_seconds must be between 20 and 1800.")
        clean["startup_timeout_seconds"] = t
    try:
        current = json.loads(_settings_path().read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        current = {}
    current.update(clean)
    _settings_path().parent.mkdir(parents=True, exist_ok=True)
    _settings_path().write_text(json.dumps(current, indent=2), encoding="utf-8")
    return settings()


# ------------------------------------------------------------------ resolution

def address() -> tuple[str, int, str]:
    """(host, port, base_url) of the enabled comfyui provider; loopback only."""
    from app.ai.registry import get_config
    prov = next((p for p in get_config().providers if p.kind == "comfyui"), None)
    url = prov.base_url if prov else "http://127.0.0.1:8188"
    u = urlparse(url)
    host = u.hostname or "127.0.0.1"
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise ComfyUIStartError(f"ComfyUI is configured at {url}; Cinesaturn only starts ComfyUI on this computer.")
    return ("127.0.0.1" if host == "localhost" else host), (u.port or 8188), url.rstrip("/")


def comfyui_dir(s: dict | None = None) -> Path | None:
    s = s or settings()
    if s.get("comfyui_dir"):
        return Path(s["comfyui_dir"])
    if not cfg.FROZEN:
        p = cfg.BACKEND_DIR.parent / "ai-engine" / "ComfyUI"
        if (p / "main.py").is_file():
            return p
    return None


def _conda_roots() -> list[Path]:
    roots: list[Path] = []
    for var in ("CONDA_EXE", "_CONDA_EXE"):
        v = os.environ.get(var)
        if v:
            roots.append(Path(v).resolve().parent.parent)          # <root>\Scripts\conda.exe or <root>/bin/conda
    if os.environ.get("CONDA_PREFIX"):
        p = Path(os.environ["CONDA_PREFIX"])
        roots.append(p.parent.parent if p.parent.name == "envs" else p)
    home = Path.home()
    for base in (home, Path(os.environ.get("LOCALAPPDATA", home)), Path(os.environ.get("ProgramData", home))):
        for name in ("miniconda3", "anaconda3", "Miniconda3", "Anaconda3", "miniforge3", "mambaforge"):
            roots.append(base / name)
    seen, out = set(), []
    for r in roots:
        k = str(r).lower()
        if k not in seen:
            seen.add(k)
            out.append(r)
    return out


def _exe(env_dir: Path) -> Path:
    return env_dir / ("python.exe" if _IS_WIN else "bin/python")


def resolve_python(s: dict | None = None, folder: Path | None = None) -> tuple[Path | None, str]:
    """(python, how it was found). Never assumes the conda base environment."""
    s = s or settings()
    if s.get("python"):
        p = Path(s["python"])
        return (p if p.is_file() else None), "configured"
    folder = folder or comfyui_dir(s)
    if folder:
        for cand in (folder.parent / "python_embeded", folder / "venv", folder / ".venv"):
            exe = _exe(cand) if cand.name == "python_embeded" else cand / ("Scripts/python.exe" if _IS_WIN else "bin/python")
            if exe.is_file():
                return exe, f"{cand.name} next to ComfyUI"
    env_name = s.get("conda_env") or "cineforge-ai"
    for root in _conda_roots():
        exe = _exe(root / "envs" / env_name)
        if exe.is_file():
            return exe, f"conda environment '{env_name}'"
    return None, f"conda environment '{env_name}' not found"


def _child_env(python: Path) -> dict:
    """The environment a `conda activate` would give, without running conda (no shell, no activation scripts)."""
    env = dict(os.environ)
    prefix = python.parent if _IS_WIN else python.parent.parent
    if (prefix / "conda-meta").is_dir():
        extra = [prefix, prefix / "Library" / "mingw-w64" / "bin", prefix / "Library" / "usr" / "bin",
                 prefix / "Library" / "bin", prefix / "Scripts", prefix / "bin"] if _IS_WIN else [prefix / "bin"]
        env["PATH"] = os.pathsep.join([str(p) for p in extra if p.exists()] + [env.get("PATH", "")])
        env["CONDA_PREFIX"] = str(prefix)
        env["CONDA_DEFAULT_ENV"] = prefix.name
    for k in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "VIRTUAL_ENV"):
        env.pop(k, None)
    for k in [k for k in env if k.startswith("_PYI") or k.startswith("_MEI")]:   # PyInstaller bootloader variables
        env.pop(k, None)
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"})
    return env


# ------------------------------------------------------------------ probing

def probe(base_url: str | None = None, timeout: float = 2.0) -> dict | None:
    """ComfyUI's /system_stats when ComfyUI answers there, else None."""
    try:
        url = base_url or address()[2]
    except ComfyUIStartError:
        return None
    u = urlparse(url)
    if u.hostname in ("127.0.0.1", "localhost") and not _listening("127.0.0.1", u.port or 8188):
        return None                                   # nothing listens: answer at once
    try:
        r = httpx.get(f"{url}/system_stats", timeout=timeout)
        data = r.json() if r.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        return None
    return data if isinstance(data, dict) and "system" in data else None


def _listening(host: str, port: int, timeout: float = 0.3) -> bool:
    """True when something accepts connections on host:port. A loopback connection to a listener completes at once;
    a short time-out avoids the ~2 s that a refused connection takes on Windows (TCP retries on loopback)."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _log_path() -> Path:
    return cfg.DATA_DIR / "logs" / "comfyui.log"


def log_tail(lines: int = 15) -> str:
    try:
        with open(_log_path(), "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 16000))
            text = f.read().decode("utf-8", "replace")
    except OSError:
        return ""
    text = _ANSI.sub("", text).replace("\r", "\n")
    rows = [r for r in text.split("\n") if r.strip() and "it/s]" not in r and "s/it]" not in r]
    return "\n".join(rows[-lines:])[-2000:]


# ------------------------------------------------------------------ Windows job object

def _job_for(pid: int):
    """Assign the (suspended) child to a Job Object that kills the whole tree when its handle closes."""
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class IO_COUNTERS(ctypes.Structure):
        _fields_ = [(n, ctypes.c_ulonglong) for n in ("r", "w", "o", "rb", "wb", "ob")]

    class BASIC(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]

    class EXTENDED(ctypes.Structure):
        _fields_ = [("Basic", BASIC), ("Io", IO_COUNTERS), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.OpenProcess.restype = wintypes.HANDLE
    h = k32.OpenProcess(0x0100 | 0x0001 | 0x0800 | 0x1000, False, pid)  # SET_QUOTA|TERMINATE|SUSPEND_RESUME|QUERY_LIMITED
    job, ok = None, False
    try:
        job = k32.CreateJobObjectW(None, None)
        info = EXTENDED()
        info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        k32.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(info), ctypes.sizeof(info))
        ok = bool(k32.AssignProcessToJobObject(wintypes.HANDLE(job), wintypes.HANDLE(h)))
    finally:   # the child was created suspended: always let it run, job or not
        ctypes.WinDLL("ntdll").NtResumeProcess(wintypes.HANDLE(h))
        k32.CloseHandle(wintypes.HANDLE(h))
    if not ok:
        _log.warning("could not assign ComfyUI to a job object (error %s); it will be stopped by PID",
                     ctypes.get_last_error())
        if job:
            k32.CloseHandle(wintypes.HANDLE(job))
        return None
    return job


def _close_job(job, kill: bool) -> None:
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32")
    if kill:
        k32.TerminateJobObject(wintypes.HANDLE(job), 1)
    k32.CloseHandle(wintypes.HANDLE(job))


# ------------------------------------------------------------------ lifecycle

def _set(**kw) -> None:
    with _LOCK:
        _STATE.update(kw)
        _READY.notify_all()


def _owned_alive() -> bool:
    p = _PROC.get("proc")
    return bool(p) and p.poll() is None


def status(check: bool = True) -> dict:
    """Current state; with check=True the live endpoint decides online/offline (external instances included)."""
    s = settings()
    with _LOCK:
        st = dict(_STATE)
    try:
        _, port, url = address()
    except ComfyUIStartError as exc:
        return {**st, "state": OFFLINE, "detail": str(exc), "auto_start": s["auto_start"]}
    if check and st["state"] != STARTING:
        live = probe(url)
        if live:
            if st["state"] != ONLINE:
                _set(state=ONLINE, managed=_owned_alive(), detail="ComfyUI is online" + ("" if _owned_alive() else
                     " (started outside Cinesaturn; it is reused and never stopped by Cinesaturn)."), error=None,
                     version=(live.get("system") or {}).get("comfyui_version"))
        elif st["state"] == ONLINE:
            if _PROC.get("proc") is not None and not _owned_alive():
                code = _PROC["proc"].returncode
                _discard()
                _set(state=FAILED, managed=False, error=f"ComfyUI stopped unexpectedly (exit code {code}).",
                     detail="ComfyUI stopped unexpectedly.", log_tail=log_tail())
            else:
                _set(state=OFFLINE, managed=False, detail="ComfyUI is not running.")
        with _LOCK:
            st = dict(_STATE)
    folder = comfyui_dir(s)
    py, how = resolve_python(s, folder)
    st.update({"url": url, "port": port, "auto_start": s["auto_start"], "startup_timeout_seconds": s["startup_timeout_seconds"],
               "comfyui_dir": str(folder) if folder else None, "python": str(py) if py else None, "python_source": how,
               "pid": _PROC["proc"].pid if _owned_alive() else None, "log": str(_log_path())})
    return st


def _launch(timeout: float) -> None:
    """Runs in a background thread: launch the managed ComfyUI and wait for readiness."""
    try:
        host, port, url = address()
        s = settings()
        folder = comfyui_dir(s)
        if folder is None or not (folder / "main.py").is_file():
            raise ComfyUIStartError("The ComfyUI folder is not set. Choose it in Settings -> Image engine (the folder "
                                    "that contains main.py).")
        py, how = resolve_python(s, folder)
        if py is None:
            raise ComfyUIStartError(f"No Python environment for ComfyUI was found ({how}). Set the ComfyUI Python in "
                                    "Settings -> Image engine.")
        if _listening(host, port):
            raise ComfyUIStartError(f"Port {port} is in use by a program that is not ComfyUI. Close it or change the "
                                    "ComfyUI address in ai_providers.json.")
        _log_path().parent.mkdir(parents=True, exist_ok=True)
        if _log_path().exists():
            try:
                _log_path().replace(_log_path().with_name("comfyui.previous.log"))
            except OSError:
                pass                                  # still open elsewhere: append to it instead
        logf = open(_log_path(), "ab")
        flags = 0
        if _IS_WIN:
            flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP | 0x00000004  # CREATE_SUSPENDED
        args = [str(py), "main.py", "--listen", host, "--port", str(port), "--disable-auto-launch"]
        proc = subprocess.Popen(args, cwd=str(folder), env=_child_env(py), stdin=subprocess.DEVNULL, stdout=logf,
                                stderr=subprocess.STDOUT, creationflags=flags, start_new_session=not _IS_WIN)
        job = _job_for(proc.pid) if _IS_WIN else None
        with _LOCK:
            _PROC.update({"proc": proc, "job": job, "log": logf, "started": time.monotonic()})
        _set(state=STARTING, managed=True, pid=proc.pid, detail=f"Starting ComfyUI ({how})...", error=None,
             started_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
        _log.info("ComfyUI launched (pid %s, %s)", proc.pid, how)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise ComfyUIStartError(f"ComfyUI exited during start-up (exit code {proc.returncode}).")
            live = probe(url)
            if live:
                secs = time.monotonic() - _PROC["started"]
                _set(state=ONLINE, managed=True, detail=f"ComfyUI is online (started by Cinesaturn in {secs:.0f} s).",
                     error=None, startup_seconds=round(secs, 1), version=(live.get("system") or {}).get("comfyui_version"))
                _log.info("ComfyUI online after %.0f s", secs)
                return
            time.sleep(1.0)
        _stop_owned(reason="start-up timeout")
        raise ComfyUIStartError(f"ComfyUI did not become ready within {timeout:.0f} s.")
    except ComfyUIStartError as exc:
        _log.warning("ComfyUI start failed: %s", exc)
        _discard()
        _set(state=FAILED, managed=False, error=str(exc), detail=str(exc), log_tail=log_tail())
    except Exception as exc:  # pragma: no cover - reported in the UI, never raised into the app
        _log.exception("ComfyUI start failed")
        _discard()
        _set(state=FAILED, managed=False, error=f"ComfyUI could not be started: {exc}", detail=str(exc), log_tail=log_tail())


def _discard() -> None:
    """Forget a managed process that has ended (or failed to start): end its job, close its log."""
    with _LOCK:
        proc, job, logf = _PROC.get("proc"), _PROC.get("job"), _PROC.get("log")
        _PROC.clear()
    if proc is not None and proc.poll() is None:
        if job and _IS_WIN:
            _close_job(job, kill=True)
            job = None
        else:
            proc.kill()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            pass
    if job and _IS_WIN:
        _close_job(job, kill=True)
    if logf:
        logf.close()


def start(timeout: float | None = None, _from_autostart: bool = False) -> dict:
    """Start ComfyUI in the background unless it is online or already starting. Never blocks."""
    with _LOCK:
        if _STATE["state"] == STARTING and not _from_autostart:
            return dict(_STATE)
        try:
            url = address()[2]
        except ComfyUIStartError as exc:
            _set(state=FAILED, managed=False, error=str(exc), detail=str(exc))
            return dict(_STATE)
        live = probe(url)
        if live:
            _set(state=ONLINE, managed=_owned_alive(), error=None, version=(live.get("system") or {}).get("comfyui_version"),
                 detail="ComfyUI is online" + ("" if _owned_alive() else " (started outside Cinesaturn; reused, never stopped by Cinesaturn)."))
            return dict(_STATE)
        _set(state=STARTING, managed=True, detail="Starting ComfyUI...", error=None, log_tail=None)
    t = threading.Thread(target=_launch, args=(float(timeout or settings()["startup_timeout_seconds"]),),
                         name="comfyui-start", daemon=True)
    t.start()
    return dict(_STATE)


def autostart() -> None:
    """Called once at backend start-up. Never blocks (all checks run in a background thread) and never raises."""
    with _LOCK:
        if _STATE["state"] == STARTING:
            return
        _STATE.update(state=STARTING, managed=False, detail="Checking for ComfyUI...", error=None)
    threading.Thread(target=_autostart, name="comfyui-autostart", daemon=True).start()


def _autostart() -> None:
    try:
        s = settings()
        if not s["auto_start"]:
            _set(state=OFFLINE, detail="Automatic start is off (Settings -> Image engine).")
            status()
            return
        if comfyui_dir(s) is None and not probe():
            _set(state=OFFLINE, detail="ComfyUI is not set up: choose its folder in Settings -> Image engine.")
            return
        start(_from_autostart=True)
    except Exception as exc:  # pragma: no cover
        _log.warning("ComfyUI auto-start failed", exc_info=True)
        _set(state=FAILED, managed=False, error=f"ComfyUI could not be started: {exc}", detail=str(exc))


def ensure_ready(timeout: float | None = None) -> bool:
    """For GPU jobs: wait while ComfyUI is starting; start it (auto-start on) when it is offline or failed."""
    s = settings()
    timeout = float(timeout or s["startup_timeout_seconds"])
    if probe():
        status()
        return True
    with _LOCK:
        state = _STATE["state"]
    if state != STARTING:
        if not s["auto_start"] or comfyui_dir(s) is None:
            return False
        start(timeout)
    deadline = time.monotonic() + timeout + 5
    with _READY:
        while _STATE["state"] == STARTING and time.monotonic() < deadline:
            _READY.wait(timeout=1.0)
    return _STATE["state"] == ONLINE


def _stop_owned(reason: str, timeout: float = 20.0) -> dict:
    with _LOCK:
        proc, job, logf = _PROC.get("proc"), _PROC.get("job"), _PROC.get("log")
    if proc is None:
        return {"stopped": False, "reason": "not started by Cinesaturn"}
    if proc.poll() is None:
        try:   # finish politely: stop a running job and unload models before the process ends
            url = address()[2]
            httpx.post(f"{url}/interrupt", timeout=3)
            httpx.post(f"{url}/free", json={"unload_models": True, "free_memory": True}, timeout=3)
        except (httpx.HTTPError, ComfyUIStartError):
            pass
        if _IS_WIN:
            if job:
                _close_job(job, kill=True)
                job = None
            else:
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True,
                               creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            import signal
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass
        try:
            proc.wait(timeout)
        except subprocess.TimeoutExpired:
            if not _IS_WIN:
                import signal
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
            proc.kill()
            proc.wait(10)
    if job:
        _close_job(job, kill=False)
    if logf:
        logf.close()
    with _LOCK:
        _PROC.clear()
    _log.info("managed ComfyUI stopped (%s, exit %s)", reason, proc.returncode)
    return {"stopped": True, "exit_code": proc.returncode, "reason": reason}


def stop(reason: str = "requested") -> dict:
    """Stop ComfyUI only if Cinesaturn started it. An external ComfyUI is left running."""
    with _LOCK:
        managed = _PROC.get("proc") is not None
    if not managed:
        return {"stopped": False, "reason": "ComfyUI was not started by Cinesaturn; it is left running."}
    out = _stop_owned(reason)
    _set(state=OFFLINE, managed=False, detail="ComfyUI was stopped by Cinesaturn.", error=None, pid=None)
    return out


def shutdown() -> None:
    """Backend shutdown: stop the managed ComfyUI (if any). Never raises."""
    try:
        stop("Cinesaturn is closing")
    except Exception:  # pragma: no cover
        _log.warning("stopping ComfyUI failed", exc_info=True)


def _reset_for_tests() -> None:  # pragma: no cover - test helper
    for t in threading.enumerate():               # let a background start from an earlier test finish first
        if t.name.startswith("comfyui-") and t is not threading.current_thread():
            t.join(timeout=60)
    _discard()
    with _LOCK:
        _PROC.clear()
        _STATE.clear()
        _STATE.update({"state": OFFLINE, "managed": False, "detail": "Not started yet.", "error": None})
