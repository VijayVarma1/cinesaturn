"""
Production management: project overview (stages, counts, pending approvals, jobs, renders, storage, warnings,
activity), human-triggered stage sync, project duplication (setup), project export package, and studio-wide
backups (consistent SQLite snapshot + media, verified by SHA-256).
"""

import hashlib
import json
import os
import shutil
import sqlite3
import threading
import uuid
import zipfile
from datetime import datetime
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import BACKUP_DIR, DATA_DIR, DATABASE_URL
from app.voice import storage as voice_storage
from app.core.version import APP_VERSION
from app.models import GenerationJob, Project, ProjectStage
from app.models.audio import AudioMix
from app.models.editing import RenderJob, Timeline
from app.models.gpu_asset import Asset
from app.models.project import utc_now

STUDIO_BACKUPS = BACKUP_DIR / "studio"
_backup_lock = threading.Lock()
# Progress of the running (or last) studio backup, read by the shared progress view:
# {"state", "stage", "done_bytes", "total_bytes", "started", "updated", "finished", "error", "result"}
BACKUP_PROGRESS: dict = {}


def _bp(**kw) -> None:
    BACKUP_PROGRESS.update(kw, updated=utc_now().isoformat())


class ProductionError(Exception):
    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


# ---------------------------------------------------------------- storage

def _dir_size(path: Path) -> tuple[int, int]:
    total = files = 0
    if path.exists():
        for f in path.rglob("*"):
            if f.is_file():
                total += f.stat().st_size
                files += 1
    return total, files


def project_storage(project_id: int) -> dict:
    parts = {"images": DATA_DIR / "assets" / f"project_{project_id}", "audio": DATA_DIR / "audio" / f"project_{project_id}",
             "renders": DATA_DIR / "renders" / f"project_{project_id}"}
    out = {k: _dir_size(v)[0] for k, v in parts.items()}
    out["total"] = sum(out.values())
    return out


def studio_storage(db: Session) -> dict:
    usage = shutil.disk_usage(DATA_DIR if DATA_DIR.exists() else DATA_DIR.parent)
    data, files = _dir_size(DATA_DIR)
    backups, _ = _dir_size(BACKUP_DIR)
    return {"data_dir": str(DATA_DIR), "data_bytes": data, "data_files": files, "backup_dir": str(BACKUP_DIR),
            "backup_bytes": backups, "drive_total": usage.total, "drive_free": usage.free,
            "drive_used_percent": round(100 * (usage.total - usage.free) / usage.total, 1) if usage.total else 0,
            "low_space": usage.free < 10 * 1024**3,
            "projects": [{"id": p.id, "title": p.title, **project_storage(p.id)}
                         for p in db.scalars(select(Project).where(Project.deleted_at.is_(None)).order_by(Project.id))]}


# ---------------------------------------------------------------- workspace summary (Dashboard)

def workspace_summary(db: Session) -> dict:
    """Real counts for the Dashboard tiles. Every number is a COUNT over the studio database; nothing is estimated."""
    from app.models.design import DesignDocument, DesignExport
    from app.models.screenplay import ScreenplayScene

    def count(q) -> int:
        return int(db.scalar(q) or 0)

    live = Project.deleted_at.is_(None)          # projects in Trash are not counted
    active = count(select(func.count()).select_from(Project).where(Project.archived_at.is_(None), live))
    by_kind = dict(db.execute(select(Asset.kind, func.count()).group_by(Asset.kind)).all())
    approved = dict(db.execute(select(Asset.kind, func.count()).where(Asset.status == "approved")
                               .group_by(Asset.kind)).all())
    return {
        "projects": count(select(func.count()).select_from(Project).where(live)),
        "projects_active": active,
        "scenes": count(select(func.count()).select_from(ScreenplayScene)),
        "images": int(by_kind.get("image", 0)), "images_approved": int(approved.get("image", 0)),
        "video_clips": int(by_kind.get("video", 0)), "audio_files": int(by_kind.get("audio", 0)),
        "ai_jobs_succeeded": count(select(func.count()).select_from(GenerationJob)
                                   .where(GenerationJob.status == "succeeded")),
        "final_renders": count(select(func.count()).select_from(RenderJob).where(RenderJob.status == "succeeded")),
        "designs": count(select(func.count()).select_from(DesignDocument)),
        "design_exports": count(select(func.count()).select_from(DesignExport)),
    }


