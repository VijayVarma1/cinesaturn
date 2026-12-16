"""File-level inventory for the Storage Manager.

Every file Cinesaturn manages is classified exactly once (one physical file = one entry), measured on disk and tied to
the record that owns it. Whether it may be deleted is decided by the Trash plans in app.storage.trash - the same rules
the studios use - so there is one deletion engine. Categories:

    image / video / audio   media files in the asset and audio folders (with or without an asset record)
    renders                 preview renders, final films and their contact sheets
    designs                 Poster & Banner Studio folders
    documents               uploaded project documents
    voice                   Voice Studio data (shown here, deleted only in Voice Studio)
    backups                 backup files (the newest and the only copy of each kind are always kept)
    projects                a view across the above, grouped by project

Application files, Python environments, ComfyUI, models, runtimes, logs and settings are never listed. Trash and
temporary files have their own lists (app.storage.trash, app.storage.review).
"""
from __future__ import annotations

import mimetypes
import os
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DesignDocument, DesignExport, DesignVersion, GenerationJob, Project, ProjectDocument, RenderJob
from app.models.gpu_asset import Asset
from app.storage import references, trash
from app.storage.safety import StorageError, backup_root, data_root, inside, resolve_managed, root_for, voice_root

CATEGORIES = {"projects": "Projects (all project folders)", "image": "Images", "video": "Video clips", "audio": "Audio",
              "renders": "Renders (previews and films)", "designs": "Posters and banners", "voice": "Voice data",
              "documents": "Documents", "backups": "Backups"}
IMAGE = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
VIDEO = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v"}
AUDIO = {".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac", ".opus"}
STUDIO_FOLDERS = ("assets", "audio", "renders", "design", "incident_documents")   # under the data folder
STATUS_LABELS = {"approved": "Approved", "referenced": "Referenced", "shared": "Shared", "in_use": "In use",
                 "unreviewed": "Not reviewed", "rejected": "Rejected", "unused": "Unused", "missing": "Missing on disk",
                 "kept": "Protected", "voice": "Voice Studio", "available": "Available", "failed": "Failed",
                 "cancelled": "Cancelled", "candidate": "Candidate"}
SECTIONS = {"documents": "Documents and sources", "images": "Images", "video": "Video clips", "audio": "Audio",
            "renders": "Preview renders", "final": "Final films", "posters": "Posters and banners",
            "other": "Other project files"}


def media_of(ext: str) -> str:
    ext = ext.lower()
    if ext in IMAGE:
        return "image"
    if ext in VIDEO:
        return "video"
    if ext in AUDIO:
        return "audio"
    if ext == ".pdf":
        return "pdf"
    if ext in {".docx", ".doc", ".txt", ".md", ".fountain", ".csv"}:
        return "document"
    if ext in {".zip", ".7z"}:
        return "archive"
    if ext in {".db", ".sqlite"}:
        return "database"
    if ext in {".json", ".yaml", ".yml"}:
        return "data"
    return "other"


def _iso(ts: float | None) -> str | None:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat() if ts else None


def _stat(path: Path, st: os.stat_result | None = None) -> tuple[int, str | None, str | None] | None:
    try:
        st = st or path.stat()
    except OSError:
        return None
    created = getattr(st, "st_birthtime", None) or (st.st_ctime if os.name == "nt" else None)
    return st.st_size, _iso(created), _iso(st.st_mtime)


_STATS: dict[Path, os.stat_result] = {}                # listing-time stats, consumed by _entry (else stat again)


def _files(folder: Path):
    """Regular files under folder, sorted, never following links. os.scandir returns each file's size and dates with
    the directory listing on Windows, so a large library is measured without one extra disk call per file."""
    def walk(d: Path):
        try:
            entries = sorted(os.scandir(d), key=lambda e: e.name)
        except OSError:
            return
        for e in entries:
            try:
                if e.is_dir(follow_symlinks=False):
                    yield from walk(Path(e.path))
                elif e.is_file(follow_symlinks=False):
                    path = Path(e.path)
                    _STATS[path] = e.stat(follow_symlinks=False)
                    yield path
            except OSError:
                continue
    yield from walk(folder)


