"""
Image generation engine (shared). Consumes the APPROVED storyboard's
provider-independent image specs; ComfyUI is the first executor.

- Each image is a generation job and, on success, an Asset that stores the
  exact (frozen) spec and generation settings that produced it.
- Files live under DATA_DIR/assets/project_<id>/storyboard_<id>/ (G: drive).
- All image jobs of a batch run under the process-wide GPU lock after the
  GPU coordinator has made ComfyUI the verified owner.
- Variants of a shot use deterministic seeds derived from the shot's seed.
"""

import hashlib
import struct
import uuid
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai import gpu
from app.ai.base import ProviderError
from app.ai.jobs import GPU_LOCK
from app.ai.registry import AIRegistryError, get_config, get_provider, resolve_task
from app.core.config import DATA_DIR
from app.core.database import SessionLocal
from app.core.logging import logged_jobs
from app.director.service import _stage
from app.models import GenerationJob, Project
from app.models.gpu_asset import Asset
from app.models.project import utc_now
from app.storyboard.service import approved_storyboard, export_specs

IMAGE_TASK = "storyboard_image"
MAX_VARIANTS = 4
ASSET_ROOT = DATA_DIR / "assets"


class ImageError(Exception):
    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _png_size(data: bytes) -> tuple[int | None, int | None]:
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        return struct.unpack(">II", data[16:24])
    return None, None


def variant_seed(base: int, variant: int) -> int:
    return base if variant == 0 else (base + variant * 1_000_003) % 2**32


def _specs(db: Session, project: Project):
    sb = approved_storyboard(db, project)
    if sb is None:
        raise ImageError("Images are generated from an approved, current storyboard. Approve one in Storyboard Studio.")
    data = export_specs(db, project, sb.id)
    return sb, {s["shot_id"]: s for s in data["shots"]}


def _assets(db: Session, project_id: int, storyboard_id: int) -> list[Asset]:
    return list(db.scalars(select(Asset).where(
        Asset.project_id == project_id, Asset.storyboard_id == storyboard_id, Asset.kind == "image"
    ).order_by(Asset.shot_id, Asset.variant)))


def _active_jobs(db: Session, project_id: int) -> list[GenerationJob]:
    return list(db.scalars(select(GenerationJob).where(
        GenerationJob.project_id == project_id, GenerationJob.task == IMAGE_TASK,
        GenerationJob.status.in_(["queued", "running"]))))


def start_images(db: Session, project: Project, shot_ids: list[str] | None, mode: str = "missing") -> list[str]:
    stage = _stage(db, project.id, "image_generation")
    if stage is not None and stage.status in ("in_review", "approved", "completed"):
        raise ImageError("The Image generation stage is in review or approved. Reopen it to make changes.")
    if _active_jobs(db, project.id):
        raise ImageError("Images are already being generated for this project.")
    try:
        task, models = resolve_task(IMAGE_TASK)
    except AIRegistryError as exc:
        raise ImageError(str(exc)) from exc
    model = models[0]

    sb, specs = _specs(db, project)
    existing = _assets(db, project.id, sb.id)
    if mode == "missing":
        covered = {a.shot_id for a in existing if a.status != "rejected"}
        # text cards are drawn legibly by app.images.text_cards, not painted by the diffusion model
        targets = [sid for sid in specs if sid not in covered and specs[sid]["shot"]["shot_type"] != "text_card"]
    else:
        unknown = [sid for sid in (shot_ids or []) if sid not in specs]
        if unknown or not shot_ids:
            raise ImageError(f"Unknown or missing shot ids: {', '.join(unknown) or '(none)'}", 422)
        targets = list(dict.fromkeys(shot_ids))
    if not targets:
        raise ImageError("Every shot already has an image. Select shots to make new variants.")

    from app.images.references import missing_portraits, resolve_for_spec

    # Phase 11 (spec 1.4): a character is drawn from an approved reference portrait in every shot, or not at all
    # (owner review of project #22: without one the keeper was a woman, then a man, then a younger man).
    missing = sorted({m for sid in targets for m in missing_portraits(db, specs[sid])})
    if missing:
        raise ImageError("Approve a reference portrait for every character first, so each person looks the same in "
                         "every shot: " + "; ".join(missing) + ". Storyboard Studio → the character → Generate "
                         "candidates → Use as reference.")
    settings = {**model.default_options, **task.options}
    planned = []
    for sid in targets:
        refs = resolve_for_spec(db, specs[sid], settings)
        planned.append((sid, refs))
    if any(refs for _, refs in planned):
        problem = get_provider(model.provider).reference_support(settings) \
            if hasattr(get_provider(model.provider), "reference_support") else "This image provider cannot use reference images."
        if problem:
            raise ImageError(f"Some identities in these shots have reference images, but they cannot be applied: {problem} "
                             "Remove the references in Storyboard Studio to generate without them.")

    job_ids = []
    for sid, refs in planned:
        highest = db.scalar(select(func.max(Asset.variant)).where(
            Asset.storyboard_id == sb.id, Asset.shot_id == sid))
        variant = 0 if highest is None else highest + 1  # (0 is a real variant, not "none")
        if variant > MAX_VARIANTS and mode != "missing":
            raise ImageError(f"Shot {sid} already has {MAX_VARIANTS + 1} variants. Reject or approve before making more.")
        spec = {**specs[sid], "seed": variant_seed(specs[sid]["seed"], variant)}
        if refs:
            spec["references"] = refs
        job = GenerationJob(
            id=str(uuid.uuid4()), project_id=project.id, task=IMAGE_TASK, provider_id=model.provider,
            model_id=model.id, status="queued",
            request={"spec": spec, "storyboard_id": sb.id, "shot_id": sid, "variant": variant,
                     "checkpoint": model.model_name, "settings": settings,
                     "vram_bytes": int((model.vram_gb or 8) * 1024**3)},
        )
        db.add(job)
        job_ids.append(job.id)
    db.commit()
    return job_ids


