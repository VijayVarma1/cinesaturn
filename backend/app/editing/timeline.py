"""
Timeline engine: provider-independent assembly of approved images into an edit.

- A timeline references assets by id + SHA-256, never an image provider (ComfyUI is irrelevant here).
- Only APPROVED images of the CURRENT approved storyboard are usable. Rejected or candidate images can never
  enter a render: validation reports them as blocking errors.
- Every change creates a new version (generated | edit | refresh); history is kept. Edits must be made on the
  latest version (optimistic concurrency).
- Transitions are stored on the outgoing clip (between clip i and i+1). Film-level fade in/out are flags.
"""

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import DATA_DIR
from app.director.service import _stage
from app.models import Project
from app.models.editing import Timeline
from app.models.gpu_asset import Asset
from app.models.project import utc_now

EDITING_STAGE = "editing"
LOCKED_STAGE_STATUSES = {"in_review", "approved", "completed"}

FORMATS: dict[str, tuple[int, int]] = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080)}
DEFAULT_FRAMING = {"16:9": "fit", "9:16": "fill", "1:1": "fill"}  # 2.39:1 frames: letterbox in 16:9, crop otherwise
TRANSITIONS = ["cut", "dissolve", "fade_to_black", "wipe"]
MOTIONS = ["static", "zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "pan_down"]
FPS = [24, 25, 30]

# storyboard camera movement -> still-image motion (Ken Burns)
MOVEMENT_TO_MOTION = {"push_in": "zoom_in", "dolly_in": "zoom_in", "zoom": "zoom_in", "dolly_out": "zoom_out",
                      "pan": "pan_right", "tracking": "pan_right", "tilt": "pan_up", "crane": "pan_up",
                      "static": "static", "handheld": "static"}


class TimelineError(Exception):
    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class Clip(BaseModel):
    shot_id: str = Field(min_length=1, max_length=40)
    scene: int = Field(ge=1)
    asset_id: int | None = None
    asset_sha256: str | None = None
    duration: float = Field(ge=0.5, le=60)
    transition: str = "cut"                  # into the next clip
    transition_duration: float = Field(default=0.75, ge=0.2, le=3.0)
    motion: str = "static"
    motion_strength: float = Field(default=0.12, ge=0.0, le=0.4)
    focus_x: float = Field(default=0.5, ge=0.0, le=1.0)  # crop centre for "fill" framing
    focus_y: float = Field(default=0.5, ge=0.0, le=1.0)
    description: str = Field(default="", max_length=600)
    disclosure_label: str | None = None
    # Phase 11: an approved animated clip for this shot (server-resolved); use_video=False keeps the still
    video_asset_id: int | None = None
    video_sha256: str | None = None
    use_video: bool = True
    hold: bool = False        # Phase 11: an intentional still (text card, or a person's choice); never "frozen"

    @field_validator("transition")
    @classmethod
    def _transition(cls, v: str) -> str:
        if v not in TRANSITIONS:
            raise ValueError(f"unknown transition '{v}'")
        return v

    @field_validator("motion")
    @classmethod
    def _motion(cls, v: str) -> str:
        if v not in MOTIONS:
            raise ValueError(f"unknown motion '{v}'")
        return v


class TimelineContent(BaseModel):
    format: str = "16:9"
    framing: str = "fit"
    fps: int = 24
    fade_in: bool = False
    fade_out: bool = False
    fade_duration: float = Field(default=1.0, ge=0.2, le=3.0)
    clips: list[Clip] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def _check(self):
        if self.format not in FORMATS:
            raise ValueError(f"format must be one of {', '.join(FORMATS)}")
        if self.framing not in ("fit", "fill"):
            raise ValueError("framing must be 'fit' or 'fill'")
        if self.fps not in FPS:
            raise ValueError(f"fps must be one of {FPS}")
        return self


# ------------------------------------------------------------------ helpers

def _locked(db: Session, project: Project) -> bool:
    stage = _stage(db, project.id, EDITING_STAGE)
    return bool(stage and stage.status in LOCKED_STAGE_STATUSES)


def _require_unlocked(db: Session, project: Project) -> None:
    if _locked(db, project):
        raise TimelineError("The Editing stage is in review or approved. Reopen it to change the timeline.")


def _latest(db: Session, project_id: int) -> Timeline | None:
    return db.scalars(select(Timeline).where(Timeline.project_id == project_id)
                      .order_by(Timeline.version.desc()).limit(1)).first()


def approved_timeline(db: Session, project: Project) -> Timeline | None:
    return db.scalars(select(Timeline).where(Timeline.project_id == project.id, Timeline.status == "approved")
                      .order_by(Timeline.version.desc()).limit(1)).first()


def _timeline(db: Session, project: Project, timeline_id: int) -> Timeline:
    tl = db.get(Timeline, timeline_id)
    if tl is None or tl.project_id != project.id:
        raise TimelineError("Timeline not found.", 404)
    return tl


def _storyboard_shots(db: Session, project: Project):
    from app.images.service import ImageError, _specs

    try:
        return _specs(db, project)  # (approved current storyboard, {shot_id: spec}) in film order
    except ImageError as exc:
        raise TimelineError(exc.message) from exc


def _approved_assets(db: Session, project_id: int, storyboard_id: int) -> dict[str, Asset]:
    return {a.shot_id: a for a in db.scalars(select(Asset).where(
        Asset.project_id == project_id, Asset.storyboard_id == storyboard_id,
        Asset.kind == "image", Asset.status == "approved"))}


def _map_transitions(specs: list[dict]) -> tuple[list[str], bool, bool]:
    """Storyboard transitions -> (outgoing transition per clip, film fade in, film fade out)."""
    n = len(specs)
    out = ["cut"] * n
    fade_in = fade_out = False
    for i, spec in enumerate(specs):
        t = spec["shot"].get("transition", "cut")
        if t == "fade_in":
            if i == 0:
                fade_in = True
            else:
                out[i - 1] = "fade_to_black"
        elif t in ("fade_out", "fade_to_black"):
            if i == n - 1:
                fade_out = True
            else:
                out[i] = "fade_to_black"
        elif t in ("dissolve", "wipe") and i < n - 1:
            out[i] = t
    return out, fade_in, fade_out


def native_framing(assets: dict[str, Asset], fmt: str) -> str:
    """Images generated in the film's own aspect fill the frame; others use the format's default."""
    out_w, out_h = FORMATS[fmt]
    sizes = [(a.width, a.height) for a in assets.values() if a.width and a.height]
    if sizes and all(abs((w / h) / (out_w / out_h) - 1) < 0.05 for w, h in sizes):
        return "fill"
    return DEFAULT_FRAMING[fmt]


LIPSYNC_ROOM = 1.0   # 0.15 s line lead-in + up to 0.75 s outgoing transition + margin


def _approved_videos(db: Session, project_id: int, storyboard_id: int) -> dict[str, Asset]:
    from app.video.service import approved_clips

    return approved_clips(db, project_id, storyboard_id)


def build_content(specs: list[dict], assets: dict[str, Asset], fmt: str = "16:9", fps: int = 24,
                  videos: dict[str, Asset] | None = None) -> dict:
    transitions, fade_in, fade_out = _map_transitions(specs)
    clips = []
    for spec, transition in zip(specs, transitions):
        asset = assets.get(spec["shot_id"])
        video = (videos or {}).get(spec["shot_id"])
        clips.append(Clip(
            shot_id=spec["shot_id"], scene=spec["scene"],
            asset_id=asset.id if asset else None, asset_sha256=asset.sha256 if asset else None,
            video_asset_id=video.id if video else None, video_sha256=video.sha256 if video else None,
            duration=min(max(float(spec["shot"].get("duration_seconds") or 4.0), 0.5), 60.0),
            transition=transition, motion=MOVEMENT_TO_MOTION.get(spec["shot"].get("movement", "static"), "static"),
            description=spec["shot"].get("description", "")[:600], disclosure_label=spec.get("disclosure_label"),
        ))
    # Phase 11 rework (owner review of project #22: two thirds of the film frozen): a movement clip's shot is no
    # longer than the clip can fill (stretched at most MAX_STRETCH), text cards are intentional holds, and every
    # other still gets a gentle push-in instead of standing frozen. Storyboards before spec 1.4 keep their timing.
    from app.editing.ffmpeg import MAX_STRETCH

    for clip, spec in zip(clips, specs):
        current = (spec.get("assembly") or "") >= "1.4"
        if spec["shot"].get("shot_type") == "text_card":
            clip.hold, clip.motion = True, "static"
            continue
        if not current:
            continue
        video = (videos or {}).get(clip.shot_id) if clip.video_asset_id else None
        if video is not None and (video.spec or {}).get("mode") == "movement":
            fill = round(float(video.spec.get("seconds") or 0) * MAX_STRETCH, 2)
            if fill >= 0.5:
                clip.duration = min(clip.duration, fill)
        elif video is None and clip.motion == "static":
            clip.motion, clip.motion_strength = "zoom_in", 0.06
    # Phase 11: a lip-sync shot lasts at least as long as its clip, with room for the line's lead-in and the
    # outgoing transition (live 11.7: a 2.8 s clip on a 2.0 s shot cut the speaker off mid-line)
    for clip in clips:
        video = (videos or {}).get(clip.shot_id) if clip.video_asset_id else None
        if video is not None and (video.spec or {}).get("mode") == "lipsync":
            need = float(video.spec.get("seconds") or 0) + LIPSYNC_ROOM
            clip.duration = min(60.0, max(clip.duration, round(need, 2)))
    # a transition may use at most half of either shot it joins (Phase 7.2 live: 0.5 s shots next to a
    # 0.75 s fade made a generated timeline that could never be approved)
    for a, b in zip(clips, clips[1:]):
        if a.transition != "cut":
            a.transition_duration = max(0.2, min(a.transition_duration, int(min(a.duration, b.duration) * 50) / 100))
    # a film fade may use at most half of the shot it sits on (live: the last shot was 1.0 s)
    limits = ([clips[0].duration / 2] if fade_in else []) + ([clips[-1].duration / 2] if fade_out else [])
    fade = round(max(0.2, min([1.0, *limits])), 2)
    return TimelineContent(format=fmt, framing=native_framing(assets, fmt), fps=fps, fade_in=fade_in,
                           fade_out=fade_out, fade_duration=fade, clips=clips).model_dump()


def total_duration(content: dict) -> float:
    clips = content["clips"]
    total = sum(c["duration"] for c in clips)
    total -= sum(c["transition_duration"] for c in clips[:-1] if c["transition"] != "cut")
    return round(total, 3)


# ------------------------------------------------------------------ validation

def validate(db: Session, project: Project, tl: Timeline) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    content = tl.content
    clips = content.get("clips", [])

    from app.storyboard.service import approved_storyboard

    sb = approved_storyboard(db, project)
    if sb is None:
        errors.append("There is no approved, current storyboard. The storyboard changed or was reopened.")
    elif sb.id != tl.storyboard_id:
        errors.append(f"This timeline was built from storyboard #{tl.storyboard_id}; the approved storyboard is now "
                      f"#{sb.id}. Generate a new timeline.")

    current = _approved_assets(db, project.id, tl.storyboard_id)
    current_videos = _approved_videos(db, project.id, tl.storyboard_id)
    seen: set[str] = set()
    for i, c in enumerate(clips):
        sid = c["shot_id"]
        if sid in seen:
            errors.append(f"{sid}: appears more than once.")
        seen.add(sid)
        asset = db.get(Asset, c["asset_id"]) if c.get("asset_id") else None
        if asset is None:
            errors.append(f"{sid}: no approved image (missing media).")
            continue
        if asset.shot_id != sid or asset.project_id != project.id:
            errors.append(f"{sid}: image #{asset.id} belongs to a different shot.")
        if asset.status != "approved":
            errors.append(f"{sid}: image v{asset.variant} is {asset.status}; only approved images can be used.")
        if c.get("asset_sha256") and c["asset_sha256"] != asset.sha256:
            errors.append(f"{sid}: image record changed since the timeline was built.")
        path = (DATA_DIR / asset.relative_path)
        if not path.exists():
            errors.append(f"{sid}: image file is missing from disk ({asset.relative_path}).")
        newer = current.get(sid)
        if newer is not None and newer.id != asset.id:
            warnings.append(f"{sid}: a different image (v{newer.variant}) is now approved. Use 'Refresh media'.")
        if c.get("video_asset_id"):
            video = db.get(Asset, c["video_asset_id"])
            if video is None or video.kind != "video" or video.shot_id != sid or video.project_id != project.id:
                errors.append(f"{sid}: animated clip #{c['video_asset_id']} does not belong to this shot.")
            elif video.status != "approved":
                errors.append(f"{sid}: animated clip v{video.variant} is {video.status}; only approved clips can be used.")
            elif c.get("video_sha256") and c["video_sha256"] != video.sha256:
                errors.append(f"{sid}: animated clip record changed since the timeline was built.")
            elif not (DATA_DIR / video.relative_path).exists():
                errors.append(f"{sid}: animated clip file is missing from disk ({video.relative_path}).")
        newer_video = current_videos.get(sid)
        if newer_video is not None and newer_video.id != c.get("video_asset_id"):
            warnings.append(f"{sid}: an animated clip (v{newer_video.variant}) is approved but not in this timeline. "
                            "Use 'Refresh media'.")
        if i < len(clips) - 1 and c["transition"] != "cut":
            limit = min(c["duration"], clips[i + 1]["duration"]) / 2
            if c["transition_duration"] > limit:
                errors.append(f"{sid}: {c['transition'].replace('_', ' ')} of {c['transition_duration']}s is longer "
                              f"than half of the adjacent shot ({limit:.2f}s).")
    fade = content.get("fade_duration", 1.0)
    if clips and content.get("fade_in") and fade > clips[0]["duration"] / 2:
        errors.append(f"The {fade}s fade-in is longer than half of the first shot ({clips[0]['duration']}s).")
    if clips and content.get("fade_out") and fade > clips[-1]["duration"] / 2:
        errors.append(f"The {fade}s fade-out is longer than half of the last shot ({clips[-1]['duration']}s).")

    if sb is not None and sb.id == tl.storyboard_id:
        _, specs = _storyboard_shots(db, project)
        omitted = [s for s in specs if s not in seen]
        if omitted:
            warnings.append(f"{len(omitted)} storyboard shot(s) are not in the timeline: {', '.join(omitted[:6])}"
                            f"{'…' if len(omitted) > 6 else ''}.")
        last_scene = 0
        for c in clips:
            if c["scene"] < last_scene:
                warnings.append(f"Scene order changed: {c['shot_id']} (scene {c['scene']}) plays after scene "
                                f"{last_scene}.")
                break
            last_scene = c["scene"]
    if content.get("framing") == "fill" and clips:
        out_w, out_h = FORMATS.get(content.get("format", "16:9"), (1920, 1080))
        source = db.get(Asset, clips[0]["asset_id"]) if clips[0].get("asset_id") else None
        if source and source.width and source.height:
            kept = min(1.0, (out_w / out_h) / (source.width / source.height))
            if kept < 0.6:
                untouched = [c["shot_id"] for c in clips if c.get("focus_x", 0.5) == 0.5]
                warnings.append(f"{content['format']} 'fill' keeps only {kept:.0%} of each frame's width. "
                                f"{len(untouched)} shot(s) still use the centre crop; set each shot's focus so the "
                                "subject stays in frame (live check: centred crops cut the subject out).")
    from app.workflows.registry import get_workflow

    rules = get_workflow(project.workflow_id)
    total = total_duration(content) if clips else 0.0
    if rules and rules.validation.max_film_seconds and total > rules.validation.max_film_seconds:
        warnings.append(f"The edit runs {total:.0f}s; {rules.name} films should be at most "
                        f"{rules.validation.max_film_seconds}s.")
    if rules and rules.validation.min_film_seconds and clips and total < rules.validation.min_film_seconds:
        warnings.append(f"The edit runs {total:.0f}s; {rules.name} films should be at least "
                        f"{rules.validation.min_film_seconds}s.")
    labelled = [c["shot_id"] for c in clips if c.get("disclosure_label")]
    if labelled:
        warnings.append(f"{len(labelled)} shot(s) carry a disclosure label (e.g. illustrative reconstruction). "
                        "Preview renders do not burn labels in yet; final renders must (Phase 4/7).")
    return {"errors": errors, "warnings": warnings, "duration": total_duration(content) if clips else 0.0}


# ------------------------------------------------------------------ versions

def _new_version(db: Session, project: Project, storyboard_id: int, content: dict, source: str, note: str,
                 parent_id: int | None) -> Timeline:
    number = (db.scalar(select(func.max(Timeline.version)).where(Timeline.project_id == project.id)) or 0) + 1
    tl = Timeline(project_id=project.id, version=number, status="draft", storyboard_id=storyboard_id,
                  parent_id=parent_id, source=source, note=(note or "")[:1000], content=content, approval={})
    db.add(tl)
    db.commit()
    db.refresh(tl)
    return tl


def default_format(db: Session, project: Project) -> str:
    from app.director.service import approved_brief
    from app.workflows.registry import get_workflow

    workflow = get_workflow(project.workflow_id)
    brief = approved_brief(db, project)
    aspect = (brief.data.get("aspect_ratio") if brief else None) or ""
    if aspect in FORMATS:
        return aspect
    return workflow.render.default_format if workflow else "16:9"


def generate(db: Session, project: Project, fmt: str | None = None, fps: int = 24) -> Timeline:
    from app.workflows.registry import get_workflow

    _require_unlocked(db, project)
    fmt = fmt or default_format(db, project)
    workflow = get_workflow(project.workflow_id)
    if workflow and fmt not in workflow.render.formats:
        raise TimelineError(f"{workflow.name} delivers {', '.join(workflow.render.formats)} only.", 422)
    if fmt not in FORMATS or fps not in FPS:
        raise TimelineError("Unsupported format or frame rate.", 422)
    sb, specs = _storyboard_shots(db, project)
    content = build_content(list(specs.values()), _approved_assets(db, project.id, sb.id), fmt, fps,
                            _approved_videos(db, project.id, sb.id))
    latest = _latest(db, project.id)
    return _new_version(db, project, sb.id, content, "generated", f"Generated from storyboard v{sb.version}",
                        latest.id if latest else None)


def edit(db: Session, project: Project, timeline_id: int, content: dict, note: str = "") -> Timeline:
    _require_unlocked(db, project)
    base = _timeline(db, project, timeline_id)
    latest = _latest(db, project.id)
    if latest is None or latest.id != base.id:
        raise TimelineError(f"Timeline v{base.version} is not the latest version (v{latest.version if latest else '?'}). "
                            "Reload and apply your edit to the latest version.")
    try:
        parsed = TimelineContent.model_validate(content)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first["loc"])
        raise TimelineError(f"Invalid timeline: {where}: {first['msg']}", 422) from exc
    # media references are resolved by the server, never trusted from the client
    by_shot = {c["shot_id"]: c for c in base.content["clips"]}
    clips = []
    for c in parsed.clips:
        known = by_shot.get(c.shot_id)
        if known is None:
            raise TimelineError(f"{c.shot_id} is not part of this timeline. Use 'Refresh media' to add shots.", 422)
        clips.append({**c.model_dump(), "asset_id": known["asset_id"], "asset_sha256": known["asset_sha256"],
                      "video_asset_id": known.get("video_asset_id"), "video_sha256": known.get("video_sha256"),
                      "scene": known["scene"], "disclosure_label": known.get("disclosure_label"),
                      "description": known.get("description", "")})
    new_content = {**parsed.model_dump(), "clips": clips}
    if new_content == base.content:
        raise TimelineError("No changes to save.", 422)
    return _new_version(db, project, base.storyboard_id, new_content, "edit", note or "Edited", base.id)