class _Ctx:
    """Everything the classification needs, read once per request."""

    def __init__(self, db: Session):
        from app.workflows.registry import get_workflow

        self.db = db
        self.projects = {p.id: p for p in db.scalars(select(Project))}
        self.live = {pid for pid, p in self.projects.items() if p.deleted_at is None}
        self.workflow = {}
        for pid, p in self.projects.items():
            wf = get_workflow(p.workflow_id) if p.workflow_id else None
            self.workflow[pid] = wf.name if wf else (p.workflow_id or "")
        self.assets: dict[str, list[Asset]] = defaultdict(list)
        for a in db.scalars(select(Asset)):
            self.assets[a.relative_path].append(a)
        self.renders: dict[str, RenderJob] = {}
        self.contact: dict[str, RenderJob] = {}
        for r in db.scalars(select(RenderJob).where(RenderJob.relative_path.is_not(None))):
            film = Path(r.relative_path)
            self.renders[film.as_posix()] = r
            self.contact[(film.parent / "contact" / film.stem).as_posix()] = r
        self.designs = {d.id: d for d in db.scalars(select(DesignDocument))}
        self.exports = {(e.design_id, Path(e.relative_path).as_posix()): e for e in db.scalars(select(DesignExport))}
        self.approved_designs = set(db.scalars(select(DesignVersion.design_id).where(DesignVersion.status == "approved")))
        self.documents = {d.stored_filename: d for d in db.scalars(select(ProjectDocument))}
        self.active_jobs = set(db.scalars(select(GenerationJob.id).where(GenerationJob.status.in_(trash.ACTIVE))))

    def project(self, pid: int | None) -> tuple[str, str]:
        p = self.projects.get(pid) if pid is not None else None
        return (p.title + (" (archived)" if p.archived_at else "") if p else ""), (self.workflow.get(pid, "") if p else "")


def _entry(ctx: _Ctx, root_key: str, rel: str, path: Path, category: str, pid: int | None, owner: tuple | None,
           missing: bool = False) -> dict:
    st = None if missing else _stat(path, _STATS.pop(path, None))
    size, created, modified = st if st else (0, None, None)
    project, workflow = ctx.project(pid)
    ext = path.suffix.lower()
    return {"id": f"{root_key}:{rel}", "name": path.name, "ext": ext.lstrip("."), "media": media_of(ext),
            "bytes": size, "created": created, "modified": modified, "path": str(path), "project_id": pid,
            "project": project, "workflow": workflow, "category": category, "missing": missing or st is None,
            "_owner": owner}


def collect(db: Session) -> tuple[_Ctx, list[dict]]:
    """Every managed file, classified once. Files of projects in Trash are not active studio content and are left out
    (they are in the Trash list)."""
    _STATS.clear()                                          # sizes are measured afresh on every call
    ctx = _Ctx(db)
    data = data_root()
    out: list[dict] = []
    seen: set[str] = set()

    def keep(e: dict) -> None:
        if e["id"] not in seen:
            seen.add(e["id"])
            out.append(e)

    for sub in ("assets", "audio"):
        for f in _files(data / sub):
            rel = f.relative_to(data).as_posix()
            rows = ctx.assets.get(rel, [])
            pid = rows[0].project_id if rows else trash._project_of(rel)
            if pid is not None and pid in ctx.projects and pid not in ctx.live:
                continue
            m = media_of(f.suffix)
            cat = m if m in ("image", "video", "audio") else "other"
            keep(_entry(ctx, "data", rel, f, cat, pid, ("asset", rows) if rows else ("file",)))
    for f in _files(data / "renders"):
        rel = f.relative_to(data).as_posix()
        if any(p.startswith("work_") for p in Path(rel).parts):
            continue                                        # working folders are temporary files
        r = ctx.renders.get(rel) or next((j for d, j in ctx.contact.items() if rel.startswith(d + "/")), None)
        pid = r.project_id if r else trash._project_of(rel)
        if pid is not None and pid in ctx.projects and pid not in ctx.live:
            continue
        keep(_entry(ctx, "data", rel, f, "renders", pid, ("render", r) if r else ("file",)))
    for f in _files(data / "design"):
        rel = f.relative_to(data).as_posix()
        folder = Path(rel).parts[1] if len(Path(rel).parts) > 2 else ""
        did = int(folder[7:]) if folder.startswith("design_") and folder[7:].isdigit() else None
        d = ctx.designs.get(did) if did is not None else None
        inner = Path(rel).relative_to(Path("design") / folder).as_posix() if folder else rel
        export = ctx.exports.get((did, inner)) if did is not None else None
        pid = d.project_id if d else None
        if pid is not None and pid in ctx.projects and pid not in ctx.live:
            pid = None
        owner = ("design_export", export) if export else ("design", d) if d else ("orphan", "No design record owns it")
        keep(_entry(ctx, "data", rel, f, "designs", pid, owner))
    for f in _files(data / "incident_documents"):
        rel = f.relative_to(data).as_posix()
        d = ctx.documents.get(f.name)
        pid = d.project_id if d else None
        if pid is not None and pid in ctx.projects and pid not in ctx.live:
            continue
        keep(_entry(ctx, "data", rel, f, "documents", pid, ("document", d) if d else ("file",)))
    vroot = voice_root()
    for f in _files(vroot):
        rel = f.relative_to(vroot).as_posix()
        if Path(rel).parts[0] == "Temporary":
            continue                                        # listed under temporary files
        keep(_entry(ctx, "voice", rel, f, "voice", None, ("voice",)))
    broot = backup_root()
    files = trash.backup_files()
    for f in files:
        rel = f.relative_to(broot).as_posix()
        keep(_entry(ctx, "backups", rel, f, "backups", None, ("backup", files)))
    # records whose file is gone: shown so they can be cleaned up
    for rel, rows in ctx.assets.items():
        if f"data:{rel}" in seen:
            continue
        a = rows[0]
        if a.project_id not in ctx.live or (data / rel).exists():
            continue
        keep(_entry(ctx, "data", rel, data / rel, a.kind if a.kind in ("image", "video", "audio") else "other",
                    a.project_id, ("asset", rows), missing=True))
    for rel, r in ctx.renders.items():
        if f"data:{rel}" not in seen and r.project_id in ctx.live and r.status == "succeeded" and not (data / rel).exists():
            keep(_entry(ctx, "data", rel, data / rel, "renders", r.project_id, ("render", r), missing=True))
    for name, d in ctx.documents.items():
        rel = f"incident_documents/{name}"
        if f"data:{rel}" not in seen and d.project_id in ctx.live and not (data / rel).exists():
            keep(_entry(ctx, "data", rel, data / rel, "documents", d.project_id, ("document", d), missing=True))
    return ctx, out


