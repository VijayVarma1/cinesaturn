"""System diagnostics (Phase 8, H-10): one read-only view of engines, GPU, disk and recent failures.

Reports states, versions and counts only -- never prompts, scripts, file contents or error text from user work.
"""

import shutil
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai import gpu
from app.ai.registry import AIRegistryError, get_config, get_provider
from app.ai.runtime import gpu_status
from app.core.config import DATA_DIR
from app.core.logging import LOG_FILE
from app.core.version import APP_VERSION
from app.editing import ffmpeg
from app.models.ai_job import GenerationJob
from app.models.editing import RenderJob
from app.models.project import utc_now

GB = 1024 ** 3
REQUIRED_KINDS = {"ollama", "comfyui", "renderer"}   # optional engines (Piper, SAPI, LM Studio) never raise a problem
LOG_TAIL_BYTES = 2 * 1024 * 1024


def _engines() -> list[dict]:
    out = []
    try:
        providers = [p for p in get_config().providers if p.enabled]
    except AIRegistryError:
        return [{"name": "AI configuration", "kind": "config", "status": "error", "version": None}]
    for p in providers:
        try:
            h = get_provider(p.id).health()
        except Exception as exc:  # noqa: BLE001 - a broken provider is a reading, not a crash
            h = {"status": "error", "detail": type(exc).__name__}
        out.append({"name": p.id, "kind": p.kind, "status": h.get("status", "unknown"), "version": h.get("version"),
                    "required": p.kind in REQUIRED_KINDS})
    tool = ffmpeg.discover()
    version = str(tool.get("version") or "")
    version = version.split()[2] if version.startswith("ffmpeg version ") and len(version.split()) > 2 else version or None
    out.append({"name": "ffmpeg", "kind": "renderer", "status": "online" if tool.get("available") else "offline",
                "version": version, "required": True})
    return out


def _gpu(db: Session) -> dict:
    state = gpu.current(db)
    card = (gpu_status() or [None])[0]
    return {"state": state["state"], "detail": state["detail"], "name": card and card["name"],
            "used_mib": card and card["memory_used_mib"], "total_mib": card and card["memory_total_mib"]}


def _disk() -> dict:
    root = DATA_DIR if DATA_DIR.exists() else DATA_DIR.parent
    usage = shutil.disk_usage(root)
    studio = 0
    for f in DATA_DIR.rglob("*") if DATA_DIR.exists() else []:
        try:
            if f.is_file():
                studio += f.stat().st_size
        except OSError:
            continue
    return {"free_gb": round(usage.free / GB, 1), "total_gb": round(usage.total / GB, 1),
            "studio_gb": round(studio / GB, 2), "low": usage.free < 20 * GB}


def _log_errors() -> int:
    """ERROR lines in the last part of the current log (rotation keeps the file small)."""
    try:
        with open(LOG_FILE, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - LOG_TAIL_BYTES))
            return sum(1 for line in f.read().decode("utf-8", "replace").splitlines() if " ERROR " in line)
    except OSError:
        return 0


def _recent(db: Session) -> dict:
    since = utc_now() - timedelta(hours=24)
    ai = db.scalar(select(func.count()).select_from(GenerationJob)
                   .where(GenerationJob.status == "failed", GenerationJob.created_at >= since)) or 0
    renders = db.scalar(select(func.count()).select_from(RenderJob)
                        .where(RenderJob.status == "failed", RenderJob.created_at >= since)) or 0
    return {"failed_jobs_24h": ai + renders, "failed_ai_jobs_24h": ai, "failed_renders_24h": renders,
            "log_errors": _log_errors(), "log_file": str(LOG_FILE)}


def report(db: Session) -> dict:
    engines, g, disk, recent = _engines(), _gpu(db), _disk(), _recent(db)
    problems = [f"{e['name']} is {e['status']}" for e in engines if e["status"] != "online" and e["kind"] in REQUIRED_KINDS]
    if disk["low"]:
        problems.append(f"Low disk space: {disk['free_gb']} GB free")
    if g["state"] == "recovery_required":
        problems.append(f"GPU coordinator: {g['state']}")
    if recent["failed_jobs_24h"]:
        problems.append(f"{recent['failed_jobs_24h']} failed job(s) in the last 24 hours")
    return {"version": APP_VERSION, "checked_at": utc_now().isoformat(), "status": "ok" if not problems else "attention",
            "problems": problems, "engines": engines, "gpu": g, "disk": disk, "recent": recent}
