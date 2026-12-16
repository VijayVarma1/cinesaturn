"""Who uses an asset? A deep scan of every place the studio records asset ids.

Asset ids are stored under keys containing "asset_id" (asset_id, video_asset_id, approved_asset_id, source_asset_id,
reference_asset_ids, ...) in timelines, audio mixes, identities, renders, other assets' specs and storyboards. The scan
is deliberately generic so a new field is covered automatically. If a JSON column cannot be read, the caller treats
the result as uncertain.
"""
from __future__ import annotations

import re
from collections import defaultdict

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import AudioMix, RenderJob, Storyboard, StoryboardScene, Timeline, VisualIdentity
from app.models.gpu_asset import Asset


def _ids(obj, out: set[int]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if "asset_id" in str(k):
                if isinstance(v, int) and not isinstance(v, bool):
                    out.add(v)
                elif isinstance(v, list):
                    out.update(x for x in v if isinstance(x, int) and not isinstance(x, bool))
            _ids(v, out)
    elif isinstance(obj, list):
        for x in obj:
            _ids(x, out)


def asset_references(db: Session) -> dict[int, list[str]]:
    """{asset_id: ["Timeline v3 (project 1)", ...]} for every asset referenced anywhere."""
    refs: dict[int, list[str]] = defaultdict(list)

    def add(json_value, where: str, exclude: int | None = None) -> None:
        found: set[int] = set()
        _ids(json_value, found)
        for a in found:
            if a != exclude:
                refs[a].append(where)

    for t in db.scalars(select(Timeline)):
        add(t.content, f"editing timeline v{t.version} ({t.status}), project {t.project_id}")
    for m in db.scalars(select(AudioMix)):
        add({"content": m.content, "render": m.render}, f"audio mix v{m.version} ({m.status}), project {m.project_id}")
    for v in db.scalars(select(VisualIdentity)):
        add({"reference_asset_ids": v.reference_asset_ids or []}, f"{v.kind} identity '{v.name}' reference image")
    for r in db.scalars(select(RenderJob)):
        add({"settings": r.settings, "output": r.output}, f"{r.kind} render {r.id[:8]}, project {r.project_id}")
    for sb in db.scalars(select(Storyboard)):
        add({"approval": sb.approval, "identity_versions": sb.identity_versions}, f"storyboard v{sb.version}")
    for sc in db.scalars(select(StoryboardScene)):
        add({"shots": sc.shots, "source": sc.source_scene}, f"storyboard scene {sc.number}")
    for a in db.scalars(select(Asset)):
        add({"spec": a.spec, "generation": a.generation}, f"derived {a.kind} asset {a.id}", exclude=a.id)
    return refs


def shared_files(db: Session) -> dict[str, list[int]]:
    """relative_path -> asset ids, for files used by more than one asset row."""
    by_path: dict[str, list[int]] = defaultdict(list)
    for aid, path in db.execute(select(Asset.id, Asset.relative_path)):
        by_path[path].append(aid)
    return {p: ids for p, ids in by_path.items() if len(ids) > 1}


# ---------------------------------------------------------------- file names recorded anywhere in the database

TABLE_LABELS = {
    "assets": "an asset record", "render_jobs": "a render", "audio_mixes": "an audio mix", "timelines": "an editing timeline",
    "storyboards": "the storyboard", "storyboard_scenes": "the storyboard", "visual_identities": "a character or location",
    "generation_jobs": "a generation job", "design_documents": "a poster design", "design_versions": "a poster design",
    "design_artworks": "a poster design", "design_exports": "a poster design", "project_documents": "a project document",
    "screenplays": "the screenplay", "projects": "the project",
}
_SKIP_TABLES = {"trash_items", "alembic_version", "document_chunks", "document_chunks_fts"}
_NAME = re.compile(r"[^/\\\"'\s:*?<>|]+\.[A-Za-z0-9]{2,5}")


def file_mentions(db: Session) -> dict[str, set[str]] | None:
    """{file name: {where}} for every file name that appears in any database value (JSON included). Files whose name
    is recorded somewhere are still in use even when no asset row owns them (QA frames, references, mix renders).
    None when the database cannot be read completely: callers then treat untracked files as uncertain."""
    out: dict[str, set[str]] = defaultdict(set)
    try:
        tables = [r[0] for r in db.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))]
        for t in tables:
            if t in _SKIP_TABLES or t.startswith("sqlite_") or t.startswith("document_chunks_fts"):
                continue
            where = TABLE_LABELS.get(t, f"the '{t}' records")
            for row in db.execute(text(f'SELECT * FROM "{t}"')):
                for v in row:
                    if isinstance(v, str) and "." in v:
                        for name in _NAME.findall(v):
                            out[name].add(where)
    except Exception:  # noqa: BLE001 - unreadable means uncertain, never "unused"
        return None
    return out
