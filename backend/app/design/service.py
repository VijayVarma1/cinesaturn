"""
Poster & Banner Studio service: designs, versions, artwork, layout, QA and export.

Storage: every design has one folder, DATA_DIR/design/design_<id>/ (DATA_DIR follows the studio's storage root):
  artwork/   generated artwork (native and upscaled) and uploaded pictures and logos
  previews/  version thumbnails
  exports/   exported files
Nothing is written outside that folder except Asset Library rows (and a copy of the export in the project's asset
folder) when an export is added to a project.

Artwork reuses the Image Studio engine: the same image task, model registry, quality profiles, ComfyUI provider (with
its cache isolation), GPU coordinator and technical validation. Text is never part of the artwork.
"""
from __future__ import annotations

import hashlib
import io
import json
import secrets
import shutil
import threading
import time
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import DATA_DIR
from app.core.database import SessionLocal
from app.design import brief as briefs
from app.design import document, fonts, presets, qa, render
from app.models import Project
from app.models.design import DesignArtwork, DesignDocument, DesignExport, DesignVersion
from app.models.project import utc_now

IMAGE_TASK = "storyboard_image"
UPSCALER = {"file": "RealESRGAN_x4plus.pth", "name": "Real-ESRGAN x4plus", "scale": 4, "licence": "BSD-3-Clause",
            "author": "Xintao Wang", "source": "https://github.com/xinntao/Real-ESRGAN/releases/tag/v0.1.0",
            "sha256": "4fa0d38905f75ac06eb49a7951b426670021be3018265fd191d2125df9d682f1"}
NEGATIVE = ("text, letters, words, typography, caption, title, watermark, logo, signature, label, writing, numbers, "
            "signage, blurry, deformed, low quality, jpeg artifacts")
MAX_UPLOAD = 40 * 1024 * 1024
UPLOAD_TYPES = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}
EXPORT_FORMATS = ("png", "jpeg", "webp", "pdf")
_RUNNING: set[int] = set()
_LOCK = threading.Lock()


class DesignError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message, self.status_code = message, status_code


# ---------------------------------------------------------------- storage

def root() -> Path:
    return DATA_DIR / "design"


def folder(design_id: int) -> Path:
    return root() / f"design_{design_id}"


def rel(design_id: int, path: Path) -> str:
    return path.relative_to(folder(design_id)).as_posix()


def safe_file(design_id: int, relative: str) -> Path:
    base = folder(design_id).resolve()
    p = (base / relative).resolve()
    if base != p and base not in p.parents:
        raise DesignError("File not found.", 404)
    if not p.is_file():
        raise DesignError("File not found.", 404)
    return p


def storage_summary() -> dict:
    total, files = 0, 0
    if root().exists():
        for p in root().rglob("*"):
            if p.is_file():
                files += 1
                total += p.stat().st_size
    return {"folder": str(root()), "files": files, "bytes": total}


# ---------------------------------------------------------------- designs

def _get(db: Session, design_id: int) -> DesignDocument:
    d = db.get(DesignDocument, design_id)
    if d is None:
        raise DesignError("Design not found.", 404)
    return d


def create(db: Session, *, title: str, category: str = "custom", format_id: str | None = None,
           width: int | None = None, height: int | None = None, dpi: int | None = None, project_id: int | None = None,
           quality: str = "sd", style: str | None = None, request: str = "") -> DesignDocument:
    title = (title or "").strip()[:200] or "Untitled design"
    if presets.find("categories", category) is None:
        raise DesignError(f"Unknown category: {category}", 422)
    presets.quality(quality)
    if style and presets.find("styles", style) is None:
        raise DesignError(f"Unknown style: {style}", 422)
    if project_id is not None and db.get(Project, project_id) is None:
        raise DesignError("Project not found.", 404)
    bleed = safe = 0
    if format_id:
        f = presets.find("formats", format_id)
        if f is None:
            raise DesignError(f"Unknown format: {format_id}", 422)
        width, height, dpi, bleed, safe = f["width"], f["height"], f.get("dpi"), f["bleed_px"], f["safe_px"]
    elif not (width and height):
        raise DesignError("Choose a format or give a width and height.", 422)
    try:
        doc = document.blank(int(width), int(height), dpi=dpi, bleed=bleed, safe=safe,
                             background="#14161c")
    except document.DocumentError as exc:
        raise DesignError(str(exc), 422) from exc
    d = DesignDocument(title=title, category=category, project_id=project_id, format_id=format_id, quality=quality,
                       style=style, status="draft", brief={"request": request.strip()[:4000]} if request else {},
                       document=doc)
    db.add(d)
    db.commit()
    db.refresh(d)
    folder(d.id).mkdir(parents=True, exist_ok=True)
    return d