@logged_jobs("image batch", "generation")
def run_image_batch(job_ids: list[str], session_factory=SessionLocal, sleep=None) -> None:
    """Acquire the GPU for ComfyUI once, then generate each image in order."""
    import time as _time
    sleep = sleep or _time.sleep
    with GPU_LOCK:
        with session_factory() as db:
            jobs = [db.get(GenerationJob, jid) for jid in job_ids]
            jobs = [j for j in jobs if j is not None and j.status == "queued"]
            if not jobs:
                return
            try:
                gpu.acquire(db, "image", required_bytes=jobs[0].request["vram_bytes"], sleep=sleep)
            except gpu.GpuUnavailable as exc:
                for job in jobs:
                    job.status, job.error_code, job.error_message = "failed", "gpu_unavailable", exc.message
                    job.finished_at = utc_now()
                db.commit()
                return
            for job in jobs:
                _run_one(db, job, sleep)


def _run_one(db: Session, job: GenerationJob, sleep) -> None:
    job.status, job.started_at = "running", utc_now()
    db.commit()
    req = job.request
    try:
        reference_images = []
        for ref in req["spec"].get("references") or []:
            path = DATA_DIR / ref["relative_path"]
            data = path.read_bytes() if path.exists() else b""
            if hashlib.sha256(data).hexdigest() != ref["sha256"]:
                raise ProviderError(f"The reference image of {ref['name']} is missing or changed on disk.",
                                    code="reference_changed")
            reference_images.append(data)
        provider = get_provider(job.provider_id)
        kwargs = {"reference_images": reference_images} if reference_images else {}
        result = provider.generate_image(
            req["spec"], req["checkpoint"], req["settings"],
            filename_prefix=f"cineforge/{req['shot_id']}_v{req['variant']:02d}", sleep=sleep, **kwargs,
        )
    except ProviderError as exc:
        job.status, job.error_code, job.error_message = "failed", exc.code, exc.message
        job.finished_at = utc_now()
        db.commit()
        return

    data = result["image"]
    folder = "references" if req.get("reference_for") else f"storyboard_{req['storyboard_id']}"
    relative = Path("assets") / f"project_{job.project_id}" / folder / f"{req['shot_id']}_v{req['variant']:02d}.png"
    target = DATA_DIR / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    width, height = _png_size(data)

    db.add(Asset(
        project_id=job.project_id, kind="image", status="candidate", storyboard_id=req["storyboard_id"],
        shot_id=req["shot_id"], variant=req["variant"], relative_path=relative.as_posix(),
        sha256=hashlib.sha256(data).hexdigest(), width=width, height=height, job_id=job.id,
        spec=req["spec"],
        generation={"provider": job.provider_id, "model": job.model_id, "checkpoint": req["checkpoint"],
                    "settings": req["settings"], "comfy_prompt_id": result["prompt_id"],
                    "duration_ms": result["duration_ms"]},
    ))
    job.status, job.duration_ms, job.finished_at = "succeeded", result["duration_ms"], utc_now()
    job.result_json = {"relative_path": relative.as_posix()}
    db.commit()


