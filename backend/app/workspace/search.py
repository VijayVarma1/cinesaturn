"""Global search over the local studio database: projects, workflows, screenplays and scenes, characters and
locations, assets, documents (names and extracted text) and Poster & Banner Studio designs.

Plain case-insensitive matching in the local SQLite database; nothing leaves the machine and nothing is changed.
Every result carries a `target` the interface uses to open the right place: a project (`project_id`), a studio page
(`page`), and for archived projects the project itself, because the studios list active projects only.
"""
from __future__ import annotations

from pathlib import PurePosixPath

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import Project, ProjectDocument
from app.models.design import DesignDocument
from app.models.document import DocumentChunk
from app.models.gpu_asset import Asset
from app.models.screenplay import SP_SUPERSEDED, Screenplay, ScreenplayScene
from app.models.storyboard import VisualIdentity

MIN_QUERY = 2
PER_GROUP = 8
ASSET_PAGE = {"image": "images", "video": "video", "audio": "audio"}


def _like(q: str) -> str:
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _snippet(text: str, q: str, width: int = 70) -> str:
    i = text.lower().find(q.lower())
    if i < 0:
        return text[: width * 2].strip()
    start, end = max(0, i - width), min(len(text), i + len(q) + width)
    return ("…" if start else "") + " ".join(text[start:end].split()) + ("…" if end < len(text) else "")


def _target(project: Project | None, page: str) -> dict:
    if project is None:
        return {"page": page, "project_id": None}
    if project.archived_at is not None:      # studios show active projects only: open the project itself
        return {"page": "project", "project_id": project.id}
    return {"page": page, "project_id": project.id}