def update(db: Session, design_id: int, data: dict) -> DesignDocument:
    d = _get(db, design_id)
    if "title" in data:
        d.title = (str(data["title"]).strip() or d.title)[:200]
    if "category" in data:
        if presets.find("categories", data["category"]) is None:
            raise DesignError("Unknown category.", 422)
        d.category = data["category"]
    if "quality" in data:
        presets.quality(data["quality"])
        d.quality = data["quality"]
    if "style" in data:
        if data["style"] and presets.find("styles", data["style"]) is None:
            raise DesignError("Unknown style.", 422)
        d.style = data["style"] or None
    if "project_id" in data:
        if data["project_id"] is not None and db.get(Project, data["project_id"]) is None:
            raise DesignError("Project not found.", 404)
        d.project_id = data["project_id"]
    if "status" in data and data["status"] in ("draft", "archived"):
        d.status = data["status"]
    if "brief" in data:
        b = data["brief"] or {}
        d.brief = {**{f: str(b.get(f) or "")[:600] for f in briefs.FIELDS},
                   "request": str(b.get("request") or (d.brief or {}).get("request") or "")[:4000],
                   "removed": b.get("removed") or [], "accepted": bool(b.get("accepted", True))}
    if "document" in data:
        doc = _normalized(data["document"])
        for layer in doc["layers"]:
            if layer["type"] == "image":
                safe_file(d.id, layer["image"]["file"])     # every image must exist in the design's folder
        d.document = doc
    d.updated_at = utc_now()
    db.commit()
    db.refresh(d)
    return d


def _normalized(doc: dict) -> dict:
    try:
        return document.normalize(doc)
    except document.DocumentError as exc:
        raise DesignError(str(exc), 422) from exc


def listing(db: Session, project_id: int | None = None, include_archived: bool = False) -> list[dict]:
    q = select(DesignDocument).order_by(DesignDocument.updated_at.desc())
    if project_id is not None:
        q = q.where(DesignDocument.project_id == project_id)
    if not include_archived:
        q = q.where(DesignDocument.status != "archived")
    out = []
    for d in db.scalars(q):
        latest = db.scalar(select(DesignVersion).where(DesignVersion.design_id == d.id)
                           .order_by(DesignVersion.number.desc()).limit(1))
        out.append({**summary(d), "latest_version": latest.number if latest else None,
                    "latest_status": latest.status if latest else None,
                    "preview": f"/api/design/{d.id}/files/{latest.preview_path}" if latest and latest.preview_path else None})
    return out


def summary(d: DesignDocument) -> dict:
    c = (d.document or {}).get("canvas") or {}
    return {"id": d.id, "title": d.title, "category": d.category, "project_id": d.project_id,
            "format_id": d.format_id, "quality": d.quality, "style": d.style, "status": d.status,
            "width": c.get("width"), "height": c.get("height"), "dpi": c.get("dpi"),
            "created_at": d.created_at.isoformat() if d.created_at else None,
            "updated_at": d.updated_at.isoformat() if d.updated_at else None}


def detail(db: Session, design_id: int) -> dict:
    d = _get(db, design_id)
    arts = db.scalars(select(DesignArtwork).where(DesignArtwork.design_id == d.id).order_by(DesignArtwork.id.desc())).all()
    versions = db.scalars(select(DesignVersion).where(DesignVersion.design_id == d.id)
                          .order_by(DesignVersion.number.desc())).all()
    exports = db.scalars(select(DesignExport).where(DesignExport.design_id == d.id).order_by(DesignExport.id.desc())).all()
    project = db.get(Project, d.project_id) if d.project_id else None
    return {**summary(d), "brief": d.brief or {}, "document": d.document,
            "project": {"id": project.id, "title": project.title} if project else None,
            "artworks": [artwork_dict(a) for a in arts], "versions": [version_dict(v) for v in versions],
            "exports": [export_dict(e) for e in exports],
            "plan": presets.artwork_plan(d.document["canvas"]["width"], d.document["canvas"]["height"], d.quality)}


# ---------------------------------------------------------------- brief and layout

def start_brief(db: Session, request: str, category: str | None = None, language: str | None = None) -> dict:
    from app.ai.jobs import JobRequestError, create_text_job, run_job
    if not (request or "").strip():
        raise DesignError("Describe the poster you want first.", 422)
    try:
        job = create_text_job(db, task="creative_concept", prompt=briefs.prompt_for(request, category, language),
                              system=briefs.SYSTEM, json_schema=briefs.SCHEMA,
                              options={"temperature": 0.3}, metadata={"design_brief": True})
    except JobRequestError as exc:
        raise DesignError(f"The text model is not available: {exc}. Use “Write the brief myself”.", 503) from exc
    threading.Thread(target=run_job, args=(job.id,), daemon=True).start()
    return {"job_id": job.id}


