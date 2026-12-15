"""
GPU coordinator: one owner at a time, decided by live evidence.

States: idle -> text | image | voice -> releasing -> idle; recovery_required on any doubt.

Rules
- The persisted state is only a hint. Every acquire() reconciles it against live
  readings: Ollama's loaded models, ComfyUI's queue and device free VRAM, nvidia-smi.
- An unload/free API response is never proof of release.
  * Ollama: released when /api/ps lists no loaded models.
  * ComfyUI: released when the device's measured free VRAM returns to the level
    recorded just before ComfyUI took the GPU ("baseline"), or - when no baseline
    exists (ComfyUI used outside Cinesaturn) - when free VRAM has settled after /free
    and the queue is empty.
- ComfyUI's torch_vram_total is NOT a reliable ownership signal: with the
  cudaMallocAsync allocator (ComfyUI's default on this machine) it reports ~32 MiB
  while a 7 GB checkpoint is loaded (found in Sprint 5 live verification). Ownership
  is therefore also recorded: a stored baseline means ComfyUI is assumed to hold
  memory until a measured release clears it. This survives restarts.
- Before an image job, measured free VRAM must cover the checkpoint + margin.
- Voice: the Voice Studio worker is a separate process. It is released by stopping that process and
  confirming it exited (an exited process holds no GPU memory - the same rule as an exited ComfyUI).
- Timeouts, two engines holding memory, or not enough free VRAM ->
  recovery_required with the readings. Nothing acquires the GPU until recover().
"""

import time
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.ai.base import ProviderError
from app.ai.registry import get_config, get_provider
from app.ai.runtime import gpu_status
from app.models.gpu_asset import GPU_IDLE, GPU_IMAGE, GPU_RECOVERY, GPU_RELEASING, GPU_TEXT, GPU_VOICE, GpuState
from app.models.project import utc_now

MIB = 1024 * 1024
COMFY_HELD_THRESHOLD = 512 * MIB      # torch counter above this = holding (default allocator only)
VRAM_MARGIN = 1024 * MIB              # working margin above the model's own requirement
RETURN_TOLERANCE = 1024 * MIB         # free VRAM within this of the baseline = memory returned
SETTLE_DELTA = 128 * MIB              # consecutive readings closer than this = settled
RELEASE_TIMEOUT_S = 45.0
POLL_S = 1.5
BASELINE = "comfy_baseline_free"
_KEEP = object()


class GpuUnavailable(Exception):
    def __init__(self, message: str, state: str):
        super().__init__(message)
        self.message = message
        self.state = state


# -------------------------------------------------------------- live readings

def _ollama_ids() -> list[str]:
    return [p.id for p in get_config().providers if p.enabled and p.kind == "ollama"]


def _comfy_ids() -> list[str]:
    return [p.id for p in get_config().providers if p.enabled and p.kind == "comfyui"]


def readings() -> dict:
    """Ask every engine what it actually holds. Unreachable engines hold nothing."""
    ollama_loaded, comfy = [], {"online": False}
    for pid in _ollama_ids():
        try:
            ollama_loaded += [m["name"] for m in get_provider(pid).loaded_models()]
        except ProviderError:
            pass
    for pid in _comfy_ids():
        status = get_provider(pid).gpu_reading()
        if status.get("online"):
            comfy = status
    gpus = gpu_status()
    return {
        "ollama_loaded": ollama_loaded,
        "comfy": comfy,
        "voice": _voice_reading(),
        "nvidia": gpus[0] if gpus else None,
        "at": utc_now().isoformat(),
    }


def _voice_reading() -> dict:
    try:
        from app.voice.runtime import worker_reading
        return worker_reading()
    except Exception:  # the voice runtime is optional; a failure to read it never blocks the coordinator
        return {"running": False}


def _voice_holds(r: dict) -> bool:
    v = r.get("voice") or {}
    return bool(v.get("running")) and v.get("device", "cuda") == "cuda"


def device_free(r: dict) -> int | None:
    """Measured free VRAM on the card (bytes): ComfyUI's CUDA reading, else nvidia-smi."""
    c = r["comfy"]
    if c.get("online") and c.get("vram_total"):
        return int(c.get("vram_free", 0))
    n = r.get("nvidia")
    if n and n.get("memory_total_mib") is not None and n.get("memory_used_mib") is not None:
        return int((n["memory_total_mib"] - n["memory_used_mib"]) * MIB)
    return None


