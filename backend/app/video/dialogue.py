"""Phase 11 rework: dialogue -> character -> shot mapping and lip-sync coverage.

Every spoken line of the approved screenplay is either
  * lip-synced on a shot that shows its speaker (mode "lipsync"), or
  * deliberately voice-over (narration, a V.O./O.S. line, or a person's choice; mode "voice_over").

The app proposes the mapping (scene by scene, in screenplay order, preferring a shot of the speaker alone, close);
a person can change any line. A dialogue line no shot can carry is "uncovered" and blocks completion of an
animated film, as does a lip-sync shot without an approved clip that speaks exactly the approved takes.
Owner review of project #22: a line played over a still with nobody speaking, and a man's voice came out of a
woman. This module is what makes both visible and blocking.
"""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audio.service import (NARRATOR, AudioError, approved_speech, character_for, lines, serialize_profile,
                               speaker_key, voice_problem)
from app.models import GenerationJob, Project
from app.models.audio import DialogueAssignment, VoiceProfile
from app.models.gpu_asset import Asset

LINE_GAP = 0.35                        # silence between two lines spoken in one lip-sync clip (as in the mix)
FRAMING = {"extreme_close_up": 0, "close_up": 0, "medium_close_up": 0, "medium": 1, "over_the_shoulder": 2,
           "two_shot": 3, "medium_wide": 3, "wide": 4, "extreme_wide": 5}
_VOICE_OVER = re.compile(r"\b(v\.?\s?o\.?|o\.?\s?s\.?|o\.?\s?c\.?|voice[- ]over|off[- ]screen)\b", re.IGNORECASE)


class DialogueError(Exception):
    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.message, self.status_code = message, status_code


def _characters(spec: dict) -> list[str]:
    return (spec["shot"].get("characters")
            or [r["name"] for r in spec.get("identity_refs") or [] if r.get("kind") == "character"])


def is_voice_over(line: dict) -> bool:
    return line["kind"] != "dialogue" or line["speaker"] == NARRATOR or bool(
        _VOICE_OVER.search(line.get("parenthetical") or "") or _VOICE_OVER.search(line["speaker"] or ""))


def _shows(db: Session, project_id: int, spec: dict, speaker: str) -> bool:
    identity = character_for(db, project_id, speaker)
    names = {speaker_key(n) for n in _characters(spec)}
    return (identity is not None and speaker_key(identity.name) in names) or speaker_key(speaker) in names


def _specs(db: Session, project: Project):
    from app.images.service import ImageError, _specs as image_specs
    try:
        return image_specs(db, project)
    except ImageError as exc:
        raise DialogueError(exc.message) from exc


def propose(db: Session, project: Project, line_list: list[dict], specs: dict) -> dict[str, dict]:
    """The app's mapping: line key -> {mode, shot_id, reason}. Deterministic for a storyboard and screenplay."""
    by_scene: dict[int, list[str]] = {}
    for sid, s in specs.items():
        if s["shot"]["shot_type"] != "text_card":
            by_scene.setdefault(s["scene"], []).append(sid)
    out, cursor, last = {}, {}, {}
    for ln in line_list:
        if is_voice_over(ln):
            out[ln["key"]] = {"mode": "voice_over", "shot_id": None,
                              "reason": "narration" if ln["kind"] != "dialogue" else "marked off-screen in the screenplay"}
            continue
        scene_shots = by_scene.get(ln["scene"], [])
        start = cursor.get(ln["scene"], 0)
        same = last.get(ln["scene"]) == speaker_key(ln["speaker"])
        # a different speaker needs the next shot; the same speaker may continue on the shot already showing them
        first = start if same else (start + 1 if ln["scene"] in last else start)
        fits = [i for i in range(first, len(scene_shots)) if _shows(db, project.id, specs[scene_shots[i]], ln["speaker"])]
        if not fits:
            out[ln["key"]] = {"mode": "lipsync", "shot_id": None,
                              "reason": f"no shot of scene {ln['scene']} after the previous line shows {ln['speaker']}"}
            continue
        alone = [i for i in fits if len(_characters(specs[scene_shots[i]])) == 1]
        pool = alone or fits
        pick = min(pool, key=lambda i: (FRAMING.get(specs[scene_shots[i]]["shot"]["shot_type"], 4) > 1, i))
        if same and start in fits:
            pick = start                    # keep a speaker's consecutive lines on one shot
        out[ln["key"]] = {"mode": "lipsync", "shot_id": scene_shots[pick], "reason": "proposed"}
        cursor[ln["scene"]], last[ln["scene"]] = pick, speaker_key(ln["speaker"])
    return out