def brief_result(db: Session, job_id: str, request: str) -> dict:
    from app.models import GenerationJob
    job = db.get(GenerationJob, job_id)
    if job is None or not (job.request or {}).get("metadata", {}).get("design_brief"):
        raise DesignError("Brief job not found.", 404)
    if job.status in ("queued", "running"):
        return {"state": job.status}
    if job.status != "succeeded" or not isinstance(job.result_json, dict):
        return {"state": "failed", "error": job.error_message or "The model returned no brief.",
                "brief": briefs.quick(request), "removed": []}
    clean, removed = briefs.guard(request, job.result_json)
    return {"state": "succeeded", "brief": clean, "removed": removed, "model": job.model_id,
            "duration_ms": job.duration_ms}


# font size as a share of the layout base (see auto_layout); tuned on the 10 acceptance designs (Dec 2026)
ROLE_STYLE = {
    "headline": {"size": 0.085, "weight": 800, "family": "Poppins"},
    "subheading": {"size": 0.046, "weight": 600, "family": "Poppins"},
    "body": {"size": 0.036, "weight": 400, "family": "Noto Sans"},
    "cta": {"size": 0.042, "weight": 700, "family": "Poppins"},
    "contact": {"size": 0.030, "weight": 400, "family": "Noto Sans"},
    "disclaimer": {"size": 0.020, "weight": 400, "family": "Noto Sans"},
}


def _dedupe(texts: list[tuple[str, str, str]]) -> list[tuple[str, str, str]]:
    """Drop a field whose text already appears in a field placed before it (the AI often repeats the date and venue
    in the supporting text)."""
    out: list[tuple[str, str, str]] = []
    norm = lambda t: " ".join(t.lower().split())  # noqa: E731
    for field, role, content in texts:
        c = norm(content)
        if any(c in norm(o[2]) for o in out):
            continue
        out.append((field, role, content))
    return out


def auto_layout(db: Session, design_id: int, artwork_id: int | None = None, text_color: str = "#ffffff",
                accent: str = "#ffd60a") -> DesignDocument:
    """A starting layout from the accepted brief: the artwork full-bleed, a gradient behind the text, the headline at
    the top and the rest stacked below, call to action and contact at the bottom. Everything stays editable."""
    d = _get(db, design_id)
    doc = document.normalize(d.document)
    c = doc["canvas"]
    W, H = c["width"], c["height"]
    margin = (c["bleed"] or 0) + max(c["safe"] or 0, round(min(W, H) * 0.06))
    layers = [l for l in doc["layers"] if l["type"] == "image" and l["image"]["source"] == "logo"]
    art = db.get(DesignArtwork, artwork_id) if artwork_id else db.scalar(
        select(DesignArtwork).where(DesignArtwork.design_id == d.id, DesignArtwork.status == "succeeded")
        .order_by(DesignArtwork.id.desc()).limit(1))
    if art is not None and art.design_id == d.id and art.relative_path:
        layers.insert(0, {"type": "image", "name": "Artwork", "x": 0, "y": 0, "w": W, "h": H,
                          "locked": True, "image": {"file": art.relative_path, "fit": "cover",
                                                    "source": "artwork" if art.source == "generated" else "upload",
                                                    "iw": art.width, "ih": art.height, "artwork_id": art.id}})
    b = d.brief or {}
    texts = _dedupe(briefs.text_layers(b))
    top = [t for t in texts if t[1] in ("headline", "subheading")]
    middle = [t for t in texts if t[1] == "body"]
    bottom = [t for t in texts if t[1] in ("cta", "contact", "disclaimer")]
    # type scales with the area, limited by the width (tall posters) and the height (wide banners)
    base = min(W, H * 1.6, (W * H) ** 0.5 * 0.9)
    if top or middle:
        layers.append({"type": "shape", "name": "Shade (top)", "x": 0, "y": 0, "w": W, "h": round(H * 0.5),
                       "shape": {"kind": "gradient", "color": "#000000", "from_opacity": 0.8, "to_opacity": 0,
                                 "direction": "down"}})
    if bottom:
        layers.append({"type": "shape", "name": "Shade (bottom)", "x": 0, "y": round(H * 0.68), "w": W,
                       "h": round(H * 0.32), "shape": {"kind": "gradient", "color": "#000000", "from_opacity": 0.85,
                                                     "to_opacity": 0, "direction": "up"}})

    def text_layer(field, role, content, y, box_h, color):
        st = ROLE_STYLE[role]
        return {"type": "text", "name": field.replace("_", " ").title(), "x": margin, "y": y, "w": W - 2 * margin,
                "h": box_h, "text": {"content": content, "role": role, "family": st["family"], "weight": st["weight"],
                                     "size": round(base * st["size"]), "color": color, "align": "center",
                                     "valign": "top", "line_height": 1.15, "required": True,
                                     "shadow": {"color": "#000000", "blur": round(base * 0.01), "dx": 0,
                                                "dy": round(base * 0.004), "opacity": 0.55}}}

    y = margin
    for field, role, content in top + middle:
        lay = text_layer(field, role, content, y, 10, accent if role == "headline" else text_color)
        size_h = document.text_layout(document._layer({**lay, "h": H}, c)).height
        lay["h"] = round(size_h + base * 0.01)
        layers.append(lay)
        y += lay["h"] + round(base * 0.025)
    yb = H - margin
    for field, role, content in reversed(bottom):
        lay = text_layer(field, role, content, 0, 10, accent if role == "cta" else text_color)
        size_h = document.text_layout(document._layer({**lay, "h": H}, c)).height
        lay["h"] = round(size_h + base * 0.01)
        yb -= lay["h"]
        lay["y"] = yb
        layers.append(lay)
        yb -= round(base * 0.02)
    doc["layers"] = layers
    d.document = _normalized(doc)
    d.updated_at = utc_now()
    db.commit()
    db.refresh(d)
    return d