# ---------------------------------------------------------------- overview

def _stages(db: Session, project: Project) -> list[dict]:
    from app.workflows.conditions import condition_status
    from app.workflows.registry import get_workflow

    workflow = get_workflow(project.workflow_id)
    refs = {s.key: s for s in workflow.stages} if workflow else {}
    out = []
    for st in db.scalars(select(ProjectStage).where(ProjectStage.project_id == project.id).order_by(ProjectStage.sequence)):
        ref = refs.get(st.stage_key)
        conditions = condition_status(db, project, ref.exit_conditions) if ref and ref.exit_conditions else []
        out.append({"key": st.stage_key, "status": st.status, "requires_approval": st.requires_approval,
                    "optional": bool(ref and ref.optional),
                    "conditions": conditions, "ready": bool(conditions) and all(c["satisfied"] for c in conditions)})
    return out


def activity(db: Session, project: Project, limit: int = 60) -> list[dict]:
    """Derived production history from the records' own timestamps (no separate log to drift)."""
    from app.models import Screenplay, Storyboard

    ev: list[tuple] = []
    for a in db.scalars(select(Asset).where(Asset.project_id == project.id)):
        name = a.shot_id or a.spec.get("original_filename") or f"asset {a.id}"
        ev.append((a.created_at, f"{a.kind} generated" if not a.generation.get("imported") else "audio imported",
                   f"{name} v{a.variant}"))
        if a.reviewed_at:
            ev.append((a.reviewed_at, f"{a.kind} {a.status}", f"{name} v{a.variant}" + (f" — {a.review_note}" if a.review_note else "")))
    for sp in db.scalars(select(Screenplay).where(Screenplay.project_id == project.id)):
        ev.append((sp.created_at, "screenplay version created", f"v{sp.version}"))
        if getattr(sp, "approved_at", None):
            ev.append((sp.approved_at, "screenplay approved", f"v{sp.version}"))
    for sb in db.scalars(select(Storyboard).where(Storyboard.project_id == project.id)):
        ev.append((sb.created_at, "storyboard version created", f"v{sb.version}"))
        if getattr(sb, "approved_at", None):
            ev.append((sb.approved_at, "storyboard approved", f"v{sb.version}"))
    for tl in db.scalars(select(Timeline).where(Timeline.project_id == project.id)):
        ev.append((tl.created_at, f"timeline {tl.source}", f"v{tl.version} {tl.note}"))
        if tl.approved_at:
            ev.append((tl.approved_at, "timeline approved", f"v{tl.version}"))
    for m in db.scalars(select(AudioMix).where(AudioMix.project_id == project.id)):
        ev.append((m.created_at, f"audio mix {m.source}", f"v{m.version} {m.note}"))
        if m.approved_at:
            ev.append((m.approved_at, "audio mix approved", f"v{m.version}"))
    for r in db.scalars(select(RenderJob).where(RenderJob.project_id == project.id)):
        ev.append((r.created_at, f"{r.kind} render {r.status}", r.error[:120] if r.error else (r.settings.get("profile") or "")))
        if r.output.get("approved_at"):
            ev.append((datetime.fromisoformat(r.output["approved_at"]), "final film approved", r.id[:8]))
    for st in db.scalars(select(ProjectStage).where(ProjectStage.project_id == project.id)):
        for when, what in ((st.started_at, "started"), (getattr(st, "approved_at", None), "approved"),
                           (st.completed_at, "completed")):
            if when:
                ev.append((when, f"stage {what}", st.stage_key.replace("_", " ")))
    ev = [e for e in ev if e[0] is not None]
    ev.sort(key=lambda e: e[0].timestamp() if hasattr(e[0], "timestamp") else 0, reverse=True)
    return [{"at": e[0], "event": e[1], "detail": e[2]} for e in ev[:limit]]


