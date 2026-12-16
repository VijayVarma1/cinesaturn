"""
Voice runtime: installation status and the single voice worker process.

The worker runs in the engine's isolated environment (<runtime dir>/envs/<env>) and serves one engine on
127.0.0.1 with a per-start token. Only one worker exists at a time. Stopping the worker is how the GPU
coordinator releases voice memory: a process that has exited holds no GPU memory.
"""
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from app.core.config import BACKEND_DIR
from app.core.logging import get_logger
from app.voice import registry, storage
from app.portability.process import NO_WINDOW as _NO_WINDOW   # 0 outside Windows

_log = get_logger("voice.runtime")
WORKER_SCRIPT = BACKEND_DIR / "voice_runtime" / "worker.py"
_LOCK = threading.RLock()
_WORKER: dict = {}


class RuntimeUnavailable(Exception):
    def __init__(self, message: str, status: int = 503, code: str = "voice_runtime_unavailable"):
        super().__init__(message)
        self.message, self.status, self.code = message, status, code


def env_python(env: str) -> Path | None:
    if env == "__backend__":
        return Path(sys.executable)
    root = storage.runtime_dir()
    if root is None:
        return None
    p = root / "envs" / env / ("python.exe" if os.name == "nt" else "bin/python")
    return p if p.exists() else None


def models_dir() -> Path | None:
    root = storage.runtime_dir()
    return root / "models" if root else None


def manifest() -> dict:
    m = models_dir()
    try:
        return json.loads((m / "manifest.json").read_text(encoding="utf-8")) if m else {}
    except (OSError, ValueError):
        return {}


def engine_status(e: dict) -> dict:
    py = env_python(e.get("env", ""))
    mf = manifest().get("models", {})
    need = e.get("model_repos", [])
    missing = [r for r in need if r not in mf]
    return {"id": e["id"], "label": e.get("label", e["id"]), "licence": e.get("licence"), "environment": bool(py),
            "models_missing": missing, "installed": bool(py) and not missing,
            "revisions": {r: mf[r]["revision"] for r in need if r in mf}, "cpu": bool(e.get("cpu")),
            "test_only": bool(e.get("test_only")), "languages": e.get("languages", {}),
            "measured": e.get("measured", {})}


