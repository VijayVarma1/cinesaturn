"""
Final film rendering + production QA.

A final render combines the APPROVED timeline, the APPROVED audio mix built on that same timeline, optional title
cards, disclosure labels burned onto labelled shots, and subtitles (burned or soft). It runs on the CPU encoders
(libx264 / libx265) so it never competes for the GPU. Every render is a new versioned file; nothing is overwritten.

QA runs on the produced file only (ffprobe + a full decode + FFmpeg detectors) and never approves anything:
final film approval is a separate human action.
"""

import hashlib
import json
import re
import shutil
import subprocess
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import CONFIG_DIR, DATA_DIR
from app.core.logging import logged_jobs
from app.editing import ffmpeg
from app.editing.ffmpeg import XFADE, _clip_filter
from app.editing.render import RENDER_ROOT, _processes, _sha256
from app.editing.timeline import TimelineError, _timeline, approved_timeline, validate
from app.models import Project
from app.models.editing import RenderJob, Timeline
from app.models.gpu_asset import Asset
from app.models.project import utc_now

PROFILES = {  # name -> (format, width, height)
    "1080p": ("16:9", 1920, 1080),
    "2160p": ("16:9", 3840, 2160),
    "vertical_1080": ("9:16", 1080, 1920),
    "square_1080": ("1:1", 1080, 1080),
}
CODECS = {"h264": ("libx264", "18", "medium"), "h265": ("libx265", "22", "medium")}
FONT_CANDIDATES = ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf",
                   "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
MB = 1024 * 1024


def font_path() -> str | None:
    cfg = CONFIG_DIR / "render.json"
    if cfg.exists():
        try:
            configured = json.loads(cfg.read_text(encoding="utf-8")).get("font_path")
            if configured and Path(configured).exists():
                return configured
        except (OSError, ValueError):
            pass
    return next((f for f in FONT_CANDIDATES if Path(f).exists()), None)


def _srt_shift(srt: str, offset: float) -> str:
    def shift(m):
        h, mi, s, ms = (int(x) for x in m.groups())
        t = h * 3600 + mi * 60 + s + ms / 1000 + offset
        ms_total = int(round(t * 1000))
        h, rem = divmod(ms_total, 3_600_000)
        mi, rem = divmod(rem, 60_000)
        s, ms = divmod(rem, 1000)
        return f"{h:02d}:{mi:02d}:{s:02d},{ms:03d}"
    return re.sub(r"(\d+):(\d+):(\d+),(\d+)", shift, srt) if offset else srt


# ---------------------------------------------------------------- start

def _require_dialogue(db: Session, project: Project) -> None:
    """Phase 11: an animated film is finished only when every spoken line is voiced by the right character and
    lip-synced on a shot of them (or deliberately voice-over). A still is never passed off as a lip-synced shot."""
    from app.video.dialogue import DialogueError, require_complete

    try:
        require_complete(db, project)
    except DialogueError as exc:
        raise TimelineError(exc.message) from exc


