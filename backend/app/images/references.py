"""
Reference images for visual identities (Phase 7.1, B-26).

A locked identity (character, location, product/prop) can have ONE reference image. A person sets it:
upload a real photo, promote an approved shot image (optionally cropped), or generate clean reference
candidates of the identity alone and pick one. Setting a reference is a human decision; nothing here
runs on its own.

At image time every shot resolves the references of the identities it shows. They travel in the
image spec (asset id + SHA-256, frozen into each generated Asset) so every image records exactly which
reference shaped it. The executor (ComfyUI + IPAdapter Plus) applies them; without references the
generation is exactly as before.
"""

import hashlib
import io
import re
import uuid
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import DATA_DIR
from app.director.service import _stage
from app.models import GenerationJob, Project
from app.models.gpu_asset import Asset
from app.models.project import utc_now
from app.models.storyboard import VisualIdentity

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 40_000_000
MAX_SIDE = 2048
REF_PREFIX = "REF-I"
# Framing only: the project's visual style (brief) is added so a watercolour film gets watercolour references
# (Phase 7.2 live: photographic references for a "Storybook watercolour" fable).
REFERENCE_PROMPTS = {
    "prop": ("the object alone, centred, entire object visible, plain light grey background, soft even lighting, "
             "sharp focus", 1024, 1024),
    # Phase 11: waist-up so the face is large enough for the face adapter, with the wardrobe still visible
    "character": ("character reference portrait, one person alone, waist-up, facing the viewer, face clearly visible "
                  "and in sharp focus, neutral expression, plain light grey background, soft even lighting", 896, 1152),
    "creature": ("the character alone in its natural pose, entire body visible, centred, plain light grey background, "
                 "soft even lighting", 1024, 1024),
    "location": ("the empty place, no people, even natural lighting, wide view", 1344, 768),
}
_NON_HUMAN = re.compile(r"\b(animal|creature|object|toy|vehicle|robot|android)\b", re.IGNORECASE)


def reference_framing(identity: VisualIdentity, style: str) -> tuple[str, int, int]:
    kind = identity.kind
    if kind == "character" and _NON_HUMAN.search(identity.prompt_fragment or ""):
        kind = "creature"          # a frog or a paper boat must not be posed like a person
    framing, width, height = REFERENCE_PROMPTS.get(kind, REFERENCE_PROMPTS["prop"])
    lead = f"{style} style reference image" if style else ("product photograph" if kind == "prop" else "reference photograph")
    return f"{lead}, {framing}", width, height


class ReferenceError(Exception):
    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _identity(db: Session, project: Project, identity_id: int) -> VisualIdentity:
    identity = db.get(VisualIdentity, identity_id)
    if identity is None or identity.project_id != project.id:
        raise ReferenceError("Visual identity not found.", 404)
    return identity


def _writable(db: Session, project: Project, identity: VisualIdentity) -> None:
    stage = _stage(db, project.id, "image_generation")
    if stage is not None and stage.status in ("in_review", "approved", "completed"):
        raise ReferenceError("The Image generation stage is in review or approved. Reopen it to change references.")
    if not identity.locked:
        raise ReferenceError("Lock the identity before giving it a reference image.")


def current_reference(db: Session, identity: VisualIdentity) -> Asset | None:
    for asset_id in identity.reference_asset_ids or []:
        asset = db.get(Asset, asset_id)
        if asset is not None and asset.kind == "reference" and asset.status == "approved":
            return asset
    return None