# ---------------------------------------------------------------- artwork

def artwork_dict(a: DesignArtwork) -> dict:
    g = a.generation or {}
    return {"id": a.id, "status": a.status, "source": a.source, "prompt": a.prompt,
            "negative_prompt": a.negative_prompt, "model_key": a.model_key,
            "model_name": g.get("model_display_name") or a.model_key, "quality_profile": a.quality_profile,
            "quality_level": a.quality_level, "seed": a.seed, "native": [a.native_width, a.native_height],
            "size": [a.width, a.height], "file": a.relative_path, "native_file": a.native_path,
            "url": f"/api/design/{a.design_id}/files/{a.relative_path}" if a.relative_path else None,
            "error": a.error, "timings": g.get("timings") or {}, "upscale": g.get("upscale"),
            "label": g.get("label"), "validation": g.get("validation"),
            "created_at": a.created_at.isoformat() if a.created_at else None}


def artwork_prompt(d: DesignDocument, extra: str = "") -> str:
    b = d.brief or {}
    style = presets.find("styles", d.style) if d.style else None
    parts = [b.get("visual_description") or b.get("subject") or b.get("key_message") or d.title]
    if extra:
        parts.append(extra)
    if b.get("mood"):
        parts.append(f"{b['mood']} mood")
    if b.get("colours"):
        parts.append(f"colour palette: {b['colours']}")
    if style:
        parts.append(style["prompt"])
    parts.append("poster background artwork, balanced composition with calm open space for a headline, "
                 "high detail, no text")
    return ", ".join(p.strip() for p in parts if p and p.strip())[:1800]


def start_artwork(db: Session, design_id: int, *, prompt: str | None = None, negative: str = "",
                  model_key: str | None = None, profile: str | None = None, quality: str | None = None,
                  seed: int | None = None) -> DesignArtwork:
    from app.ai.registry import AIRegistryError, resolve_task
    from app.images import model_registry, profiles
    d = _get(db, design_id)
    level = quality or d.quality
    plan = presets.artwork_plan(d.document["canvas"]["width"], d.document["canvas"]["height"], level)
    try:
        _, models = resolve_task(IMAGE_TASK)
    except AIRegistryError as exc:
        raise DesignError(f"Image generation is not configured: {exc}", 503) from exc
    key = model_key or model_registry.default_model() or models[0].model_name
    try:
        _, base = model_registry.generation_config(key)
        _, profile_id = profiles.apply(base, profile)
    except model_registry.RegistryError as exc:
        raise DesignError(exc.message, exc.status_code) from exc
    except ValueError as exc:
        raise DesignError(str(exc), 422) from exc
    with _LOCK:
        busy = db.scalar(select(func.count()).select_from(DesignArtwork).where(
            DesignArtwork.design_id == d.id, DesignArtwork.status.in_(("queued", "running"))))
        if busy:
            raise DesignError("Artwork for this design is already being generated.", 409)
        a = DesignArtwork(design_id=d.id, status="queued", source="generated",
                          prompt=(prompt or artwork_prompt(d)).strip()[:2000],
                          negative_prompt=", ".join(x for x in (NEGATIVE, negative.strip()) if x)[:1000],
                          model_key=key, quality_profile=profile_id, quality_level=level,
                          seed=int(seed) if seed is not None else secrets.randbelow(2**31 - 1),
                          native_width=plan["native"][0], native_height=plan["native"][1],
                          generation={"plan": plan}, error="")
        db.add(a)
        db.commit()
        db.refresh(a)
    threading.Thread(target=run_artwork, args=(a.id,), daemon=True).start()
    return a