def plan(db: Session, project: Project) -> tuple[object, dict, list[dict], dict[str, dict]]:
    """(storyboard, specs, lines, mapping) with a person's choices applied over the proposal."""
    sb, specs = _specs(db, project)
    try:
        _, line_list = lines(db, project)
    except AudioError as exc:
        raise DialogueError(exc.message) from exc
    mapping = propose(db, project, line_list, specs)
    for row in db.scalars(select(DialogueAssignment).where(DialogueAssignment.storyboard_id == sb.id)):
        if row.line_key in mapping and (row.shot_id is None or row.shot_id in specs):
            mapping[row.line_key] = {"mode": row.mode, "shot_id": row.shot_id, "reason": "chosen by a person",
                                     "note": row.note}
    return sb, specs, line_list, mapping


def assign(db: Session, project: Project, line_key: str, mode: str, shot_id: str | None, note: str = "") -> None:
    """A person's choice for one line (or 'auto' to go back to the proposal)."""
    sb, specs, line_list, _ = plan(db, project)
    line = next((ln for ln in line_list if ln["key"] == line_key), None)
    if line is None:
        raise DialogueError("Unknown line.", 404)
    row = db.scalar(select(DialogueAssignment).where(DialogueAssignment.storyboard_id == sb.id,
                                                     DialogueAssignment.line_key == line_key))
    if mode == "auto":
        if row is not None:
            db.delete(row)
            db.commit()
        return
    if mode not in ("lipsync", "voice_over"):
        raise DialogueError("mode must be lipsync, voice_over or auto.", 422)
    if mode == "lipsync":
        if shot_id not in specs:
            raise DialogueError("Choose a shot of this storyboard.", 422)
        if not _shows(db, project.id, specs[shot_id], line["speaker"]):
            raise DialogueError(f"{shot_id} does not show {line['speaker']}. A line is lip-synced only on a shot of "
                                "its speaker; make it voice-over if they are meant to be off screen.", 422)
    if row is None:
        row = DialogueAssignment(project_id=project.id, storyboard_id=sb.id, line_key=line_key, mode=mode, source="user")
        db.add(row)
    row.mode, row.shot_id, row.source = mode, shot_id if mode == "lipsync" else None, "user"
    row.note = (note or "").strip()[:500] or None
    db.commit()


def shot_lines(mapping: dict[str, dict], line_list: list[dict]) -> dict[str, list[dict]]:
    """Lip-sync shot -> the lines it speaks, in screenplay order."""
    out: dict[str, list[dict]] = {}
    for ln in line_list:
        m = mapping.get(ln["key"]) or {}
        if m.get("mode") == "lipsync" and m.get("shot_id"):
            out.setdefault(m["shot_id"], []).append(ln)
    return out


def speech_plan(takes: list[Asset]) -> list[dict]:
    """Where each take starts inside one lip-sync clip's audio."""
    out, t = [], 0.0
    for a in takes:
        out.append({"asset_id": a.id, "sha256": a.sha256, "line_key": a.shot_id, "offset": round(t, 3),
                    "duration": float(a.spec.get("duration") or 0), "text": a.spec.get("text")})
        t += float(a.spec.get("duration") or 0) + LINE_GAP
    return out