# ---------------------------------------------------------------- review

def _asset(db: Session, asset_id: int) -> Asset:
    asset = db.get(Asset, asset_id)
    if asset is None:
        raise ImageError("Asset not found.", 404)
    return asset


def review(db: Session, asset_id: int, decision: str, note: str = "", acknowledge_flags: bool = False) -> Asset:
    asset = _asset(db, asset_id)
    project = db.get(Project, asset.project_id)
    stage_key = {"audio": "audio_production", "video": "video_generation"}.get(asset.kind, "image_generation")
    stage = _stage(db, project.id, stage_key)
    if stage is not None and stage.status in ("in_review", "approved", "completed"):
        raise ImageError(f"The {stage_key.replace('_', ' ')} stage is in review or approved. Reopen it to change approvals.")
    if decision == "approve" and asset.kind == "video" and not acknowledge_flags:
        # Phase 11: a clip the automatic check flagged (or could not check) needs a person who watched it
        from app.video.review import approval_problem

        problem = approval_problem(asset)
        if problem:
            raise ImageError(problem, 428)
    if decision == "approve":
        # one approved take per shot/line; imported audio (no shot_id) can have many approved files
        others = [] if asset.shot_id is None else db.scalars(select(Asset).where(
            Asset.project_id == asset.project_id, Asset.kind == asset.kind, Asset.storyboard_id == asset.storyboard_id,
            Asset.shot_id == asset.shot_id, Asset.status == "approved", Asset.id != asset.id))
        for other in others:
            other.status = "candidate"
        asset.status = "approved"
    elif decision == "reject":
        asset.status = "rejected"
    elif decision == "reset":
        asset.status = "candidate"
    else:
        raise ImageError("Unknown review decision.", 422)
    asset.review_note = (note or "").strip()[:1000]
    asset.reviewed_at = utc_now()
    db.commit()
    db.refresh(asset)
    return asset


def asset_file(db: Session, asset_id: int) -> Path:
    asset = _asset(db, asset_id)
    path = (DATA_DIR / asset.relative_path).resolve()
    if not str(path).startswith(str(DATA_DIR.resolve())) or not path.exists():
        raise ImageError("Image file is missing.", 404)
    return path


def serialize_asset(a: Asset) -> dict:
    return {"id": a.id, "shot_id": a.shot_id, "variant": a.variant, "status": a.status, "width": a.width,
            "height": a.height, "seed": a.spec.get("seed"), "spec_version": a.spec.get("spec_version"),
            "prompt": a.spec.get("prompt"), "disclosure_label": a.spec.get("disclosure_label"),
            "generation": a.generation, "review_note": a.review_note, "created_at": a.created_at,
            "reviewed_at": a.reviewed_at}


# ---------------------------------------------------------------- asset library

def _library_item(a: Asset, project_title: str) -> dict:
    return {**serialize_asset(a), "kind": a.kind, "project_id": a.project_id, "project_title": project_title,
            "storyboard_id": a.storyboard_id, "job_id": a.job_id}


def library(db: Session, *, project_id: int | None = None, status: str | None = None, kind: str | None = None,
            search: str = "", limit: int = 60, offset: int = 0) -> dict:
    """All stored assets across projects, newest first, with counts for the current filter."""
    query = select(Asset, Project.title).join(Project, Project.id == Asset.project_id)
    if project_id is not None:
        query = query.where(Asset.project_id == project_id)
    if kind:
        query = query.where(Asset.kind == kind)
    if search.strip():
        from sqlalchemy import String, cast, or_

        term = f"%{search.strip()}%"
        query = query.where(or_(Asset.shot_id.ilike(term), cast(Asset.spec, String).ilike(term)))
    counts = {"candidate": 0, "approved": 0, "rejected": 0}
    filtered = query.subquery()
    for st, in db.execute(select(filtered.c.status)).all():
        counts[st] = counts.get(st, 0) + 1
    if status:
        query = query.where(Asset.status == status)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.execute(query.order_by(Asset.created_at.desc(), Asset.id.desc()).limit(limit).offset(offset)).all()
    return {"total": total, "counts": counts, "items": [_library_item(a, title) for a, title in rows]}