def start_final(db: Session, project: Project, timeline_id: int, settings: dict) -> RenderJob:
    from app.audio import mix as mixes

    _require_dialogue(db, project)

    from app.workflows.registry import get_workflow

    workflow = get_workflow(project.workflow_id)
    render_defaults = workflow.render if workflow else None
    profile = settings.get("profile") or "auto"   # auto: the profile matching the timeline's format
    codec = settings.get("codec") or (render_defaults.default_codec if render_defaults else "h264")
    subtitles = settings.get("subtitles") or (render_defaults.default_subtitles if render_defaults else "soft")
    if workflow and workflow.audio.require_subtitles and subtitles == "none":
        raise TimelineError(f"{workflow.name} films must carry subtitles (accessibility). Choose soft or burned.", 422)
    settings = {**settings, "profile": profile, "codec": codec, "subtitles": subtitles}
    field = render_defaults.disclaimer_field if render_defaults else ""
    if field:
        from app.director.service import approved_brief

        brief = approved_brief(db, project)
        disclaimer = " ".join(str((brief.data if brief else {}).get(field) or "").split())
        if disclaimer:
            outro = (settings.get("outro_text") or "").strip()
            if not outro:
                settings["outro_text"] = disclaimer[:200]   # the approved disclaimer, as the closing card
            elif disclaimer[:200].lower() not in " ".join(outro.split()).lower():
                raise TimelineError("The outro must contain the brief's mandatory disclaimer: " + disclaimer[:200], 422)
    if (profile != "auto" and profile not in PROFILES) or codec not in CODECS or subtitles not in ("none", "soft", "burned"):
        raise TimelineError("Unknown profile, codec or subtitle mode.", 422)
    tl = _timeline(db, project, timeline_id)
    approved = approved_timeline(db, project)
    if approved is None or approved.id != tl.id:
        raise TimelineError("Final renders use the approved timeline. Approve this timeline in Editing Studio first.")
    check = validate(db, project, tl)
    if check["errors"]:
        raise TimelineError("The approved timeline no longer validates: " + " ".join(check["errors"][:3]))
    if profile == "auto":
        wanted = render_defaults.default_profile if render_defaults else "1080p"
        profile = wanted if PROFILES.get(wanted, ("",))[0] == tl.content["format"] else \
            {"16:9": "1080p", "9:16": "vertical_1080", "1:1": "square_1080"}[tl.content["format"]]
        settings = {**settings, "profile": profile}
    fmt, w, h = PROFILES[profile]
    if fmt != tl.content["format"]:
        raise TimelineError(f"Profile {profile} is {fmt}; the timeline is {tl.content['format']}.", 422)
    mix = mixes.approved_mix(db, project)
    if mix is None or mix.timeline_id != tl.id:
        raise TimelineError("The final film needs an approved audio mix built on this timeline (Audio Studio).")
    if mixes.validate(db, project, mix)["errors"]:
        raise TimelineError("The approved audio mix no longer validates. Review it in Audio Studio.")
    wav = DATA_DIR / mix.render.get("relative_path", "")
    if not wav.is_file() or _sha256(wav) != mix.render.get("sha256"):
        raise TimelineError("The approved mix's rendered audio is missing or changed. Render it again.")
    labels = any(c.get("disclosure_label") for c in tl.content["clips"])
    cards = [settings.get(k, "").strip() for k in ("intro_text", "outro_text")]
    font = font_path()
    if (labels or any(cards)) and not font:
        raise TimelineError("A font is needed for title cards and disclosure labels. Set font_path in "
                            "backend/config/render.json.")
    if subtitles == "burned" and not mix.content.get("subtitles"):
        raise TimelineError("The mix has no subtitles to burn in.", 422)
    tool = ffmpeg.discover()
    if not tool["available"]:
        raise TimelineError(tool["detail"])
    seconds = check["duration"] + sum(float(settings.get(k, 4.0)) for k, t in
                                      (("intro_seconds", cards[0]), ("outro_seconds", cards[1])) if t)
    pixels_ratio = (w * h) / (1920 * 1080)
    estimate = int(seconds * (1.5 * MB) * max(pixels_ratio, 1) * (0.6 if codec == "h265" else 1.0)) + 50 * MB
    free = shutil.disk_usage(DATA_DIR).free
    if free < estimate * 3:
        raise TimelineError(f"Not enough free disk space: {free // MB} MB free, about {estimate * 3 // MB} MB needed.")
    if db.scalars(select(RenderJob).where(RenderJob.project_id == project.id,
                                          RenderJob.status.in_(("queued", "running")))).first():
        raise TimelineError("A render for this project is already queued or running.")
    job = RenderJob(id=str(uuid.uuid4()), project_id=project.id, timeline_id=tl.id, kind="final", scene=None,
                    status="queued", output={},
                    settings={"profile": profile, "width": w, "height": h, "fps": tl.content["fps"],
                              "format": fmt, "codec": codec, "subtitles": subtitles,
                              "intro_text": cards[0][:200], "outro_text": cards[1][:200],
                              "intro_seconds": float(settings.get("intro_seconds", 4.0)),
                              "outro_seconds": float(settings.get("outro_seconds", 4.0)),
                              "audio_mix_id": mix.id, "audio_mix_version": mix.version,
                              "timeline_version": tl.version, "estimated_bytes": estimate,
                              "estimated_seconds": round(seconds, 3)})
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def retry(db: Session, project: Project, job_id: str) -> RenderJob:
    old = db.get(RenderJob, job_id)
    if old is None or old.project_id != project.id or old.kind != "final":
        raise TimelineError("Final render not found.", 404)
    if old.status not in ("failed", "cancelled"):
        raise TimelineError("Only a failed or cancelled render can be retried.")
    return start_final(db, project, old.timeline_id, old.settings)


# ---------------------------------------------------------------- run