def pending_approvals(db: Session, project: Project) -> list[dict]:
    """Decisions waiting for the human reviewer in one project. Each item has the text and studio shown in the
    Production overview, plus a stable `key` and `kind`/`at` for the notification centre."""
    counts: dict[str, dict[str, int]] = {}
    for kind, status, n in db.execute(select(Asset.kind, Asset.status, func.count()).where(Asset.project_id == project.id)
                                      .group_by(Asset.kind, Asset.status)):
        counts.setdefault(kind, {})[status] = n
    pending = []
    for kind, c in counts.items():
        if c.get("candidate"):
            latest = db.scalar(select(func.max(Asset.created_at)).where(Asset.project_id == project.id,
                                                                       Asset.kind == kind, Asset.status == "candidate"))
            pending.append({"item": f"{c['candidate']} {kind} candidate(s) awaiting review",
                            "where": "Image Studio" if kind == "image" else "Audio Studio",
                            "key": f"{kind}-candidates:{c['candidate']}", "kind": kind, "at": latest})
    for model, where in ((Timeline, "Editing Studio"), (AudioMix, "Audio Studio")):
        draft = db.scalars(select(model).where(model.project_id == project.id).order_by(model.version.desc())).first()
        if draft is not None and draft.status == "draft":
            pending.append({"item": f"{model.__name__} v{draft.version} is a draft (not approved)", "where": where,
                            "key": f"{model.__name__.lower()}:v{draft.version}", "kind": model.__name__.lower(),
                            "at": draft.created_at})
    finals = list(db.scalars(select(RenderJob).where(RenderJob.project_id == project.id, RenderJob.kind == "final",
                                                    RenderJob.status == "succeeded")))
    if finals and not any(f.output.get("approved_at") for f in finals):
        last = max(finals, key=lambda f: f.finished_at or f.created_at)
        pending.append({"item": "A final render is waiting to be watched and approved", "where": "Editing Studio",
                        "key": f"final:{last.id}", "kind": "final", "at": last.finished_at or last.created_at})
    return pending


def overview(db: Session, project: Project) -> dict:
    from app.services.project_service import serialize_project

    counts: dict[str, dict[str, int]] = {}
    for kind, status, n in db.execute(select(Asset.kind, Asset.status, func.count()).where(Asset.project_id == project.id)
                                      .group_by(Asset.kind, Asset.status)):
        counts.setdefault(kind, {})[status] = n
    pending = [{"item": p["item"], "where": p["where"]} for p in pending_approvals(db, project)]
    jobs = {f"{t}:{s}": n for t, s, n in db.execute(select(GenerationJob.task, GenerationJob.status, func.count())
                                                     .where(GenerationJob.project_id == project.id)
                                                     .group_by(GenerationJob.task, GenerationJob.status))}
    renders = [{"id": r.id, "kind": r.kind, "status": r.status, "created_at": r.created_at,
                "profile": r.settings.get("profile"), "approved_at": r.output.get("approved_at"),
                "qa_passed": r.output.get("qa", {}).get("passed")}
               for r in db.scalars(select(RenderJob).where(RenderJob.project_id == project.id)
                                   .order_by(RenderJob.created_at.desc()).limit(15))]
    stages = _stages(db, project)
    warnings = []
    if any(s["ready"] and s["status"] not in ("approved", "completed") for s in stages):
        warnings.append("Some stages are ready to complete but not marked yet — use 'Bring stages up to date'.")
    failed = sum(n for k, n in jobs.items() if k.endswith(":failed"))
    if failed:
        warnings.append(f"{failed} AI job(s) failed in this project.")
    missing = [a.id for a in db.scalars(select(Asset).where(Asset.project_id == project.id))
               if not (DATA_DIR / a.relative_path).exists()]
    if missing:
        warnings.append(f"{len(missing)} asset file(s) are missing from disk.")
    return {"project": serialize_project(db, project), "stages": stages, "asset_counts": counts,
            "pending_approvals": pending, "jobs": jobs, "renders": renders, "storage": project_storage(project.id),
            "warnings": warnings, "activity": activity(db, project)}