def run_artwork(artwork_id: int, session_factory=SessionLocal, sleep=time.sleep) -> None:
    from app.ai import gpu
    from app.ai.base import ProviderError
    from app.ai.jobs import GPU_LOCK
    from app.ai.registry import get_provider, resolve_task
    from app.images import model_registry, profiles
    from app.images.validation import technical_check
    with _LOCK:
        if artwork_id in _RUNNING:
            return
        _RUNNING.add(artwork_id)
    try:
        with GPU_LOCK, session_factory() as db:
            a = db.get(DesignArtwork, artwork_id)
            if a is None or a.status != "queued":
                return
            a.status = "running"
            db.commit()
            plan = (a.generation or {}).get("plan") or presets.artwork_plan(a.native_width, a.native_height,
                                                                             a.quality_level)
            timings: dict = {}
            try:
                _, models = resolve_task(IMAGE_TASK)
                model = models[0]
                record, base = model_registry.generation_config(a.model_key)
                settings, _ = profiles.apply(base, a.quality_profile)
                settings = {k: v for k, v in settings.items() if k != "reference"}
                gpu.acquire(db, "image", required_bytes=int((model.vram_gb or 8) * 1024**3), sleep=sleep)
                provider = get_provider(model.provider)
                if plan["scale"] > 1 and UPSCALER["file"] not in provider.upscale_models():
                    raise ProviderError(f"{UPSCALER['name']} is not installed. Put {UPSCALER['file']} in ComfyUI's "
                                        "upscale_models folder (ai-engine/models/upscale_models) and restart ComfyUI, "
                                        "or choose SD quality.", code="model_not_found")
                spec = {"prompt": a.prompt, "negative_prompt": a.negative_prompt, "width": a.native_width,
                        "height": a.native_height, "seed": a.seed}
                t0 = time.perf_counter()
                result = provider.generate_image(spec, a.model_key, settings,
                                                 filename_prefix=f"cineforge_design/d{a.design_id}_a{a.id}", sleep=sleep)
                timings["generate_ms"] = int((time.perf_counter() - t0) * 1000)
                data = result["image"]
                check = technical_check(data, (a.native_width, a.native_height))
                if check["status"] == "failed":     # a blank or noise-corrupted generation is never offered for use
                    raise ProviderError("The generated picture failed the technical check: " +
                                        " ".join(check["reasons"]) + " Generate again (another seed or model).",
                                        code="validation_failed")
                art_dir = folder(a.design_id) / "artwork"
                art_dir.mkdir(parents=True, exist_ok=True)
                native = art_dir / f"artwork_{a.id}_native.png"
                native.write_bytes(data)
                a.native_path = rel(a.design_id, native)
                final, final_bytes = native, data
                up_info = None
                if plan["scale"] > 1:
                    t1 = time.perf_counter()
                    up = provider.upscale_image(data, UPSCALER["file"],
                                                filename_prefix=f"cineforge_design/d{a.design_id}_a{a.id}_x4", sleep=sleep)
                    timings["upscale_ms"] = int((time.perf_counter() - t1) * 1000)
                    from PIL import Image
                    im = Image.open(io.BytesIO(up["image"])).convert("RGB")
                    target = (a.native_width * plan["scale"], a.native_height * plan["scale"])
                    if im.size != target:
                        im = im.resize(target, Image.LANCZOS)
                    final = art_dir / f"artwork_{a.id}_{plan['level']}.png"
                    im.save(final)
                    final_bytes = final.read_bytes()
                    up_info = {"model": UPSCALER["name"], "file": UPSCALER["file"], "licence": UPSCALER["licence"],
                               "model_scale": 4, "applied_scale": plan["scale"],
                               "resample": "Lanczos from 4x" if plan["scale"] < 4 else None}
                from PIL import Image
                with Image.open(final) as im:
                    a.width, a.height = im.size
                a.relative_path = rel(a.design_id, final)
                a.sha256 = hashlib.sha256(final_bytes).hexdigest()
                a.generation = {**(a.generation or {}), "provider": model.provider,
                                "model_display_name": record.get("display_name", a.model_key),
                                "model_record": {k: record.get(k) for k in ("key", "family", "version", "sha256",
                                                                            "status", "settings_source")},
                                "settings": settings, "comfy_prompt_id": result.get("prompt_id"),
                                "cache_reset": result.get("cache_reset"), "validation": check,
                                "timings": timings, "upscale": up_info, "label": plan["label"],
                                "bytes": len(final_bytes)}
                a.status = "succeeded"
            except (ProviderError, gpu.GpuUnavailable, model_registry.RegistryError) as exc:
                a.status, a.error = "failed", str(getattr(exc, "message", exc))[:1000]
            except Exception as exc:  # never leave a job running
                a.status, a.error = "failed", f"Unexpected error: {exc}"[:1000]
            a.finished_at = utc_now()
            db.commit()
    finally:
        with _LOCK:
            _RUNNING.discard(artwork_id)


