"""Notification centre: things that need the person's attention, derived from real records in the local database.

Sources (nothing is invented; every notification points at an existing record):
* pending human approvals per active project (the same rules as the Production overview);
* AI jobs that completed or failed, grouped per project, task and day so a batch of shots is one notification;
* completed and failed renders;
* runtime problems the app already detects: ComfyUI stopped unexpectedly, FFmpeg missing, low disk space.

Routine background work is left out: automatic image checks that succeed and diagnostics. Archived projects
produce no notifications. Each notification has a stable id built from the event itself, so the same event never
appears twice. Read state is kept in <settings folder>/notifications_state.json and survives restarts.
"""
from __future__ import annotations

import json
import os
import shutil
import threading
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import CONFIG_DIR, DATA_DIR
from app.models import GenerationJob, Project
from app.models.editing import RenderJob
from app.models.project import utc_now

STATE_FILE = "notifications_state.json"
WINDOW_DAYS = 14                 # jobs and renders older than this are history, not news
MAX_ITEMS = 60
MAX_READ_IDS = 2000
LOW_SPACE_BYTES = 10 * 1024**3   # same threshold as the studio storage report
ROUTINE_SUCCESS = {"image_understanding", "diagnostic", "text_embedding"}   # automatic; success needs no action
NO_NOTICE = {"diagnostic"}
TASK_LABELS = {
    "creative_concept": "Concepts", "production_plan": "Production plan", "screenplay": "Screenplay scenes",
    "storyboard": "Storyboard scenes", "visual_identity": "Visual identities", "storyboard_image": "Storyboard images",
    "image_understanding": "Automatic image checks", "shot_video": "Shot videos", "shot_lipsync": "Lip-sync clips",
    "speech": "Narration and dialogue", "voice_generation": "Voice Studio speech", "voice_studio": "Voice Studio",
    "piper": "Piper speech", "lfi_evidence": "Investigation evidence", "lfi_narrative": "Investigation narrative",
}
TASK_PAGES = {
    "creative_concept": "ai-director", "production_plan": "ai-director", "screenplay": "screenplay",
    "storyboard": "storyboard", "visual_identity": "storyboard", "storyboard_image": "images",
    "image_understanding": "images", "shot_video": "video", "shot_lipsync": "video", "speech": "audio",
    "voice_generation": "voice", "voice_studio": "voice", "piper": "audio", "lfi_evidence": "lfi",
    "lfi_narrative": "lfi",
}
APPROVAL_PAGES = {"image": "images", "video": "video", "audio": "audio", "timeline": "editing", "final": "editing",
                  "audiomix": "audio"}
_LOCK = threading.Lock()


def _iso(dt) -> str | None:
    if dt is None:
        return None
    return dt.isoformat() if dt.tzinfo else dt.isoformat() + "Z"


def _state_path() -> Path:
    return Path(CONFIG_DIR) / STATE_FILE


def load_state() -> dict:
    try:
        data = json.loads(_state_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) and isinstance(data.get("read"), dict) else {"read": {}}
    except (OSError, ValueError):
        return {"read": {}}


def _save_state(state: dict) -> None:
    read = state["read"]
    if len(read) > MAX_READ_IDS:                       # keep the most recent marks only
        state["read"] = dict(sorted(read.items(), key=lambda kv: kv[1])[-MAX_READ_IDS:])
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def mark_read(ids: list[str]) -> int:
    now = _iso(utc_now())
    with _LOCK:
        state = load_state()
        for i in ids:
            if isinstance(i, str) and i:
                state["read"].setdefault(i, now)
        _save_state(state)
    return len(ids)


def _system(items: list[dict]) -> None:
    from app.ai import comfyui_runtime
    from app.editing import ffmpeg

    try:
        st = comfyui_runtime.status(check=False)
        if st.get("state") == comfyui_runtime.FAILED and st.get("error"):
            items.append({"id": f"system:comfyui-failed:{st.get('started_at') or st['error'][:60]}", "category": "system",
                          "severity": "error", "title": "ComfyUI needs attention", "detail": st["error"],
                          "at": None, "target": {"page": "settings", "project_id": None}})
    except Exception:  # noqa: BLE001 - a broken probe is not a notification
        pass
    try:
        if not ffmpeg.discover().get("available"):
            items.append({"id": "system:ffmpeg-missing", "category": "system", "severity": "warning",
                          "title": "FFmpeg was not found", "detail": "Editing, rendering and audio mixing need FFmpeg. "
                          "Install it or set its location in Settings.", "at": None,
                          "target": {"page": "settings", "project_id": None}})
    except Exception:  # noqa: BLE001
        pass
    try:
        base = DATA_DIR if DATA_DIR.exists() else DATA_DIR.parent
        free = shutil.disk_usage(base).free
        if free < LOW_SPACE_BYTES:
            gb = free / 1024**3
            items.append({"id": "system:low-space", "category": "system", "severity": "warning",
                          "title": "Storage drive is almost full", "detail": f"{gb:.1f} GB free on the drive that "
                          "holds your studio data. Free space or move storage in Settings.", "at": None,
                          "target": {"page": "settings", "project_id": None}})
    except OSError:
        pass


