"""Generated-audio library: browse, search, filter, sort, rename, export, save to a project, delete."""
import hashlib
import shutil

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import DATA_DIR
from app.models.gpu_asset import Asset
from app.models.project import Project
from app.models.voice_studio import VoiceStudioAsset, VoiceStudioProfile
from app.voice import audio_io, generation, storage
from app.voice.consent import audit

SORTS = {"newest": VoiceStudioAsset.created_at.desc(), "oldest": VoiceStudioAsset.created_at.asc(),
         "title": VoiceStudioAsset.title.asc(), "longest": VoiceStudioAsset.duration_s.desc()}


class LibraryError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message, self.status = message, status


def browse(db: Session, q: str = "", profile_id: int | None = None, language: str | None = None,
           project_id: int | None = None, status: str | None = None, sort: str = "newest", limit: int = 200) -> list[dict]:
    stmt = select(VoiceStudioAsset)
    if q:
        like = f"%{q.strip()[:100]}%"
        stmt = stmt.where(or_(VoiceStudioAsset.title.ilike(like), VoiceStudioAsset.text.ilike(like)))
    if profile_id:
        stmt = stmt.where(VoiceStudioAsset.profile_id == profile_id)
    if language:
        stmt = stmt.where(VoiceStudioAsset.language == language)
    if project_id is not None:
        stmt = stmt.where(VoiceStudioAsset.project_id == project_id)
    if status:
        stmt = stmt.where(VoiceStudioAsset.status == status)
    stmt = stmt.order_by(SORTS.get(sort, SORTS["newest"])).limit(min(max(limit, 1), 500))
    return [generation.serialize(db, a) for a in db.scalars(stmt)]


def rename(db: Session, a: VoiceStudioAsset, title: str) -> VoiceStudioAsset:
    t = (title or "").strip()[:200]
    if not t:
        raise LibraryError("Title is required.", 422)
    a.title = t
    db.commit()
    return a


def export(db: Session, a: VoiceStudioAsset, folder: str, fmt: str = "wav", sample_rate: int = 48000, channels: int = 1,
           loudness: float | None = -16.0, filename: str | None = None) -> dict:
    """Writes a delivery file to a folder the user chose. The stitched original is never modified."""
    src = generation.audio_path(a)
    dest = storage.export_target(folder)
    name = storage.safe_name(filename or a.title or f"voice_{a.id}", f"voice_{a.id}")
    out = storage.unique_path(dest, f"{name}.{fmt}")
    audio_io.finish(src, out, fmt, sample_rate, channels, loudness)
    audit(db, "exported", a.profile_id, asset_id=a.id, format=fmt)
    db.commit()
    return {"path": str(out), "bytes": out.stat().st_size, "format": fmt, "sample_rate": sample_rate, "channels": channels}


def save_to_project(db: Session, a: VoiceStudioAsset, project_id: int) -> Asset:
    """Adds the audio to a project's assets (Audio Studio / Editing Studio) as a candidate, with full metadata.
    A copy is made in the project's audio folder; the library original stays where it is."""
    project = db.get(Project, project_id)
    if project is None:
        raise LibraryError("Project not found.", 404)
    src = generation.audio_path(a)
    folder = DATA_DIR / "audio" / f"project_{project.id}" / "voice_studio"
    folder.mkdir(parents=True, exist_ok=True)
    take = (a.checks or {}).get("take", 1)
    out = storage.unique_path(folder, f"voice_{a.id:06d}_take{take:02d}.wav")
    shutil.copy2(src, out)
    data = out.read_bytes()
    p = db.get(VoiceStudioProfile, a.profile_id) if a.profile_id else None
    asset = Asset(project_id=project.id, kind="audio", status="candidate", storyboard_id=None, shot_id=None, variant=0,
                  relative_path=out.relative_to(DATA_DIR).as_posix(), sha256=hashlib.sha256(data).hexdigest(),
                  spec={"category": "voice_studio",
                        "licence": ("piper voice: " + str(a.settings.get("licence") or "see model card")) if a.engine_id == "piper" else "original",
                        "licence_meaning": (f"Generated with the Piper voice {a.settings.get('piper_voice')}; the voice's "
                                            "dataset licence applies (Settings -> Piper text-to-speech)")
                        if a.engine_id == "piper" else "Generated in Voice Studio from an authorised voice profile",
                        "original_filename": out.name, "duration": a.duration_s, "text": a.text[:5000],
                        "title": a.title, "language": a.language, "suggested_track": "narration"},
                  generation={"provider": "piper" if a.engine_id == "piper" else "voice_studio", "engine": a.engine_id, "model_revision": a.model_revision,
                              "voice_profile_id": a.profile_id, "voice_profile_name": p.name if p else None,
                              "voice_profile_version": a.profile_version, "language": a.language,
                              "settings": {k: v for k, v in a.settings.items() if k != "pronunciations"},
                              "voice_studio_asset_id": a.id, "take": take})
    db.add(asset)
    db.flush()
    a.project_id, a.project_asset_id = project.id, asset.id
    audit(db, "saved_to_project", a.profile_id, asset_id=a.id, project_id=project.id, project_asset_id=asset.id)
    db.commit()
    return asset


def delete(db: Session, a: VoiceStudioAsset, confirm: bool) -> dict:
    """Deletes the library item and its folder (inside GeneratedAudio only). A copy already saved to a project
    stays with the project."""
    if not confirm:
        raise LibraryError("Confirm the deletion.", 422)
    if a.status in ("queued", "generating"):
        raise LibraryError("Cancel the generation first.", 409)
    folder = storage.resolve(a.folder) if a.folder else None
    root = (storage.data_dir() / "GeneratedAudio").resolve()
    if folder is not None and root not in folder.parents:
        raise LibraryError("Refusing to delete outside the generated-audio folder.", 500)
    aid, pid = a.id, a.profile_id
    db.delete(a)
    audit(db, "deleted_audio", pid, asset_id=aid)
    db.commit()
    if folder is not None and folder.exists():
        shutil.rmtree(folder)
    return {"deleted": aid}
