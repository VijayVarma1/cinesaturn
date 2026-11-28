"""
Animated video engine (Phase 11, shared). Turns APPROVED storyboard frames into short clips in the local ComfyUI.

- movement: Wan2.2 TI2V-5B animates an approved frame (water, wind, people moving) for the length of its shot.
- lip sync: Wan2.2 S2V-14B makes the person in an approved frame speak an approved speech take.
Each clip is a generation job and, on success, an Asset (kind "video") that stores the exact spec, the SHA-256 of
the frame and speech it was made from, and the generation settings. Clips are candidates until a person approves
them; the edit uses an approved clip for its shot and keeps the still (zoom/pan) wherever there is none.
Video runs as the GPU's "image" engine (ComfyUI) under the process-wide GPU lock, never next to the text engine.
Standard Mode (no suitable GPU) refuses video, exactly like image generation.
"""

import hashlib
import math
import time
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
from app.images.service import ImageError, _assets as image_assets, _specs, variant_seed
from app.models import GenerationJob, Project
from app.models.gpu_asset import Asset
from app.models.project import utc_now

MOVEMENT_TASK, LIPSYNC_TASK = "shot_video", "shot_lipsync"
TASKS = {"movement": MOVEMENT_TASK, "lipsync": LIPSYNC_TASK}
STAGE = "video_generation"
MAX_VARIANTS = 4
NEGATIVE = ("blurry, distorted face, deformed hands, extra fingers, morphing, flicker, jitter, text, watermark, logo, "
            "low quality, static frozen image, extra people, additional person, another person entering the frame, "
            "new face, crowd, face changing")
CAMERA = {"push_in": "slow camera push-in", "dolly_in": "slow dolly in", "zoom": "slow zoom in",
          "dolly_out": "slow dolly out", "pan": "slow pan", "tracking": "smooth tracking shot",
          "tilt": "slow tilt", "crane": "slow crane move", "handheld": "subtle handheld camera",
          "static": "locked-off camera"}
_support_cache: dict[tuple, tuple[float, str | None]] = {}


class VideoError(ImageError):
    pass


def _locked(db: Session, project: Project) -> bool:
    stage = _stage(db, project.id, STAGE)
    return bool(stage and stage.status in ("in_review", "approved", "completed"))


def _require_writable(db: Session, project: Project) -> None:
    from app.core import config

    if config.OPERATING_MODE == "standard":
        raise VideoError("Animated video needs GPU Production Mode. Standard Mode is selected; films use the still "
                         "frames with camera movement instead.")
    if _locked(db, project):
        raise VideoError("The Video generation stage is in review or approved. Reopen it to make changes.")
    if active_jobs(db, project.id):
        raise VideoError("Clips are already being generated for this project.")


def active_jobs(db: Session, project_id: int) -> list[GenerationJob]:
    return list(db.scalars(select(GenerationJob).where(
        GenerationJob.project_id == project_id, GenerationJob.task.in_(list(TASKS.values())),
        GenerationJob.status.in_(["queued", "running"]))))


def video_assets(db: Session, project_id: int, storyboard_id: int) -> list[Asset]:
    return list(db.scalars(select(Asset).where(
        Asset.project_id == project_id, Asset.storyboard_id == storyboard_id, Asset.kind == "video"
    ).order_by(Asset.shot_id, Asset.variant)))


def approved_clips(db: Session, project_id: int, storyboard_id: int) -> dict[str, Asset]:
    return {a.shot_id: a for a in video_assets(db, project_id, storyboard_id) if a.status == "approved"}