def search(db: Session, query: str) -> dict:
    q = " ".join((query or "").split())
    groups: list[dict] = []
    if len(q) < MIN_QUERY:
        return {"query": q, "groups": groups, "total": 0}
    pat, ql = _like(q), q.lower()
    projects = {p.id: p for p in db.scalars(select(Project).where(Project.deleted_at.is_(None)))}   # not Trash

    def proj_label(pid: int | None) -> str:
        p = projects.get(pid) if pid is not None else None
        return (p.title + (" (archived)" if p.archived_at else "")) if p else "No project"

    # Projects
    rows = [p for p in projects.values() if ql in f"{p.title}\n{p.description}\n{p.genre}".lower()]
    rows.sort(key=lambda p: (ql not in p.title.lower(), p.title.lower()))
    groups.append({"key": "projects", "label": "Projects", "results": [
        {"id": f"project-{p.id}", "title": p.title, "description": " · ".join(x for x in (
            p.workflow_id.replace("_", " ").title(), p.status, "archived" if p.archived_at else "") if x),
         "target": {"page": "project", "project_id": p.id}} for p in rows[:PER_GROUP]]})

    # Workflows (registry definitions)
    from app.workflows.registry import list_workflows
    wf = [w for w in list_workflows() if ql in f"{w.name}\n{w.description}".lower()]
    groups.append({"key": "workflows", "label": "Workflows", "results": [
        {"id": f"workflow-{w.id}", "title": w.name, "description": _snippet(w.description, q),
         "target": {"page": "workflows", "project_id": None}} for w in wf[:PER_GROUP]]})

    # Screenplays and scenes (current versions only, not superseded ones)
    scenes: list[dict] = []
    for sp in db.scalars(select(Screenplay).where(Screenplay.status != SP_SUPERSEDED).order_by(Screenplay.id.desc())):
        if ql in (sp.title or "").lower():
            scenes.append({"id": f"screenplay-{sp.id}", "title": sp.title,
                           "description": f"Screenplay v{sp.version} · {sp.status} · {proj_label(sp.project_id)}",
                           "target": _target(projects.get(sp.project_id), "screenplay")})
        for sc in db.scalars(select(ScreenplayScene).where(ScreenplayScene.screenplay_id == sp.id)
                             .order_by(ScreenplayScene.number)):
            heading = (sc.content or {}).get("heading") or (sc.plan_scene or {}).get("title") or ""
            body = " ".join(e.get("text") or "" for e in (sc.content or {}).get("elements", []) if isinstance(e, dict))
            if ql in heading.lower() or ql in body.lower():
                scenes.append({"id": f"scene-{sc.id}", "title": f"Scene {sc.number}: {heading or 'untitled'}",
                               "description": (_snippet(body, q) if ql in body.lower() and ql not in heading.lower()
                                               else f"{sp.title} · {proj_label(sp.project_id)}"),
                               "target": _target(projects.get(sp.project_id), "screenplay")})
        if len(scenes) >= PER_GROUP:
            break
    groups.append({"key": "scenes", "label": "Screenplays and scenes", "results": scenes[:PER_GROUP]})

    # Characters, locations and props (storyboard visual identities)
    ids = db.scalars(select(VisualIdentity).where(or_(VisualIdentity.name.ilike(pat, escape="\\"),
                                                      VisualIdentity.prompt_fragment.ilike(pat, escape="\\")))
                     .order_by(VisualIdentity.name).limit(PER_GROUP))
    groups.append({"key": "identities", "label": "Characters and locations", "results": [
        {"id": f"identity-{v.id}", "title": v.name, "description": f"{v.kind.title()} · {proj_label(v.project_id)}"
         + (" · locked" if v.locked else ""), "target": _target(projects.get(v.project_id), "storyboard")}
        for v in ids]})

    # Assets and media (file name, shot, review note)
    assets = db.scalars(select(Asset).where(or_(Asset.relative_path.ilike(pat, escape="\\"),
                                                Asset.shot_id.ilike(pat, escape="\\"),
                                                Asset.review_note.ilike(pat, escape="\\")))
                        .order_by(Asset.created_at.desc()).limit(PER_GROUP))
    groups.append({"key": "assets", "label": "Assets and media", "results": [
        {"id": f"asset-{a.id}", "title": PurePosixPath(a.relative_path).name,
         "description": " · ".join(x for x in (a.kind, a.status, f"shot {a.shot_id}" if a.shot_id else "",
                                               proj_label(a.project_id)) if x),
         "target": _target(projects.get(a.project_id), ASSET_PAGE.get(a.kind, "assets"))} for a in assets]})

    # Documents: file names, then extracted text
    docs: list[dict] = []
    seen: set[str] = set()
    for d in db.scalars(select(ProjectDocument).where(ProjectDocument.original_filename.ilike(pat, escape="\\"),
                                                      ProjectDocument.superseded_by.is_(None)).limit(PER_GROUP)):
        seen.add(d.document_id)
        docs.append({"id": f"document-{d.document_id}", "title": d.original_filename,
                     "description": f"{d.format.upper()} · {d.page_count or '?'} page(s) · {proj_label(d.project_id)}",
                     "target": {"page": "project-documents", "project_id": d.project_id}})
    if len(docs) < PER_GROUP:
        names = {d.document_id: d for d in db.scalars(select(ProjectDocument))}
        for ch in db.scalars(select(DocumentChunk).where(DocumentChunk.text.ilike(pat, escape="\\"))
                             .order_by(DocumentChunk.project_id, DocumentChunk.document_id, DocumentChunk.chunk)):
            if ch.document_id in seen or len(docs) >= PER_GROUP:
                continue
            seen.add(ch.document_id)
            d = names.get(ch.document_id)
            docs.append({"id": f"document-{ch.document_id}", "title": d.original_filename if d else "Document",
                         "description": (f"p. {ch.page} · " if ch.page else "") + _snippet(ch.text, q),
                         "target": {"page": "project-documents", "project_id": ch.project_id}})
    groups.append({"key": "documents", "label": "Documents", "results": docs})

    # Poster & Banner Studio designs (titles only; opens the studio)
    designs = db.scalars(select(DesignDocument).where(DesignDocument.title.ilike(pat, escape="\\"))
                         .order_by(DesignDocument.id.desc()).limit(PER_GROUP))
    groups.append({"key": "designs", "label": "Posters and banners", "results": [
        {"id": f"design-{d.id}", "title": d.title, "description": f"{d.category.replace('_', ' ')} · "
         + proj_label(d.project_id), "target": {"page": "posters", "project_id": None}} for d in designs]})

    trashed = set(db.scalars(select(Project.id).where(Project.deleted_at.is_not(None))))
    for g in groups:                                   # nothing from a project in Trash
        g["results"] = [r for r in g["results"] if r["target"].get("project_id") not in trashed]
    groups = [g for g in groups if g["results"]]
    return {"query": q, "groups": groups, "total": sum(len(g["results"]) for g in groups)}
