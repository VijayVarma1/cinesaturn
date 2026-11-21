"""
GPU coordinator: one owner at a time, decided by live evidence.

States: idle -> text | image -> releasing -> idle; recovery_required on any doubt.

Rules
- The persisted state is only a hint. Every acquire() first reconciles it
  against live readings: Ollama's loaded models, ComfyUI's queue and the
  memory ComfyUI's process holds (torch_vram_total), plus nvidia-smi.
- A release counts as done only when the engine itself reports it holds
  nothing (Ollama: no loaded models; ComfyUI: empty queue and torch memory
  below a small threshold). An unload/free API response is never enough.
- Before an image job, ComfyUI's reported free VRAM must cover the
  checkpoint's requirement. Free memory is measured, never assumed from a
  fixed baseline (other applications use VRAM too).
- Timeouts, both engines holding memory, or not enough free VRAM ->
  recovery_required with the readings. Nothing acquires the GPU until a
  recover() call proves it is clean.
"""

import time
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.ai.base import ProviderError
from app.ai.registry import get_config, get_provider
from app.ai.runtime import gpu_status
from app.models.gpu_asset import GPU_IDLE, GPU_IMAGE, GPU_RECOVERY, GPU_RELEASING, GPU_TEXT, GpuState
from app.models.project import utc_now

MIB = 1024 * 1024
COMFY_HELD_THRESHOLD = 512 * MIB      # ComfyUI process holding less than this = released
VRAM_MARGIN = 1024 * MIB              # working margin above the model's own requirement
RELEASE_TIMEOUT_S = 45.0
POLL_S = 1.5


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
        "nvidia": gpus[0] if gpus else None,
        "at": utc_now().isoformat(),
    }


def _comfy_holds(r: dict) -> bool:
    c = r["comfy"]
    return bool(c.get("online") and (c.get("queue_running", 0) > 0 or c.get("torch_vram_total", 0) > COMFY_HELD_THRESHOLD))


def owner_from(r: dict) -> str:
    text, image = bool(r["ollama_loaded"]), _comfy_holds(r)
    if text and image:
        return GPU_RECOVERY
    return GPU_TEXT if text else GPU_IMAGE if image else GPU_IDLE


# -------------------------------------------------------------- persistence

def _row(db: Session) -> GpuState:
    row = db.get(GpuState, 1)
    if row is None:
        row = GpuState(id=1, state=GPU_IDLE, detail="", evidence={})
        db.add(row)
        db.commit()
    return row


def _set(db: Session, state: str, detail: str, evidence: dict) -> GpuState:
    row = _row(db)
    row.state, row.detail, row.evidence = state, detail[:2000], evidence
    db.commit()
    return row


def current(db: Session) -> dict:
    row = _row(db)
    return {"state": row.state, "detail": row.detail, "evidence": row.evidence, "updated_at": row.updated_at}


def reconcile(db: Session) -> GpuState:
    """Startup / on-demand: derive ownership from live readings. Never trusts the stored value alone."""
    row = _row(db)
    r = readings()
    live = owner_from(r)
    if row.state == GPU_RECOVERY and live != GPU_IDLE:
        return _set(db, GPU_RECOVERY, row.detail or "Recovery still required.", r)
    if live == GPU_RECOVERY:
        return _set(db, GPU_RECOVERY, "Ollama and ComfyUI both hold GPU memory.", r)
    if row.state == GPU_RECOVERY and live == GPU_IDLE:
        return _set(db, GPU_RECOVERY, row.detail or "Recovery required; confirm with Recover.", r)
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


def _release_image(db: Session, sleep=time.sleep, timeout=RELEASE_TIMEOUT_S) -> dict:
    _set(db, GPU_RELEASING, "Asking ComfyUI to unload models and free memory.", readings())
    for pid in _comfy_ids():
        get_provider(pid).free()
    ok, r = _wait_until(lambda x: not _comfy_holds(x), timeout, sleep)
    if not ok:
        held = r["comfy"].get("torch_vram_total", 0) / MIB
        _set(db, GPU_RECOVERY, f"ComfyUI still holds {held:.0f} MiB after {timeout:.0f}s "
                               f"(queue running: {r['comfy'].get('queue_running', 0)}).", r)
        raise GpuUnavailable("ComfyUI did not release the GPU.", GPU_RECOVERY)
    return r


def acquire(db: Session, engine: str, *, required_bytes: int = 0, sleep=time.sleep,
            timeout: float = RELEASE_TIMEOUT_S) -> dict:
    """
    Make `engine` ("text" or "image") the GPU owner. Call only while holding the
    process-wide GPU lock (app.ai.jobs.GPU_LOCK) so transitions never interleave.
    """
    target = GPU_TEXT if engine == "text" else GPU_IMAGE
    row = _row(db)
    if row.state == GPU_RECOVERY:
        raise GpuUnavailable(f"GPU needs recovery before use: {row.detail}", GPU_RECOVERY)

    r = readings()
    live = owner_from(r)
    if live == GPU_RECOVERY:
        _set(db, GPU_RECOVERY, "Ollama and ComfyUI both hold GPU memory.", r)
        raise GpuUnavailable("Both engines hold GPU memory; recovery required.", GPU_RECOVERY)

    if live not in (GPU_IDLE, target):
        r = _release_text(db, sleep, timeout) if live == GPU_TEXT else _release_image(db, sleep, timeout)

    if target == GPU_IMAGE and required_bytes:
        comfy = r["comfy"]
        if not comfy.get("online"):
            _set(db, GPU_IDLE, "ComfyUI is offline.", r)
            raise GpuUnavailable("ComfyUI is not running. Start it and try again.", GPU_IDLE)
        free = comfy.get("vram_free", 0)  # ComfyUI's figure already includes its reusable torch cache
        need = required_bytes + VRAM_MARGIN
        if live != GPU_IMAGE and free < need:
            _set(db, GPU_RECOVERY, f"Not enough free VRAM for the image model: {free / MIB:.0f} MiB free, "
                                   f"{need / MIB:.0f} MiB needed. Close other GPU applications, then Recover.", r)
            raise GpuUnavailable("Not enough free VRAM for image generation.", GPU_RECOVERY)

    _set(db, target, f"{'Ollama' if target == GPU_TEXT else 'ComfyUI'} owns the GPU.", r)
    return r


def release(db: Session, sleep=time.sleep, timeout: float = RELEASE_TIMEOUT_S) -> dict:
    """Release whichever engine holds the GPU and confirm it."""
    r = readings()
    live = owner_from(r)
    if live in (GPU_TEXT, GPU_RECOVERY) and r["ollama_loaded"]:
        r = _release_text(db, sleep, timeout)
    if _comfy_holds(r):
        r = _release_image(db, sleep, timeout)
    _set(db, GPU_IDLE, "Released and confirmed: no engine holds GPU memory.", r)
    return r


def recover(db: Session, sleep=time.sleep, timeout: float = RELEASE_TIMEOUT_S) -> dict:
    """Explicit recovery: release everything; only a confirmed clean reading returns the GPU to idle."""
    row = _row(db)
    row.state = GPU_RELEASING
    db.commit()
    return release(db, sleep, timeout)