def _comfy_holds(r: dict, recorded: bool = False) -> bool:
    c = r["comfy"]
    if not c.get("online"):
        return False  # process gone -> its memory is gone
    return bool(recorded or c.get("queue_running", 0) > 0 or c.get("torch_vram_total", 0) > COMFY_HELD_THRESHOLD)


def holders_text(r: dict, recorded: bool = False) -> str:
    names = [n for n, held in (("Ollama", bool(r["ollama_loaded"])), ("ComfyUI", _comfy_holds(r, recorded)),
                               ("the voice engine", _voice_holds(r))) if held]
    return (" and ".join(names) + (" both hold" if len(names) == 2 else " all hold")) + " GPU memory."


def owner_from(r: dict, recorded: bool = False) -> str:
    text, image, voice = bool(r["ollama_loaded"]), _comfy_holds(r, recorded), _voice_holds(r)
    if text + image + voice > 1:
        return GPU_RECOVERY
    return GPU_TEXT if text else GPU_IMAGE if image else GPU_VOICE if voice else GPU_IDLE


# -------------------------------------------------------------- persistence

def _row(db: Session) -> GpuState:
    row = db.get(GpuState, 1)
    if row is None:
        row = GpuState(id=1, state=GPU_IDLE, detail="", evidence={})
        db.add(row)
        db.commit()
    return row


def _baseline(row: GpuState) -> int | None:
    value = (row.evidence or {}).get(BASELINE)
    return int(value) if value is not None else None


def _set(db: Session, state: str, detail: str, evidence: dict, baseline=_KEEP) -> GpuState:
    """Persist state. The ComfyUI baseline survives only while ComfyUI may hold memory."""
    row = _row(db)
    keep = _baseline(row) if baseline is _KEEP else baseline
    if state in (GPU_IDLE, GPU_TEXT) and baseline is _KEEP:
        keep = None
    row.state, row.detail = state, detail[:2000]
    row.evidence = {**evidence, BASELINE: keep} if keep is not None else dict(evidence)
    db.commit()
    return row


def current(db: Session) -> dict:
    row = _row(db)
    return {"state": row.state, "detail": row.detail, "evidence": row.evidence, "updated_at": row.updated_at}


def reconcile(db: Session) -> GpuState:
    """Startup / on-demand: derive ownership from live readings plus the recorded ComfyUI baseline."""
    row = _row(db)
    r = readings()
    recorded = _baseline(row) is not None
    if recorded and not r["comfy"].get("online"):
        recorded = False  # ComfyUI exited: its memory went with it
        row = _set(db, row.state, row.detail, r, baseline=None)
    live = owner_from(r, recorded)
    if row.state == GPU_RECOVERY:
        return _set(db, GPU_RECOVERY, row.detail or "Recovery required; confirm with Recover.", r)
    if live == GPU_RECOVERY:
        return _set(db, GPU_RECOVERY, holders_text(r, recorded), r)
    return _set(db, live, f"Reconciled from live readings: {live}.", r)


# -------------------------------------------------------------- release / acquire

def _wait_until(predicate: Callable[[dict], bool], timeout: float, sleep=time.sleep) -> tuple[bool, dict]:
    deadline = time.monotonic() + timeout
    r = readings()
    while not predicate(r):
        if time.monotonic() >= deadline:
            return False, r
        sleep(POLL_S)
        r = readings()
    return True, r


def _release_text(db: Session, sleep=time.sleep, timeout=RELEASE_TIMEOUT_S) -> dict:
    _set(db, GPU_RELEASING, "Unloading Ollama models.", readings())
    for pid in _ollama_ids():
        try:
            get_provider(pid).unload()
        except ProviderError:
            pass
    ok, r = _wait_until(lambda x: not x["ollama_loaded"], timeout, sleep)
    if not ok:
        _set(db, GPU_RECOVERY, f"Ollama still reports loaded models after {timeout:.0f}s: {r['ollama_loaded']}", r)
        raise GpuUnavailable("Ollama did not release the GPU.", GPU_RECOVERY)
    return r