def _clip_status(db: Session, project_id: int, sb_id: int, shot_id: str, take_ids: list[int]) -> dict:
    clips = list(db.scalars(select(Asset).where(Asset.project_id == project_id, Asset.storyboard_id == sb_id,
                                                Asset.kind == "video", Asset.shot_id == shot_id)
                            .order_by(Asset.variant.desc())))
    lips = [c for c in clips if (c.spec or {}).get("mode") == "lipsync"]

    def speaks(c: Asset) -> list[int]:
        s = c.spec or {}
        return [x["asset_id"] for x in s.get("speech_lines") or []] or ([s["speech"]["asset_id"]] if s.get("speech") else [])

    approved = next((c for c in lips if c.status == "approved"), None)
    wrong = next((c for c in clips if c.status == "approved" and (c.spec or {}).get("mode") != "lipsync"), None)
    job = db.scalars(select(GenerationJob).where(GenerationJob.project_id == project_id,
                                                 GenerationJob.task == "shot_lipsync")
                     .order_by(GenerationJob.created_at.desc())).all()
    job = next((j for j in job if j.request.get("shot_id") == shot_id), None)
    if approved is not None:
        status = "approved" if speaks(approved) == take_ids else "stale"
        return {"status": status, "clip_id": approved.id, "flags": ((approved.generation or {}).get("qa") or {}).get("flags", [])}
    if wrong is not None:
        return {"status": "wrong_clip", "clip_id": wrong.id, "flags": []}
    if job is not None and job.status in ("queued", "running"):
        return {"status": job.status, "clip_id": None, "flags": []}
    candidate = next((c for c in lips if c.status == "candidate"), None)
    if candidate is not None:
        return {"status": "candidate" if speaks(candidate) == take_ids else "stale", "clip_id": candidate.id,
                "flags": ((candidate.generation or {}).get("qa") or {}).get("flags", [])}
    if job is not None and job.status == "failed":
        return {"status": "failed", "clip_id": None, "error": job.error_message, "flags": []}
    if lips and all(c.status == "rejected" for c in lips):
        return {"status": "rejected", "clip_id": lips[0].id, "flags": []}
    return {"status": "missing", "clip_id": None, "flags": []}


LIPSYNC_TEXT = {"approved": "lip-synced (approved)", "candidate": "clip waiting for review",
                "queued": "queued", "running": "being made", "failed": "FAILED - flagged for review",
                "rejected": "clip rejected - make a new one", "missing": "no lip-sync clip yet",
                "stale": "clip speaks an older take - make a new one",
                "wrong_clip": "a movement clip is approved on a speaking shot - approve a lip-sync clip"}


def max_lipsync_seconds() -> float:
    """How much speech one lip-sync clip can hold (frames / fps, less the 0.4 s tail)."""
    from app.video.service import LIPSYNC_TASK, VideoError, _model
    try:
        _, settings = _model(LIPSYNC_TASK)
    except VideoError:
        return 7.0
    return round((int(settings.get("max_frames", 121)) - 1) / float(settings.get("fps", 16)) - 0.4, 2)


def too_long(per_shot: dict[str, list[dict]], approved: dict) -> dict[str, str]:
    """Speaking shots whose lines are longer than one lip-sync clip, with what to do about it."""
    limit, out = max_lipsync_seconds(), {}
    for sid, lns in per_shot.items():
        takes = [approved[ln["key"]] for ln in lns if ln["key"] in approved]
        if len(takes) != len(lns):
            continue
        total = sum(float(t.spec.get("duration") or 0) for t in takes) + LINE_GAP * (len(takes) - 1)
        if total > limit:
            out[sid] = (f"the lines on {sid} last {total:.1f} s; one lip-sync clip holds up to {limit:.1f} s. "
                        "Put them on two shots of the speaker, or shorten the line in the screenplay.")
    return out


def is_animated(db: Session, project: Project) -> bool:
    """An animated film: any clip was made. Coverage is then required before the film can be completed."""
    return db.scalar(select(Asset.id).where(Asset.project_id == project.id, Asset.kind == "video").limit(1)) is not None