def text_size(w: int, h: int, divisor: int, minimum: int) -> int:
    """Font size from the SHORTER side, so vertical frames do not get oversized text."""
    return max(minimum, min(w, h) // divisor)


CARD_FILL, LABEL_FILL = 0.86, 0.6


def text_width(line: str, size: int, font: str | None) -> float:
    """Pixel width of a line in the font FFmpeg draws with (FreeType via Pillow); a 0.56 x size estimate if no font."""
    if font:
        try:
            from PIL import ImageFont

            return float(ImageFont.truetype(font, size).getlength(line))
        except OSError:
            pass
    return len(line) * 0.56 * size


def wrap_text(text: str, size: int, width: int, fill: float = CARD_FILL, font: str | None = None) -> str:
    """Greedy wrap so that every line, measured in the real font, fits `fill` of the frame width.
    (Phase 7.2 live: an unwrapped outro ran off both edges of a 1080x1920 film. Phase 8: measured, not estimated.)"""
    limit = width * fill
    lines: list[str] = []
    for word in " ".join(text.split()).split(" "):
        trial = f"{lines[-1]} {word}" if lines else word
        if lines and text_width(trial, size, font) <= limit:
            lines[-1] = trial
        else:
            lines.append(word)
    return "\n".join(lines) or text


def text_layout(s: dict, tl_content: dict, w: int, h: int, font: str | None) -> list[dict]:
    """Every card and label line as it will be drawn, with its measured width against the allowed width (B-34)."""
    items = []
    for key in ("intro", "outro"):
        if s.get(f"{key}_text"):
            size = text_size(w, h, 14, 24)
            items.append((f"{key} card", wrap_text(s[f"{key}_text"], size, w, CARD_FILL, font), size, w * CARD_FILL))
    for label in sorted({c.get("disclosure_label") for c in tl_content.get("clips", []) if c.get("disclosure_label")}):
        size = text_size(w, h, 32, 16)
        items.append(("disclosure label", wrap_text(label, size, w, LABEL_FILL, font), size, w * LABEL_FILL))
    out = []
    for kind, wrapped, size, limit in items:
        for line in wrapped.split("\n"):
            width = text_width(line, size, font)
            bad_chars = [hex(ord(c)) for c in line if ord(c) < 32 or 0x7f <= ord(c) < 0xa0]
            out.append({"kind": kind, "line": line, "size": size, "width": round(width), "limit": round(limit),
                        "fits": width <= limit + 1, "bad_chars": bad_chars})
    return out


def line_files(work: Path, stem: str, text: str) -> list[str]:
    """One text file per wrapped line. FFmpeg 8 drawtext draws a newline as a box glyph (live, Windows),
    so multi-line text is drawn line by line instead of relying on newline handling."""
    names = []
    for i, line in enumerate(text.split("\n")):
        name = f"{stem}_{i}.txt"
        (work / name).write_text(line, encoding="utf-8", newline="\n")
        names.append(name)
    return names


def _card_filter(index: int, files: list[str], seconds: float, w: int, h: int, fps: int) -> str:
    size = text_size(w, h, 14, 24)
    step = int(size * 1.35)
    top = f"(h-{step * len(files)})/2"
    fade = min(0.75, seconds / 4)
    lines = ",".join(f"drawtext=fontfile=font.ttf:textfile={f}:fontcolor=white:fontsize={size}:"
                     f"x=(w-text_w)/2:y={top}+{i * step}" for i, f in enumerate(files))
    return (f"[{index}:v]{lines},fade=t=in:st=0:d={fade},"
            f"fade=t=out:st={seconds - fade:.3f}:d={fade},setsar=1,format=yuv420p,settb=1/{fps}[card{index}]")


def build_final(tool: dict, tl_content: dict, sources: list[tuple[str, int, int]], job: RenderJob, work: Path,
                wav: Path, srt_text: str | None) -> tuple[list[str], float, list[dict]]:
    """Return (argv run with cwd=work, expected duration, timing map of clips incl. cards)."""
    s = job.settings
    w, h, fps = s["width"], s["height"], s["fps"]
    clips = tl_content["clips"]
    args = [tool["path"], "-hide_banner", "-y", "-nostdin", "-loglevel", "error", "-progress", "pipe:1", "-nostats"]
    for path, _, _ in sources:
        args += ["-i", path]
    parts = [_clip_filter(i, c, sw, sh, w, h, tl_content["framing"], fps) for i, (c, (_, sw, sh)) in
             enumerate(zip(clips, sources))]
    # film body: same joining rules as previews
    acc, length, timing, t = "v0", clips[0]["duration"], [], 0.0
    for i in range(len(clips)):
        c = clips[i]
        played = None
        if c.get("source") == "video":     # how long the clip itself moves on screen (Phase 11 animation coverage)
            secs = float(c.get("video_seconds") or 0)
            played = min(c["duration"], (float(c.get("video_offset") or 0) + secs) if c.get("video_mode") == "lipsync"
                         else secs * min(max(c["duration"] / max(secs, 0.1), 1.0), ffmpeg.MAX_STRETCH))
        timing.append({"shot_id": c["shot_id"], "start": t, "end": t + c["duration"],
                       "motion": "video" if c.get("source") == "video" else c["motion"],
                       "label": c.get("disclosure_label"), "hold": bool(c.get("hold")),
                       "video_mode": c.get("video_mode"), "video_played": played,
                       "video_offset": float(c.get("video_offset") or 0)})
        if i + 1 < len(clips):
            t += clips[i]["duration"] - (clips[i]["transition_duration"] if clips[i]["transition"] != "cut" else 0)
    for i in range(1, len(clips)):
        prev = clips[i - 1]
        if prev["transition"] == "cut":
            parts.append(f"[{acc}][v{i}]concat=n=2:v=1:a=0,settb=1/{fps}[b{i}]")
            length += clips[i]["duration"]
        else:
            d = prev["transition_duration"]
            parts.append(f"[{acc}][v{i}]xfade=transition={XFADE[prev['transition']]}:duration={d}:"
                         f"offset={length - d:.3f},settb=1/{fps}[b{i}]")
            length += clips[i]["duration"] - d
        acc = f"b{i}"
    fades = []
    if tl_content.get("fade_in"):
        fades.append(f"fade=t=in:st=0:d={tl_content['fade_duration']}")
    if tl_content.get("fade_out"):
        fades.append(f"fade=t=out:st={length - tl_content['fade_duration']:.3f}:d={tl_content['fade_duration']}")
    # disclosure labels: burned while the labelled shot is on screen (illustrative reconstruction, etc.)
    for n, seg in enumerate(x for x in timing if x["label"]):
        size = text_size(w, h, 32, 16)
        step = int(size * 1.6)
        for i, name in enumerate(line_files(work, f"label{n}", wrap_text(seg["label"], size, w, LABEL_FILL, font_path()))):
            fades.append(f"drawtext=fontfile=font.ttf:textfile={name}:fontcolor=white:fontsize={size}:"
                         f"box=1:boxcolor=black@0.55:boxborderw={size // 3}:x=w-text_w-{size}:y={size + i * step}:"
                         f"enable='between(t,{seg['start']:.3f},{seg['end']:.3f})'")
    parts.append(f"[{acc}]" + (",".join(fades) + "," if fades else "") + f"format=yuv420p,settb=1/{fps}[body]")
    # title cards
    seq, intro = ["[body]"], 0.0
    next_input = len(sources)
    for key, place in (("intro", 0), ("outro", None)):
        text = s.get(f"{key}_text")
        if not text:
            continue
        seconds = s[f"{key}_seconds"]
        files = line_files(work, key, wrap_text(text, text_size(w, h, 14, 24), w, CARD_FILL, font_path()))
        args += ["-f", "lavfi", "-i", f"color=c=black:s={w}x{h}:r={fps}:d={seconds}"]
        parts.append(_card_filter(next_input, files, seconds, w, h, fps))
        if place == 0:
            seq.insert(0, f"[card{next_input}]")
            intro = seconds
        else:
            seq.append(f"[card{next_input}]")
        length += seconds
        next_input += 1
    video_label = "[body]"
    if len(seq) > 1:
        parts.append("".join(seq) + f"concat=n={len(seq)}:v=1:a=0,settb=1/{fps}[film]")
        video_label = "[film]"
    if srt_text and s["subtitles"] == "burned":
        (work / "subs.srt").write_text(_srt_shift(srt_text, intro), encoding="utf-8")
        style = f"FontName=Arial,FontSize={max(14, h // 40)},Outline=2,MarginV={max(20, h // 18)}"
        parts.append(f"{video_label}subtitles=subs.srt:force_style='{style}'[subbed]")
        video_label = "[subbed]"
    audio_index = next_input
    args += ["-i", str(wav)]
    soft = bool(srt_text) and s["subtitles"] == "soft"
    if soft:  # inputs must precede every output option
        (work / "subs.srt").write_text(_srt_shift(srt_text, intro), encoding="utf-8")
        args += ["-i", "subs.srt"]
    delay = int(round(intro * 1000))
    parts.append(f"[{audio_index}:a]adelay={delay}|{delay},apad=whole_dur={length:.3f},"
                 f"atrim=duration={length:.3f}[aud]")
    args += ["-filter_complex", ";".join(parts), "-map", video_label, "-map", "[aud]"]
    if soft:
        args += ["-map", f"{audio_index + 1}:s", "-c:s", "mov_text", "-metadata:s:s:0", "language=eng"]
    encoder, crf, preset = CODECS[s["codec"]]
    args += ["-c:v", encoder, "-preset", preset, "-crf", crf, "-pix_fmt", "yuv420p", "-r", str(fps)]
    if s["codec"] == "h265":
        args += ["-tag:v", "hvc1"]
    args += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", "out.mp4"]
    for seg in timing:
        seg["start"] += intro
        seg["end"] += intro
    return args, round(length, 3), timing


@logged_jobs("final render", "render")
def run_final(job_id: str, session_factory=None) -> None:
    from app.core.database import SessionLocal
    from app.editing.render import RENDER_LOCK, _cancelled

    with RENDER_LOCK:
        with (session_factory or SessionLocal)() as db:
            job = db.get(RenderJob, job_id)
            if job is None or job.status != "queued" or job_id in _cancelled:
                return
            job.status, job.started_at = "running", utc_now()
            db.commit()
            work = RENDER_ROOT / f"project_{job.project_id}" / f"work_{job.id[:8]}"
            try:
                _final(db, job, work)
            except (TimelineError, ffmpeg.FFmpegError, OSError) as exc:
                db.rollback()
                job = db.get(RenderJob, job_id)
                if job.status != "cancelled":
                    job.status, job.error = "failed", getattr(exc, "message", None) or str(exc)
                job.finished_at = job.finished_at or utc_now()
                db.commit()
            finally:
                _processes.pop(job_id, None)
                shutil.rmtree(work, ignore_errors=True)
    # Phase 11 rework: an animated film is looked at, not only measured - frames of the rendered file at every
    # spoken line go to the vision model (after the render lock, so previews are not held up)
    from app.core.database import SessionLocal as _Session
    from app.models import Project
    from app.video.review import film_review, needs_review

    with (session_factory or _Session)() as db:
        job = db.get(RenderJob, job_id)
        if job is not None and job.status == "succeeded" and needs_review(db, db.get(Project, job.project_id)):
            job.output = {**job.output, "review": {"status": "running"}}
            db.commit()
    if job is not None and job.status == "succeeded" and (job.output or {}).get("review"):
        film_review(job_id, session_factory or _Session)


def _final(db: Session, job: RenderJob, work: Path) -> None:
    from app.audio import mix as mixes
    from app.audio.mix import AudioMix

    project = db.get(Project, job.project_id)
    tl = db.get(Timeline, job.timeline_id)
    mix = db.get(AudioMix, job.settings["audio_mix_id"])
    work.mkdir(parents=True, exist_ok=True)
    # media: each shot's approved animated clip or still (Phase 11); lip-sync clips start with their line in the mix
    from app.editing.media import resolve

    clip_starts, t = [], 0.0
    for i, c in enumerate(tl.content["clips"]):
        clip_starts.append(t)
        t += c["duration"] - (c["transition_duration"] if c["transition"] != "cut" and i + 1 < len(tl.content["clips"]) else 0)
    line_starts = {c["asset_id"]: c["start"] for c in mix.content["clips"]
                   if c["track"] in ("narration", "dialogue") and c.get("asset_id") and not c.get("muted")}
    sources, resolved = resolve(db, tl.content["clips"], line_starts, clip_starts)
    wav = DATA_DIR / mix.render["relative_path"]
    if _sha256(wav) != mix.render["sha256"]:
        raise TimelineError("The approved mix audio changed (SHA-256 mismatch). Rendering stopped.")
    font = font_path()
    if font:
        shutil.copyfile(font, work / "font.ttf")
    tool = ffmpeg.discover()
    srt = mixes.subtitles(mix, "srt") if mix.content.get("subtitles") and job.settings["subtitles"] != "none" else None
    args, expected, timing = build_final(tool, {**tl.content, "clips": resolved}, sources, job, work, wav, srt)
    graph = work / "graph.txt"
    args = ffmpeg.externalize_graph(args, graph, tool.get("version"))
    if "-filter_complex" not in args:  # externalized: refer to it relative to cwd
        args[args.index(str(graph))] = "graph.txt"

    def progress(value: float) -> None:
        if abs(value - job.progress) >= 0.01:
            job.progress = round(value * 0.9, 3)  # last 10% = QA
            db.commit()

    log = _run_in(args, expected, progress, work, job.id)
    db.refresh(job)
    if job.status == "cancelled":
        return
    folder = RENDER_ROOT / f"project_{project.id}" / "final"
    folder.mkdir(parents=True, exist_ok=True)
    s = job.settings
    out = folder / (f"film_t{tl.version:03d}_m{mix.version:03d}_{s['profile']}_{s['codec']}_"
                    f"{utc_now().strftime('%Y%m%d-%H%M%S')}_{job.id[:8]}.mp4")
    shutil.move(str(work / "out.mp4"), out)
    speech = [(c["start"] + (s["intro_seconds"] if s.get("intro_text") else 0),
               c["start"] + c["duration"] + (s["intro_seconds"] if s.get("intro_text") else 0), c.get("line_key") or c["id"])
              for c in mix.content["clips"] if c["track"] in ("narration", "dialogue") and c.get("asset_id")]
    qa = production_qa(tool, out, s, expected, timing, tl.content, speech, srt is not None and s["subtitles"] == "soft")
    job.relative_path = out.relative_to(DATA_DIR).as_posix()
    job.output = {**qa["probe"], "expected_duration": expected, "sha256": _sha256(out), "qa": qa,
                  "timing": timing, "size": out.stat().st_size}
    job.log = (log or "")[-4000:]
    job.status, job.progress, job.finished_at = "succeeded", 1.0, utc_now()
    db.commit()


def _run_in(args: list[str], expected: float, on_progress, cwd: Path, job_id: str) -> str:
    import os

    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=str(cwd),
                            creationflags=flags)
    _processes[job_id] = proc
    import threading

    err: list[str] = []
    reader = threading.Thread(target=lambda: err.append(proc.stderr.read()), daemon=True)
    reader.start()
    for line in proc.stdout:
        key, _, value = line.strip().partition("=")
        if key == "out_time_us" and value.isdigit() and expected > 0:
            on_progress(min(int(value) / 1e6 / expected, 0.99))
    code = proc.wait()
    reader.join(timeout=5)
    if code != 0:
        raise ffmpeg.FFmpegError("".join(err).strip()[-1500:] or f"FFmpeg exited with code {code}")
    return "".join(err)