def _release_image(db: Session, sleep=time.sleep, timeout=RELEASE_TIMEOUT_S, *, settle_only=False) -> dict:
    """
    Send ComfyUI /free, then prove the memory came back by measurement.
    settle_only (explicit Recover): accept a settled reading even below the baseline,
    because other applications may legitimately have taken memory meanwhile.
    """
    row = _row(db)
    baseline = None if settle_only else _baseline(row)
    before = readings()
    if not before["comfy"].get("online"):
        _set(db, GPU_RELEASING, "ComfyUI is not running; nothing to release.", before, baseline=None)
        return before
    _set(db, GPU_RELEASING, "Asking ComfyUI to unload models and free memory.", before)
    for pid in _comfy_ids():
        get_provider(pid).free()

    previous: list[int | None] = [None]

    def released(x: dict) -> bool:
        c = x["comfy"]
        if not c.get("online"):
            return True
        if c.get("queue_running", 0) > 0 or c.get("torch_vram_total", 0) > COMFY_HELD_THRESHOLD:
            return False
        free = int(c.get("vram_free", 0))
        if baseline is not None:
            return free >= baseline - RETURN_TOLERANCE
        settled = previous[0] is not None and abs(free - previous[0]) < SETTLE_DELTA
        previous[0] = free
        return settled

    ok, r = _wait_until(released, timeout, sleep)
    free_before, free_after = device_free(before) or 0, device_free(r) or 0
    if not ok:
        expected = f", expected at least {(baseline - RETURN_TOLERANCE) / MIB:.0f} MiB (free before it loaded)" if baseline else ""
        _set(db, GPU_RECOVERY, f"ComfyUI did not release GPU memory within {timeout:.0f}s: "
                               f"{free_after / MIB:.0f} MiB free{expected}.", r)
        raise GpuUnavailable("ComfyUI did not release the GPU.", GPU_RECOVERY)
    _set(db, GPU_RELEASING, f"ComfyUI released {(free_after - free_before) / MIB:.0f} MiB "
                            f"({free_after / MIB:.0f} MiB free, measured).", r, baseline=None)
    return r


def _release_voice(db: Session, sleep=time.sleep, timeout=RELEASE_TIMEOUT_S) -> dict:
    """Stop the voice worker and confirm the process exited (its memory went with it)."""
    from app.voice.runtime import stop_worker
    _set(db, GPU_RELEASING, "Stopping the voice engine.", readings())
    result = stop_worker(timeout=min(timeout, 30))
    ok, r = _wait_until(lambda x: not (x.get("voice") or {}).get("running"), timeout, sleep)
    if not ok:
        _set(db, GPU_RECOVERY, f"The voice engine did not stop within {timeout:.0f}s.", r)
        raise GpuUnavailable("The voice engine did not release the GPU.", GPU_RECOVERY)
    _set(db, GPU_RELEASING, f"Voice engine stopped (exit {result.get('exit_code')}); "
                            f"{(device_free(r) or 0) / MIB:.0f} MiB free, measured.", r)
    return r


