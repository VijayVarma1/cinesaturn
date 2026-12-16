"""Trash: move deletable items out of the way (files into DATA_DIR/trash, rows into the trash record), restore them
exactly, or remove them for good.

Kinds and the rules each one checks before anything moves:

* asset (image / video / audio): not approved; not referenced by any timeline, audio mix, identity, render,
  storyboard or other asset; no running job. A file shared with another asset row stays where it is.
* render: not running; a final film that was approved is refused.
* timeline: not the current (latest) version, not approved, no render or audio mix built on it.
* design (Poster & Banner Studio): no artwork job running. Its whole folder moves.
* design_export: one exported file of a design.
* document: an uploaded project document (and its search passages); refused while it is cited as evidence.
* file: a file in a project folder that no database record owns or names (for example a leftover from an older
  version); refused while a job runs for its project.
* backup: a backup file. The only backup of its kind and the newest one are always kept, upgrade reports are audit
  records and are kept; trashed backups wait in BACKUP_DIR/.trash and need a second confirmation to delete for good.
* project: no job running. The project is marked deleted (rows kept, so a restore brings back every relationship);
  its own folders and uploaded documents move to Trash. Files that another project's assets point to stay in place.

Moves happen before the database commit; if the commit fails, every moved file is moved back. Permanent deletion
removes the trashed files (and, for a project, its rows) and keeps the trash record as an audit entry ('purged').
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from sqlalchemy import func, inspect as sa_inspect, select
from sqlalchemy.orm import Session

from app.models import (AudioMix, DesignArtwork, DesignDocument, DesignExport, DesignVersion, GenerationJob, Project,
                        ProjectDocument, RenderJob, Timeline)
from app.models.document import DocumentChunk
from app.models.lfi import EvidenceItem
from app.models.gpu_asset import Asset
from app.models.project import utc_now
from app.models.trash import TrashItem
from app.storage import references
from app.storage.safety import (BACKUP_TRASH_DIRNAME, StorageError, backup_root, data_root, free_target, inside, move,
                                remove_empty_dirs, resolve_managed, root_for, sha256, size_of, trash_root,
                                trash_root_for)

KINDS = ("asset", "render", "timeline", "design", "design_export", "document", "file", "backup", "project")
ACTIVE = ("queued", "running")
TYPE_LABEL = {"image": "Image", "video": "Video clip", "audio": "Audio file", "document": "Document"}
ASSET_LOCATION = {"image": "Image Studio", "video": "Video Studio", "audio": "Audio Studio", "document": "Documents"}


# ---------------------------------------------------------------- row (de)serialisation

def _enc(v):
    return {"__dt__": v.isoformat()} if isinstance(v, datetime) else v


def _dec(v):
    if isinstance(v, dict) and set(v) == {"__dt__"}:
        return datetime.fromisoformat(v["__dt__"])
    return v


def dump(obj) -> dict:
    return {c.key: _enc(getattr(obj, c.key)) for c in sa_inspect(obj).mapper.column_attrs}


def load(model, data: dict):
    return model(**{k: _dec(v) for k, v in data.items()})


MODELS = {"assets": Asset, "render_jobs": RenderJob, "timelines": Timeline, "design_documents": DesignDocument,
          "design_versions": DesignVersion, "design_artworks": DesignArtwork, "design_exports": DesignExport,
          "project_documents": ProjectDocument, "document_chunks": DocumentChunk}


# ---------------------------------------------------------------- plans

@dataclass
class Plan:
    kind: str
    ref_id: str
    label: str = ""
    item_type: str = ""
    project_id: int | None = None
    project_title: str = ""
    location: str = ""
    files: list[Path] = field(default_factory=list)          # absolute paths to move into Trash
    rows: dict = field(default_factory=dict)                 # {table: [row dicts]} removed from the database
    ok: bool = True
    reason: str = ""                                        # why it cannot be deleted
    warnings: list[str] = field(default_factory=list)
    details: dict = field(default_factory=dict)
    apply: Callable[[Session], None] | None = None
    root_key: str = "data"                                  # which storage root the files live under

    @property
    def bytes(self) -> int:
        return sum(size_of(p) for p in self.files)

    def refuse(self, reason: str) -> "Plan":
        self.ok, self.reason = False, reason
        return self

    def public(self) -> dict:
        return {"kind": self.kind, "id": self.ref_id, "label": self.label, "type": self.item_type,
                "project_id": self.project_id, "project": self.project_title, "location": self.location,
                "bytes": self.bytes if self.ok else 0, "files": len(self.files), "ok": self.ok, "reason": self.reason,
                "warnings": self.warnings, "details": self.details}


def _project(db: Session, pid: int | None) -> Project | None:
    return db.get(Project, pid) if pid is not None else None


def _in_trash(db: Session, kind: str, ref_id: str) -> TrashItem | None:
    return db.scalar(select(TrashItem).where(TrashItem.kind == kind, TrashItem.ref_id == str(ref_id),
                                             TrashItem.status == "trashed"))


def _plan_asset(db: Session, aid: int, refs: dict, shared: dict) -> Plan:
    a = db.get(Asset, aid)
    p = Plan("asset", str(aid))
    if a is None:
        return p.refuse("Already in Trash." if _in_trash(db, "asset", str(aid)) else "This item no longer exists.")
    proj = _project(db, a.project_id)
    p.label, p.item_type = Path(a.relative_path).name, TYPE_LABEL.get(a.kind, a.kind.title())
    p.project_id, p.project_title = a.project_id, proj.title if proj else ""
    p.location = ASSET_LOCATION.get(a.kind, "Asset Library")
    p.details = {"status": a.status, "kind": a.kind, "shot_id": a.shot_id}
    if proj is not None and proj.deleted_at is not None:
        return p.refuse("Its project is in Trash; restore or delete the project instead.")
    if a.status == "approved":
        return p.refuse("Approved by the reviewer. Reject it in its studio first if you really want to remove it.")
    if refs.get(aid):
        return p.refuse("In use: " + "; ".join(sorted(set(refs[aid]))[:4]) + ".")
    if a.job_id and db.scalar(select(GenerationJob.status).where(GenerationJob.id == a.job_id)) in ACTIVE:
        return p.refuse("Its generation job is still running.")
    others = [x for x in shared.get(a.relative_path, []) if x != aid]
    if others:
        p.warnings.append(f"The file is shared with asset(s) {', '.join(map(str, others))}; it stays on disk.")
    else:
        path = resolve_managed(a.relative_path)
        p.files = [path] if path.exists() else []
        if not path.exists():
            p.warnings.append("The file is already missing from disk; only the record is removed.")
    p.rows = {"assets": [dump(a)]}
    p.apply = lambda s: s.delete(s.get(Asset, aid))
    return p


def _plan_render(db: Session, rid: str) -> Plan:
    r = db.get(RenderJob, rid)
    p = Plan("render", rid)
    if r is None:
        return p.refuse("Already in Trash." if _in_trash(db, "render", rid) else "This item no longer exists.")
    proj = _project(db, r.project_id)
    p.label = Path(r.relative_path).name if r.relative_path else f"{r.kind} render {rid[:8]}"
    p.item_type = "Final film" if r.kind == "final" else "Preview render"
    p.project_id, p.project_title, p.location = r.project_id, proj.title if proj else "", "Editing Studio"
    p.details = {"status": r.status, "kind": r.kind}
    if r.status in ACTIVE:
        return p.refuse("This render is still running; cancel it first.")
    if r.output.get("approved_at"):
        return p.refuse("This final film was approved; it is kept.")
    if r.relative_path:
        film = resolve_managed(r.relative_path)
        p.files = [f for f in (film, film.parent / "contact" / film.stem) if f.exists()]
    p.rows = {"render_jobs": [dump(r)]}
    p.apply = lambda s: s.delete(s.get(RenderJob, rid))
    return p


def _plan_timeline(db: Session, tid: int) -> Plan:
    t = db.get(Timeline, tid)
    p = Plan("timeline", str(tid))
    if t is None:
        return p.refuse("Already in Trash." if _in_trash(db, "timeline", str(tid)) else "This item no longer exists.")
    proj = _project(db, t.project_id)
    p.label, p.item_type, p.location = f"Timeline v{t.version}", "Timeline version", "Editing Studio"
    p.project_id, p.project_title = t.project_id, proj.title if proj else ""
    p.details = {"status": t.status}
    latest = db.scalar(select(func.max(Timeline.version)).where(Timeline.project_id == t.project_id))
    if t.status == "approved":
        return p.refuse("Approved timeline versions are kept.")
    if t.version == latest:
        return p.refuse("This is the current timeline version.")
    if db.scalar(select(func.count()).select_from(RenderJob).where(RenderJob.timeline_id == tid)):
        return p.refuse("A render was made from this version; delete its renders first.")
    if db.scalar(select(func.count()).select_from(AudioMix).where(AudioMix.timeline_id == tid)):
        return p.refuse("An audio mix is laid against this version.")
    if db.scalar(select(func.count()).select_from(Timeline).where(Timeline.parent_id == tid)):
        p.warnings.append("Later versions were edited from this one; their content is complete on its own.")
    p.rows = {"timelines": [dump(t)]}
    p.apply = lambda s: s.delete(s.get(Timeline, tid))
    return p


def design_folder(design_id: int) -> Path:
    from app.design.service import root as design_root
    return Path(design_root()) / f"design_{design_id}"


def _plan_design(db: Session, did: int) -> Plan:
    d = db.get(DesignDocument, did)
    p = Plan("design", str(did))
    if d is None:
        return p.refuse("Already in Trash." if _in_trash(db, "design", str(did)) else "This item no longer exists.")
    proj = _project(db, d.project_id)
    p.label, p.item_type, p.location = d.title, "Poster / banner design", "Poster & Banner Studio"
    p.project_id, p.project_title = d.project_id, proj.title if proj else ""
    arts = list(db.scalars(select(DesignArtwork).where(DesignArtwork.design_id == did)))
    if any(a.status in ACTIVE for a in arts):
        return p.refuse("Artwork for this design is still being generated.")
    versions = list(db.scalars(select(DesignVersion).where(DesignVersion.design_id == did)))
    exports = list(db.scalars(select(DesignExport).where(DesignExport.design_id == did)))
    if any(v.status == "approved" for v in versions):
        p.warnings.append("This design has an approved version; it goes to Trash with the design.")
    folder = resolve_managed(design_folder(did))
    p.files = [folder] if folder.exists() else []
    p.details = {"versions": len(versions), "artworks": len(arts), "exports": len(exports)}
    p.rows = {"design_documents": [dump(d)], "design_versions": [dump(v) for v in versions],
              "design_artworks": [dump(a) for a in arts], "design_exports": [dump(e) for e in exports]}
    p.apply = lambda s: s.delete(s.get(DesignDocument, did))
    return p


def _plan_design_export(db: Session, eid: int) -> Plan:
    e = db.get(DesignExport, eid)
    p = Plan("design_export", str(eid))
    if e is None:
        return p.refuse("Already in Trash." if _in_trash(db, "design_export", str(eid)) else "This item no longer exists.")
    d = db.get(DesignDocument, e.design_id)
    p.label, p.item_type, p.location = Path(e.relative_path).name, f"{e.format.upper()} export", "Poster & Banner Studio"
    if d is not None:
        proj = _project(db, d.project_id)
        p.project_id, p.project_title = d.project_id, proj.title if proj else ""
    f = resolve_managed(design_folder(e.design_id) / e.relative_path)
    p.files = [f] if f.exists() else []
    p.rows = {"design_exports": [dump(e)]}
    p.apply = lambda s: s.delete(s.get(DesignExport, eid))
    return p


def _plan_document(db: Session, did: int) -> Plan:
    d = db.get(ProjectDocument, did)
    p = Plan("document", str(did))
    if d is None:
        return p.refuse("Already in Trash." if _in_trash(db, "document", str(did)) else "This item no longer exists.")
    proj = _project(db, d.project_id)
    p.label, p.item_type, p.location = d.original_filename, f"{d.format.upper()} document", "Project documents"
    p.project_id, p.project_title = d.project_id, proj.title if proj else ""
    p.details = {"status": d.status, "role": d.role}
    if proj is not None and proj.deleted_at is not None:
        return p.refuse("Its project is in Trash; restore or delete the project instead.")
    cited = db.scalar(select(func.count()).select_from(EvidenceItem).where(EvidenceItem.document_id == d.document_id))
    if cited:
        return p.refuse(f"Cited {cited} time(s) as evidence in the investigation; it is kept.")
    path = resolve_managed(f"incident_documents/{d.stored_filename}")
    p.files = [path] if path.exists() else []
    if not path.exists():
        p.warnings.append("The file is already missing from disk; only the record is removed.")
    chunks = list(db.scalars(select(DocumentChunk).where(DocumentChunk.document_id == d.document_id)))
    if chunks:
        p.warnings.append(f"Its {len(chunks)} search passage(s) are removed with it and come back if it is restored.")
    p.warnings.append("Text already taken from it into briefs or screenplays is not changed.")
    p.rows = {"project_documents": [dump(d)], "document_chunks": [dump(c) for c in chunks]}
    doc_id = d.document_id

    def remove(s: Session) -> None:
        for c in s.scalars(select(DocumentChunk).where(DocumentChunk.document_id == doc_id)):
            s.delete(c)
        s.delete(s.get(ProjectDocument, did))
    p.apply = remove
    return p


FILE_FOLDERS = ("assets", "audio", "renders", "incident_documents")             # where untracked files may be offered for deletion


def _project_of(rel: str) -> int | None:
    for part in Path(rel).parts[1:2]:
        if part.startswith("project_") and part[8:].isdigit():
            return int(part[8:])
    return None


def _plan_file(db: Session, fid: str, mentions: dict | None) -> Plan:
    """A file in a project folder that no record owns or names. The reference checks are repeated here, so a stale
    list in the browser can never delete a file that has since become used."""
    p = Plan("file", fid)
    key, _, rel = fid.partition(":")
    if key != "data" or not rel:
        return p.refuse("Only files in project folders can be deleted this way.")
    path = resolve_managed(rel)
    rel = path.relative_to(data_root()).as_posix()
    p.ref_id, p.label, p.item_type, p.location = f"data:{rel}", path.name, "File without a record", "Project folders"
    parts = Path(rel).parts
    if parts[0] not in FILE_FOLDERS or any(x.startswith("work_") for x in parts):
        return p.refuse("This file is not in a project folder Cinesaturn manages this way.")
    if not path.is_file():
        return p.refuse("Already in Trash." if _in_trash(db, "file", p.ref_id) else "This file no longer exists.")
    pid = _project_of(rel)
    proj = _project(db, pid)
    p.project_id, p.project_title = pid, proj.title if proj else ""
    if proj is not None and proj.deleted_at is not None:
        return p.refuse("Its project is in Trash; restore or delete the project instead.")
    if db.scalar(select(func.count()).select_from(Asset).where(Asset.relative_path == rel)):
        return p.refuse("An asset record owns this file; delete the asset instead.")
    for r in db.scalars(select(RenderJob).where(RenderJob.relative_path.is_not(None))):
        film = Path(r.relative_path)
        if rel == film.as_posix() or rel.startswith((film.parent / "contact" / film.stem).as_posix() + "/"):
            return p.refuse("Part of a render; delete the render instead.")
    if mentions is None:
        return p.refuse("The database could not be checked completely, so this file is kept.")
    if mentions.get(path.name):
        return p.refuse("Still named by " + ", ".join(sorted(mentions[path.name])[:3]) + ".")
    if pid is not None:
        busy = db.scalar(select(func.count()).select_from(GenerationJob)
                         .where(GenerationJob.project_id == pid, GenerationJob.status.in_(ACTIVE)))
        busy += db.scalar(select(func.count()).select_from(RenderJob)
                          .where(RenderJob.project_id == pid, RenderJob.status.in_(ACTIVE)))
        if busy:
            return p.refuse("A job is running for this project and may be using its files.")
    p.warnings.append("No record refers to this file, so Cinesaturn cannot tell where it came from.")
    p.files = [path]
    p.apply = lambda _s: None
    return p


BACKUP_GROUPS = (("studio", "Studio backup"), ("pre_upgrade", "Pre-upgrade database copy"),
                 ("export", "Project export"), ("upgrade_report", "Upgrade report"), ("other", "Backup file"))


def backup_group(rel: str) -> tuple[str, str]:
    """(group key, label) of a file under the backup folder; the group decides which copy is the newest."""
    path = Path(rel)
    if path.parts[0] == "studio" and path.name.startswith("cineforge_studio_") and path.suffix == ".zip":
        return "studio", "Studio backup"
    if len(path.parts) == 1 and path.suffix == ".db" and "_pre_" in path.name:
        return "pre_upgrade", "Pre-upgrade database copy"
    if path.parts[0] == "exports" and path.suffix == ".zip":
        project = path.name.rsplit("_", 1)[0]               # project_<id>_<stamp>.zip
        return f"export:{project}", "Project export"
    if path.parts[0] == "upgrade_reports":
        return "upgrade_report", "Upgrade report"
    return "other", "Backup file"


def backup_files() -> list[Path]:
    root = backup_root()
    if not root.exists():
        return []
    from app.production.environment import PROBE_NAME
    return sorted(f for f in root.rglob("*") if f.is_file() and BACKUP_TRASH_DIRNAME not in f.relative_to(root).parts
                  and f.name != PROBE_NAME)


def backup_protection(rel: str, files: list[Path] | None = None) -> str:
    """Why a backup must stay ('' when it may go to Trash)."""
    root = backup_root()
    path = Path(rel)
    if path.name.startswith("."):
        return "A backup is being written; it is in use."
    group, label = backup_group(rel)
    if group == "upgrade_report":
        return "Upgrade reports are audit records of database upgrades; they are kept."
    if group == "other":
        return ""
    files = files if files is not None else backup_files()
    same = [f for f in files if not f.name.startswith(".") and backup_group(f.relative_to(root).as_posix())[0] == group]
    if len(same) <= 1:
        return f"This is the only {label.lower()}; it is always kept."
    newest = max(same, key=lambda f: (f.stat().st_mtime, f.name))
    if newest.relative_to(root).as_posix() == path.as_posix():
        return f"This is the newest {label.lower()}; it is always kept."
    return ""


def _plan_backup(db: Session, fid: str) -> Plan:
    p = Plan("backup", fid, root_key="backups")
    key, _, rel = fid.partition(":")
    if key != "backups" or not rel:
        return p.refuse("Not a backup file.")
    root = backup_root()
    path = resolve_managed(rel, root)
    rel = path.relative_to(root).as_posix()
    p.ref_id, p.label, p.location = f"backups:{rel}", path.name, "Backups"
    p.item_type = backup_group(rel)[1]
    if not path.is_file():
        return p.refuse("Already in Trash." if _in_trash(db, "backup", p.ref_id) else "This backup no longer exists.")
    reason = backup_protection(rel)
    if reason:
        return p.refuse(reason)
    p.warnings.append("Deleting a backup from the Trash later needs a second confirmation.")
    p.files = [path]
    p.apply = lambda _s: None
    return p


def project_folders(pid: int) -> list[Path]:
    root = data_root()
    return [root / "assets" / f"project_{pid}", root / "audio" / f"project_{pid}", root / "renders" / f"project_{pid}"]


def _plan_project(db: Session, pid: int) -> Plan:
    proj = db.get(Project, pid)
    p = Plan("project", str(pid))
    if proj is None:
        return p.refuse("This project no longer exists.")
    if proj.deleted_at is not None:
        return p.refuse("Already in Trash.")
    p.label, p.item_type, p.location = proj.title, "Project", "My Projects"
    p.project_id, p.project_title = pid, proj.title
    busy = db.scalar(select(func.count()).select_from(GenerationJob)
                     .where(GenerationJob.project_id == pid, GenerationJob.status.in_(ACTIVE)))
    busy += db.scalar(select(func.count()).select_from(RenderJob)
                      .where(RenderJob.project_id == pid, RenderJob.status.in_(ACTIVE)))
    if busy:
        return p.refuse(f"{busy} job(s) are still running for this project; wait for them or cancel them first.")
    root = data_root()
    folders = project_folders(pid)
    # files under this project's folders that another project's asset rows use stay where they are
    foreign = {a.relative_path for a in db.scalars(select(Asset).where(Asset.project_id != pid))
               if any(inside(root / a.relative_path, f) for f in folders)}
    keep = {(root / r).resolve() for r in foreign}
    files: list[Path] = []
    for f in folders:
        if f.exists():
            files += [x for x in f.rglob("*") if x.is_file() and x.resolve() not in keep]
    docs = list(db.scalars(select(ProjectDocument).where(ProjectDocument.project_id == pid)))
    for d in docs:
        path = root / "incident_documents" / d.stored_filename
        if path.exists():
            files.append(path)
    p.files = [resolve_managed(f) for f in files]
    counts = dict(db.execute(select(Asset.kind, func.count()).where(Asset.project_id == pid).group_by(Asset.kind)).all())
    outside = [a.id for a in db.scalars(select(Asset).where(Asset.project_id == pid))
               if not any(inside(root / a.relative_path, f) for f in folders)]
    designs = db.scalar(select(func.count()).select_from(DesignDocument).where(DesignDocument.project_id == pid))
    p.details = {"images": counts.get("image", 0), "videos": counts.get("video", 0), "audio": counts.get("audio", 0),
                 "documents": len(docs), "renders": db.scalar(select(func.count()).select_from(RenderJob)
                                                              .where(RenderJob.project_id == pid)),
                 "approved_assets": db.scalar(select(func.count()).select_from(Asset)
                                              .where(Asset.project_id == pid, Asset.status == "approved")),
                 "shared_files_kept": len(keep), "linked_designs_kept": designs, "archived": proj.archived_at is not None}
    if keep:
        p.warnings.append(f"{len(keep)} file(s) in this project's folders are used by other projects; they stay.")
    if outside:
        p.warnings.append(f"{len(outside)} asset file(s) of this project live outside its folders; they stay.")
    if designs:
        p.warnings.append(f"{designs} linked poster design(s) stay in Poster & Banner Studio.")
    if p.details["approved_assets"]:
        p.warnings.append(f"It has {p.details['approved_assets']} approved asset(s); they move to Trash with it.")
    p.rows = {}                                            # rows stay in the database (deleted_at marks it)

    def mark(s: Session) -> None:
        s.get(Project, pid).deleted_at = utc_now()
    p.apply = mark
    return p


def plan(db: Session, kind: str, ref, *, _cache: dict | None = None) -> Plan:
    if kind not in KINDS:
        raise StorageError(f"Unknown item type '{kind}'.")
    if kind == "asset":
        cache = _cache if _cache is not None else {}
        if "refs" not in cache:
            cache["refs"], cache["shared"] = references.asset_references(db), references.shared_files(db)
        return _plan_asset(db, int(ref), cache["refs"], cache["shared"])
    if kind == "render":
        return _plan_render(db, str(ref))
    if kind == "timeline":
        return _plan_timeline(db, int(ref))
    if kind == "design":
        return _plan_design(db, int(ref))
    if kind == "design_export":
        return _plan_design_export(db, int(ref))
    if kind == "document":
        return _plan_document(db, int(ref))
    if kind == "file":
        cache = _cache if _cache is not None else {}
        if "mentions" not in cache:
            cache["mentions"] = references.file_mentions(db)
        return _plan_file(db, str(ref), cache["mentions"])
    if kind == "backup":
        return _plan_backup(db, str(ref))
    return _plan_project(db, int(ref))


# ---------------------------------------------------------------- operations

def preview(db: Session, items: list[dict]) -> dict:
    cache: dict = {}
    plans = [plan(db, i["kind"], i["id"], _cache=cache).public() for i in items]
    ok = [x for x in plans if x["ok"]]
    return {"items": plans, "count": len(ok), "bytes": sum(x["bytes"] for x in ok), "refused": len(plans) - len(ok)}


def _rel(path: Path, root: Path | None = None) -> str:
    return path.resolve().relative_to(root or data_root()).as_posix()


def _root(entry: dict) -> Path:
    """Root of a trash file entry: the data folder unless recorded otherwise (backups)."""
    return root_for(entry.get("root", "data"))


def _move_to_trash(p: Plan, token: str) -> list[dict]:
    moved: list[dict] = []
    root = root_for(p.root_key)
    try:
        for src in p.files:
            if not src.exists():
                continue
            entry = {"original": _rel(src, root), "bytes": size_of(src), "sha256": sha256(src), "dir": src.is_dir()}
            if p.root_key != "data":
                entry["root"] = p.root_key
            dst = trash_root_for(p.root_key) / token / entry["original"]
            move(src, dst)
            entry["trash"] = _rel(dst, root)
            moved.append(entry)
            remove_empty_dirs(src.parent, root)
    except OSError as exc:
        _move_back(moved)
        raise StorageError(f"Could not move '{src.name}' to Trash: {exc.strerror or exc}. Nothing was deleted.", 409)
    return moved


def _move_back(moved: list[dict]) -> dict[str, str]:
    """Move files back to their original place; returns {original: restored_as} for renamed ones."""
    renamed: dict[str, str] = {}
    for e in reversed(moved):
        root = _root(e)
        src = root / e["trash"]
        if not src.exists():
            continue
        target = free_target(root / e["original"])
        move(src, target)
        remove_empty_dirs(src.parent, trash_root_for(e.get("root", "data")))
        if _rel(target, root) != e["original"]:
            renamed[e["original"]] = _rel(target, root)
    return renamed


def to_trash(db: Session, items: list[dict]) -> dict:
    """Move every eligible item to Trash. Ineligible ones are reported and left untouched."""
    done, refused, cache = [], [], {}
    for i in items:
        p = plan(db, i["kind"], i["id"], _cache=cache)
        if not p.ok:
            refused.append(p.public())
            continue
        token = uuid.uuid4().hex
        info = p.public()
        moved = _move_to_trash(p, token)
        try:
            p.apply(db)
            item = TrashItem(kind=p.kind, ref_id=p.ref_id, label=p.label[:300], item_type=p.item_type,
                             project_id=p.project_id, project_title=p.project_title[:200], location=p.location,
                             size_bytes=sum(e["bytes"] for e in moved), status="trashed", rows=p.rows, files=moved,
                             note="; ".join(p.warnings)[:1000])
            db.add(item)
            db.commit()
        except Exception:
            db.rollback()
            _move_back(moved)
            raise
        cache.clear()                                       # references changed
        done.append({**info, "trash_id": item.id, "bytes": item.size_bytes})
    return {"trashed": done, "refused": refused, "bytes": sum(d["bytes"] for d in done)}


def serialize(t: TrashItem) -> dict:
    return {"id": t.id, "kind": t.kind, "ref_id": t.ref_id, "label": t.label, "type": t.item_type,
            "project_id": t.project_id, "project": t.project_title, "location": t.location, "bytes": t.size_bytes,
            "files": len(t.files or []), "status": t.status, "note": t.note,
            "deleted_at": t.deleted_at.isoformat() if t.deleted_at else None,
            "finished_at": t.finished_at.isoformat() if t.finished_at else None}


def list_trash(db: Session) -> dict:
    items = [serialize(t) for t in db.scalars(select(TrashItem).where(TrashItem.status == "trashed")
                                              .order_by(TrashItem.deleted_at.desc()))]
    return {"items": items, "count": len(items), "bytes": sum(i["bytes"] for i in items),
            "on_disk_bytes": size_of(trash_root()) + size_of(trash_root_for("backups")), "location": str(trash_root()),
            "backup_location": str(trash_root_for("backups"))}


def _reinsert(db: Session, table: str, rows: list[dict], id_map: dict) -> None:
    model = MODELS[table]
    for r in rows:
        data = dict(r)
        if "design_id" in data and ("design_documents", data["design_id"]) in id_map:
            data["design_id"] = id_map[("design_documents", data["design_id"])]
        pk = data.get("id")
        if pk is not None and db.get(model, _dec(pk)) is not None:   # id taken since deletion: take a new one
            data.pop("id")
        obj = load(model, data)
        db.add(obj)
        db.flush()
        if pk is not None and obj.id != pk:
            id_map[(table, pk)] = obj.id


def restore(db: Session, ids: list[int]) -> dict:
    results = []
    for tid in ids:
        t = db.get(TrashItem, tid)
        if t is None or t.status != "trashed":
            results.append({"id": tid, "ok": False, "reason": "Not in Trash."})
            continue
        if t.kind in ("asset", "render", "timeline", "document", "file") and t.project_id is not None:
            proj = db.get(Project, t.project_id)
            if proj is None:
                results.append({"id": tid, "ok": False, "reason": "Its project no longer exists."})
                continue
            if proj.deleted_at is not None:
                results.append({"id": tid, "ok": False, "reason": "Its project is in Trash; restore the project first."})
                continue
        if t.kind == "design_export" and db.get(DesignDocument, int(t.rows["design_exports"][0]["design_id"])) is None:
            results.append({"id": tid, "ok": False, "reason": "Its design is no longer there; restore the design first."})
            continue
        files = list(t.files or [])
        if t.kind == "design":                              # a design restored under a new id needs its own folder
            old = int(t.ref_id)
            if db.get(DesignDocument, old) is not None:
                new_id = (db.scalar(select(func.max(DesignDocument.id))) or 0) + 1
                files = [{**e, "original": e["original"].replace(f"design_{old}", f"design_{new_id}", 1)} for e in files]
                t.rows["design_documents"][0]["id"] = new_id
        renamed = _move_back(files)
        try:
            id_map: dict = {}
            for table in ("design_documents", "design_versions", "design_artworks", "design_exports",
                          "assets", "render_jobs", "timelines", "project_documents", "document_chunks"):
                if table in (t.rows or {}):
                    _reinsert(db, table, t.rows[table], id_map)
            if t.kind == "project":
                db.get(Project, int(t.ref_id)).deleted_at = None
            for old, new in renamed.items():                # a file came back under a new name: point rows at it
                for a in db.scalars(select(Asset).where(Asset.relative_path == old)):
                    a.relative_path = new
                for r in db.scalars(select(RenderJob).where(RenderJob.relative_path == old)):
                    r.relative_path = new
                if old.startswith("incident_documents/"):
                    for d in db.scalars(select(ProjectDocument)
                                        .where(ProjectDocument.stored_filename == old.split("/", 1)[1])):
                        d.stored_filename = new.split("/", 1)[1]
            t.status, t.finished_at = "restored", utc_now()
            if renamed:
                t.note = (t.note + "; " if t.note else "") + f"{len(renamed)} file(s) restored under a new name"
            db.commit()
        except Exception as exc:
            db.rollback()
            for e in files:                                 # put the files back into Trash
                orig = _root(e) / renamed.get(e["original"], e["original"])
                if orig.exists():
                    move(orig, _root(e) / e["trash"])
            results.append({"id": tid, "ok": False, "reason": f"Restore failed: {exc}"})
            continue
        results.append({"id": tid, "ok": True, "label": t.label, "renamed": renamed})
    return {"results": results, "restored": sum(1 for r in results if r["ok"])}


def purge(db: Session, ids: list[int]) -> dict:
    """Permanently delete trashed items: their files are removed from disk; a project's rows are deleted."""
    import shutil

    results, freed = [], 0
    for tid in ids:
        t = db.get(TrashItem, tid)
        if t is None or t.status != "trashed":
            results.append({"id": tid, "ok": False, "reason": "Not in Trash."})
            continue
        failed, remaining = [], []
        for e in t.files or []:
            path = _root(e) / e["trash"]
            troot = trash_root_for(e.get("root", "data"))
            if not inside(path, troot):
                failed.append(e["original"])
                remaining.append(e)
                continue
            try:
                if path.is_dir():
                    shutil.rmtree(path)
                elif path.exists():
                    path.unlink()
                freed += e["bytes"]
                remove_empty_dirs(path.parent, troot)
            except OSError:
                failed.append(e["original"])
                remaining.append(e)
        if failed:
            t.files = remaining
            t.size_bytes = sum(e["bytes"] for e in remaining)
            t.note = (t.note + "; " if t.note else "") + f"{len(failed)} file(s) could not be removed (in use?)"
            db.commit()
            results.append({"id": tid, "ok": False, "reason": f"{len(failed)} file(s) could not be removed; try again "
                            "after closing programs that use them."})
            continue
        if t.kind == "project":
            proj = db.get(Project, int(t.ref_id))
            if proj is not None:
                db.delete(proj)                             # cascades to all project rows
        t.status, t.finished_at, t.files = "purged", utc_now(), []
        db.commit()
        results.append({"id": tid, "ok": True, "label": t.label})
    return {"results": results, "purged": sum(1 for r in results if r["ok"]), "freed_bytes": freed}


def empty(db: Session) -> dict:
    ids = list(db.scalars(select(TrashItem.id).where(TrashItem.status == "trashed")))
    return purge(db, ids)