def refresh_media(db: Session, project: Project, timeline_id: int) -> Timeline:
    """Re-resolve every clip to the currently approved image of its shot and add shots that were missing."""
    _require_unlocked(db, project)
    base = _timeline(db, project, timeline_id)
    sb, specs = _storyboard_shots(db, project)
    if sb.id != base.storyboard_id:
        raise TimelineError("The approved storyboard changed. Generate a new timeline instead.")
    assets = _approved_assets(db, project.id, sb.id)
    videos = _approved_videos(db, project.id, sb.id)
    clips = []
    for c in base.content["clips"]:
        a, v = assets.get(c["shot_id"]), videos.get(c["shot_id"])
        clips.append({**c, "asset_id": a.id if a else None, "asset_sha256": a.sha256 if a else None,
                      "video_asset_id": v.id if v else None, "video_sha256": v.sha256 if v else None,
                      "use_video": c.get("use_video", True)})
    content = {**base.content, "clips": clips}
    if content == base.content:
        raise TimelineError("Media is already up to date.", 422)
    return _new_version(db, project, sb.id, content, "refresh", "Media refreshed to the current approved images",
                        base.id)


def approve(db: Session, project: Project, timeline_id: int, acknowledge: bool) -> Timeline:
    _require_unlocked(db, project)
    tl = _timeline(db, project, timeline_id)
    if tl.status != "draft":
        raise TimelineError("Only a draft timeline can be approved.")
    result = validate(db, project, tl)
    if result["errors"]:
        raise TimelineError("Blocking problems: " + " ".join(result["errors"][:5]))
    if result["warnings"] and not acknowledge:
        raise TimelineError(f"The timeline has {len(result['warnings'])} warning(s). Review them and confirm you "
                            "accept them to approve.", 428)
    for other in db.scalars(select(Timeline).where(Timeline.project_id == project.id, Timeline.status == "approved")):
        other.status = "superseded"
    tl.status, tl.approved_at = "approved", utc_now()
    tl.approval = {"warnings_acknowledged": result["warnings"], "duration": result["duration"]}
    db.commit()
    db.refresh(tl)
    return tl