def status() -> dict:
    root = storage.runtime_dir()
    info = {"runtime_dir": str(root) if root else None, "installed": False, "engines": [], "worker": worker_reading(),
            "data_dir": str(storage.data_dir()), "data_on_system_drive": storage.on_system_drive(storage.data_dir()),
            "runtime_on_system_drive": bool(root) and storage.on_system_drive(root)}
    if root and root.exists():
        try:
            info["runtime"] = json.loads((root / "runtime.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            info["runtime"] = None
        try:
            info["free_gb"] = round(shutil.disk_usage(root).free / 1024**3, 1)
        except OSError:
            pass
    info["engines"] = [engine_status(e) for e in registry.engines()]
    info["installed"] = any(e["installed"] for e in info["engines"] if not e["test_only"])
    # offer a language only when an engine validated for it is actually installed: without the runtime the studio
    # stays usable (profiles, consent, recordings, library) but no generation is offered that would only fail
    ready = {e["id"] for e in info["engines"] if e["installed"]}
    info["languages"] = {lang: row for lang, row in registry.offered_languages().items()
                         if any(eid in ready and st in registry.OFFERED for eid, st in row["engines"].items())}
    info["validated_languages"] = registry.offered_languages()
    return info


# ----------------------------------------------------------------- worker

def _request(path: str, body: dict | None = None, timeout: float = 600) -> dict:
    w = _WORKER
    if not w:
        raise RuntimeUnavailable("The voice engine is not running.")
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(f"http://127.0.0.1:{w['port']}{path}", data=data, method="GET" if body is None else "POST",
                                 headers={"X-Voice-Token": w["token"], "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read() or b"{}")
        except ValueError:
            detail = {}
        raise RuntimeUnavailable(detail.get("error") or f"Voice engine error {exc.code}", 502 if exc.code >= 500 else 422,
                                 detail.get("code") or "engine_error") from exc
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        raise RuntimeUnavailable(f"The voice engine did not answer: {exc}") from exc


def running() -> bool:
    p = _WORKER.get("proc")
    return bool(p) and p.poll() is None


def worker_reading() -> dict:
    if not running():
        return {"running": False}
    w = _WORKER
    out = {"running": True, "engine": w["engine"], "device": w["device"], "pid": w["proc"].pid, "started": w["started"]}
    try:
        h = _request("/health", timeout=5)
        out.update({"loaded": h.get("loaded"), "vram_reserved_bytes": h.get("vram_reserved_bytes", 0)})
    except RuntimeUnavailable:
        out["loaded"] = None
    return out


def ensure_worker(engine_id: str, device: str = "cuda") -> dict:
    """Start (or reuse) the worker for engine_id. The caller holds the GPU (coordinator) for cuda work."""
    with _LOCK:
        if running() and _WORKER["engine"] == engine_id and _WORKER["device"] == device:
            return _WORKER
        stop_worker()
        e = registry.engine(engine_id)
        if device == "cpu" and not e.get("cpu"):
            raise RuntimeUnavailable(f"{e.get('label', engine_id)} has no CPU mode.", 422, "cpu_unsupported")
        py = env_python(e.get("env", ""))
        models = models_dir() if not e.get("test_only") else storage.ensure_layout() / "Temporary"
        if py is None or models is None:
            raise RuntimeUnavailable("The voice runtime is not installed. Open Voice Studio -> Runtime to install it.")
        if not e.get("test_only"):
            missing = engine_status(e)["models_missing"]
            if missing:
                raise RuntimeUnavailable(f"Voice models missing: {', '.join(missing)}. Run the runtime installer.")
        tmp = storage.ensure_layout() / "Temporary"
        token = secrets.token_hex(24)
        tf = tmp / f"worker_{secrets.token_hex(6)}.token"
        tf.write_text(token, encoding="utf-8")
        env = dict(os.environ)
        root = storage.runtime_dir()
        if root:
            env.update({"HF_HOME": str(root / "cache" / "hf"), "TORCH_HOME": str(root / "cache" / "torch"),
                        "TRITON_CACHE_DIR": str(root / "cache" / "triton"), "TEMP": str(root / "tmp"),
                        "TMP": str(root / "tmp")})
        env.update({"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1",
                    "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})
        env.pop("PYTHONPATH", None)
        log = open(tmp / f"worker_{engine_id}.log", "ab")
        proc = subprocess.Popen([str(py), str(WORKER_SCRIPT), "--engine", engine_id, "--models", str(models),
                                 "--device", device, "--port", "0", "--token-file", str(tf), "--parent-pid", str(os.getpid())],
                                cwd=str(WORKER_SCRIPT.parent), env=env, stdout=log, stderr=log,
                                creationflags=_NO_WINDOW)
        port_file = tf.with_name(tf.name + ".port")
        deadline = time.monotonic() + 90
        while not port_file.exists():
            if proc.poll() is not None or time.monotonic() > deadline:
                proc.kill() if proc.poll() is None else None
                tf.unlink(missing_ok=True)
                raise RuntimeUnavailable("The voice engine did not start. See Temporary/worker_*.log in the voice folder.")
            time.sleep(0.2)
        port = int(port_file.read_text(encoding="utf-8").strip())
        tf.unlink(missing_ok=True)
        port_file.unlink(missing_ok=True)
        _WORKER.clear()
        _WORKER.update({"proc": proc, "port": port, "token": token, "engine": engine_id, "device": device,
                        "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "log": log, "prepared": {}})
        _log.info("voice worker started: %s on %s (pid %s)", engine_id, device, proc.pid)
        return _WORKER


def load(timeout: float = 600) -> dict:
    return _request("/load", {}, timeout=timeout)


def prepare(key: str, wav: Path, transcript: str, lang: str, sha: str) -> None:
    """Conditions the running engine on a reference; cached per worker start (key includes the file hash)."""
    if _WORKER.get("prepared", {}).get(key) == sha:
        return
    _request("/prepare_reference", {"key": key, "wav": str(wav), "transcript": transcript, "lang": lang}, timeout=600)
    _WORKER["prepared"][key] = sha


def generate(text: str, lang: str, key: str, settings: dict, out_wav: Path, timeout: float = 1800) -> dict:
    return _request("/generate", {"text": text, "lang": lang, "reference_key": key, "settings": settings,
                                  "out_wav": str(out_wav)}, timeout=timeout)


def stop_worker(timeout: float = 20) -> dict:
    """Stops the worker and waits for the process to exit. Returns what happened (for the GPU coordinator)."""
    with _LOCK:
        p = _WORKER.get("proc")
        if not p:
            return {"stopped": False, "was_running": False}
        if p.poll() is None:
            try:
                _request("/shutdown", {}, timeout=10)
            except RuntimeUnavailable:
                pass
            try:
                p.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait(timeout=10)
        try:
            _WORKER.get("log") and _WORKER["log"].close()
        except OSError:
            pass
        engine_id = _WORKER.get("engine")
        _WORKER.clear()
        _log.info("voice worker stopped: %s (exit %s)", engine_id, p.returncode)
        return {"stopped": True, "was_running": True, "engine": engine_id, "exit_code": p.returncode}
