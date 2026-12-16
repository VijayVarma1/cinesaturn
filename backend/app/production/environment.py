"""Operating mode, storage locations and network policy (Phase 9).

Standard Mode runs on any Windows laptop (CPU only). GPU Production Mode is used only when a suitable NVIDIA GPU is
detected. Nothing here changes the shared engines: it reports what is available and why, so the UI can say which
operations need an optional local runtime. Read-only apart from tiny write probes in temporary files.
"""

import os
import shutil
import tempfile
from pathlib import Path

from app.ai.registry import AIRegistryError, get_config, get_provider
from app.ai.runtime import gpu_status
from app.core import config
from app.core.config import BACKUP_DIR, CONFIG_DIR, DATA_DIR, DATABASE_URL
from app.editing import ffmpeg

MIN_GPU_VRAM_MIB = 8000          # SDXL image generation with IP-Adapter needs ~7 GB
LOW_SPACE_GB = 20
GB = 1024 ** 3


def _health(kind: str) -> dict:
    try:
        cfg = get_config()
    except AIRegistryError as exc:
        return {"status": "error", "detail": str(exc)[:200]}
    for p in cfg.providers:
        if p.enabled and p.kind == kind:
            try:
                return get_provider(p.id).health()
            except Exception as exc:  # noqa: BLE001 - a broken provider is a reading, not a crash
                return {"status": "error", "detail": type(exc).__name__}
    return {"status": "not_configured"}


def gpu_reading() -> dict:
    cards = gpu_status() or []
    best = max(cards, key=lambda c: c.get("memory_total_mib") or 0, default=None)
    if best is None:
        return {"present": False, "reason": "No NVIDIA GPU detected (nvidia-smi not found or no device)."}
    total = best.get("memory_total_mib") or 0
    ok = total >= MIN_GPU_VRAM_MIB
    return {"present": True, "name": best["name"], "total_mib": total, "used_mib": best.get("memory_used_mib"),
            "suitable": ok, "reason": None if ok else f"{total} MiB VRAM; GPU Production Mode needs {MIN_GPU_VRAM_MIB} MiB."}


def operating_mode() -> dict:
    configured = config.OPERATING_MODE if config.OPERATING_MODE in ("auto", "standard", "gpu") else "auto"
    gpu = gpu_reading()
    if configured == "standard":
        effective, reason = "standard", "Standard Mode selected in settings."
    elif gpu.get("suitable"):
        effective, reason = "gpu", f"{gpu['name']} with {gpu['total_mib']} MiB detected."
    else:
        effective = "standard"
        reason = ("GPU Production Mode was requested but is not available: " if configured == "gpu" else "") + gpu["reason"]
    text, image = _health("ollama"), _health("comfyui")
    sapi, piper = _health("windows_sapi"), _health("piper")
    tool = ffmpeg.discover()
    text_ok, image_ok = text.get("status") == "online", image.get("status") == "online"
    speech_ok = "online" in (sapi.get("status"), piper.get("status"))
    render_ok = bool(tool.get("available"))
    image_allowed = image_ok and configured != "standard"

    def cap(feature, available, needs, why_not=""):
        return {"feature": feature, "available": available, "needs": needs, "reason": None if available else why_not}

    always = "built in"
    caps = [
        cap("Projects, workflows, approvals, asset library", True, always),
        cap("Document ingestion (PDF, DOCX)", True, always),
        cap("Creative brief, storyboard editing, timelines", True, always),
        cap("AI Director, screenplay, storyboard generation", text_ok, "local text runtime (Ollama)",
            "Ollama is not running or not installed."),
        cap("Image generation", image_allowed, "GPU Production Mode + ComfyUI",
            "Standard Mode is selected." if configured == "standard" else "ComfyUI is not running or not installed."),
        _video_capability(cap, image_allowed, configured),
        cap("Text cards", True, always),
        cap("Narration (speech synthesis)", speech_ok, "Windows SAPI (built into Windows) or Piper",
            "No speech engine is available."),
        cap("Subtitles", True, always),
        cap("Editing, rendering, QA, export", render_ok, "FFmpeg (approved copy, not bundled)",
            "FFmpeg was not found: install an approved copy and set its path in Settings."),
        cap("Backup and restore", True, always),
    ]
    return {"configured": configured, "effective": effective, "reason": reason, "gpu": gpu, "offline": config.OFFLINE,
            "capabilities": caps}