def _png(data: bytes, crop: list[int] | None = None) -> tuple[bytes, int, int]:
    try:
        image = Image.open(io.BytesIO(data))
        if image.width * image.height > MAX_PIXELS:   # checked from the header, before decoding the pixels
            raise ReferenceError(f"The image is too large ({image.width}x{image.height}); at most "
                                 f"{MAX_PIXELS // 1_000_000} megapixels.", 413)
        image.load()
    except Image.DecompressionBombError as exc:
        raise ReferenceError(f"The image is too large; at most {MAX_PIXELS // 1_000_000} megapixels.", 413) from exc
    except (UnidentifiedImageError, OSError) as exc:
        raise ReferenceError("The file is not a readable image (PNG, JPEG or WebP).", 422) from exc
    if image.width * image.height > MAX_PIXELS:   # decompression bombs: tiny files that declare huge images
        raise ReferenceError(f"The image is too large ({image.width}x{image.height}); at most {MAX_PIXELS // 1_000_000} megapixels.", 413)
    image = image.convert("RGB")
    if crop:
        x0, y0, x1, y1 = (int(v) for v in crop)
        if not (0 <= x0 < x1 <= image.width and 0 <= y0 < y1 <= image.height) or (x1 - x0) < 64 or (y1 - y0) < 64:
            raise ReferenceError("The crop must lie inside the image and be at least 64x64 pixels.", 422)
        image = image.crop((x0, y0, x1, y1))
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue(), image.width, image.height


def _store(db: Session, project: Project, identity: VisualIdentity, data: bytes, width: int, height: int,
           origin: dict, note: str) -> Asset:
    sha = hashlib.sha256(data).hexdigest()
    relative = Path("assets") / f"project_{project.id}" / "references" / f"identity_{identity.id}_{sha[:12]}.png"
    target = DATA_DIR / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    for old in [db.get(Asset, a) for a in identity.reference_asset_ids or []]:
        if old is not None and old.kind == "reference" and old.status == "approved":
            old.status, old.review_note, old.reviewed_at = "rejected", "Replaced by a newer reference.", utc_now()
    asset = Asset(project_id=project.id, kind="reference", status="approved", storyboard_id=None,
                  shot_id=f"{REF_PREFIX}{identity.id}", variant=0, relative_path=relative.as_posix(), sha256=sha,
                  width=width, height=height,
                  spec={"identity_id": identity.id, "identity_name": identity.name, "identity_kind": identity.kind,
                        "identity_version": identity.version, **origin},
                  generation={"provider": "reference", **origin}, review_note=note, reviewed_at=utc_now())
    db.add(asset)
    db.flush()
    identity.reference_asset_ids = [asset.id]
    db.commit()
    db.refresh(asset)
    return asset


def set_from_asset(db: Session, project: Project, identity_id: int, asset_id: int,
                   crop: list[int] | None = None) -> Asset:
    identity = _identity(db, project, identity_id)
    _writable(db, project, identity)
    source = db.get(Asset, asset_id)
    if source is None or source.project_id != project.id or source.kind != "image":
        raise ReferenceError("Image not found in this project.", 404)
    is_candidate_for_this = source.shot_id == f"{REF_PREFIX}{identity.id}"
    if is_candidate_for_this:
        if source.status == "rejected":
            raise ReferenceError("This reference candidate was rejected.")
    elif source.status != "approved":
        raise ReferenceError("Only approved shot images (or this identity's reference candidates) can become references.")
    path = DATA_DIR / source.relative_path
    if not path.exists():
        raise ReferenceError("The image file is missing from disk.", 404)
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != source.sha256:
        raise ReferenceError("The image file no longer matches its recorded SHA-256; it cannot be trusted as a reference.")
    data, width, height = _png(raw, crop)
    return _store(db, project, identity, data, width, height,
                  {"origin": "generated_candidate" if is_candidate_for_this else "shot_image",
                   "source_asset_id": source.id, "source_sha256": source.sha256, "crop": crop},
                  "Set as reference by the user.")