def asset_detail(db: Session, asset_id: int, verify: bool = False) -> dict:
    """Full record: frozen spec, generation settings, file location and (optionally) an integrity check."""
    asset = _asset(db, asset_id)
    project = db.get(Project, asset.project_id)
    path = (DATA_DIR / asset.relative_path).resolve()
    inside = str(path).startswith(str(DATA_DIR.resolve()))
    exists = inside and path.exists()
    integrity = None
    if verify:
        if not exists:
            integrity = {"ok": False, "detail": "File is missing."}
        else:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            integrity = {"ok": digest == asset.sha256, "sha256": digest,
                         "detail": "File matches the recorded SHA-256." if digest == asset.sha256
                         else "File differs from the recorded SHA-256 (modified or replaced)."}
    return {**_library_item(asset, project.title if project else ""), "spec": asset.spec,
            "sha256": asset.sha256, "relative_path": asset.relative_path, "file_exists": exists,
            "file_bytes": path.stat().st_size if exists else None, "integrity": integrity}


def all_shots_approved(db: Session, project: Project) -> str | None:
    try:
        sb, specs = _specs(db, project)
    except ImageError as exc:
        return exc.message
    approved = {a.shot_id for a in _assets(db, project.id, sb.id) if a.status == "approved"}
    missing = [sid for sid in specs if sid not in approved]
    return f"{len(missing)} of {len(specs)} shots have no approved image" if missing else None


def state(db: Session, project: Project) -> dict:
    comfy_ids = [p.id for p in get_config().providers if p.kind == "comfyui" and p.enabled]
    comfy = get_provider(comfy_ids[0]).health() if comfy_ids else {"status": "disabled"}
    sb = approved_storyboard(db, project)
    stage = _stage(db, project.id, "image_generation")
    base = {"project_id": project.id, "comfyui": comfy, "gpu": gpu.current(db),
            "stage_status": stage.status if stage else None,
            "locked": bool(stage and stage.status in ("in_review", "approved", "completed"))}
    if sb is None:
        return {**base, "storyboard": None, "shots": [], "jobs": []}
    from app.images.drift import report

    specs = export_specs(db, project, sb.id)["shots"]
    consistency = report(db, project.id)
    by_shot: dict[str, list] = {}
    for a in _assets(db, project.id, sb.id):
        by_shot.setdefault(a.shot_id, []).append({**serialize_asset(a), "consistency": consistency.get(a.id, []),
                                                  "references": [{"identity": r["name"], "asset_id": r["asset_id"]}
                                                                 for r in a.spec.get("references") or []]})
    jobs = list(db.scalars(select(GenerationJob).where(GenerationJob.project_id == project.id,
                                                        GenerationJob.task == IMAGE_TASK)
                           .order_by(GenerationJob.created_at.desc()).limit(200)))
    latest_job = {}
    for j in jobs:
        latest_job.setdefault(j.request.get("shot_id"), j)
    shots = []
    for s in specs:
        job = latest_job.get(s["shot_id"])
        shots.append({
            "shot_id": s["shot_id"], "scene": s["scene"], "shot": s["shot"], "prompt": s["prompt"],
            "disclosure_label": s["disclosure_label"], "width": s["width"], "height": s["height"],
            "assets": by_shot.get(s["shot_id"], []),
            "approved_asset_id": next((a["id"] for a in by_shot.get(s["shot_id"], []) if a["status"] == "approved"), None),
            "job": ({"id": job.id, "status": job.status, "error": job.error_message} if job else None),
        })
    return {**base, "storyboard": {"id": sb.id, "version": sb.version}, "shots": shots,
            "active_jobs": sum(1 for j in jobs if j.status in ("queued", "running")),
            "consistency_running": sum(1 for results in consistency.values() for c in results
                                       if c["job_status"] in ("queued", "running")),
            "approved_count": sum(1 for s in shots if s["approved_asset_id"]),
            "image_count": sum(len(s["assets"]) for s in shots)}
