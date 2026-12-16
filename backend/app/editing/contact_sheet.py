"""Phase 11.8: the contact sheet - one frame per second of the rendered film, with what the viewer will see marked.

Owner review of project #22: every machine check passed while 36 of 56 seconds stood still. Machine checks prove
the pipeline ran, not that the film is watchable. The contact sheet puts the whole film on one screen, with the
moments worth a look marked (frozen picture, a still where a clip should move, a line spoken over a still, a clip
the automatic reviewers flagged or disagreed on, film-review findings). Approving a final film needs a person to
confirm they looked through it. Nothing here approves or rejects anything.
"""

import json
import subprocess
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import DATA_DIR
from app.editing import ffmpeg
from app.editing.timeline import TimelineError
from app.models import Project, RenderJob
from app.models.gpu_asset import Asset
from app.portability.process import NO_WINDOW as _NO_WINDOW   # 0 outside Windows

WIDTH = 320


def _job(db: Session, project: Project, job_id: str) -> RenderJob:
    job = db.get(RenderJob, job_id)
    if job is None or job.project_id != project.id or job.kind != "final":
        raise TimelineError("Final render not found.", 404)
    if job.status != "succeeded" or not job.relative_path:
        raise TimelineError("The contact sheet needs a finished final render.")
    return job


def folder(job: RenderJob) -> Path:
    film = DATA_DIR / job.relative_path
    return film.parent / "contact" / film.stem


def frames(job: RenderJob) -> list[Path]:
    """Extract (once per rendered file) one frame per second; returns the frame files in order."""
    out = folder(job)
    manifest = out / "manifest.json"
    sha = (job.output or {}).get("sha256")
    if manifest.exists():
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
            if data.get("sha256") == sha:
                return [out / name for name in data["frames"]]
        except (ValueError, KeyError):
            pass
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("t_*.jpg"):
        try:
            old.unlink()          # frames of an earlier render of this file; FFmpeg overwrites them anyway
        except OSError:
            pass
    tool = ffmpeg.discover()
    if not tool.get("available"):
        raise TimelineError("FFmpeg is not available, so the contact sheet cannot be made.", 503)
    try:
        subprocess.run([tool["path"], "-hide_banner", "-loglevel", "error", "-y", "-i", str(DATA_DIR / job.relative_path),
                        "-vf", f"fps=1,scale={WIDTH}:-2", "-q:v", "5", str(out / "t_%04d.jpg")],
                       check=True, stdin=subprocess.DEVNULL, timeout=600, creationflags=_NO_WINDOW)
    except (subprocess.SubprocessError, OSError) as exc:
        raise TimelineError(f"The contact sheet could not be made: {exc}", 500) from exc
    files = sorted(out.glob("t_*.jpg"))
    manifest.write_text(json.dumps({"sha256": sha, "frames": [f.name for f in files]}), encoding="utf-8")
    return files


def _clip_qa(db: Session, project_id: int) -> dict[str, dict]:
    """Approved clips by shot: what the automatic reviewers said about each."""
    out = {}
    for a in db.scalars(select(Asset).where(Asset.project_id == project_id, Asset.kind == "video",
                                            Asset.status == "approved")):
        qa = (a.generation or {}).get("qa") or {}
        out[a.shot_id] = {"flags": qa.get("flags") or [], "contested": qa.get("contested") or [],
                          "status": qa.get("status"), "note": a.review_note}
    return out


def marks_for(t: float, timing: list[dict], frozen: list[dict], lines: list[dict], clips: dict[str, dict],
              animated: bool) -> tuple[dict | None, list[str]]:
    seg = next((s for s in timing if s["start"] <= t < s["end"]), None)
    marks = []
    if animated and any(f["from"] <= t < f["to"] for f in frozen):   # still-image films stand still by design
        marks.append("frozen picture")
    if seg:
        if seg.get("motion") == "video":
            played = seg.get("video_played")
            if played is not None and t >= seg["start"] + played + 0.25:
                marks.append("clip has ended - picture holds")
            qa = clips.get(seg["shot_id"]) or {}
            if qa.get("flags"):
                marks.append("clip approved over check findings: " + "; ".join(qa["flags"]))
            if qa.get("contested"):
                marks.append("reviewers disagreed on this clip: " + "; ".join(qa["contested"]))
            if qa.get("status") and qa.get("status") != "checked":
                marks.append("clip was not checked automatically")
        elif animated and not seg.get("label"):
            marks.append("still picture" + ("" if seg.get("motion") not in (None, "static") else ", no camera motion"))
    for line in lines:
        if t <= line["at"] < t + 1.0:          # the line starts within this second
            on_still = seg is not None and seg.get("motion") != "video"
            if line.get("mode") == "lipsync" and on_still:
                marks.append(f"{line['speaker']} speaks over a still")
            for flag in line.get("flags") or []:
                marks.append(flag)
    return seg, list(dict.fromkeys(marks))


def build(db: Session, project: Project, job_id: str) -> dict:
    job = _job(db, project, job_id)
    files = frames(job)
    out = job.output or {}
    timing = out.get("timing") or []
    animation = (out.get("qa") or {}).get("animation") or {}
    review = out.get("review") or {}
    clips = _clip_qa(db, project.id)
    seconds, counts = [], {"frozen": 0, "still": 0, "clip": 0, "marked": 0}
    for i, f in enumerate(files):
        t = float(i)
        seg, marks = marks_for(t, timing, animation.get("frozen") or [], review.get("lines") or [], clips,
                               bool(animation.get("animated")))
        source = "card" if seg is None or seg.get("label") else ("clip" if seg.get("motion") == "video" else "still")
        counts["frozen"] += "frozen picture" in marks
        counts["still"] += source == "still"
        counts["clip"] += source == "clip"
        counts["marked"] += bool(marks)
        seconds.append({"t": t, "index": i + 1, "shot_id": seg and seg["shot_id"], "source": source,
                        "marks": marks, "image": f"/api/renders/{job.id}/contact/{i + 1}.jpg"})
    return {"render_id": job.id, "seconds": seconds, "summary": {**counts, "total": len(seconds)},
            "animated": bool(animation.get("animated")), "reviewed_at": out.get("contact_sheet_reviewed_at"),
            "reviewed_by_note": out.get("contact_sheet_note")}


def frame_file(db: Session, job_id: str, index: int) -> Path:
    job = db.get(RenderJob, job_id)
    if job is None or job.kind != "final" or not job.relative_path:
        raise TimelineError("Final render not found.", 404)
    path = (folder(job) / f"t_{index:04d}.jpg").resolve()
    if not str(path).startswith(str(DATA_DIR.resolve())) or not path.exists():
        raise TimelineError("Contact sheet frame not found. Open the contact sheet first.", 404)
    return path