def set_from_upload(db: Session, project: Project, identity_id: int, data: bytes, filename: str) -> Asset:
    identity = _identity(db, project, identity_id)
    _writable(db, project, identity)
    if not data:
        raise ReferenceError("The upload is empty.", 422)
    if len(data) > MAX_UPLOAD_BYTES:
        raise ReferenceError("Reference images are limited to 20 MB.", 413)
    png, width, height = _png(data)
    return _store(db, project, identity, png, width, height,
                  {"origin": "upload", "filename": Path(filename or "upload").name[:200],
                   "upload_sha256": hashlib.sha256(data).hexdigest()},
                  "Uploaded as reference by the user.")


def clear(db: Session, project: Project, identity_id: int) -> VisualIdentity:
    identity = _identity(db, project, identity_id)
    _writable(db, project, identity)
    for asset in [db.get(Asset, a) for a in identity.reference_asset_ids or []]:
        if asset is not None and asset.kind == "reference" and asset.status == "approved":
            asset.status, asset.review_note, asset.reviewed_at = "rejected", "Reference removed by the user.", utc_now()
    identity.reference_asset_ids = []
    db.commit()
    return identity


def start_reference_generation(db: Session, project: Project, identity_id: int, count: int = 2) -> list[str]:
    """Queue `count` clean reference candidates of the identity alone (no references applied)."""
    from app.ai.registry import AIRegistryError, resolve_task
    from app.images.service import IMAGE_TASK, _active_jobs
    from app.workflows.registry import get_workflow

    identity = _identity(db, project, identity_id)
    _writable(db, project, identity)
    if _active_jobs(db, project.id):
        raise ReferenceError("Images are already being generated for this project.")
    try:
        task, models = resolve_task(IMAGE_TASK)
    except AIRegistryError as exc:
        raise ReferenceError(str(exc)) from exc
    model = models[0]
    from app.storyboard.service import _visual_style

    style, _ = _visual_style(db, project)
    framing, width, height = reference_framing(identity, style)
    workflow = get_workflow(project.workflow_id)
    negative = workflow.storyboard.negative_prompt if workflow and workflow.storyboard else ""
    if identity.kind != "character":
        negative = f"{negative}, people, person, hands".strip(", ")
    shot_id = f"{REF_PREFIX}{identity.id}"
    highest = db.scalar(select(func.max(Asset.variant)).where(Asset.project_id == project.id, Asset.shot_id == shot_id))
    first = 0 if highest is None else highest + 1
    base_seed = int(hashlib.sha1(f"{project.id}:{shot_id}".encode()).hexdigest()[:8], 16)
    job_ids = []
    for variant in range(first, first + max(1, min(count, 4))):
        subject = identity.prompt_fragment
        attrs = identity.attributes or {}
        if identity.kind == "character" and attrs.get("presentation") in ("man", "woman", "boy", "girl"):
            subject = f"a {attrs['presentation']}{', ' + attrs['age'] if attrs.get('age') else ''}. {subject}"
        spec = {"spec_version": "ref-1.1", "shot_id": shot_id, "prompt": f"{framing}. {subject}",
                "negative_prompt": negative, "width": width, "height": height,
                "seed": (base_seed + variant * 1_000_003) % 2**32, "identity_id": identity.id,
                "identity_version": identity.version}
        job = GenerationJob(
            id=str(uuid.uuid4()), project_id=project.id, task=IMAGE_TASK, provider_id=model.provider,
            model_id=model.id, status="queued",
            request={"spec": spec, "storyboard_id": None, "shot_id": shot_id, "variant": variant,
                     "reference_for": identity.id, "checkpoint": model.model_name,
                     "settings": {**model.default_options, **task.options},
                     "vram_bytes": int((model.vram_gb or 8) * 1024**3)})
        db.add(job)
        job_ids.append(job.id)
    db.commit()
    return job_ids


def candidates(db: Session, project_id: int, identity_id: int) -> list[Asset]:
    return list(db.scalars(select(Asset).where(
        Asset.project_id == project_id, Asset.kind == "image", Asset.shot_id == f"{REF_PREFIX}{identity_id}",
        Asset.status != "rejected").order_by(Asset.variant)))