def acquire(db: Session, engine: str, *, required_bytes: int = 0, sleep=time.sleep,
            timeout: float = RELEASE_TIMEOUT_S) -> dict:
    """
    Make `engine` ("text", "image" or "voice") the GPU owner. Call only while holding the
    process-wide GPU lock (app.ai.jobs.GPU_LOCK) so transitions never interleave.
    """
    target = {"text": GPU_TEXT, "image": GPU_IMAGE, "voice": GPU_VOICE}[engine]
    row = _row(db)
    if row.state == GPU_RECOVERY:
        raise GpuUnavailable(f"GPU needs recovery before use: {row.detail}", GPU_RECOVERY)

    r = readings()
    recorded = _baseline(row) is not None
    live = owner_from(r, recorded)
    if live == GPU_RECOVERY:
        _set(db, GPU_RECOVERY, holders_text(r, recorded), r)
        raise GpuUnavailable(holders_text(r, recorded) + " Recovery required.", GPU_RECOVERY)

    if target != GPU_VOICE and _voice_holds(r):
        r = _release_voice(db, sleep, timeout)
        live = owner_from(r, recorded)

    if target == GPU_VOICE:
        if live == GPU_VOICE:  # the voice engine already runs and holds its memory (measured free VRAM excludes it)
            _set(db, GPU_VOICE, "The voice engine owns the GPU.", r, baseline=None)
            return r
        if live == GPU_TEXT:
            r = _release_text(db, sleep, timeout)
        if r["comfy"].get("online"):
            r = _release_image(db, sleep, timeout)  # ComfyUI may hold memory without saying so: free and measure
        free = device_free(r)
        need = required_bytes + VRAM_MARGIN
        if required_bytes and free is not None and free < need:
            _set(db, GPU_RECOVERY, f"Not enough free VRAM for the voice engine: {free / MIB:.0f} MiB free, "
                                   f"{need / MIB:.0f} MiB needed. Close other GPU applications, then Recover.", r)
            raise GpuUnavailable("Not enough free VRAM for the voice engine.", GPU_RECOVERY)
        _set(db, GPU_VOICE, "The voice engine owns the GPU.", r, baseline=None)
        return r

    if target == GPU_TEXT:
        # ComfyUI may hold memory without saying so (cudaMallocAsync, or a workflow run from
        # its own UI). Whenever Ollama is not already the owner, free ComfyUI and measure.
        if r["comfy"].get("online") and not r["ollama_loaded"]:
            r = _release_image(db, sleep, timeout)
        _set(db, GPU_TEXT, "Ollama owns the GPU.", r)
        return r

    if live == GPU_TEXT:
        r = _release_text(db, sleep, timeout)
    comfy = r["comfy"]
    from app.ai import comfyui_runtime
    if required_bytes and not comfy.get("online"):
        if comfyui_runtime.ensure_ready():   # starting, or offline with auto-start on: wait for it
            r = readings()
            comfy = r["comfy"]
    if required_bytes and not comfy.get("online"):
        _set(db, GPU_IDLE, "ComfyUI is offline.", r)
        st = comfyui_runtime.status(check=False)
        why = st.get("error") or "Start it (Settings -> Image engine) and try again."
        raise GpuUnavailable(f"ComfyUI is not running. {why}", GPU_IDLE)
    if live == GPU_IMAGE:
        _set(db, GPU_IMAGE, "ComfyUI owns the GPU.", r)
        return r
    free = device_free(r) or 0
    need = required_bytes + VRAM_MARGIN
    if required_bytes and free < need:
        _set(db, GPU_RECOVERY, f"Not enough free VRAM for the image model: {free / MIB:.0f} MiB free, "
                               f"{need / MIB:.0f} MiB needed. Close other GPU applications, then Recover.", r)
        raise GpuUnavailable("Not enough free VRAM for image generation.", GPU_RECOVERY)
    # Record free VRAM before ComfyUI loads anything: the release must give it back.
    _set(db, GPU_IMAGE, f"ComfyUI owns the GPU ({free / MIB:.0f} MiB free before loading).", r,
         baseline=free if comfy.get("online") else None)
    return r


def release(db: Session, sleep=time.sleep, timeout: float = RELEASE_TIMEOUT_S, *, settle_only=False) -> dict:
    """Release whichever engine holds the GPU and confirm each by measurement."""
    r = readings()
    if _voice_holds(r):
        r = _release_voice(db, sleep, timeout)
    if r["ollama_loaded"]:
        r = _release_text(db, sleep, timeout)
    if r["comfy"].get("online"):
        r = _release_image(db, sleep, timeout, settle_only=settle_only)
    detail = _row(db).detail
    _set(db, GPU_IDLE, f"Released and confirmed. {detail}" if detail.startswith("ComfyUI released") else
         "Released and confirmed: no engine holds GPU memory.", r, baseline=None)
    return r


def recover(db: Session, sleep=time.sleep, timeout: float = RELEASE_TIMEOUT_S) -> dict:
    """Explicit recovery: release everything; a settled measured reading returns the GPU to idle."""
    row = _row(db)
    row.state = GPU_RELEASING
    db.commit()
    return release(db, sleep, timeout, settle_only=True)