# ---------------------------------------------------------------- QA

def production_qa(tool: dict, path: Path, s: dict, expected: float, timing: list[dict], tl_content: dict,
                  speech: list[tuple[float, float, str]], soft_subs: bool) -> dict:
    checks: list[dict] = []
    critical: list[str] = []
    warnings: list[str] = []

    def check(name, ok, detail, severity="critical", at=None):
        checks.append({"check": name, "passed": ok, "detail": detail, "at": at})
        if not ok:
            (critical if severity == "critical" else warnings).append(detail)

    info = json.loads(subprocess.run([tool["ffprobe"], "-v", "error", "-show_entries",
                                      "format=duration,size,bit_rate:stream=index,codec_type,codec_name,width,height,"
                                      "r_frame_rate,duration,sample_rate,channels", "-of", "json", str(path)],
                                     capture_output=True, text=True, timeout=120).stdout or "{}")
    streams = info.get("streams", [])
    video = next((x for x in streams if x.get("codec_type") == "video"), {})
    audio = next((x for x in streams if x.get("codec_type") == "audio"), {})
    duration = float(info.get("format", {}).get("duration", 0) or 0)
    fps_num, _, fps_den = (video.get("r_frame_rate") or "0/1").partition("/")
    fps = float(fps_num) / float(fps_den or 1) if fps_den != "0" else 0
    check("readable", bool(video), "ffprobe reads the file and finds a video stream.")
    check("dimensions", (video.get("width"), video.get("height")) == (s["width"], s["height"]),
          f"{video.get('width')}x{video.get('height')} (expected {s['width']}x{s['height']}).")
    check("frame rate", abs(fps - s["fps"]) < 0.01, f"{fps:.3f} fps (expected {s['fps']}).")
    layout = text_layout(s, tl_content, s["width"], s["height"], font_path())
    if layout:   # B-34: cards and labels measured in the drawing font against the frame
        over = [f"{x['kind']} line '{x['line'][:40]}' is {x['width']}px, allowed {x['limit']}px" for x in layout if not x["fits"]]
        odd = [f"{x['kind']} line '{x['line'][:40]}' has control characters {x['bad_chars']}" for x in layout if x["bad_chars"]]
        check("text fits the frame", not over and not odd, "; ".join(over + odd) or
              f"{len(layout)} card/label line(s) measured; all fit the {s['width']}px frame.")
    check("duration", abs(duration - expected) <= max(0.1, 1.5 / s["fps"]),
          f"{duration:.3f}s (timeline + cards {expected:.3f}s).")
    check("audio present", bool(audio), "An AAC audio track is present." if audio else "No audio track.")
    if audio:
        a_dur = float(audio.get("duration") or duration)
        check("audio duration", abs(a_dur - duration) <= 0.1, f"Audio {a_dur:.3f}s vs video {duration:.3f}s (sync).")
    if soft_subs:
        check("subtitle track", any(x.get("codec_type") == "subtitle" for x in streams), "Soft subtitle track present.")
    # pass 1: strict decode of every frame and sample - only real errors are printed at this level
    decode = subprocess.run([tool["path"], "-v", "error", "-nostats", "-i", str(path), "-f", "null", "-"],
                            capture_output=True, text=True, timeout=7200)
    errors = [ln for ln in decode.stderr.splitlines() if ln.strip()][:5]
    check("full decode", decode.returncode == 0 and not errors,
          "Every frame decodes." if not errors else "Decode errors: " + " | ".join(errors))
    # pass 2: detectors and meters (they report at info level)
    meters = subprocess.run([tool["path"], "-hide_banner", "-nostats", "-i", str(path), "-af",
                             "astats=metadata=0,ebur128=peak=sample,silencedetect=noise=-50dB:d=1.5",
                             "-vf", "blackdetect=d=0.5:pic_th=0.97,freezedetect=n=0.003:d=1", "-f", "null", "-"],
                            capture_output=True, text=True, timeout=7200)
    log = meters.stderr
    # black frames: expected only inside fades / fade-to-black transitions / card fades
    expected_black = []
    if tl_content.get("fade_in") and timing:
        expected_black.append((timing[0]["start"] - 0.1, timing[0]["start"] + tl_content["fade_duration"] + 0.1))
    if tl_content.get("fade_out") and timing:
        expected_black.append((timing[-1]["end"] - tl_content["fade_duration"] - 0.1, timing[-1]["end"] + 0.1))
    for c, seg in zip(tl_content["clips"], timing):
        if c["transition"] == "fade_to_black":
            expected_black.append((seg["end"] - c["transition_duration"] - 0.2, seg["end"] + 0.2))
    if s.get("intro_text"):
        expected_black.append((0, s["intro_seconds"] + 0.1))
    if s.get("outro_text"):
        expected_black.append((duration - s["outro_seconds"] - 0.1, duration + 0.1))
    blacks = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", log)]
    unexpected = [(a, b) for a, b in blacks if not any(x <= a and b <= y for x, y in expected_black)]
    check("no unintended black frames", not unexpected,
          "; ".join(f"black {a:.2f}–{b:.2f}s" for a, b in unexpected[:5]) or "Only expected fades are black.",
          "warning", [a for a, _ in unexpected[:5]])
    # frozen video: still images with 'static' motion are frozen by design
    freezes, start = [], None
    for kind, value in re.findall(r"freeze_(start|end): ([\d.]+)", log):
        if kind == "start":
            start = float(value)
        elif start is not None:
            freezes.append((start, float(value)))
            start = None
    if start is not None:          # frozen until the last frame: FFmpeg reports no end (missed before Phase 11)
        freezes.append((start, duration))
    animated = any(seg["motion"] == "video" for seg in timing)
    cards = s["intro_seconds"] if s.get("intro_text") else 0.0
    if animated:
        # Phase 11 rework: in an animated film only intentional holds (text cards, a person's choice) and the
        # intro/outro cards may stand still; any other frozen stretch over 1 s fails QA
        static = [(seg["start"] + cards - 0.1, seg["end"] + cards + 0.1) for seg in timing if seg.get("hold")]
    else:   # still-image films (before Phase 11): static stills and held clips are frozen by design
        static = [(seg["start"] - 0.1, seg["end"] + 0.1) for seg in timing if seg["motion"] in ("static", "video")]
    if s.get("intro_text"):
        static.append((0, s["intro_seconds"] + 0.1))
    if s.get("outro_text"):
        static.append((duration - s["outro_seconds"] - 0.1, duration + 0.1))
    odd = [(a, b) for a, b in freezes if not any(x <= a and b <= y for x, y in static)]
    check("no unexpected frozen picture", not odd,
          "; ".join(f"frozen {a:.2f}–{b:.2f}s" for a, b in odd[:6]) or
          ("No frozen stretch outside intentional holds." if animated else "Freezes only on static shots."),
          "critical" if animated else "warning", [a for a, _ in odd[:6]])
    body = sum(seg["end"] - seg["start"] for seg in timing) or 1.0
    moving = sum(seg["video_played"] or 0 for seg in timing if seg["motion"] == "video")
    camera = sum(seg["end"] - seg["start"] for seg in timing if seg["motion"] not in ("video", "static"))
    held = sum(seg["end"] - seg["start"] for seg in timing if seg.get("hold"))
    frozen = sum(b - a for a, b in odd)
    animation = {"animated": animated, "film_seconds": round(body, 2), "animated_seconds": round(moving, 2),
                 "camera_motion_seconds": round(camera, 2), "intentional_hold_seconds": round(held, 2),
                 "unexplained_frozen_seconds": round(frozen, 2), "animated_share": round(moving / body, 3),
                 "frozen": [{"from": round(a, 2), "to": round(b, 2)} for a, b in odd]}
    if animated:
        check("animation coverage", True, f"{moving:.1f} s of {body:.1f} s is animated clip "
              f"({moving / body:.0%}), {camera:.1f} s still with camera movement, {held:.1f} s intentional hold, "
              f"{frozen:.1f} s frozen without reason.", "warning")
    peaks = [float(x) for x in re.findall(r"Peak level dB:\s*(-?[\d.]+)", log)]
    peak = max(peaks) if peaks else -120.0
    check("audio not silent", peak > -60, f"Audio peak {peak:.1f} dBFS.")
    check("no clipping", peak < -0.1, f"Audio sample peak {peak:.2f} dBFS.")
    lufs = re.findall(r"I:\s*(-?[\d.]+) LUFS", log)
    if lufs:
        value = float(lufs[-1])
        check("loudness", -30 <= value <= -14, f"Integrated loudness {value:.1f} LUFS (target −16 to −23).", "warning")
    silences, s0 = [], None
    for kind, value in re.findall(r"silence_(start|end): (-?[\d.]+)", log):
        if kind == "start":
            s0 = float(value)
        elif s0 is not None:
            silences.append((s0, float(value)))
            s0 = None
    gaps = [f"{label} at {max(a, g0):.2f}s" for a, b, label in speech for g0, g1 in silences
            if min(b, g1) - max(a, g0) > 1.5]
    check("speech audible where placed", not gaps, "; ".join(gaps[:5]) or "Speech present in every line.", "warning")
    return {"checks": checks, "critical": critical, "warnings": warnings, "passed": not critical,
            "animation": animation,
            "probe": {"duration": duration, "video": video, "audio": audio,
                      "size": int(info.get("format", {}).get("size", 0) or 0)},
            "recommendations": _recommend(checks)}