def resolve_for_spec(db: Session, spec: dict, settings: dict) -> list[dict]:
    """References for the identities a shot shows: strongest first, at most `max_references`.

    Spec 1.4 (Phase 11): characters use the face adapter (cfg.face) and are all kept (up to
    max_references_characters); with two or more characters each face reference is confined to that character's
    part of the frame (left to right, as the prompt places them), so the faces do not blend."""
    cfg = settings.get("reference") or {}
    if (spec.get("assembly") or "") >= "1.4" and cfg.get("face"):
        return _resolve_v14(db, spec, cfg)
    weights = cfg.get("weights") or {}
    found, seen = [], set()
    for ref in spec.get("identity_refs") or []:
        if ref["id"] in seen:          # a shot can name the same identity twice (e.g. as character and prop)
            continue
        seen.add(ref["id"])
        identity = db.get(VisualIdentity, ref["id"])
        asset = current_reference(db, identity) if identity is not None else None
        if asset is None:
            continue
        found.append({"identity_id": identity.id, "name": identity.name, "kind": identity.kind,
                      "asset_id": asset.id, "sha256": asset.sha256, "relative_path": asset.relative_path,
                      "weight": float(weights.get(identity.kind, 0.5))})
    found.sort(key=lambda r: -r["weight"])
    return found[: int(cfg.get("max_references", 2))]


def _resolve_v14(db: Session, spec: dict, cfg: dict) -> list[dict]:
    face, weights = cfg["face"], cfg.get("weights") or {}
    layout = spec.get("character_layout") or []
    people, others, seen = [], [], set()
    for ref in spec.get("identity_refs") or []:
        if ref["id"] in seen:
            continue
        seen.add(ref["id"])
        identity = db.get(VisualIdentity, ref["id"])
        asset = current_reference(db, identity) if identity is not None else None
        if asset is None:
            continue
        item = {"identity_id": identity.id, "name": identity.name, "kind": identity.kind, "asset_id": asset.id,
                "sha256": asset.sha256, "relative_path": asset.relative_path}
        if identity.kind == "character":
            people.append({**item, "adapter": "face", "weight": float(face.get("weight", 0.85)),
                           "start_at": float(face.get("start_at", 0.3)), "end_at": float(face.get("end_at", 1.0))})
        else:
            others.append({**item, "adapter": "plus", "weight": float(weights.get(identity.kind, 0.5))})
    if len(people) >= 2:
        order = {n: i for i, n in enumerate(layout)}
        people.sort(key=lambda r: order.get(r["name"], len(order)))
        for i, r in enumerate(people):
            r["mask"] = {"index": i, "of": len(people)}
    others.sort(key=lambda r: -r["weight"])
    limit = int(cfg.get("max_references_characters", 3))
    return (people + others)[: max(limit, len(people))]


def missing_portraits(db: Session, spec: dict) -> list[str]:
    """Characters a 1.4 shot shows that have no approved reference portrait or no presentation."""
    if (spec.get("assembly") or "") < "1.4":
        return []
    out = []
    for ref in spec.get("identity_refs") or []:
        if ref["kind"] != "character":
            continue
        identity = db.get(VisualIdentity, ref["id"])
        if identity is None:
            continue
        if current_reference(db, identity) is None:
            out.append(f"{identity.name} (no approved reference portrait)")
        elif not (identity.attributes or {}).get("presentation"):
            out.append(f"{identity.name} (man, woman, boy, girl... not set)")
    return sorted(set(out))


def serialize_reference(asset: Asset | None) -> dict | None:
    if asset is None:
        return None
    return {"asset_id": asset.id, "sha256": asset.sha256, "width": asset.width, "height": asset.height,
            "origin": asset.spec.get("origin"), "source_asset_id": asset.spec.get("source_asset_id"),
            "crop": asset.spec.get("crop"), "created_at": asset.created_at}