def serialize(db: Session, project: Project, tl: Timeline, with_validation: bool = True) -> dict:
    data = {"id": tl.id, "version": tl.version, "status": tl.status, "storyboard_id": tl.storyboard_id,
            "parent_id": tl.parent_id, "source": tl.source, "note": tl.note, "content": tl.content,
            "approval": tl.approval, "created_at": tl.created_at, "approved_at": tl.approved_at,
            "duration": total_duration(tl.content) if tl.content.get("clips") else 0.0}
    if with_validation:
        data["validation"] = validate(db, project, tl)
    return data


def state(db: Session, project: Project) -> dict:
    from app.workflows.registry import get_workflow

    versions = list(db.scalars(select(Timeline).where(Timeline.project_id == project.id)
                               .order_by(Timeline.version.desc())))
    latest = versions[0] if versions else None
    stage = _stage(db, project.id, EDITING_STAGE)
    from app.storyboard.service import approved_storyboard

    sb = approved_storyboard(db, project)
    return {
        "project_id": project.id,
        "storyboard": {"id": sb.id, "version": sb.version} if sb else None,
        "stage_status": stage.status if stage else None,
        "locked": _locked(db, project),
        "formats": (wf.render.formats if (wf := get_workflow(project.workflow_id)) else list(FORMATS)),
        "default_format": default_format(db, project),
        "render_defaults": wf.render.model_dump() if wf else None,
        "transitions": TRANSITIONS, "motions": MOTIONS, "fps_options": FPS,
        "latest": serialize(db, project, latest) if latest else None,
        "history": [{"id": t.id, "version": t.version, "status": t.status, "source": t.source, "note": t.note,
                     "created_at": t.created_at, "clips": len(t.content.get("clips", [])),
                     "duration": total_duration(t.content) if t.content.get("clips") else 0.0} for t in versions],
        "approved_id": (a.id if (a := approved_timeline(db, project)) else None),
    }


def timeline_approved_reason(db: Session, project: Project) -> str | None:
    tl = approved_timeline(db, project)
    if tl is None:
        return "no approved timeline"
    if validate(db, project, tl)["errors"]:
        return "the approved timeline no longer validates (media or storyboard changed)"
    return None