def _recommend(checks: list[dict]) -> list[str]:
    tips = {"duration": "Re-render; if it persists, check transitions longer than half a shot.",
            "audio duration": "Render the mix again from Audio Studio, then re-render the film.",
            "no clipping": "Lower track or clip gain in Audio Studio and render the mix again.",
            "loudness": "Adjust track volumes so integrated loudness sits between −16 and −23 LUFS.",
            "no unintended black frames": "Check the shots at the listed times for dark images or wrong transitions.",
            "no unexpected frozen picture": "Check motion settings of the shots at the listed times.",
            "speech audible where placed": "Check that the narration/dialogue tracks are not muted and takes are correct.",
            "full decode": "The file is damaged: delete it and render again; check free disk space."}
    return [tips[c["check"]] for c in checks if not c["passed"] and c["check"] in tips]


CONTACT_SHEET_NEEDED = ("Look through the contact sheet (one frame per second, with the moments worth a look marked) "
                        "and confirm you did before approving the film.")


def approve_film(db: Session, project: Project, job_id: str, acknowledge: bool,
                 contact_sheet_reviewed: bool = False, note: str = "") -> RenderJob:
    job = db.get(RenderJob, job_id)
    if job is None or job.project_id != project.id or job.kind != "final":
        raise TimelineError("Final render not found.", 404)
    if job.status != "succeeded":
        raise TimelineError("Only a finished render can be approved.")
    _require_dialogue(db, project)
    from app.video.review import review_problem

    problem = review_problem(job)
    if problem and ("still running" in problem or not acknowledge):
        raise TimelineError(problem, 409 if "still running" in problem else 428)
    qa = job.output.get("qa", {})
    if qa.get("critical"):
        raise TimelineError("Production QA found critical problems: " + " ".join(qa["critical"][:3]))
    path = DATA_DIR / job.relative_path
    if not path.exists() or _sha256(path) != job.output.get("sha256"):
        raise TimelineError("The rendered file is missing or changed since QA.")
    if qa.get("warnings") and not acknowledge:
        raise TimelineError(f"QA reported {len(qa['warnings'])} warning(s). Watch the film and confirm.", 428)
    if not contact_sheet_reviewed:   # Phase 11.8: machine checks prove the pipeline ran, not that the film is watchable
        raise TimelineError(CONTACT_SHEET_NEEDED, 428)
    for other in db.scalars(select(RenderJob).where(RenderJob.project_id == project.id, RenderJob.kind == "final")):
        if other.output.get("approved_at") and other.id != job.id:
            other.output = {**other.output, "approved_at": None, "superseded_at": utc_now().isoformat()}
    job.output = {**job.output, "approved_at": utc_now().isoformat(), "warnings_acknowledged": qa.get("warnings", []),
                  "contact_sheet_reviewed_at": utc_now().isoformat(), "contact_sheet_note": note.strip()[:1000]}
    db.commit()
    db.refresh(job)
    return job


