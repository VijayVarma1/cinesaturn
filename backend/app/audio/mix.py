"""
Audio mix: versioned, laid against an edit timeline. Separate tracks (narration, dialogue, music, ambience, sfx)
with position, trim, gain, fades, loop, mute/solo, ducking of music/ambience under speech, and subtitles
generated from the approved speech lines (exact text, editable timing/wrapping).

Rendering: FFmpeg -> 48 kHz stereo WAV, then QA (ffprobe duration, peak, loudness, silence vs speech placement).
"""

import hashlib
import json
import re
import subprocess
import uuid

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audio.service import AUDIO_ROOT, AudioError, _require_unlocked, approved_speech, lines
from app.core.config import DATA_DIR
from app.editing import ffmpeg
from app.editing.timeline import _latest as latest_timeline
from app.editing.timeline import total_duration
from app.models import Project
from app.models.audio import AudioMix
from app.models.editing import Timeline
from app.models.gpu_asset import Asset
from app.models.project import utc_now

TRACKS = ["narration", "dialogue", "music", "ambience", "sfx"]
SPEECH_TRACKS = {"narration", "dialogue"}
BED_TRACKS = {"music", "ambience"}
WORDS_PER_SECOND = 2.6          # only for placing lines that have no audio yet
SCENE_LEAD_IN = 0.5
LINE_GAP = 0.35
LIPSYNC_LEAD = 0.15   # a lip-synced line starts just after its shot appears