def frame_count(seconds: float, fps: int, max_frames: int, tail: float = 0.0) -> tuple[int, bool]:
    """Wan needs 4n+1 frames. Returns (frames, shortened) for a clip of `seconds` (+ tail) at `fps`."""
    wanted = max(int(math.ceil((seconds + tail) * fps)), 17)
    frames = 4 * math.ceil((wanted - 1) / 4) + 1
    if frames > max_frames:
        return 4 * ((max_frames - 1) // 4) + 1, True
    return frames, False


def _model(task_name: str):
    try:
        task, models = resolve_task(task_name)
    except AIRegistryError as exc:
        raise VideoError(str(exc)) from exc
    return models[0], {**models[0].default_options, **task.options}


def support(mode: str) -> str | None:
    """Why this kind of clip cannot be made right now (None = ready). Cached for a minute (object_info is large)."""
    try:
        model, settings = _model(TASKS[mode])
    except VideoError as exc:
        return exc.message
    provider = get_provider(model.provider)
    if not hasattr(provider, "video_support"):
        return "The configured video provider cannot make clips."
    key = (mode, model.model_name)
    hit = _support_cache.get(key)
    if hit and time.monotonic() - hit[0] < 60:
        return hit[1]
    reason = provider.video_support(mode, model.model_name, settings)
    _support_cache[key] = (time.monotonic(), reason)
    return reason


def _size(db: Session, project: Project, settings: dict) -> tuple[int, int]:
    from app.editing.timeline import default_format

    sizes = settings.get("sizes") or {}
    w, h = sizes.get(default_format(db, project)) or sizes.get("16:9") or (832, 480)
    return int(w), int(h)


def motion_prompt(spec: dict) -> str:
    shot = spec["shot"]
    camera = CAMERA.get(shot.get("movement") or "static", "locked-off camera")
    action = (shot.get("description") or "").strip().rstrip(".")
    look = (spec.get("prompt") or "")[:500]
    return (f"{action}. {camera}. Natural, realistic motion; the same people, place, light and style as the first "
            f"frame. {look}")[:1500]


def _frame(db: Session, project: Project, sb_id: int, shot_id: str) -> Asset:
    frame = next((a for a in image_assets(db, project.id, sb_id) if a.shot_id == shot_id and a.status == "approved"), None)
    if frame is None:
        raise VideoError(f"{shot_id}: a clip is made from the shot's approved image. Approve one in Image Studio first.")
    return frame


def _next_variant(db: Session, sb_id: int, shot_id: str) -> int:
    highest = db.scalar(select(func.max(Asset.variant)).where(
        Asset.storyboard_id == sb_id, Asset.shot_id == shot_id, Asset.kind == "video"))
    return 0 if highest is None else highest + 1


def _job(db: Session, project: Project, mode: str, model, settings: dict, sb_id: int, shot_id: str, spec: dict) -> str:
    variant = _next_variant(db, sb_id, shot_id)
    if variant > MAX_VARIANTS:
        raise VideoError(f"{shot_id} already has {MAX_VARIANTS + 1} clips. Reject or approve before making more.")
    spec["seed"] = variant_seed(spec["seed"], variant)
    job = GenerationJob(
        id=str(uuid.uuid4()), project_id=project.id, task=TASKS[mode], provider_id=model.provider, model_id=model.id,
        status="queued",
        request={"spec": spec, "storyboard_id": sb_id, "shot_id": shot_id, "variant": variant,
                 "model_file": model.model_name, "settings": settings,
                 "vram_bytes": int((model.vram_gb or 8) * 1024**3)})
    db.add(job)
    return job.id


def start_clips(db: Session, project: Project, mode: str = "missing", shot_ids: list[str] | None = None,
                prompts: dict[str, str] | None = None) -> list[str]:
    """Queue movement clips: every shot with an approved image and no clip yet ('missing'), or the selected shots."""
    _require_writable(db, project)
    model, settings = _model(MOVEMENT_TASK)
    sb, specs = _specs(db, project)
    approved = {a.shot_id for a in image_assets(db, project.id, sb.id) if a.status == "approved"}
    from app.video.dialogue import lipsync_shots

    speaking = lipsync_shots(db, project)     # a shot whose speaker talks gets a lip-sync clip, not a movement one
    if mode == "missing":
        covered = {a.shot_id for a in video_assets(db, project.id, sb.id) if a.status != "rejected"}
        targets = [sid for sid, s in specs.items() if sid in approved and sid not in covered
                   and s["shot"]["shot_type"] != "text_card" and sid not in speaking]
    else:
        unknown = [sid for sid in (shot_ids or []) if sid not in specs]
        if unknown or not shot_ids:
            raise VideoError(f"Unknown or missing shot ids: {', '.join(unknown) or '(none)'}", 422)
        cards = [sid for sid in shot_ids if specs[sid]["shot"]["shot_type"] == "text_card"]
        if cards:
            raise VideoError(f"Text cards stay still: {', '.join(cards)}", 422)
        talking = [sid for sid in shot_ids if sid in speaking]
        if talking:
            raise VideoError(f"These shots carry dialogue and get lip-sync clips instead: {', '.join(talking)}", 422)
        targets = list(dict.fromkeys(shot_ids))
    if not targets:
        raise VideoError("Every shot with an approved image already has a clip. Select shots to make new variants.")
    reason = support("movement")
    if reason:
        raise VideoError(reason)
    width, height = _size(db, project, settings)
    ids = []
    for sid in targets:
        frame = _frame(db, project, sb.id, sid)
        s = specs[sid]
        frames, shortened = frame_count(float(s["shot"].get("duration_seconds") or 3), settings["fps"],
                                        settings["max_frames"])
        spec = {"mode": "movement", "prompt": ((prompts or {}).get(sid) or motion_prompt(s))[:1500],
                "negative_prompt": NEGATIVE, "seed": s["seed"], "width": width, "height": height,
                "frames": frames, "fps": settings["fps"], "seconds": round(frames / settings["fps"], 3),
                "shortened": shortened, "disclosure_label": s.get("disclosure_label"),
                "planned_people": len(_characters(s)),
                "source_image": {"asset_id": frame.id, "sha256": frame.sha256, "variant": frame.variant}}
        ids.append(_job(db, project, "movement", model, settings, sb.id, sid, spec))
    db.commit()
    return ids


def speech_lines(db: Session, project: Project) -> list[dict]:
    """Approved speech takes a lip-sync clip can be made from."""
    rows = db.scalars(select(Asset).where(Asset.project_id == project.id, Asset.kind == "audio",
                                          Asset.status == "approved").order_by(Asset.id))
    return [{"asset_id": a.id, "speaker": a.spec.get("speaker"), "text": a.spec.get("text"),
             "scene": a.spec.get("scene"), "duration": a.spec.get("duration"), "category": a.spec.get("category")}
            for a in rows if a.spec.get("text")]


def start_lipsync(db: Session, project: Project, shot_id: str, speech_asset_id: int | None = None,
                  prompt: str = "", commit: bool = True) -> str:
    """Queue a lip-sync clip: the person in the shot's approved frame speaks the lines mapped to this shot
    (Dialogue coverage), one after another with the mix's gap. `speech_asset_id` (one take) is kept for
    compatibility and must then be one of those lines."""
    from app.audio.service import approved_speech
    from app.video.dialogue import plan, shot_lines, speech_plan

    if commit:
        _require_writable(db, project)
    model, settings = _model(LIPSYNC_TASK)
    sb, specs = _specs(db, project)
    if shot_id not in specs:
        raise VideoError(f"Unknown shot {shot_id}.", 422)
    if specs[shot_id]["shot"]["shot_type"] == "text_card":
        raise VideoError("Text cards stay still.", 422)
    _, _, line_list, mapping = plan(db, project)
    mapped = shot_lines(mapping, line_list).get(shot_id, [])
    approved = approved_speech(db, project.id, line_list)
    if speech_asset_id is not None:
        speech = db.get(Asset, speech_asset_id)
        if speech is None or speech.project_id != project.id or speech.kind != "audio" or speech.status != "approved":
            raise VideoError("Choose an approved speech take of this project.", 422)
        if mapped and speech.shot_id not in {ln["key"] for ln in mapped}:
            raise VideoError(f"That line is not spoken on {shot_id} (see Dialogue coverage).", 422)
        takes = [speech]
    else:
        if not mapped:
            raise VideoError(f"No line is spoken on {shot_id}. Map a line to it in Dialogue coverage first.", 422)
        missing = [ln["key"] for ln in mapped if ln["key"] not in approved]
        if missing:
            raise VideoError(f"Approve a speech take for {', '.join(missing)} first (Audio Studio).")
        takes = [approved[ln["key"]] for ln in mapped]
    frame = _frame(db, project, sb.id, shot_id)
    reason = support("lipsync")
    if reason:
        raise VideoError(reason)
    width, height = _size(db, project, settings)
    lines_plan = speech_plan(takes)
    duration = lines_plan[-1]["offset"] + lines_plan[-1]["duration"]
    frames, shortened = frame_count(duration, settings["fps"], settings["max_frames"], tail=0.4)
    if shortened:
        raise VideoError(f"{shot_id}: the lines last {duration:.1f} s, longer than one lip-sync clip "
                         f"({(settings['max_frames'] - 1) / settings['fps']:.1f} s). Split them over two shots of the "
                         "speaker in Dialogue coverage.", 422)
    s = specs[shot_id]
    speaker = takes[0].spec.get("speaker") or "the person"
    text = prompt.strip() or (f"{speaker} speaks naturally, lips moving with the words, small natural head movement "
                              f"and blinking; only the people already in the frame. {(s.get('prompt') or '')[:400]}")
    first = takes[0]
    spec = {"mode": "lipsync", "prompt": text[:1500], "negative_prompt": NEGATIVE, "seed": s["seed"],
            "width": width, "height": height, "frames": frames, "fps": settings["fps"],
            "seconds": round(frames / settings["fps"], 3), "shortened": shortened,
            "disclosure_label": s.get("disclosure_label"), "planned_people": len(_characters(s)),
            "source_image": {"asset_id": frame.id, "sha256": frame.sha256, "variant": frame.variant},
            "speech": {"asset_id": first.id, "sha256": first.sha256, "speaker": speaker,
                       "text": " ".join(t.spec.get("text") or "" for t in takes), "duration": round(duration, 3)},
            "speech_lines": lines_plan}
    job_id = _job(db, project, "lipsync", model, settings, sb.id, shot_id, spec)
    if commit:
        db.commit()
    return job_id


def start_all_lipsync(db: Session, project: Project) -> tuple[list[str], list[str]]:
    """Queue a lip-sync clip for every speaking shot that has none, a failed or rejected one, or one that speaks an
    older take. Shots that cannot be made yet (no approved take, lines too long for one clip) are skipped with the
    reason; uncovered lines are reported in Dialogue coverage. Returns (job ids, skipped reasons)."""
    from app.video.dialogue import coverage

    _require_writable(db, project)
    report = coverage(db, project)
    redo = sorted({r["shot_id"] for r in report["lines"] if r["mode"] == "lipsync" and r["shot_id"]
                   and r["lipsync"]["status"] in ("missing", "failed", "rejected", "stale", "wrong_clip")})
    if not redo:
        raise VideoError("No speaking shot needs a lip-sync clip (each is approved, waiting for review or being made"
                         + (", or has no shot showing its speaker yet" if report["summary"].get("uncovered") else "")
                         + "). See Dialogue coverage.")
    ids, skipped = [], []
    for sid in redo:
        try:
            ids.append(start_lipsync(db, project, sid, commit=False))
        except VideoError as exc:
            skipped.append(exc.message)
    if not ids:
        db.rollback()
        raise VideoError("No lip-sync clip could be queued: " + " ".join(skipped))
    db.commit()
    return ids, skipped


def _characters(spec: dict) -> list[str]:
    """Who is on screen: the shot spec carries the cast as character identity references."""
    return (spec["shot"].get("characters")
            or [r["name"] for r in spec.get("identity_refs") or [] if r.get("kind") == "character"])


def _speech_audio(spec: dict, db: Session) -> bytes:
    """One WAV with every line of a lip-sync clip at its offset (verified takes, placed with FFmpeg)."""
    import subprocess
    import tempfile

    from app.editing import ffmpeg

    lines_ = spec.get("speech_lines") or [{**spec["speech"], "offset": 0.0}]
    if len(lines_) == 1:
        return _read_verified(lines_[0]["asset_id"], lines_[0]["sha256"], "speech take", db)
    tool = ffmpeg.discover()
    if not tool["available"]:
        raise ProviderError("FFmpeg is needed to join the lines of a lip-sync clip.", code="unavailable")
    with tempfile.TemporaryDirectory() as tmp:
        inputs, filters = [], []
        for i, ln in enumerate(lines_):
            path = Path(tmp) / f"l{i}.wav"
            path.write_bytes(_read_verified(ln["asset_id"], ln["sha256"], "speech take", db))
            inputs += ["-i", str(path)]
            ms = int(round(float(ln["offset"]) * 1000))
            filters.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=mono,adelay={ms}:all=1[a{i}]")
        out = Path(tmp) / "lines.wav"
        graph = ";".join(filters) + ";" + "".join(f"[a{i}]" for i in range(len(lines_))) + \
            f"amix=inputs={len(lines_)}:normalize=0:duration=longest[out]"
        subprocess.run([tool["path"], "-hide_banner", "-loglevel", "error", "-y", *inputs, "-filter_complex", graph,
                        "-map", "[out]", "-ar", "48000", "-ac", "1", str(out)], check=True, stdin=subprocess.DEVNULL,
                       timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return out.read_bytes()


def _read_verified(asset_id: int, sha256: str, what: str, db: Session) -> bytes:
    asset = db.get(Asset, asset_id)
    path = DATA_DIR / asset.relative_path if asset else None
    data = path.read_bytes() if path and path.exists() else b""
    if hashlib.sha256(data).hexdigest() != sha256:
        raise ProviderError(f"The {what} this clip was planned from is missing or changed on disk.", code="source_changed")
    return data


@logged_jobs("video batch", "generation")
def run_video_batch(job_ids: list[str], session_factory=SessionLocal, sleep=None) -> None:
    """Make ComfyUI the verified GPU owner once, then generate each clip in order."""
    sleep = sleep or time.sleep
    with GPU_LOCK:
        with session_factory() as db:
            jobs = [j for j in (db.get(GenerationJob, jid) for jid in job_ids) if j is not None and j.status == "queued"]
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
            made = [aid for job in jobs if (aid := _run_one(db, job, sleep))]
    # Phase 11 rework: every new clip is checked for unplanned people and changing faces (outside the GPU lock:
    # the vision model takes the GPU over from ComfyUI through the coordinator). Flagged clips are rejected.
    if made:
        from app.video.review import check_clips

        check_clips(made, session_factory)


def _run_one(db: Session, job: GenerationJob, sleep) -> None:
    job.status, job.started_at = "running", utc_now()
    db.commit()
    req, spec = job.request, job.request["spec"]
    try:
        image = _read_verified(spec["source_image"]["asset_id"], spec["source_image"]["sha256"], "approved image", db)
        audio = _speech_audio(spec, db) if spec["mode"] == "lipsync" else None
        result = get_provider(job.provider_id).generate_video(
            spec, req["model_file"], req["settings"], image,
            filename_prefix=f"cineforge_video/{req['shot_id']}_{spec['mode']}_v{req['variant']:02d}",
            audio=audio, sleep=sleep)
    except ProviderError as exc:
        job.status, job.error_code, job.error_message = "failed", exc.code, exc.message
        job.finished_at = utc_now()
        db.commit()
        return None
    data = result["video"]
    relative = (Path("assets") / f"project_{job.project_id}" / f"storyboard_{req['storyboard_id']}" / "video"
                / f"{req['shot_id']}_{spec['mode']}_v{req['variant']:02d}.mp4")
    target = DATA_DIR / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    clip = Asset(
        project_id=job.project_id, kind="video", status="candidate", storyboard_id=req["storyboard_id"],
        shot_id=req["shot_id"], variant=req["variant"], relative_path=relative.as_posix(),
        sha256=hashlib.sha256(data).hexdigest(), width=spec["width"], height=spec["height"], job_id=job.id, spec=spec,
        generation={"provider": job.provider_id, "model": job.model_id, "model_file": req["model_file"],
                    "settings": req["settings"], "comfy_prompt_id": result["prompt_id"],
                    "duration_ms": result["duration_ms"]})
    db.add(clip)
    job.status, job.duration_ms, job.finished_at = "succeeded", result["duration_ms"], utc_now()
    job.result_json = {"relative_path": relative.as_posix()}
    db.commit()
    return clip.id


def serialize_clip(a: Asset) -> dict:
    s = a.spec
    return {"id": a.id, "shot_id": a.shot_id, "variant": a.variant, "status": a.status, "mode": s.get("mode"),
            "width": a.width, "height": a.height, "seconds": s.get("seconds"), "fps": s.get("fps"),
            "frames": s.get("frames"), "shortened": s.get("shortened"), "prompt": s.get("prompt"),
            "source_image_id": (s.get("source_image") or {}).get("asset_id"),
            "speech": ({k: s["speech"].get(k) for k in ("asset_id", "speaker", "text", "duration")}
                       if s.get("speech") else None),
            "minutes": round((a.generation or {}).get("duration_ms", 0) / 60000, 1),
            "speech_lines": s.get("speech_lines"), "qa": (a.generation or {}).get("qa"),
            "review_note": a.review_note, "created_at": a.created_at, "reviewed_at": a.reviewed_at}


def state(db: Session, project: Project) -> dict:
    from app.core import config

    comfy_ids = [p.id for p in get_config().providers if p.kind == "comfyui" and p.enabled]
    comfy = get_provider(comfy_ids[0]).health() if comfy_ids else {"status": "disabled"}
    stage = _stage(db, project.id, STAGE)
    standard = config.OPERATING_MODE == "standard"
    ready = {m: ("Standard Mode is selected." if standard else
                 "ComfyUI is offline." if comfy.get("status") != "online" else support(m)) for m in TASKS}
    base = {"project_id": project.id, "comfyui": comfy, "gpu": gpu.current(db), "standard_mode": standard,
            "unavailable": ready, "stage_status": stage.status if stage else None, "locked": _locked(db, project)}
    try:
        sb, specs = _specs(db, project)
    except ImageError as exc:
        return {**base, "storyboard": None, "shots": [], "lines": [], "message": exc.message}
    frames = {a.shot_id: a for a in image_assets(db, project.id, sb.id) if a.status == "approved"}
    clips: dict[str, list] = {}
    for a in video_assets(db, project.id, sb.id):
        clips.setdefault(a.shot_id, []).append(serialize_clip(a))
    jobs = list(db.scalars(select(GenerationJob).where(GenerationJob.project_id == project.id,
                                                        GenerationJob.task.in_(list(TASKS.values())))
                           .order_by(GenerationJob.created_at.desc()).limit(300)))
    latest = {}
    for j in jobs:
        latest.setdefault(j.request.get("shot_id"), j)
    from app.video.dialogue import DialogueError, coverage

    try:
        report = coverage(db, project)
    except DialogueError as exc:
        report = {"lines": [], "summary": {}, "complete": False, "required": False, "blocking": [exc.message]}
    speaks: dict[str, list] = {}
    for r in report["lines"]:
        if r["mode"] == "lipsync" and r["shot_id"]:
            speaks.setdefault(r["shot_id"], []).append({"line_key": r["line_key"], "speaker": r["speaker"],
                                                        "text": r["text"], "take": r["take"]})
    shots = []
    for sid, s in specs.items():
        job = latest.get(sid)
        shots.append({"shot_id": sid, "scene": s["scene"], "shot_type": s["shot"]["shot_type"],
                      "description": s["shot"].get("description"), "characters": _characters(s),
                      "duration": s["shot"].get("duration_seconds"), "motion_prompt": motion_prompt(s),
                      "image_asset_id": frames[sid].id if sid in frames else None,
                      "speaks": speaks.get(sid, []),
                      "clips": clips.get(sid, []),
                      "approved_clip_id": next((c["id"] for c in clips.get(sid, []) if c["status"] == "approved"), None),
                      "job": ({"id": job.id, "status": job.status, "mode": (job.request.get("spec") or {}).get("mode"),
                               "error": job.error_message} if job else None)})
    return {**base, "storyboard": {"id": sb.id, "version": sb.version}, "shots": shots,
            "lines": speech_lines(db, project),
            "active_jobs": sum(1 for j in jobs if j.status in ("queued", "running")),
            "approved_count": sum(1 for s in shots if s["approved_clip_id"]),
            "dialogue": {k: report[k] for k in ("summary", "complete", "required", "blocking")},
            "clip_count": sum(len(s["clips"]) for s in shots)}