def add_upload(db: Session, design_id: int, data: bytes, content_type: str, kind: str = "upload",
               filename: str = "") -> dict:
    """A picture or logo the person supplies. Stored in the design's folder; never sent anywhere."""
    from PIL import Image
    d = _get(db, design_id)
    if content_type not in UPLOAD_TYPES:
        raise DesignError("Use a PNG, JPEG or WebP image.", 415)
    if len(data) > MAX_UPLOAD:
        raise DesignError("The image is larger than 40 MB.", 413)
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.verify()
        with Image.open(io.BytesIO(data)) as im:
            w, h = im.size
    except Exception as exc:
        raise DesignError("The file is not a readable image.", 422) from exc
    sha = hashlib.sha256(data).hexdigest()
    p = folder(d.id) / "artwork" / f"{kind}_{sha[:16]}{UPLOAD_TYPES[content_type]}"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    a = DesignArtwork(design_id=d.id, status="succeeded", source="upload", prompt=filename[:200], negative_prompt="",
                      quality_level="sd", width=w, height=h, native_width=w, native_height=h,
                      relative_path=rel(d.id, p), native_path=rel(d.id, p), sha256=sha,
                      generation={"kind": kind, "original_name": filename[:200], "label": "uploaded by you"},
                      error="", finished_at=utc_now())
    db.add(a)
    db.commit()
    db.refresh(a)
    return artwork_dict(a)


# ---------------------------------------------------------------- versions, QA and approval

def version_dict(v: DesignVersion) -> dict:
    return {"id": v.id, "number": v.number, "label": v.label, "status": v.status, "digest": v.digest,
            "review_note": v.review_note, "qa": v.qa, "document": v.document,
            "preview": f"/api/design/{v.design_id}/files/{v.preview_path}" if v.preview_path else None,
            "created_at": v.created_at.isoformat() if v.created_at else None,
            "reviewed_at": v.reviewed_at.isoformat() if v.reviewed_at else None}


def run_qa(db: Session, design_id: int, doc: dict | None = None) -> dict:
    d = _get(db, design_id)
    doc = _normalized(doc) if doc is not None else document.normalize(d.document)
    fmt = presets.find("formats", d.format_id) if d.format_id else None
    return qa.check(doc, folder(d.id), required_roles=briefs.required_roles(d.brief or {}),
                    print_format=bool(fmt and fmt.get("group") in ("print", "banner") and fmt.get("mm")))


def save_version(db: Session, design_id: int, label: str = "") -> DesignVersion:
    d = _get(db, design_id)
    doc = document.normalize(d.document)
    digest = document.digest(doc)
    last = db.scalar(select(DesignVersion).where(DesignVersion.design_id == d.id)
                     .order_by(DesignVersion.number.desc()).limit(1))
    if last is not None and last.digest == digest:
        raise DesignError(f"Nothing changed since version {last.number}.", 409)
    number = (last.number + 1) if last else 1
    report = run_qa(db, d.id, doc)
    png, _ = render.rasterize(doc, folder(d.id), scale=min(1.0, 640 / max(doc["canvas"]["width"], doc["canvas"]["height"])))
    prev = folder(d.id) / "previews" / f"v{number:03d}.png"
    prev.parent.mkdir(parents=True, exist_ok=True)
    prev.write_bytes(png)
    v = DesignVersion(design_id=d.id, number=number, label=(label or "").strip()[:200], document=doc,
                      brief=dict(d.brief or {}), digest=digest, preview_path=rel(d.id, prev), status="candidate",
                      review_note="", qa={"counts": report["counts"], "passed": report["passed"],
                                          "findings": report["findings"][:60]})
    db.add(v)
    db.commit()
    db.refresh(v)
    return v


def _version(db: Session, design_id: int, version_id: int) -> DesignVersion:
    v = db.get(DesignVersion, version_id)
    if v is None or v.design_id != design_id:
        raise DesignError("Version not found.", 404)
    return v


def restore_version(db: Session, design_id: int, version_id: int) -> DesignDocument:
    d = _get(db, design_id)
    v = _version(db, design_id, version_id)
    for layer in v.document.get("layers", []):
        if layer["type"] == "image":
            safe_file(d.id, layer["image"]["file"])
    d.document = v.document
    d.updated_at = utc_now()
    db.commit()
    db.refresh(d)
    return d


def review_version(db: Session, design_id: int, version_id: int, decision: str, note: str = "",
                   acknowledge_qa: bool = False) -> DesignVersion:
    """Human review. Approval is refused while QA has errors unless the reviewer acknowledges them."""
    v = _version(db, design_id, version_id)
    if decision not in ("approve", "reject", "reopen"):
        raise DesignError("Decision must be approve, reject or reopen.", 422)
    if decision == "approve":
        if document.digest(v.document) != v.digest:
            raise DesignError("This version's content no longer matches what was saved.", 409)
        if (v.qa or {}).get("counts", {}).get("error") and not acknowledge_qa:
            raise DesignError("This version has quality-check errors. Fix them in a new version, or confirm that "
                              "you have checked them.", 409)
        v.status = "approved"
    else:
        v.status = "rejected" if decision == "reject" else "candidate"
    v.review_note = (note or "").strip()[:1000]
    v.reviewed_at = utc_now()
    db.commit()
    db.refresh(v)
    return v