# ---------------------------------------------------------------- stage sync (human-triggered)

def _approved_clips(db: Session, project: Project) -> int:
    return db.scalar(select(func.count()).select_from(Asset).where(
        Asset.project_id == project.id, Asset.kind == "video", Asset.status == "approved")) or 0


def sync_stages(db: Session, project: Project) -> list[dict]:
    """Advance stages, in order, whose exit conditions are met by already-approved work. Stops at the first stage
    that is not ready. Stages without exit conditions always need a person to complete them."""
    from app.workflows.service import StageTransitionError, transition_stage

    changes = []
    for st in _stages(db, project):
        if st["status"] in ("approved", "completed", "skipped"):
            continue
        ready = st["ready"]
        if st["optional"] and not st["conditions"]:
            # Phase 11: the video stage is done when animated clips were approved; otherwise it is skipped
            clips = _approved_clips(db, project) if st["key"] == "video_generation" else 0
            if clips:
                ready = True
            else:
                note = ("Optional stage skipped (no approved animated clips; the film uses still frames)"
                        if st["key"] == "video_generation" else "Optional stage skipped")
                try:
                    transition_stage(db, project, st["key"], "skipped", note)
                    changes.append({"stage": st["key"], "result": "skipped"})
                    continue
                except StageTransitionError as exc:
                    changes.append({"stage": st["key"], "result": f"stopped: {exc}"})
                    break
        if not ready:
            break
        path = ["in_progress", "in_review", "approved"] if st["requires_approval"] else ["in_progress", "completed"]
        if st["status"] == "in_progress":
            path = path[1:]
        elif st["status"] == "in_review":
            path = path[2:]
        try:
            for status in path:
                transition_stage(db, project, st["key"], status, "Brought up to date from approved work")
        except StageTransitionError as exc:
            changes.append({"stage": st["key"], "result": f"stopped: {exc}"})
            break
        changes.append({"stage": st["key"], "result": path[-1]})
    from app.workflows.service import refresh_project_status
    db.flush()
    refresh_project_status(project, list(project.stages))
    db.commit()
    return changes


# ---------------------------------------------------------------- duplication

def duplicate(db: Session, project: Project, title: str) -> Project:
    """New project with the same workflow and a copy of the latest brief (as a new draft). Creative work
    (screenplays, images, audio) is deliberately not copied: it belongs to the original's approvals."""
    from app.models import ProjectBrief
    from app.workflows.service import ensure_project_stages

    copy = Project(title=title.strip()[:200] or f"{project.title} (copy)", genre=project.genre,
                   description=project.description, status="Draft", workflow_id=project.workflow_id)
    db.add(copy)
    db.flush()
    brief = db.scalars(select(ProjectBrief).where(ProjectBrief.project_id == project.id)
                       .order_by(ProjectBrief.version.desc())).first()
    if brief is not None:  # copied as an unapproved v1: approval stays a decision for the new project
        db.add(ProjectBrief(project_id=copy.id, version=1, workflow_id=brief.workflow_id, data=dict(brief.data),
                            notes=f"Copied from project #{project.id} brief v{brief.version}. {brief.notes}"[:2000],
                            source="user"))
    db.commit()
    ensure_project_stages(db, copy)
    db.refresh(copy)
    return copy


# ---------------------------------------------------------------- export package