def coverage(db: Session, project: Project) -> dict:
    """Every line: speaker, voice, assigned shot, lip-sync status and what is wrong. Shown before rendering."""
    sb, specs, line_list, mapping = plan(db, project)
    approved = approved_speech(db, project.id, line_list)
    profiles = {p.speaker: p for p in db.scalars(select(VoiceProfile).where(VoiceProfile.project_id == project.id))}
    per_shot = shot_lines(mapping, line_list)
    shot_status = {sid: _clip_status(db, project.id, sb.id, sid,
                                     [approved[ln["key"]].id for ln in lns if ln["key"] in approved])
                   for sid, lns in per_shot.items()}
    long_shots = too_long(per_shot, approved)
    rows, blocking = [], []
    for ln in line_list:
        m = mapping[ln["key"]]
        prof = profiles.get(ln["speaker"])
        voice = serialize_profile(prof) if prof else None
        take = approved.get(ln["key"])
        spec = specs.get(m.get("shot_id")) if m.get("shot_id") else None
        problems = []
        if voice is None or not voice["voice"]:
            problems.append(f"{ln['speaker']} has no voice yet (Audio Studio).")
        elif voice["problem"]:
            problems.append(voice["problem"] + (" (chosen by a person)" if voice["source"] == "user" else ""))
        if take is None:
            problems.append("no approved speech take")
        else:
            heard, want = take.spec.get("voice_heard"), {"man": "male", "boy": "male", "woman": "female",
                                                          "girl": "female"}.get((voice or {}).get("presentation") or "")
            if want and heard in ("male", "female") and heard != want:
                problems.append(f"the approved take sounds {heard} ({take.spec.get('pitch_hz')} Hz) but "
                                f"{ln['speaker']} is a {voice['presentation']}")
        lipsync = {"status": "not_needed"}
        if m["mode"] == "lipsync":
            if not m.get("shot_id"):
                problems.append(f"Uncovered: {m['reason']}. Revise the storyboard scene or make the line voice-over.")
            else:
                lipsync = shot_status[m["shot_id"]]
                if m["shot_id"] in long_shots and lipsync["status"] != "approved":
                    problems.append(long_shots[m["shot_id"]])
                elif lipsync["status"] != "approved":
                    problems.append(f"{m['shot_id']}: {LIPSYNC_TEXT[lipsync['status']]}")
        row = {"line_key": ln["key"], "scene": ln["scene"], "kind": ln["kind"], "speaker": ln["speaker"],
               "text": ln["text"], "mode": m["mode"], "shot_id": m.get("shot_id"), "reason": m["reason"],
               "shot_type": spec["shot"]["shot_type"] if spec else None,
               "shot_characters": _characters(spec) if spec else [],
               "voice": ({k: voice[k] for k in ("voice", "voice_gender", "presentation", "language", "accent", "style",
                                                 "source")} if voice else None),
               "take": ({"asset_id": take.id, "duration": take.spec.get("duration"),
                         "pitch_hz": take.spec.get("pitch_hz"), "voice_heard": take.spec.get("voice_heard")}
                        if take else None),
               "lipsync": lipsync, "problems": problems}
        rows.append(row)
        blocking += [f"{ln['key']} ({ln['speaker']}): {p}" for p in problems
                     if not p.endswith("(chosen by a person)")]
    lip = [r for r in rows if r["mode"] == "lipsync"]
    return {"storyboard": {"id": sb.id, "version": sb.version}, "lines": rows,
            "summary": {"lines": len(rows), "lipsync": len(lip), "voice_over": len(rows) - len(lip),
                        "lipsync_approved": sum(r["lipsync"]["status"] == "approved" for r in lip),
                        "uncovered": sum(1 for r in lip if not r["shot_id"]),
                        "lipsync_shots": sorted(per_shot)},
            "required": is_animated(db, project), "complete": not blocking, "blocking": blocking}


def require_complete(db: Session, project: Project) -> None:
    """Refuse to finish an animated film whose dialogue is not fully covered."""
    if not is_animated(db, project):
        return
    report = coverage(db, project)
    if report["blocking"]:
        shown = "; ".join(report["blocking"][:6]) + (" ..." if len(report["blocking"]) > 6 else "")
        raise DialogueError("Dialogue coverage is incomplete (see Video Studio → Dialogue coverage): " + shown)


def lipsync_shots(db: Session, project: Project) -> set[str]:
    try:
        _, _, line_list, mapping = plan(db, project)
    except DialogueError:
        return set()
    return set(shot_lines(mapping, line_list))
