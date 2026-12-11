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
from app.images.validation import approval_problem as image_approval_problem, record_approval, review_state, technical, validate_asset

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


def start_images(db: Session, project: Project, shot_ids: list[str] | None, mode: str = "missing",
                 regenerate: dict | None = None, profile: str | None = None, model_key: str | None = None) -> list[str]:
    """regenerate: {"asset": Asset, "reason": str, "identity": str | None} - a failure-aware new version of one shot
    (app.images.regeneration); the earlier image and every other shot are left exactly as they are.

    Multi-model: every shot is generated with its own image model and quality profile - `model_key`/`profile` when
    given (a regeneration that switches model), otherwise the shot's saved choice (shot_image_settings), otherwise
    the studio default. Each model brings its own validated settings (app.images.model_registry)."""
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
    from app.images import model_registry, profiles

    if regenerate is not None and profile is None:   # a regeneration keeps the source image's quality profile
        profile = ((regenerate["asset"].generation or {}).get("settings") or {}).get("quality_profile")
    chosen = shot_settings_map(db, project.id)
    default_key = model_registry.default_model() or model.model_name
    planned = []
    configs: dict[str, tuple[dict, dict]] = {}
    for sid in targets:
        saved = chosen.get(sid) or {}
        key = model_key or saved.get("model_key") or default_key
        if key not in configs:
            try:
                configs[key] = model_registry.generation_config(key)
            except model_registry.RegistryError as exc:
                raise ImageError(f"Shot {sid}: {exc.message}", exc.status_code) from exc
        record, base = configs[key]
        try:
            settings, shot_profile = profiles.apply(base, profile or saved.get("quality_profile"))
        except ValueError as exc:
            raise ImageError(str(exc), 422) from exc
        refs = resolve_for_spec(db, specs[sid], settings)
        planned.append((sid, refs, key, record, settings))
    if any(p[1] for p in planned):
        provider = get_provider(model.provider)
        for settings in {id(p[4]): p[4] for p in planned if p[1]}.values():
            problem = provider.reference_support(settings) \
                if hasattr(provider, "reference_support") else "This image provider cannot use reference images."
            if problem:
                raise ImageError(f"Some identities in these shots have reference images, but they cannot be applied: "
                                 f"{problem} Remove the references in Storyboard Studio to generate without them.")
    # one model after the other: each switch unloads the previous checkpoint first (ComfyUI provider)
    order = {k: i for i, k in enumerate(dict.fromkeys(p[2] for p in planned))}
    planned.sort(key=lambda p: order[p[2]])

    job_ids = []
    for sid, refs, key, record, settings in planned:
        highest = db.scalar(select(func.max(Asset.variant)).where(
            Asset.storyboard_id == sb.id, Asset.shot_id == sid))
        variant = 0 if highest is None else highest + 1  # (0 is a real variant, not "none")
        # rejected versions stay in history but do not count: the reviewer can always reject everything and retry
        open_versions = db.scalar(select(func.count()).select_from(Asset).where(
            Asset.storyboard_id == sb.id, Asset.shot_id == sid, Asset.status != "rejected")) or 0
        if open_versions > MAX_VARIANTS and mode != "missing":
            raise ImageError(f"Shot {sid} already has {open_versions} open versions. Reject the ones you do not want "
                             "before making more.")
        spec = {**specs[sid], "seed": variant_seed(specs[sid]["seed"], variant)}
        shot_settings = settings
        if regenerate is not None:
            from app.images import regeneration

            source = regenerate["asset"]
            refs, carried = regeneration.carry_references(source, refs)
            try:
                shot_settings, refs, notes = regeneration.plan(regenerate["reason"], settings, refs,
                                                               regenerate.get("identity"))
            except ValueError as exc:
                raise ImageError(str(exc), 422) from exc
            notes = regeneration.model_notes(source, key, record, settings) + carried + notes
            spec["regeneration"] = {"from_asset_id": source.id, "from_variant": source.variant,
                                    "from_model": (source.generation or {}).get("model_key")
                                    or (source.generation or {}).get("checkpoint"),
                                    "to_model": key,
                                    "reason": regenerate["reason"], "identity": regenerate.get("identity"),
                                    "adjustments": notes}
        if refs:
            spec["references"] = refs
        job = GenerationJob(
            id=str(uuid.uuid4()), project_id=project.id, task=IMAGE_TASK, provider_id=model.provider,
            model_id=model_registry.model_id(key, model), status="queued",
            request={"spec": spec, "storyboard_id": sb.id, "shot_id": sid, "variant": variant,
                     "checkpoint": key, "settings": shot_settings,
                     "model": {"key": key, "display_name": record.get("display_name", key),
                               "family": record.get("family"), "version": record.get("version"),
                               "sha256": record.get("sha256"), "status": record.get("status"),
                               "settings_source": record.get("settings_source")},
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

    asset = Asset(
        project_id=job.project_id, kind="image", status="candidate", storyboard_id=req["storyboard_id"],
        shot_id=req["shot_id"], variant=req["variant"], relative_path=relative.as_posix(),
        sha256=hashlib.sha256(data).hexdigest(), width=width, height=height, job_id=job.id,
        spec=req["spec"],
        generation={"provider": job.provider_id, "model": job.model_id, "checkpoint": req["checkpoint"],
                    "model_key": (req.get("model") or {}).get("key", req["checkpoint"]),
                    "model_display_name": (req.get("model") or {}).get("display_name"),
                    "model_record": req.get("model"),
                    "settings": req["settings"], "comfy_prompt_id": result["prompt_id"],
                    "duration_ms": result["duration_ms"],
                    # the exact ComfyUI workflow and whether its cache was reset first (image-quality root cause)
                    "workflow": result.get("graph"), "cache_reset": result.get("cache_reset")},
    )
    db.add(asset)
    validate_asset(db, asset, commit=False)     # technical integrity, measured from the file before anyone sees it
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
    acknowledged: list[str] = []
    if decision == "approve" and _validated_kind(asset):
        # image-quality transformation: a failed technical check blocks approval; warnings and reference problems
        # need a person who looked at the image (acknowledge_flags)
        from app.images.drift import report

        consistency = report(db, asset.project_id).get(asset.id, [])
        problem = image_approval_problem(db, asset, consistency, acknowledge_flags)
        if problem:
            db.commit()   # keep the technical check that was just measured
            raise ImageError(*problem)
        acknowledged = review_state(asset, consistency)["needs_acknowledgement"]
    if decision == "approve":
        # one approved take per shot/line; imported audio (no shot_id) can have many approved files
        others = [] if asset.shot_id is None else db.scalars(select(Asset).where(
            Asset.project_id == asset.project_id, Asset.kind == asset.kind, Asset.storyboard_id == asset.storyboard_id,
            Asset.shot_id == asset.shot_id, Asset.status == "approved", Asset.id != asset.id))
        for other in others:
            other.status = "candidate"
        asset.status = "approved"
        if _validated_kind(asset):
            from app.editing.final import reviewer_identity

            ident = reviewer_identity()
            record_approval(asset, acknowledged, f"{ident['account']} ({ident['workspace']})")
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


def _legacy_model_name(a: Asset) -> str | None:
    """Display name for images made before the model registry: from their own recorded checkpoint, never guessed."""
    ckpt = (a.generation or {}).get("checkpoint")
    if not ckpt:
        return None
    from app.images import model_registry

    entry = model_registry.catalog()["models"].get(ckpt.replace("\\", "/").split("/")[-1], {})
    return entry.get("display_name") or ckpt


def shot_settings_map(db: Session, project_id: int) -> dict[str, dict]:
    from app.models import ShotImageSetting

    return {r.shot_id: {"model_key": r.model_key, "quality_profile": r.quality_profile}
            for r in db.scalars(select(ShotImageSetting).where(ShotImageSetting.project_id == project_id))}


def set_shot_settings(db: Session, project: Project, shot_id: str, model_key: str | None = None,
                      quality_profile: str | None = None, clear_model: bool = False) -> dict:
    """Save the image model / quality profile chosen for one shot. Other shots are never touched."""
    from app.images import model_registry, profiles
    from app.models import ShotImageSetting

    _, specs = _specs(db, project)
    if shot_id not in specs:
        raise ImageError("Unknown shot.", 404)
    if model_key:
        m = model_registry.get(model_key, refresh=True)
        if m is None or not m["selectable"]:
            label = m["status_label"] if m else "not found"
            raise ImageError(f"That image model cannot be selected ({label}).", 409)
    if quality_profile:
        try:
            profiles.apply({}, quality_profile)
        except ValueError as exc:
            raise ImageError(str(exc), 422) from exc
    row = db.scalar(select(ShotImageSetting).where(ShotImageSetting.project_id == project.id,
                                                   ShotImageSetting.shot_id == shot_id))
    if row is None:
        row = ShotImageSetting(project_id=project.id, shot_id=shot_id)
        db.add(row)
    if model_key or clear_model:
        row.model_key = model_key or None
    if quality_profile:
        row.quality_profile = quality_profile
    db.commit()
    return {"shot_id": shot_id, "model_key": row.model_key, "quality_profile": row.quality_profile}


def regenerate_asset(db: Session, asset_id: int, reason: str, identity: str | None = None,
                     model_key: str | None = None, profile: str | None = None) -> list[str]:
    """A new version of this image's shot, adjusted for what the reviewer says is wrong with it."""
    asset = _asset(db, asset_id)
    if asset.kind != "image" or not asset.shot_id or asset.storyboard_id is None:
        raise ImageError("Only storyboard shot images can be regenerated here.", 422)
    if (asset.generation or {}).get("provider") == "text_card":
        raise ImageError("Text cards are redrawn with Render text cards, not regenerated.", 422)
    project = db.get(Project, asset.project_id)
    if model_key is None:      # keep the model that made this image (falls back to the shot's choice if it is gone)
        from app.images import model_registry

        own = (asset.generation or {}).get("model_key") or (asset.generation or {}).get("checkpoint")
        m = model_registry.get(own) if own else None
        if m is not None and (m["selectable"] or own == model_registry.configured_default_file()):
            model_key = own
    return start_images(db, project, [asset.shot_id], "selected",
                        regenerate={"asset": asset, "reason": reason, "identity": identity},
                        profile=profile, model_key=model_key)


def _validated_kind(asset: Asset) -> bool:
    """Generated shot and reference images go through the validation layer (not imported audio/video/documents)."""
    return asset.kind == "image" and (asset.generation or {}).get("provider") not in (None, "text_card")


def usable_approved(asset: Asset) -> bool:
    """An approved image can satisfy a stage only when its file passed (or warned in) the technical check."""
    if asset.status != "approved":
        return False
    tech = technical(asset)
    return tech is None or tech.get("status") != "failed"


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
            "reviewed_at": a.reviewed_at,
            "model_key": (a.generation or {}).get("model_key") or (a.generation or {}).get("checkpoint"),
            "model_name": (a.generation or {}).get("model_display_name") or _legacy_model_name(a),
            "reference_settings": [{"name": r.get("name"), "kind": r.get("kind"), "adapter": r.get("adapter"),
                                    "weight": r.get("weight")} for r in (a.spec or {}).get("references") or []],
            "regeneration": (a.spec or {}).get("regeneration")}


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
    assets = _assets(db, project.id, sb.id)
    for a in assets:
        if a.status == "approved" and _validated_kind(a) and technical(a) is None:
            validate_asset(db, a, commit=False)
    db.commit()
    approved = {a.shot_id for a in assets if usable_approved(a)}
    broken = sorted({a.shot_id for a in assets if a.status == "approved" and not usable_approved(a)} - approved)
    missing = [sid for sid in specs if sid not in approved]
    if not missing:
        return None
    note = (f" ({len(broken)} approved image{'s' if len(broken) != 1 else ''} failed the technical check: "
            f"{', '.join(broken[:6])} - regenerate {'them' if len(broken) != 1 else 'it'})") if broken else ""
    return f"{len(missing)} of {len(specs)} shots have no approved image{note}"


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
    shot_assets = _assets(db, project.id, sb.id)
    missing_checks = [a for a in shot_assets if _validated_kind(a) and technical(a) is None]
    for a in missing_checks:          # images made before the validation layer: measured once, stored
        validate_asset(db, a, commit=False)
    if missing_checks:
        db.commit()
    for a in shot_assets:
        by_shot.setdefault(a.shot_id, []).append({**serialize_asset(a), "consistency": consistency.get(a.id, []),
                                                  "review": review_state(a, consistency.get(a.id, [])),
                                                  "references": [{"identity": r["name"], "asset_id": r["asset_id"]}
                                                                 for r in a.spec.get("references") or []]})
    jobs = list(db.scalars(select(GenerationJob).where(GenerationJob.project_id == project.id,
                                                        GenerationJob.task == IMAGE_TASK)
                           .order_by(GenerationJob.created_at.desc()).limit(200)))
    latest_job = {}
    for j in jobs:
        latest_job.setdefault(j.request.get("shot_id"), j)
    from app.images import model_registry

    saved = shot_settings_map(db, project.id)
    default_key = model_registry.default_model()
    shots = []
    for s in specs:
        job = latest_job.get(s["shot_id"])
        own = saved.get(s["shot_id"]) or {}
        shots.append({
            "shot_id": s["shot_id"], "scene": s["scene"], "shot": s["shot"], "prompt": s["prompt"],
            "disclosure_label": s["disclosure_label"], "width": s["width"], "height": s["height"],
            "assets": by_shot.get(s["shot_id"], []),
            "approved_asset_id": next((a["id"] for a in by_shot.get(s["shot_id"], []) if a["status"] == "approved"), None),
            "approved_usable": any(a["status"] == "approved"
                                   and (a["review"]["technical"] or {}).get("status") != "failed"
                                   for a in by_shot.get(s["shot_id"], [])),
            "job": ({"id": job.id, "status": job.status, "error": job.error_message} if job else None),
            "generation_settings": {"model_key": own.get("model_key"), "quality_profile": own.get("quality_profile"),
                                    "effective_model": own.get("model_key") or default_key,
                                    "effective_profile": own.get("quality_profile") or "gpu_production"},
            "identity_refs": [{"name": r.get("name"), "kind": r.get("kind")} for r in s.get("identity_refs") or []],
            "aspect_ratio": s.get("aspect_ratio"),
        })
    return {**base, "storyboard": {"id": sb.id, "version": sb.version}, "shots": shots,
            "active_jobs": sum(1 for j in jobs if j.status in ("queued", "running")),
            "consistency_running": sum(1 for results in consistency.values() for c in results
                                       if c["job_status"] in ("queued", "running")),
            "approved_count": sum(1 for s in shots if s["approved_asset_id"]),
            "approved_usable_count": sum(1 for s in shots if s["approved_usable"]),
            "image_count": sum(len(s["assets"]) for s in shots)}