def export_project(db: Session, project: Project, include_media: bool = True) -> Path:
    """Zip with manifest.json (approvals, provenance, hashes) and the approved media."""
    from app.audio.mix import approved_mix
    from app.editing.final import approved_film
    from app.editing.timeline import approved_timeline

    ov = overview(db, project)
    assets = list(db.scalars(select(Asset).where(Asset.project_id == project.id).order_by(Asset.id)))
    tl, mix, film = approved_timeline(db, project), approved_mix(db, project), approved_film(db, project)
    manifest = {
        "format": "cineforge.project_export", "format_version": 1, "app_version": APP_VERSION,
        "exported_at": utc_now().isoformat(), "project": ov["project"], "stages": ov["stages"],
        "assets": [{"id": a.id, "kind": a.kind, "status": a.status, "shot_or_line": a.shot_id, "variant": a.variant,
                    "file": a.relative_path, "sha256": a.sha256, "spec": a.spec, "generation": a.generation,
                    "review_note": a.review_note, "reviewed_at": a.reviewed_at.isoformat() if a.reviewed_at else None}
                   for a in assets],
        "approved_timeline": {"id": tl.id, "version": tl.version, "content": tl.content} if tl else None,
        "approved_mix": {"id": mix.id, "version": mix.version, "render": mix.render} if mix else None,
        "approved_film": {"id": film.id, "file": film.relative_path, "sha256": film.output.get("sha256"),
                          "qa": film.output.get("qa"), "approved_at": film.output.get("approved_at")} if film else None,
        "activity": ov["activity"],
    }
    folder = BACKUP_DIR / "exports"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"project_{project.id}_{utc_now().strftime('%Y%m%d-%H%M%S')}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(manifest, indent=2, default=str))
        if include_media:
            files = [a.relative_path for a in assets if a.status == "approved"]
            files += [mix.render["relative_path"]] if mix and mix.render.get("relative_path") else []
            files += [film.relative_path] if film else []
            for rel in files:
                path = DATA_DIR / rel
                if path.exists():
                    z.write(path, f"media/{rel}")
    return out


# ---------------------------------------------------------------- studio backup