def _section(e: dict) -> str:
    cat = e["category"]
    if cat == "documents":
        return "documents"
    if cat == "image":
        return "images"
    if cat in ("video", "audio"):
        return cat
    if cat == "renders":
        return "final" if "/final/" in e["id"] else "renders"
    if cat == "designs":
        return "posters"
    return "other"


def _annotate(ctx: _Ctx, e: dict, plans: dict, cache: dict, refs: dict) -> None:
    """Status and deletion eligibility of one entry. Eligibility always comes from the Trash plan of the record
    that owns the file, so the inventory never offers a deletion the Trash would refuse."""
    owner = e.pop("_owner")
    kind = owner[0]
    ref, status, note, in_use, reason, record = None, "available", "", False, "", ""
    if kind == "asset" and len(owner[1]) > 1:
        rows = owner[1]
        status = "shared"
        reason = (f"One file shared by {len(rows)} asset records ({', '.join(str(a.id) for a in rows[:5])}); delete "
                  "those assets in their studios.")
    elif kind == "asset":
        a = owner[1][0]
        ref, record = {"kind": "asset", "id": a.id}, f"Asset {a.id} ({a.status})"
        if a.status == "approved":
            status = "approved"
        elif refs.get(a.id):
            status = "referenced"
        else:
            status = {"rejected": "rejected", "candidate": "unreviewed"}.get(a.status, "available")
    elif kind == "render":
        r = owner[1]
        ref = {"kind": "render", "id": r.id}
        status = "approved" if r.output.get("approved_at") else {"succeeded": "available"}.get(r.status, r.status)
        note = "Deleting removes the whole render: the film and its contact sheet."
        record = f"{'Final film' if r.kind == 'final' else 'Preview render'} {r.id[:8]} ({r.status})"
    elif kind == "design_export":
        ref, record = {"kind": "design_export", "id": owner[1].id}, f"Export of design {owner[1].design_id}"
    elif kind == "design":
        d = owner[1]
        ref, record = {"kind": "design", "id": d.id}, f"Design {d.id}: {d.title}"
        status = "approved" if d.id in ctx.approved_designs else "available"
        note = f"Part of design '{d.title}': deleting removes the whole design folder."
    elif kind == "document":
        d = owner[1]
        ref, record = {"kind": "document", "id": d.id}, f"Document '{d.original_filename}' ({d.status})"
    elif kind == "file":
        ref, record = {"kind": "file", "id": e["id"]}, "No record"
    elif kind == "backup":
        ref = {"kind": "backup", "id": e["id"]}
        record = trash.backup_group(e["id"].split(":", 1)[1])[1]
    elif kind == "voice":
        status = "voice"
        reason = "Voice data is deleted in Voice Studio, where its consent and audit rules apply."
        part = Path(e["id"].split(":", 1)[1]).parts[0]
        record = {"Profiles": "Recording or reference sample", "GeneratedAudio": "Generated speech",
                  "Backups": "Voice Studio backup"}.get(part, "Voice Studio file")
    else:
        status, reason = "kept", owner[1] if len(owner) > 1 else "Kept."
    ok = False
    if ref is not None:
        key = (ref["kind"], str(ref["id"]))
        if key not in plans:
            plans[key] = trash.plan(ctx.db, ref["kind"], ref["id"], _cache=cache)
        p = plans[key]
        ok, reason = p.ok, p.reason
        if p.warnings:
            e["warnings"] = p.warnings
        low = p.reason.lower()
        if not p.ok and any(w in low for w in ("running", "being written", "being generated")):
            status, in_use = "in_use", True
        elif not p.ok and status in ("available", "unreviewed", "rejected"):
            status = "referenced" if any(w in low for w in ("in use", "named by", "cited", "part of a render",
                                                              "owns this file")) else "kept"
        elif p.ok and kind == "file":
            status = "unused"
    if e["missing"]:
        status = "missing"
    e.update(ref=ref, ok=ok, reason=reason, status=status, in_use=in_use, note=note, record=record,
             status_label=STATUS_LABELS.get(status, status.replace("_", " ").title()),
             preview=e["media"] in ("image", "video", "audio", "pdf") and not e["missing"])