def _video_capability(cap, image_allowed: bool, configured: str) -> dict:
    """Animated video (Phase 11): GPU Production Mode, ComfyUI and the Wan 2.2 models in ComfyUI."""
    needs = "GPU Production Mode + ComfyUI + Wan 2.2 video models (download-video-models.ps1)"
    if not image_allowed:
        return cap("Animated video (movement, lip sync)", False, needs,
                   "Standard Mode is selected." if configured == "standard" else "ComfyUI is not running or not installed.")
    from app.video.service import support

    reason = support("movement")
    return cap("Animated video (movement, lip sync)", reason is None, needs, reason or "")


PROBE_NAME = ".cineforge_write_check"


def _writable(folder: Path) -> bool:
    """Writable means Cinesaturn can create and write a file there. One fixed, tiny probe file is overwritten each
    time and never deleted, so the check leaves no clutter and needs no delete permission."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / PROBE_NAME).write_bytes(b"ok")
        return True
    except OSError:
        return False


def _location(label: str, path: Path, holds: str) -> dict:
    existing = path if path.exists() else next((p for p in path.parents if p.exists()), None)
    usage = shutil.disk_usage(existing) if existing else None
    system_drive = os.environ.get("SystemDrive", "").upper()
    drive = path.drive.upper() if path.drive else ""
    out = {"label": label, "path": str(path), "holds": holds, "exists": path.exists(), "writable": _writable(path),
           "free_gb": round(usage.free / GB, 1) if usage else None, "total_gb": round(usage.total / GB, 1) if usage else None,
           "on_system_drive": bool(system_drive) and drive == system_drive, "warnings": []}
    if usage and usage.free < LOW_SPACE_GB * GB:
        out["warnings"].append(f"Less than {LOW_SPACE_GB} GB free.")
    if not out["writable"]:
        out["warnings"].append("Not writable.")
    return out


def storage_paths() -> dict:
    db = Path(DATABASE_URL.removeprefix("sqlite:///")) if DATABASE_URL.startswith("sqlite:///") else None
    models = os.environ.get("CINEFORGE_MODELS_DIR")
    items = [
        _location("Projects and media", DATA_DIR, "images, audio, renders, documents, logs"),
        _location("Backups", BACKUP_DIR, "pre-upgrade database backups, studio backups, upgrade reports"),
        _location("Settings", CONFIG_DIR, "ai_providers.json, render.json, audio.json"),
        _location("Temporary files", Path(tempfile.gettempdir()), "short-lived processing files"),
    ]
    if db is not None:
        items.insert(1, {**_location("Database", db.parent, "cineforge.db (SQLite)"), "file": str(db)})
    if models:
        items.append(_location("Models (optional runtimes)", Path(models), "Piper voices; Ollama/ComfyUI keep their own"))
    if any(i["label"] == "Projects and media" and i["on_system_drive"] for i in items):
        items[0]["warnings"].append("Media is on the system drive; large projects may fill it. Relocation is supported.")
    return {"root": config.STORAGE_ROOT or None, "frozen": config.FROZEN, "locations": items}


def network_policy() -> dict:
    """Every outbound destination the application may contact, and why. No telemetry exists."""
    entries = []
    try:
        cfg = get_config()
        allow_remote = cfg.allow_remote_providers
        for p in cfg.providers:
            entries.append({"name": p.id, "kind": p.kind, "address": p.base_url, "locality": p.locality,
                            "enabled": p.enabled, "purpose": p.description or "AI runtime"})
    except AIRegistryError as exc:
        allow_remote = False
        entries.append({"name": "AI configuration", "kind": "error", "address": None, "locality": "local",
                        "enabled": False, "purpose": str(exc)[:200]})
    remote = [e for e in entries if e["locality"] == "remote" and e["enabled"]]
    return {"offline_mode": config.OFFLINE, "allow_remote_providers": allow_remote and not config.OFFLINE,
            "remote_enabled": len(remote), "telemetry": "none", "updates": "none (no automatic update checks)",
            "frontend_external_resources": "none (fonts are bundled)", "connections": entries,
            "summary": "All enabled connections are on this computer." if not remote
            else f"{len(remote)} remote provider(s) enabled by explicit configuration."}