class MixClip(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    track: str
    asset_id: int | None = None
    asset_sha256: str | None = None
    start: float = Field(ge=0)
    trim_in: float = Field(default=0, ge=0)
    duration: float = Field(gt=0, le=7200)
    gain_db: float = Field(default=0, ge=-40, le=12)
    fade_in: float = Field(default=0, ge=0, le=30)
    fade_out: float = Field(default=0, ge=0, le=30)
    loop: bool = False
    line_key: str | None = None
    scene: int | None = None
    text: str | None = None

    @field_validator("track")
    @classmethod
    def _track(cls, v: str) -> str:
        if v not in TRACKS:
            raise ValueError(f"unknown track '{v}'")
        return v


class TrackSettings(BaseModel):
    volume_db: float = Field(default=0, ge=-40, le=12)
    mute: bool = False
    solo: bool = False


class Subtitle(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    text: str = Field(min_length=1, max_length=400)
    speaker: str | None = None
    line_key: str | None = None

    @model_validator(mode="after")
    def _order(self):
        if self.end <= self.start:
            raise ValueError("subtitle end must be after its start")
        return self


class MixContent(BaseModel):
    tracks: dict[str, TrackSettings]
    ducking_enabled: bool = True
    ducking_db: float = Field(default=10, ge=0, le=30)
    clips: list[MixClip] = Field(max_length=2000)
    subtitles: list[Subtitle] = Field(default_factory=list, max_length=5000)

    @model_validator(mode="after")
    def _check(self):
        if set(self.tracks) != set(TRACKS):
            raise ValueError(f"tracks must be exactly {', '.join(TRACKS)}")
        ids = [c.id for c in self.clips]
        if len(ids) != len(set(ids)):
            raise ValueError("clip ids must be unique")
        return self


# ---------------------------------------------------------------- timing helpers

def scene_windows(timeline_content: dict) -> dict[int, tuple[float, float]]:
    t, windows = 0.0, {}
    clips = timeline_content["clips"]
    for i, c in enumerate(clips):
        start, end = t, t + c["duration"]
        s0, e0 = windows.get(c["scene"], (start, end))
        windows[c["scene"]] = (min(s0, start), max(e0, end))
        t = end - (c["transition_duration"] if i < len(clips) - 1 and c["transition"] != "cut" else 0)
    return windows


def lipsync_windows(db: Session, timeline_content: dict) -> dict[int, tuple[float, float, str]]:
    """Phase 11: speech asset id -> (when the line must start, shot end, shot) for every line an approved lip-sync
    clip speaks. A clip's audio starts LIPSYNC_LEAD after its shot appears; each line sits at its offset in it."""
    out, t = {}, 0.0
    clips = timeline_content["clips"]
    for i, c in enumerate(clips):
        if c.get("video_asset_id") and c.get("use_video", True):
            v = db.get(Asset, c["video_asset_id"])
            spec = (v.spec or {}) if v is not None else {}
            if v is not None and v.status == "approved" and spec.get("mode") == "lipsync":
                spoken = spec.get("speech_lines") or ([{**spec["speech"], "offset": 0.0}] if spec.get("speech") else [])
                for ln in spoken:
                    out.setdefault(ln["asset_id"], (round(t + LIPSYNC_LEAD + float(ln.get("offset") or 0), 3),
                                                    round(t + c["duration"], 3), c["shot_id"]))
        t += c["duration"] - (c["transition_duration"] if i < len(clips) - 1 and c["transition"] != "cut" else 0)
    return out


def _wrap(text: str, width: int = 42) -> str:
    words, lines_, current = text.split(), [], ""
    for w in words:
        if current and len(current) + 1 + len(w) > width:
            lines_.append(current)
            current = w
        else:
            current = f"{current} {w}".strip()
    if current:
        lines_.append(current)
    return "\n".join(lines_)


def _mix(db: Session, project: Project, mix_id: int) -> AudioMix:
    m = db.get(AudioMix, mix_id)
    if m is None or m.project_id != project.id:
        raise AudioError("Audio mix not found.", 404)
    return m


def _latest(db: Session, project_id: int) -> AudioMix | None:
    return db.scalars(select(AudioMix).where(AudioMix.project_id == project_id)
                      .order_by(AudioMix.version.desc()).limit(1)).first()


def approved_mix(db: Session, project: Project) -> AudioMix | None:
    return db.scalars(select(AudioMix).where(AudioMix.project_id == project.id, AudioMix.status == "approved")
                      .order_by(AudioMix.version.desc()).limit(1)).first()


def _new_version(db: Session, project: Project, timeline_id: int, content: dict, source: str, note: str,
                 parent_id: int | None) -> AudioMix:
    number = (db.scalar(select(func.max(AudioMix.version)).where(AudioMix.project_id == project.id)) or 0) + 1
    m = AudioMix(project_id=project.id, version=number, status="draft", timeline_id=timeline_id, parent_id=parent_id,
                 source=source, note=(note or "")[:1000], content=content, approval={}, render={})
    db.add(m)
    db.commit()
    db.refresh(m)
    return m


# ---------------------------------------------------------------- generation / edits

def generate(db: Session, project: Project) -> AudioMix:
    """Place every approved line on its scene (in screenplay order) against the latest timeline."""
    _require_unlocked(db, project)
    tl = latest_timeline(db, project.id)
    if tl is None:
        raise AudioError("Create an edit timeline in Editing Studio first: speech is placed against its scenes.")
    _, line_list = lines(db, project)
    approved = approved_speech(db, project.id, line_list)
    windows = scene_windows(tl.content)
    lips = lipsync_windows(db, tl.content)
    clips, subs, cursor_by_scene, previous_end = [], [], {}, 0.0
    for ln in line_list:
        asset = approved.get(ln["key"])
        duration = asset.spec["duration"] if asset else round(max(1.0, len(ln["text"].split()) / WORDS_PER_SECOND), 2)
        scene_start = windows.get(ln["scene"], (previous_end, previous_end))[0]
        start = max(cursor_by_scene.get(ln["scene"], scene_start + SCENE_LEAD_IN), previous_end + 0.1)
        if asset is not None and asset.id in lips:      # the speaker's lips move on that shot: speak with them
            start = max(lips[asset.id][0], previous_end + 0.05)
        start = round(start, 3)
        track = "dialogue" if ln["kind"] == "dialogue" else "narration"
        clips.append(MixClip(id=ln["key"], track=track, asset_id=asset.id if asset else None,
                             asset_sha256=asset.sha256 if asset else None, start=start, duration=duration,
                             line_key=ln["key"], scene=ln["scene"], text=ln["text"]).model_dump())
        subs.append(Subtitle(id=ln["key"], start=start, end=round(start + duration, 3), text=_wrap(ln["text"]),
                             speaker=ln["speaker"], line_key=ln["key"]).model_dump())
        previous_end = start + duration
        cursor_by_scene[ln["scene"]] = previous_end + LINE_GAP
    content = MixContent(tracks={t: TrackSettings() for t in TRACKS}, clips=[MixClip(**c) for c in clips],
                         subtitles=[Subtitle(**s) for s in subs]).model_dump()
    prev = _latest(db, project.id)
    return _new_version(db, project, tl.id, content, "generated",
                        f"Placed {len(approved)}/{len(line_list)} approved lines on timeline v{tl.version}",
                        prev.id if prev else None)


def _resolve(db: Session, project: Project, content: dict) -> dict:
    """Server-side media resolution: a client can move clips but never forge a hash or another project's file."""
    for c in content["clips"]:
        if c.get("asset_id"):
            a = db.get(Asset, c["asset_id"])
            if a is None or a.project_id != project.id or a.kind != "audio":
                raise AudioError(f"Clip {c['id']}: audio asset #{c['asset_id']} is not an audio file of this project.",
                                 422)
            c["asset_sha256"] = a.sha256
        else:
            c["asset_sha256"] = None
    return content


def edit(db: Session, project: Project, mix_id: int, content: dict, note: str = "") -> AudioMix:
    _require_unlocked(db, project)
    base = _mix(db, project, mix_id)
    latest = _latest(db, project.id)
    if latest.id != base.id:
        raise AudioError(f"Mix v{base.version} is not the latest version (v{latest.version}). Reload first.")
    try:
        parsed = MixContent.model_validate(content).model_dump()
    except ValidationError as exc:
        first = exc.errors()[0]
        raise AudioError(f"Invalid mix: {'.'.join(str(p) for p in first['loc'])}: {first['msg']}", 422) from exc
    parsed = _resolve(db, project, parsed)
    if parsed == base.content:
        raise AudioError("No changes to save.", 422)
    return _new_version(db, project, base.timeline_id, parsed, "edit", note or "Edited", base.id)


def refresh_speech(db: Session, project: Project, mix_id: int) -> AudioMix:
    """Point line clips at the currently approved take of each line (keeps positions and edits)."""
    _require_unlocked(db, project)
    base = _mix(db, project, mix_id)
    _, line_list = lines(db, project)
    approved = approved_speech(db, project.id, line_list)
    content = json.loads(json.dumps(base.content))
    for c in content["clips"]:
        if c.get("line_key") in approved:
            a = approved[c["line_key"]]
            if c.get("asset_id") != a.id:
                c["asset_id"], c["asset_sha256"] = a.id, a.sha256
                c["duration"], c["trim_in"] = a.spec["duration"], 0
                for s in content["subtitles"]:
                    if s.get("line_key") == c["line_key"]:
                        s["start"], s["end"] = c["start"], round(c["start"] + c["duration"], 3)
    if content == base.content:
        raise AudioError("Speech is already up to date.", 422)
    return _new_version(db, project, base.timeline_id, content, "refresh", "Speech refreshed to approved takes", base.id)


# ---------------------------------------------------------------- validation

def validate(db: Session, project: Project, m: AudioMix) -> dict:
    errors, warnings = [], []
    tl = db.get(Timeline, m.timeline_id)
    if tl is None:
        return {"errors": ["The timeline this mix was built on no longer exists."], "warnings": [], "duration": 0}
    length = total_duration(tl.content)
    latest = latest_timeline(db, project.id)
    if latest and latest.id != tl.id:
        warnings.append(f"Built on timeline v{tl.version}; the latest timeline is v{latest.version}. "
                        "Generate a new mix if shot timing changed.")
    content = m.content
    try:
        _, line_list = lines(db, project)
        texts = {ln["key"]: ln["text"] for ln in line_list}
    except AudioError as exc:
        errors.append(exc.message)
        texts = {}
    windows = scene_windows(tl.content)
    lips = lipsync_windows(db, tl.content)
    for c in content["clips"]:
        label = c.get("line_key") or c["id"]
        if c.get("asset_id") in lips and c["track"] in SPEECH_TRACKS and not c.get("muted"):
            due, l1, shot = lips[c["asset_id"]]
            if abs(c["start"] - due) > 0.1 or c["start"] + c["duration"] > l1 + 0.05:
                warnings.append(f"{label}: the lips move on {shot} from {due:.2f}s (shot ends {l1:.1f}s) but the line "
                                f"is at {c['start']:.2f}s — lips and voice are out of step. Regenerate the mix.")
        if not c.get("asset_id"):
            errors.append(f"{label}: no approved audio (missing media).")
            continue
        a = db.get(Asset, c["asset_id"])
        if a is None:
            errors.append(f"{label}: audio asset was deleted.")
            continue
        if a.status != "approved":
            errors.append(f"{label}: audio take v{a.variant} is {a.status}; only approved audio can be mixed.")
        if c.get("asset_sha256") != a.sha256 or not (DATA_DIR / a.relative_path).exists():
            errors.append(f"{label}: audio file is missing or changed.")
        if c.get("line_key") and texts and a.spec.get("text") != texts.get(c["line_key"]):
            errors.append(f"{label}: the recorded text no longer matches the approved screenplay.")
        source_len = float(a.spec.get("duration") or 0)
        if not c["loop"] and source_len and c["trim_in"] + c["duration"] > source_len + 0.02:
            errors.append(f"{label}: trim/duration ({c['trim_in'] + c['duration']:.2f}s) exceeds the file "
                          f"({source_len:.2f}s). Enable loop or shorten it.")
        if c["start"] >= length:
            errors.append(f"{label}: starts at {c['start']:.2f}s, after the film ends ({length:.2f}s).")
        elif c["start"] + c["duration"] > length + 0.01:
            warnings.append(f"{label}: runs {c['start'] + c['duration'] - length:.2f}s past the end of the film.")
        if c.get("scene") in windows and c["track"] in SPEECH_TRACKS:
            s0, s1 = windows[c["scene"]]
            if c["start"] + c["duration"] > s1 + 0.25 or c["start"] < s0 - 0.25:
                warnings.append(f"{label}: plays outside scene {c['scene']} ({s0:.1f}–{s1:.1f}s) — check sync.")
    speech = sorted((c for c in content["clips"] if c["track"] in SPEECH_TRACKS), key=lambda c: c["start"])
    for a, b in zip(speech, speech[1:]):
        if b["start"] < a["start"] + a["duration"] - 0.05:
            warnings.append(f"{a.get('line_key') or a['id']} and {b.get('line_key') or b['id']} overlap.")
    missing_lines = [k for k in texts if k not in {c.get("line_key") for c in content["clips"]}]
    if missing_lines:
        warnings.append(f"{len(missing_lines)} screenplay line(s) are not in the mix.")
    subs = sorted(content.get("subtitles", []), key=lambda s: s["start"])
    for a, b in zip(subs, subs[1:]):
        if b["start"] < a["end"] - 0.01:
            errors.append(f"Subtitles overlap at {b['start']:.2f}s.")
            break
    for s in subs:
        if s["end"] > length + 0.01:
            warnings.append(f"Subtitle at {s['start']:.2f}s ends after the film.")
        if s["end"] - s["start"] < 0.7:
            warnings.append(f"Subtitle at {s['start']:.2f}s is shown for under 0.7 s.")
        if s.get("line_key") in texts and " ".join(s["text"].split()) != " ".join(texts[s["line_key"]].split()):
            warnings.append(f"Subtitle at {s['start']:.2f}s differs from the approved line text.")
    return {"errors": errors, "warnings": warnings, "duration": length}


# ---------------------------------------------------------------- render + QA

def _active_clips(content: dict) -> list[dict]:
    tracks = content["tracks"]
    soloed = {t for t, s in tracks.items() if s["solo"]}
    return [c for c in content["clips"] if c.get("asset_id") and not tracks[c["track"]]["mute"]
            and (not soloed or c["track"] in soloed)]


def build_mix_command(ffmpeg_path: str, clips: list[tuple[dict, str]], content: dict, length: float,
                      out_path) -> list[str]:
    args = [ffmpeg_path, "-hide_banner", "-y", "-nostdin", "-loglevel", "error"]
    parts, groups = [], {"speech": [], "bed": [], "sfx": []}
    for i, (c, path) in enumerate(clips):
        args += (["-stream_loop", "-1"] if c["loop"] else []) + ["-i", path]
        gain = c["gain_db"] + content["tracks"][c["track"]]["volume_db"]
        delay = int(round(c["start"] * 1000))
        chain = [f"aformat=sample_rates=48000:channel_layouts=stereo",
                 f"atrim=start={c['trim_in']}:duration={c['duration']}", "asetpts=PTS-STARTPTS"]
        if c["fade_in"] > 0:
            chain.append(f"afade=t=in:st=0:d={min(c['fade_in'], c['duration'])}")
        if c["fade_out"] > 0:
            fo = min(c["fade_out"], c["duration"])
            chain.append(f"afade=t=out:st={c['duration'] - fo:.3f}:d={fo}")
        chain += [f"volume={gain}dB", f"adelay={delay}|{delay}"]
        parts.append(f"[{i}:a]" + ",".join(chain) + f"[c{i}]")
        group = "speech" if c["track"] in SPEECH_TRACKS else "bed" if c["track"] in BED_TRACKS else "sfx"
        groups[group].append(f"[c{i}]")
    finals = []
    for name, labels in groups.items():
        if not labels:
            continue
        mixer = "anull" if len(labels) == 1 else f"amix=inputs={len(labels)}:normalize=0:dropout_transition=0"
        parts.append("".join(labels) + f"{mixer}[{name}]")
    if groups["speech"] and groups["bed"] and content["ducking_enabled"] and content["ducking_db"] > 0:
        ratio = min(20.0, max(2.0, 10 ** (content["ducking_db"] / 20)))
        parts.append("[speech]asplit=2[speechmix][key]")
        parts.append(f"[bed][key]sidechaincompress=threshold=0.03:ratio={ratio:.2f}:attack=30:release=500[bedduck]")
        finals += ["[speechmix]", "[bedduck]"]
    else:
        finals += [f"[{n}]" for n in ("speech", "bed") if groups[n]]
    if groups["sfx"]:
        finals.append("[sfx]")
    if not finals:
        args += ["-f", "lavfi", "-t", f"{length:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        parts.append(f"[{len(clips)}:a]anull[mix]")
    elif len(finals) == 1:
        parts.append(f"{finals[0]}anull[mix]")
    else:
        parts.append("".join(finals) + f"amix=inputs={len(finals)}:normalize=0:dropout_transition=0[mix]")
    # FFmpeg 8 can hand the mix frames with missing or invalid timestamps (amix in 8.0.x, depending on thread
    # timing; adelay before a trimmed clip in 8.0 and 8.1). apad then stamps its padding with invalid timestamps
    # and atrim discards it, so the mix ends early. The mix always starts at 0, so rebuilding the timestamps from
    # the sample count gives exactly the timestamps of a correct mix.
    parts.append(f"[mix]asetpts=N/SR/TB,apad=whole_dur={length:.3f},atrim=duration={length:.3f}[out]")
    return args + ["-filter_complex", ";".join(parts), "-map", "[out]", "-c:a", "pcm_s16le", "-ar", "48000",
                   "-ac", "2", str(out_path)]


def analyse(ffmpeg_path: str, path, speech_windows: list[tuple[float, float, str]], expected: float,
            ffprobe_path: str) -> dict:
    """Audio QA from FFmpeg's own meters. Returns pass/fail checks with timestamps."""
    out = subprocess.run([ffmpeg_path, "-hide_banner", "-nostats", "-i", str(path), "-af",
                          "astats=metadata=0,ebur128=peak=sample,silencedetect=noise=-50dB:d=1.5", "-f", "null", "-"],
                         capture_output=True, text=True, timeout=600)
    log = out.stderr
    peaks = [float(x) for x in re.findall(r"Peak level dB:\s*(-?[\d.]+|-inf)", log) if x != "-inf"]
    peak = max(peaks) if peaks else -120.0
    lufs_match = re.findall(r"I:\s*(-?[\d.]+|-inf) LUFS", log)
    lufs = float(lufs_match[-1]) if lufs_match and lufs_match[-1] != "-inf" else None
    silences, start = [], None
    for kind, value in re.findall(r"silence_(start|end): (-?[\d.]+)", log):
        if kind == "start":
            start = float(value)
        elif start is not None:
            silences.append((start, float(value)))
            start = None
    if start is not None:
        silences.append((start, expected))
    probe = ffmpeg.probe_audio(ffprobe_path, path)
    checks, errors, warnings = [], [], []

    def check(name: str, ok: bool, detail: str, severity: str = "error"):
        checks.append({"check": name, "passed": ok, "detail": detail})
        if not ok:
            (errors if severity == "error" else warnings).append(detail)

    check("duration", abs(probe["duration"] - expected) <= 0.05,
          f"Mix is {probe['duration']:.2f}s; timeline is {expected:.2f}s.")
    check("not silent", peak > -60, f"Peak level {peak:.1f} dBFS" + (" — the mix is silent." if peak <= -60 else "."))
    check("no clipping", peak < -0.1, f"Sample peak {peak:.2f} dBFS" + (" — clipping." if peak >= -0.1 else "."))
    if lufs is not None:
        check("loudness", -30 <= lufs <= -14, f"Integrated loudness {lufs:.1f} LUFS (video target −16 to −23).",
              "warning")
    gaps = []
    for s0, s1, label in speech_windows:
        for g0, g1 in silences:
            overlap = min(s1, g1) - max(s0, g0)
            if overlap > 1.5:  # natural pauses between sentences are ~0.9 s (live SAPI take)
                gaps.append(f"{label}: silent from {max(s0, g0):.2f}s to {min(s1, g1):.2f}s although speech is placed there")
    check("speech present where placed", not gaps, "; ".join(gaps[:5]) or "Speech audible in every placed line.",
          "warning")
    return {"checks": checks, "errors": errors, "warnings": warnings, "peak_db": peak, "lufs": lufs,
            "silences": [{"start": a, "end": b} for a, b in silences][:200], "duration": probe["duration"]}


def _content_hash(content: dict) -> str:
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


def render(db: Session, project: Project, mix_id: int) -> AudioMix:
    """Mix down to WAV and run QA. Synchronous: an audio mixdown of a short film takes seconds."""
    m = _mix(db, project, mix_id)
    check = validate(db, project, m)
    if check["errors"]:
        raise AudioError("Fix the mix before rendering: " + " ".join(check["errors"][:3]))
    tool = ffmpeg.discover()
    if not tool["available"]:
        raise AudioError(tool["detail"])
    clips = []
    for c in _active_clips(m.content):
        a = db.get(Asset, c["asset_id"])
        path = DATA_DIR / a.relative_path
        if hashlib.sha256(path.read_bytes()).hexdigest() != a.sha256:
            raise AudioError(f"{c.get('line_key') or c['id']}: audio file changed (SHA-256 mismatch).")
        clips.append((c, str(path)))
    folder = AUDIO_ROOT / f"project_{project.id}" / "mixes"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"mix_v{m.version:03d}_{uuid.uuid4().hex[:8]}.wav"
    length = check["duration"]
    args = build_mix_command(tool["path"], clips, m.content, length, out)
    args = ffmpeg.externalize_graph(args, out.with_suffix(".filtergraph.txt"), tool.get("version"))
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=1800)
    finally:
        out.with_suffix(".filtergraph.txt").unlink(missing_ok=True)
    if result.returncode != 0:
        raise AudioError(f"Mixdown failed: {result.stderr.strip()[-800:]}")
    speech_windows = [(c["start"], c["start"] + c["duration"], c.get("line_key") or c["id"])
                      for c, _ in clips if c["track"] in SPEECH_TRACKS]
    qa = analyse(tool["path"], out, speech_windows, length, tool["ffprobe"])
    m.render = {"relative_path": out.relative_to(DATA_DIR).as_posix(), "sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
                "content_hash": _content_hash(m.content), "rendered_at": utc_now().isoformat(), "qa": qa,
                "clips_mixed": len(clips)}
    db.commit()
    db.refresh(m)
    return m


def approve(db: Session, project: Project, mix_id: int, acknowledge: bool) -> AudioMix:
    _require_unlocked(db, project)
    m = _mix(db, project, mix_id)
    if m.status != "draft":
        raise AudioError("Only a draft mix can be approved.")
    check = validate(db, project, m)
    if check["errors"]:
        raise AudioError("Blocking problems: " + " ".join(check["errors"][:5]))
    if not m.render or m.render.get("content_hash") != _content_hash(m.content):
        raise AudioError("Render and listen to this version of the mix before approving it.")
    qa = m.render["qa"]
    if qa["errors"]:
        raise AudioError("Audio QA failed: " + " ".join(qa["errors"][:3]))
    warnings = check["warnings"] + qa["warnings"]
    if warnings and not acknowledge:
        raise AudioError(f"The mix has {len(warnings)} warning(s). Review them and confirm you accept them.", 428)
    for other in db.scalars(select(AudioMix).where(AudioMix.project_id == project.id, AudioMix.status == "approved")):
        other.status = "superseded"
    m.status, m.approved_at = "approved", utc_now()
    m.approval = {"warnings_acknowledged": warnings, "render_sha256": m.render["sha256"]}
    db.commit()
    db.refresh(m)
    return m


# ---------------------------------------------------------------- subtitles

def _ts(seconds: float, sep: str) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    mnt, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{mnt:02d}:{s:02d}{sep}{ms:03d}"


def subtitles(m: AudioMix, fmt: str) -> str:
    subs = sorted(m.content.get("subtitles", []), key=lambda s: s["start"])
    if fmt == "srt":
        return "\n".join(f"{i}\n{_ts(s['start'], ',')} --> {_ts(s['end'], ',')}\n{s['text']}\n"
                         for i, s in enumerate(subs, 1))
    return "WEBVTT\n\n" + "\n".join(f"{_ts(s['start'], '.')} --> {_ts(s['end'], '.')}\n{s['text']}\n" for s in subs)


def parse_srt(text: str) -> list[dict]:
    """SRT import (e.g. a translated subtitle file). Timing and text only."""
    out = []
    for block in re.split(r"\r?\n\s*\r?\n", text.strip()):
        rows = [r for r in block.splitlines() if r.strip()]
        timing = next((i for i, r in enumerate(rows) if "-->" in r), None)
        if timing is None:
            continue
        m = re.match(r"\s*(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", rows[timing])
        if not m:
            raise AudioError(f"Invalid SRT timing: {rows[timing][:60]}", 422)
        g = [int(x) for x in m.groups()]
        start = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        end = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        out.append({"id": f"srt{len(out) + 1}", "start": start, "end": end, "text": "\n".join(rows[timing + 1:])[:400],
                    "speaker": None, "line_key": None})
    if not out:
        raise AudioError("No subtitles found in the file.", 422)
    return out


def import_srt(db: Session, project: Project, mix_id: int, text: str) -> AudioMix:
    _require_unlocked(db, project)
    base = _mix(db, project, mix_id)
    content = {**base.content, "subtitles": parse_srt(text)}
    MixContent.model_validate(content)
    return _new_version(db, project, base.timeline_id, content, "edit", "Subtitles imported from SRT", base.id)


# ---------------------------------------------------------------- state

def serialize(db: Session, project: Project, m: AudioMix) -> dict:
    return {"id": m.id, "version": m.version, "status": m.status, "timeline_id": m.timeline_id,
            "timeline_version": (t.version if (t := db.get(Timeline, m.timeline_id)) else None),
            "parent_id": m.parent_id, "source": m.source, "note": m.note, "content": m.content,
            "approval": m.approval, "render": m.render, "created_at": m.created_at, "approved_at": m.approved_at,
            "render_current": bool(m.render) and m.render.get("content_hash") == _content_hash(m.content),
            "validation": validate(db, project, m)}


def mix_state(db: Session, project: Project) -> dict:
    versions = list(db.scalars(select(AudioMix).where(AudioMix.project_id == project.id)
                               .order_by(AudioMix.version.desc())))
    return {"latest": serialize(db, project, versions[0]) if versions else None,
            "history": [{"id": v.id, "version": v.version, "status": v.status, "source": v.source, "note": v.note,
                         "created_at": v.created_at} for v in versions],
            "approved_id": (a.id if (a := approved_mix(db, project)) else None), "tracks": TRACKS}


def mix_file(db: Session, mix_id: int):
    m = db.get(AudioMix, mix_id)
    if m is None or not m.render.get("relative_path"):
        raise AudioError("This mix has not been rendered.", 404)
    path = (DATA_DIR / m.render["relative_path"]).resolve()
    if not str(path).startswith(str(DATA_DIR.resolve())) or not path.exists():
        raise AudioError("Mix file is missing.", 404)
    return path


def audio_approved_reason(db: Session, project: Project) -> str | None:
    m = approved_mix(db, project)
    if m is None:
        return "no approved audio mix"
    if validate(db, project, m)["errors"]:
        return "the approved mix no longer validates (speech, files or timeline changed)"
    return None
