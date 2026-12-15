"""Poster & Banner Studio API (/api/design)."""
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.design import document, fonts, service, textlayout
from app.design.service import DesignError

router = APIRouter(prefix="/api/design", tags=["Poster & Banner Studio"])


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except DesignError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except document.DocumentError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class CreateRequest(BaseModel):
    title: str = Field(default="", max_length=200)
    category: str = Field(default="custom", max_length=40)
    format_id: str | None = Field(default=None, max_length=40)
    width: int | None = Field(default=None, ge=16, le=20000)
    height: int | None = Field(default=None, ge=16, le=20000)
    dpi: int | None = Field(default=None, ge=36, le=1200)
    project_id: int | None = None
    quality: str = Field(default="sd", max_length=16)
    style: str | None = Field(default=None, max_length=40)
    request: str = Field(default="", max_length=4000)


class BriefRequest(BaseModel):
    request: str = Field(min_length=1, max_length=4000)
    category: str | None = Field(default=None, max_length=40)
    language: str | None = Field(default=None, max_length=10)


class ArtworkRequest(BaseModel):
    prompt: str | None = Field(default=None, max_length=2000)
    negative: str = Field(default="", max_length=600)
    model_key: str | None = Field(default=None, max_length=300)
    profile: str | None = Field(default=None, pattern="^(standard|gpu_production|high_quality)$")
    quality: str | None = Field(default=None, max_length=16)
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1)


class LayoutRequest(BaseModel):
    artwork_id: int | None = None
    text_color: str = Field(default="#ffffff", pattern="^#[0-9a-fA-F]{6}$")
    accent: str = Field(default="#ffd60a", pattern="^#[0-9a-fA-F]{6}$")


class VersionRequest(BaseModel):
    label: str = Field(default="", max_length=200)


class ReviewRequest(BaseModel):
    decision: str = Field(pattern="^(approve|reject|reopen)$")
    note: str = Field(default="", max_length=1000)
    acknowledge_qa: bool = False


class ExportRequest(BaseModel):
    format: str = Field(pattern="^(png|jpeg|webp|pdf)$")
    version_id: int | None = None
    scale: float = Field(default=1.0, ge=0.05, le=8)
    quality: int = Field(default=92, ge=40, le=100)
    add_to_project: bool = False


class TextLayoutRequest(BaseModel):
    text: str = Field(max_length=textlayout.MAX_CHARS)
    family: str = "Noto Sans"
    weight: int = Field(default=400, ge=100, le=900)
    size: float = Field(default=48, gt=0, le=5000)


@router.get("/options")
def get_options():
    return service.options()


@router.get("")
def list_designs(project_id: int | None = None, archived: bool = False, db: Session = Depends(get_db)):
    return service.listing(db, project_id, archived)


@router.post("", status_code=201)
def create_design(body: CreateRequest, db: Session = Depends(get_db)):
    d = _call(service.create, db, **body.model_dump())
    return service.detail(db, d.id)


@router.get("/{design_id}")
def get_design(design_id: int, db: Session = Depends(get_db)):
    return _call(service.detail, db, design_id)


@router.patch("/{design_id}")
def patch_design(design_id: int, body: dict, db: Session = Depends(get_db)):
    allowed = {"title", "category", "quality", "style", "project_id", "status", "brief", "document"}
    unknown = set(body) - allowed
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown fields: {', '.join(sorted(unknown))}")
    _call(service.update, db, design_id, body)
    return service.detail(db, design_id)


@router.post("/brief")
def brief(body: BriefRequest, db: Session = Depends(get_db)):
    return _call(service.start_brief, db, body.request, body.category, body.language)


@router.post("/brief/{job_id}")
def brief_result(job_id: str, body: BriefRequest, db: Session = Depends(get_db)):
    return _call(service.brief_result, db, job_id, body.request)


@router.post("/brief-quick")
def brief_quick(body: BriefRequest):
    from app.design import brief as briefs
    return {"state": "succeeded", "brief": briefs.quick(body.request), "removed": []}


@router.post("/{design_id}/layout")
def layout(design_id: int, body: LayoutRequest, db: Session = Depends(get_db)):
    _call(service.auto_layout, db, design_id, body.artwork_id, body.text_color, body.accent)
    return service.detail(db, design_id)