def approved_film(db: Session, project: Project) -> RenderJob | None:
    for job in db.scalars(select(RenderJob).where(RenderJob.project_id == project.id, RenderJob.kind == "final",
                                                  RenderJob.status == "succeeded").order_by(RenderJob.finished_at.desc())):
        if job.output.get("approved_at"):
            return job
    return None


def qa_passed_reason(db: Session, project: Project) -> str | None:
    latest = db.scalars(select(RenderJob).where(RenderJob.project_id == project.id, RenderJob.kind == "final",
                                                RenderJob.status == "succeeded").order_by(RenderJob.finished_at.desc())).first()
    if latest is None:
        return "no finished final render"
    return None if latest.output.get("qa", {}).get("passed") else "the latest final render has critical QA problems"


def film_approved_reason(db: Session, project: Project) -> str | None:
    job = approved_film(db, project)
    if job is None:
        return "no final film approved after watching it"
    path = DATA_DIR / job.relative_path
    if not path.exists() or _sha256(path) != job.output.get("sha256"):
        return "the approved film file is missing or changed"
    return None


def qa_report_markdown(job: RenderJob) -> str:
    qa = job.output.get("qa", {})
    s = job.settings
    rows = "\n".join(f"| {'✅' if c['passed'] else ('❌' if c['detail'] in qa.get('critical', []) else '⚠️')} "
                     f"| {c['check']} | {c['detail']} |" for c in qa.get("checks", []))
    recs = "\n".join(f"- {r}" for r in qa.get("recommendations", [])) or "- None."
    return (f"# Production QA report\n\nRender `{job.id}` · timeline v{s.get('timeline_version')} · "
            f"audio mix v{s.get('audio_mix_version')} · {s.get('profile')} {s.get('codec')} · "
            f"subtitles {s.get('subtitles')}\n\nFile SHA-256: `{job.output.get('sha256')}`\n\n"
            f"**Result:** {'PASSED (no critical problems)' if qa.get('passed') else 'FAILED'} — "
            f"{len(qa.get('critical', []))} critical, {len(qa.get('warnings', []))} warnings.\n\n"
            f"| | Check | Detail |\n|---|---|---|\n{rows}\n\n## Recommended corrections\n{recs}\n\n"
            f"Automated QA never approves a film. Final approval: "
            f"{job.output.get('approved_at') or 'not yet given'}.\n")