def collect(db: Session) -> list[dict]:
    from app.production.service import pending_approvals

    items: list[dict] = []
    projects = {p.id: p for p in db.scalars(select(Project).where(Project.deleted_at.is_(None)))}   # not Trash
    active = {pid: p for pid, p in projects.items() if p.archived_at is None}

    for p in active.values():
        for a in pending_approvals(db, p):
            items.append({"id": f"approval:{p.id}:{a['key']}", "category": "approval", "severity": "action",
                          "title": f"{p.title}: approval needed", "detail": f"{a['item']} — {a['where']}.",
                          "at": _iso(a.get("at")), "target": {"page": APPROVAL_PAGES.get(a["kind"], "production"),
                                                               "project_id": p.id}})

    since = utc_now() - timedelta(days=WINDOW_DAYS)
    groups: dict[tuple, dict] = {}
    for j in db.scalars(select(GenerationJob).where(GenerationJob.status.in_(("succeeded", "failed")),
                                                    GenerationJob.finished_at.is_not(None),
                                                    GenerationJob.finished_at >= since)):
        if j.task in NO_NOTICE or (j.status == "succeeded" and j.task in ROUTINE_SUCCESS):
            continue
        if j.project_id is not None and j.project_id not in active:
            continue
        key = (j.status, j.project_id, j.task, j.finished_at.date().isoformat())
        g = groups.setdefault(key, {"n": 0, "at": j.finished_at, "error": None})
        g["n"] += 1
        if j.finished_at > g["at"]:
            g["at"] = j.finished_at
        if j.status == "failed" and j.error_message:
            g["error"] = j.error_message
    for (status, pid, task, day), g in groups.items():
        label = TASK_LABELS.get(task, task.replace("_", " ").capitalize())
        where = active[pid].title if pid in active else "Poster & Banner Studio" if task == "creative_concept" else "Studio"
        page = TASK_PAGES.get(task, "production") if pid is not None else ("posters" if task == "creative_concept"
                                                                            else "dashboard")
        ok = status == "succeeded"
        items.append({"id": f"job-{status}:{pid}:{task}:{day}", "category": "job",
                      "severity": "success" if ok else "error",
                      "title": f"{label}: {g['n']} job{'s' if g['n'] != 1 else ''} {'completed' if ok else 'failed'}",
                      "detail": where + ("" if ok else f" — last error: {(g['error'] or 'see the studio')[:160]}"),
                      "at": _iso(g["at"]), "target": {"page": page, "project_id": pid}})

    for r in db.scalars(select(RenderJob).where(RenderJob.status.in_(("succeeded", "failed")),
                                                RenderJob.created_at >= since)):
        if r.project_id not in active:
            continue
        ok = r.status == "succeeded"
        what = "Final film" if r.kind == "final" else "Preview" if r.kind == "preview" else f"{r.kind.title()} render"
        items.append({"id": f"render:{r.id}:{r.status}", "category": "render", "severity": "success" if ok else "error",
                      "title": f"{what} {'rendered' if ok else 'render failed'}",
                      "detail": active[r.project_id].title + ("" if ok else f" — {(r.error or 'see Editing Studio')[:160]}"),
                      "at": _iso(r.finished_at or r.created_at), "target": {"page": "editing", "project_id": r.project_id}})

    _system(items)
    items.sort(key=lambda n: (n["at"] is not None, n["at"] or ""), reverse=True)   # undated system items first
    items.sort(key=lambda n: n["category"] != "system")
    return items[:MAX_ITEMS]


def listing(db: Session) -> dict:
    read = load_state()["read"]
    items = [{**n, "read": n["id"] in read} for n in collect(db)]
    return {"items": items, "unread": sum(1 for n in items if not n["read"])}