@router.post("/{design_id}/artwork", status_code=202)
def artwork(design_id: int, body: ArtworkRequest, db: Session = Depends(get_db)):
    a = _call(service.start_artwork, db, design_id, prompt=body.prompt, negative=body.negative,
              model_key=body.model_key, profile=body.profile, quality=body.quality, seed=body.seed)
    return service.artwork_dict(a)


@router.post("/{design_id}/upload", status_code=201)
async def upload(design_id: int, file: UploadFile = File(...), kind: str = Form("upload"),
                 db: Session = Depends(get_db)):
    if kind not in ("upload", "logo"):
        raise HTTPException(status_code=422, detail="kind must be upload or logo")
    data = await file.read(service.MAX_UPLOAD + 1)
    return _call(service.add_upload, db, design_id, data, file.content_type or "", kind, file.filename or "")


@router.post("/{design_id}/preview")
def preview(design_id: int, body: dict | None = None, db: Session = Depends(get_db)):
    """The SVG of a document (the working copy, or the one sent) for the editor: images are API links, text layers
    carry their measured layout so the editor can show overflow and handles."""
    d = _call(service._get, db, design_id)
    doc = _call(document.normalize, (body or {}).get("document") or d.document)
    layouts: dict = {}
    svg = document.to_svg(doc, href=lambda f: f"/api/design/{design_id}/files/{f}", layouts=layouts,
                          guides=bool((body or {}).get("guides", True)))
    return {"svg": svg, "layouts": {k: {x: y for x, y in v.as_dict().items() if x != "paths"}
                                    for k, v in layouts.items()}}


@router.post("/{design_id}/qa")
def run_qa(design_id: int, body: dict | None = None, db: Session = Depends(get_db)):
    return _call(service.run_qa, db, design_id, (body or {}).get("document"))


@router.post("/{design_id}/versions", status_code=201)
def save_version(design_id: int, body: VersionRequest, db: Session = Depends(get_db)):
    return service.version_dict(_call(service.save_version, db, design_id, body.label))


@router.post("/{design_id}/versions/{version_id}/restore")
def restore(design_id: int, version_id: int, db: Session = Depends(get_db)):
    _call(service.restore_version, db, design_id, version_id)
    return service.detail(db, design_id)


@router.post("/{design_id}/versions/{version_id}/review")
def review(design_id: int, version_id: int, body: ReviewRequest, db: Session = Depends(get_db)):
    return service.version_dict(_call(service.review_version, db, design_id, version_id, body.decision, body.note,
                                      body.acknowledge_qa))


@router.get("/{design_id}/compare")
def compare(design_id: int, a: int, b: int, db: Session = Depends(get_db)):
    return _call(service.compare, db, design_id, a, b)


@router.post("/{design_id}/export", status_code=201)
def export(design_id: int, body: ExportRequest, db: Session = Depends(get_db)):
    e = _call(service.export, db, design_id, body.format, version_id=body.version_id, scale=body.scale,
              quality=body.quality, add_to_project=body.add_to_project)
    return service.export_dict(e)


@router.post("/{design_id}/exports/{export_id}/asset")
def export_to_asset(design_id: int, export_id: int, db: Session = Depends(get_db)):
    return _call(service.add_export_to_project, db, design_id, export_id)


@router.get("/{design_id}/files/{path:path}")
def files(design_id: int, path: str):
    p = _call(service.safe_file, design_id, path)
    return FileResponse(p, headers={"Cache-Control": "no-store"})


@router.post("/text/check")
def text_check(body: TextLayoutRequest):
    if body.family not in fonts.FAMILIES:
        raise HTTPException(status_code=422, detail="Unknown font family")
    return fonts.check_text(body.family, body.weight, body.text)


@router.get("/fonts/{family}/preview.svg")
def font_preview(family: str, text: str = "Aa अ અ"):
    if family not in fonts.FAMILIES:
        raise HTTPException(status_code=404, detail="Unknown font family")
    lay = textlayout.layout(text[:60], family=family, size=40)
    w, h = max(10, lay.width + 8), max(10, lay.height + 8)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}">'
           f'<path transform="translate(4 4)" d="{lay.paths}" fill="currentColor"/></svg>')
    return Response(svg, media_type="image/svg+xml")