def _totals(items: list[dict]) -> dict:
    return {"files": len(items), "bytes": sum(i["bytes"] for i in items),
            "eligible": sum(1 for i in items if i.get("ok")),
            "protected": sum(1 for i in items if not i.get("ok") and not i.get("in_use")),
            "in_use": sum(1 for i in items if i.get("in_use")),
            "missing": sum(1 for i in items if i["missing"])}


def summary(db: Session) -> dict[str, dict]:
    """{category: {files, bytes, ...}} without the deletion checks (fast; used by the overview)."""
    ctx, entries = collect(db)
    out: dict[str, dict] = {}
    for key in CATEGORIES:
        items = _in_category(ctx, entries, key)
        out[key] = {"files": len(items), "bytes": sum(i["bytes"] for i in items),
                    "tracked": sum(1 for i in items if i["_owner"][0] not in ("file", "orphan")),
                    "projects": len({i["project_id"] for i in items}) if key == "projects" else None}
    return out


def _in_category(ctx: _Ctx, entries: list[dict], category: str) -> list[dict]:
    if category == "projects":
        return [e for e in entries if e["project_id"] in ctx.live and e["category"] not in ("voice", "backups")]
    return [e for e in entries if e["category"] == category]


def inventory(db: Session, category: str) -> dict:
    if category not in CATEGORIES:
        raise StorageError(f"Unknown storage category '{category}'.", 404)
    ctx, entries = collect(db)
    items = _in_category(ctx, entries, category)
    plans: dict = {}
    cache: dict = {}
    refs = references.asset_references(db)
    for e in items:
        _annotate(ctx, e, plans, cache, refs)
        e["section"] = _section(e)
    out = {"category": category, "label": CATEGORIES[category], "items": items, "totals": _totals(items),
           "root": str(backup_root() if category == "backups" else voice_root() if category == "voice" else data_root())}
    if category == "projects":
        groups: dict[int, list[dict]] = defaultdict(list)
        for e in items:
            groups[e["project_id"]].append(e)
        projects = []
        for pid in sorted(ctx.live, key=lambda i: ctx.projects[i].title.lower()):
            p, files = ctx.projects[pid], groups.get(pid, [])
            sections = []
            for key, label in SECTIONS.items():
                part = [f for f in files if f["section"] == key]
                if part:
                    sections.append({"key": key, "label": label, "files": len(part), "bytes": sum(f["bytes"] for f in part)})
            projects.append({"id": pid, "title": p.title, "workflow": ctx.workflow.get(pid, ""),
                             "archived": p.archived_at is not None, "files": len(files),
                             "bytes": sum(f["bytes"] for f in files),
                             "approved": sum(1 for f in files if f["status"] == "approved"), "sections": sections})
        out["projects"] = projects
    return out


def file_path(file_id: str) -> Path:
    """The on-disk path of a listed file, for preview or download. Only studio data, backups and voice data; never
    application files, runtimes, models, logs or anything in Trash."""
    key, _, rel = file_id.partition(":")
    if not rel:
        raise StorageError("Unknown file.", 404)
    root = root_for(key)
    path = resolve_managed(rel, root)
    if key == "data" and path.relative_to(root).parts[0] not in STUDIO_FOLDERS:
        raise StorageError("This file is not studio data.", 403)
    if not path.is_file():
        raise StorageError("The file is not on disk.", 404)
    if key == "voice" and inside(path, root / "Temporary"):
        raise StorageError("Temporary files are not shown here.", 403)
    return path


def content_type(path: Path) -> str:
    return mimetypes.guess_type(path.name)[0] or "application/octet-stream"