def _sqlite_path() -> Path:
    if not DATABASE_URL.startswith("sqlite:///"):
        raise ProductionError("Studio backups support the local SQLite database only.")
    return Path(DATABASE_URL.removeprefix("sqlite:///"))


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def create_backup(note: str = "") -> Path:
    """Consistent snapshot: SQLite online-backup API (safe while running) + every file under DATA_DIR."""
    if not _backup_lock.acquire(blocking=False):
        raise ProductionError("A backup is already running.")
    BACKUP_PROGRESS.clear()
    _bp(state="running", stage="preparing", done_bytes=0, total_bytes=None, started=utc_now().isoformat(),
        finished=None, error=None, result=None)
    try:
        STUDIO_BACKUPS.mkdir(parents=True, exist_ok=True)
        data_bytes, _ = _dir_size(DATA_DIR)
        _bp(total_bytes=data_bytes)
        if shutil.disk_usage(STUDIO_BACKUPS).free < data_bytes * 1.2 + 500 * 1024**2:
            raise ProductionError("Not enough free disk space for a studio backup.")
        stamp = utc_now().strftime("%Y%m%d-%H%M%S")
        out = STUDIO_BACKUPS / f"cineforge_studio_{stamp}_{uuid.uuid4().hex[:6]}.zip"
        snapshot = STUDIO_BACKUPS / f".snapshot_{stamp}.db"
        _bp(stage="snapshot")
        src = sqlite3.connect(_sqlite_path())
        dst = sqlite3.connect(snapshot)
        with dst:
            src.backup(dst)
        revision = dst.execute("select version_num from alembic_version").fetchone()[0]
        src.close()
        dst.close()
        files = []
        # written under a temporary name and renamed when complete, so a backup in progress is never listed
        # (or verified) as if it were finished
        partial = STUDIO_BACKUPS / f".writing_{out.name}"
        _bp(stage="writing")
        with zipfile.ZipFile(partial, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
            z.write(snapshot, "cineforge.db")
            files.append({"path": "cineforge.db", "sha256": _sha256(snapshot), "bytes": snapshot.stat().st_size})
            voice_tmp = (voice_storage.data_dir() / "Temporary").resolve()
            for f in sorted(DATA_DIR.rglob("*")):
                if f.is_file() and "work_" not in f.parent.name and voice_tmp not in f.resolve().parents:
                    rel = f.relative_to(DATA_DIR).as_posix()
                    z.write(f, f"data/{rel}")
                    files.append({"path": f"data/{rel}", "sha256": _sha256(f), "bytes": f.stat().st_size})
                    _bp(done_bytes=BACKUP_PROGRESS["done_bytes"] + files[-1]["bytes"])
            # Voice Studio: the voice data folder may be on another drive; it is backed up too
            vdir = voice_storage.data_dir()
            if vdir.exists() and DATA_DIR.resolve() not in vdir.resolve().parents:
                for f in sorted(vdir.rglob("*")):
                    if f.is_file() and voice_tmp not in f.resolve().parents:
                        rel = f.relative_to(vdir).as_posix()
                        z.write(f, f"voice_data/{rel}")
                        files.append({"path": f"voice_data/{rel}", "sha256": _sha256(f), "bytes": f.stat().st_size})
            _bp(stage="finalising")
            z.writestr("manifest.json", json.dumps({
                "format": "cineforge.studio_backup", "format_version": 1, "app_version": APP_VERSION,
                "schema_revision": revision, "created_at": utc_now().isoformat(), "note": note[:500],
                "files": files}, indent=1))
        os.replace(partial, out)
        snapshot.unlink(missing_ok=True)
        _bp(state="completed", stage="completed", finished=utc_now().isoformat(), result=out.name)
        return out
    except Exception as exc:
        _bp(state="failed", finished=utc_now().isoformat(), error=getattr(exc, "message", None) or str(exc))
        raise
    finally:
        _backup_lock.release()


def list_backups() -> list[dict]:
    out = []
    for z in sorted(STUDIO_BACKUPS.glob("cineforge_studio_*.zip"), reverse=True):
        try:
            with zipfile.ZipFile(z) as f:
                m = json.loads(f.read("manifest.json"))
            out.append({"name": z.name, "bytes": z.stat().st_size, "created_at": m["created_at"],
                        "app_version": m["app_version"], "schema_revision": m["schema_revision"],
                        "files": len(m["files"]), "note": m.get("note", "")})
        except (zipfile.BadZipFile, KeyError, ValueError):
            out.append({"name": z.name, "bytes": z.stat().st_size, "error": "unreadable backup"})
    return out


def verify_backup(name: str) -> dict:
    path = (STUDIO_BACKUPS / name).resolve()
    if path.parent != STUDIO_BACKUPS.resolve() or not path.exists():
        raise ProductionError("Backup not found.", 404)
    problems = []
    with zipfile.ZipFile(path) as z:
        m = json.loads(z.read("manifest.json"))
        for f in m["files"]:
            h = hashlib.sha256()
            with z.open(f["path"]) as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            if h.hexdigest() != f["sha256"]:
                problems.append(f["path"])
        db_bytes = z.read("cineforge.db")
    tmp = STUDIO_BACKUPS / f".verify_{uuid.uuid4().hex[:6]}.db"
    tmp.write_bytes(db_bytes)
    try:
        con = sqlite3.connect(tmp)
        integrity = con.execute("pragma integrity_check").fetchone()[0]
        projects = con.execute("select count(*) from projects").fetchone()[0]
        con.close()
    finally:
        tmp.unlink(missing_ok=True)
    return {"name": name, "files_checked": len(m["files"]), "hash_mismatches": problems,
            "database_integrity": integrity, "projects": projects, "ok": not problems and integrity == "ok"}