def compare(db: Session, design_id: int, a_id: int, b_id: int) -> dict:
    a, b = _version(db, design_id, a_id), _version(db, design_id, b_id)
    la = {l["id"]: l for l in a.document.get("layers", [])}
    lb = {l["id"]: l for l in b.document.get("layers", [])}
    changes = []
    for lid in dict.fromkeys(list(la) + list(lb)):
        x, y = la.get(lid), lb.get(lid)
        if x is None:
            changes.append({"layer": y["name"], "change": "added"})
        elif y is None:
            changes.append({"layer": x["name"], "change": "removed"})
        elif x != y:
            fields = sorted(k for k in set(x) | set(y) if x.get(k) != y.get(k))
            sub = []
            for k in ("text", "image", "shape"):
                if k in fields:
                    sub += [f"{k}.{s}" for s in sorted(set(x[k] or {}) | set(y[k] or {}))
                            if (x[k] or {}).get(s) != (y[k] or {}).get(s)]
            changes.append({"layer": y["name"], "change": "changed",
                            "fields": [f for f in fields if f not in ("text", "image", "shape")] + sub})
    if a.document.get("canvas") != b.document.get("canvas"):
        changes.insert(0, {"layer": "Canvas", "change": "changed"})
    return {"a": version_dict(a), "b": version_dict(b), "changes": changes}


# ---------------------------------------------------------------- export

def export_dict(e: DesignExport) -> dict:
    return {"id": e.id, "version_id": e.version_id, "format": e.format, "width": e.width, "height": e.height,
            "dpi": e.dpi, "bytes": e.bytes, "sha256": e.sha256, "details": e.details, "asset_id": e.asset_id,
            "url": f"/api/design/{e.design_id}/files/{e.relative_path}", "file": e.relative_path,
            "created_at": e.created_at.isoformat() if e.created_at else None}


def _metadata(d: DesignDocument, v: DesignVersion | None, doc: dict, facts: dict) -> dict:
    arts = sorted({l["image"].get("artwork_id") for l in doc["layers"] if l["type"] == "image"
                   and l["image"].get("artwork_id")})
    return {"Software": "CineForge AI Studio 1.0.0 - Poster & Banner Studio", "Title": d.title,
            "CineForge-Design": str(d.id), "CineForge-Version": str(v.number) if v else "working copy",
            "CineForge-Created": facts["created"], "CineForge-Size": f"{facts['width']}x{facts['height']}",
            "CineForge-DPI": str(facts.get("dpi") or ""), "CineForge-Artwork": ",".join(map(str, arts)),
            "CineForge-Colour": "sRGB (screen). Not converted for print presses."}


def export(db: Session, design_id: int, fmt: str, *, version_id: int | None = None, scale: float = 1.0,
           quality: int = 92, add_to_project: bool = False) -> DesignExport:
    from PIL import Image, PngImagePlugin
    d = _get(db, design_id)
    fmt = fmt.lower()
    if fmt not in EXPORT_FORMATS:
        raise DesignError(f"Export format must be one of {', '.join(EXPORT_FORMATS)}.", 422)
    if not 0.05 <= scale <= 8:
        raise DesignError("Scale must be between 0.05 and 8.", 422)
    v = _version(db, design_id, version_id) if version_id else None
    doc = document.normalize(v.document if v else d.document)
    started = time.perf_counter()
    try:
        png, facts = render.rasterize(doc, folder(d.id), scale=scale)
    except render.RenderError as exc:
        raise DesignError(exc.args[0], 422) from exc
    dpi = round(doc["canvas"]["dpi"] * scale) if doc["canvas"].get("dpi") else None
    facts.update(created=utc_now().isoformat(), dpi=dpi)
    meta = _metadata(d, v, doc, facts)
    img = Image.open(io.BytesIO(png))
    out = io.BytesIO()
    if fmt == "png":
        info = PngImagePlugin.PngInfo()
        for k, val in meta.items():
            info.add_itxt(k, val)
        img.save(out, "PNG", pnginfo=info, dpi=(dpi, dpi) if dpi else None)
    elif fmt == "jpeg":
        img.convert("RGB").save(out, "JPEG", quality=int(quality), optimize=False, dpi=(dpi, dpi) if dpi else (72, 72),
                                comment=json.dumps(meta).encode()[:60000])
    elif fmt == "webp":
        img.save(out, "WEBP", quality=int(quality), method=4)
    else:
        out = _pdf(img.convert("RGB"), doc, dpi, meta)
    data = out.getvalue()
    ext = {"png": "png", "jpeg": "jpg", "webp": "webp", "pdf": "pdf"}[fmt]
    stamp = time.strftime("%Y%m%d-%H%M%S")
    name = f"{_slug(d.title)}_v{v.number if v else 0}_{facts['width']}x{facts['height']}_{stamp}.{ext}"
    target = folder(d.id) / "exports" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    verified = verify_export(target, fmt, facts["width"], facts["height"])
    e = DesignExport(design_id=d.id, version_id=v.id if v else None, format=fmt, width=facts["width"],
                     height=facts["height"], dpi=dpi, relative_path=rel(d.id, target), bytes=len(data),
                     sha256=hashlib.sha256(data).hexdigest(),
                     details={"render_ms": facts["render_ms"], "total_ms": int((time.perf_counter() - started) * 1000),
                              "scale": scale, "quality": quality if fmt in ("jpeg", "webp") else None,
                              "metadata": meta, "verified": verified,
                              "colour": "sRGB (screen). CMYK conversion is not part of this version.",
                              "approved_version": bool(v and v.status == "approved")})
    db.add(e)
    db.commit()
    db.refresh(e)
    if add_to_project:
        add_export_to_project(db, d.id, e.id)
    return e


def _pdf(img, doc: dict, dpi: int | None, meta: dict) -> io.BytesIO:
    """A PDF page the size of the design (at its DPI, or 72 dpi for screen designs) with the rendered image."""
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas as pdfcanvas
    eff = dpi or 72
    w_pt, h_pt = img.width / eff * 72, img.height / eff * 72
    buf = io.BytesIO()
    c = pdfcanvas.Canvas(buf, pagesize=(w_pt, h_pt), pageCompression=1)
    c.setTitle(meta["Title"])
    c.setCreator(meta["Software"])
    c.setSubject(f"CineForge design {meta['CineForge-Design']}, version {meta['CineForge-Version']}")
    c.drawImage(ImageReader(img), 0, 0, width=w_pt, height=h_pt)
    c.showPage()
    c.save()
    return buf


def verify_export(path: Path, fmt: str, width: int, height: int) -> dict:
    """Open the written file again and confirm it decodes at the expected size."""
    try:
        if fmt == "pdf":
            from pypdf import PdfReader
            r = PdfReader(str(path))
            box = r.pages[0].mediabox
            return {"ok": len(r.pages) == 1, "pages": len(r.pages),
                    "page_pt": [round(float(box.width), 1), round(float(box.height), 1)]}
        from PIL import Image
        with Image.open(path) as im:
            im.load()
            return {"ok": im.size == (width, height), "size": list(im.size), "mode": im.mode}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:300]}


def _slug(s: str) -> str:
    import re
    s = re.sub(r"[^\w-]+", "-", s.strip().lower(), flags=re.UNICODE).strip("-")
    return (s or "design")[:40]


def add_export_to_project(db: Session, design_id: int, export_id: int) -> dict:
    """Copy an image export into the project's asset folder and list it in the Asset Library (status candidate:
    it is approved there like any other asset)."""
    from app.images.validation import technical_check
    from app.models.gpu_asset import Asset
    d = _get(db, design_id)
    e = db.get(DesignExport, export_id)
    if e is None or e.design_id != d.id:
        raise DesignError("Export not found.", 404)
    if d.project_id is None:
        raise DesignError("This design is not linked to a project. Choose a project first.", 409)
    if e.format == "pdf":
        raise DesignError("Add a PNG, JPEG or WebP export to the Asset Library; PDFs stay in the design's exports.", 422)
    if e.asset_id:
        return {"asset_id": e.asset_id, "already": True}
    src = folder(d.id) / e.relative_path
    relative = Path("assets") / f"project_{d.project_id}" / "designs" / f"design_{d.id}_{Path(e.relative_path).name}"
    target = DATA_DIR / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, target)
    data = target.read_bytes()
    asset = Asset(project_id=d.project_id, kind="image", status="candidate", relative_path=relative.as_posix(),
                  sha256=hashlib.sha256(data).hexdigest(), width=e.width, height=e.height,
                  spec={"source": "poster_banner_studio", "design_id": d.id, "design_title": d.title,
                        "version_id": e.version_id, "export_id": e.id, "format": e.format},
                  generation={"provider": "cineforge.design", "renderer": "resvg + HarfBuzz",
                              "validation": technical_check(data) if e.format == "png" else None})
    db.add(asset)
    db.commit()
    db.refresh(asset)
    e.asset_id = asset.id
    db.commit()
    return {"asset_id": asset.id, "already": False}


def options() -> dict:
    data = presets.load()
    from app.images import model_registry
    try:
        default = model_registry.default_model()
        models = [{"key": m["key"], "name": m.get("display_name", m["key"]), "status": m.get("status_label"),
                   "selectable": m.get("selectable", False), "default": m["key"] == default}
                  for m in model_registry.models()]
    except Exception:
        models = []
    from app.images import profiles
    return {"categories": data["categories"], "styles": data["styles"], "quality_levels": data["quality_levels"],
            "formats": data["formats"], "fonts": fonts.catalogue(),
            "languages": [{"code": k, "name": v[0]} for k, v in fonts.LANGUAGES.items()],
            "roles": list(document.TEXT_ROLES), "models": models, "profiles": profiles.available(),
            "upscaler": UPSCALER, "brief_fields": briefs.FIELDS, "storage": storage_summary(),
            "user_overrides": data.get("user_overrides"), "user_overrides_error": data.get("user_overrides_error")}
