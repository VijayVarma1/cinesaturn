"""Phase 11 rework: automatic checks on what the viewer will actually see and hear.

* Clip check (after every generated clip): three frames (start, middle, end) go to the local vision model, which
  counts the people in each and says whether anyone new appears or a face changes. A clip that brings in an
  unplanned person or changes a face is REJECTED automatically, with the reason, so it can never slip into a film;
  a person can still reinstate it after watching. Nothing here ever approves anything.
* Voice check: the median pitch of each approved speech take is measured from the audio itself and compared with
  the character (a male-range voice on a woman is flagged), not only with the voice's catalogue entry.
* Film review (after the final render of an animated film): at every lip-synced line, frames of the RENDERED film
  are checked - is a person shown speaking, how many people, man or woman - against the speaker and voice.
  Findings must be acknowledged by the person approving the film.
Owner review of project #22 is why: a stranger slid into a clip, and a man's voice came out of a woman.

Phase 11.8: the clip check samples one frame per second, not three. With a local image encoder installed every
sample is compared with the first frame (a second, independent reviewer); the frame that changed most is the one
shown to the vision model as its "middle" frame, so a person who walks in and out between start and end is not
missed. When only the encoder sees a problem the clip is "contested": not rejected, but it needs a person.
"""

import array
import hashlib
import json
import subprocess
import wave
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.embeddings import cosine, embed_images
from app.ai.jobs import create_text_job, run_job
from app.core.config import DATA_DIR
from app.core.database import SessionLocal
from app.editing import ffmpeg
from app.models import GenerationJob
from app.models.gpu_asset import Asset
from app.models.project import utc_now
from app.portability.process import NO_WINDOW as _NO_WINDOW   # 0 outside Windows

TASK = "image_understanding"
CLIP_KIND, FILM_KIND = "clip_check", "film_review"

CLIP_SCHEMA = {"type": "object", "properties": {
    "people_start": {"type": "integer"}, "people_middle": {"type": "integer"}, "people_end": {"type": "integer"},
    "new_person_appears": {"type": "boolean"}, "same_faces": {"type": "boolean"},
    "notes": {"type": "string", "maxLength": 300}},
    "required": ["people_start", "people_middle", "people_end", "new_person_appears", "same_faces", "notes"]}
CLIP_SYSTEM = ("You check AI-generated film clips for continuity errors. Count carefully; a partly visible person or "
               "a face at the edge of the frame counts. Answer in JSON.")
CLIP_PROMPT = ("The three images are frames of ONE short clip, in order: start, middle, end.\n"
               "people_start / people_middle / people_end: how many distinct people (a face or a body) are visible in "
               "each frame?\n"
               "new_person_appears: does any person appear in the middle or end frame who is not in the start frame "
               "(for example someone entering from an edge)?\n"
               "same_faces: does every person keep the same face (the same person) across the three frames?\n"
               "notes: one sentence on anything wrong.")

FILM_SCHEMA = {"type": "object", "properties": {
    "people": {"type": "integer"}, "person_speaking_visible": {"type": "boolean"},
    "main_person": {"type": "string", "enum": ["man", "woman", "boy", "girl", "none", "unclear"]},
    "notes": {"type": "string", "maxLength": 300}},
    "required": ["people", "person_speaking_visible", "main_person", "notes"]}
FILM_SYSTEM = ("You review frames of a finished film. Describe only what is visible. Answer in JSON.")
FILM_PROMPT = ("These two frames are from the moment a character speaks a line of dialogue.\n"
               "people: how many people are visible (the larger count of the two frames)?\n"
               "person_speaking_visible: is a person's face clearly visible with the mouth open or forming words in "
               "either frame?\n"
               "main_person: is the most prominent person a man, woman, boy or girl (none if nobody is visible, "
               "unclear if you cannot tell)?\n"
               "notes: one short sentence.")
EXPECT = {"man": "male", "boy": "male", "woman": "female", "girl": "female"}


# ---------------------------------------------------------------- helpers

def frame_at(video: Path, seconds: float, out: Path, width: int = 640) -> dict:
    tool = ffmpeg.discover()
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([tool["path"], "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{max(seconds, 0):.3f}",
                    "-i", str(video), "-frames:v", "1", "-vf", f"scale={width}:-2", str(out)],
                   check=True, stdin=subprocess.DEVNULL, timeout=120, creationflags=_NO_WINDOW)
    data = out.read_bytes()
    return {"relative_path": out.relative_to(DATA_DIR).as_posix(), "sha256": hashlib.sha256(data).hexdigest()}


def pitch_hz(path: Path) -> float | None:
    """Median fundamental frequency of the voiced parts of a speech WAV (plain-Python autocorrelation)."""
    try:
        with wave.open(str(path)) as w:
            rate, width, channels = w.getframerate(), w.getsampwidth(), w.getnchannels()
            raw = w.readframes(w.getnframes())
    except (OSError, wave.Error, EOFError):
        return None
    if width != 2:
        return None
    samples = array.array("h", raw)[::channels]
    step = max(1, rate // 8000)                       # ~8 kHz is plenty for 70-400 Hz
    x = samples[::step]
    sr = rate / step
    win = int(sr * 0.04)
    lo, hi = int(sr / 400), int(sr / 70)
    if len(x) < win + hi:
        return None
    energies = [sum(v * v for v in x[i:i + win]) / win for i in range(0, len(x) - win - hi, win)]
    if not energies:
        return None
    floor = sorted(energies)[int(len(energies) * 0.6)]    # the louder 40 % of windows are voiced speech
    found = []
    for n, i in enumerate(range(0, len(x) - win - hi, win)):
        if energies[n] < floor or energies[n] <= 0:
            continue
        seg = x[i:i + win + hi]
        e0 = sum(v * v for v in seg[:win]) or 1
        corr = []
        for k in range(lo, hi):
            ek = sum(v * v for v in seg[k:k + win]) or 1
            corr.append(sum(seg[j] * seg[j + k] for j in range(win)) / (e0 * ek) ** 0.5)
        top = max(corr)
        if top < 0.5:                  # not clearly periodic: unvoiced or noisy
            continue
        # the shortest lag that is nearly as strong as the best: avoids reading half the pitch (sub-harmonics)
        k = next(n for n, c in enumerate(corr) if c >= 0.9 * top and (n == 0 or c >= corr[n - 1])
                 and (n + 1 == len(corr) or c >= corr[n + 1]))
        found.append(sr / (lo + k))
    if not found:
        return None
    found.sort()
    return round(found[len(found) // 2], 1)


def voice_range(hz: float | None) -> str:
    if hz is None:
        return "unknown"
    return "male" if hz < 155 else "female" if hz > 170 else "unclear"


def _vision(db: Session, prompt: str, system: str, schema: dict, images: list[dict], project_id: int,
            meta: dict) -> dict | None:
    job = create_text_job(db, task=TASK, prompt=prompt, system=system, json_schema=schema, project_id=project_id,
                          options={"temperature": 0}, metadata=meta, images=images)
    run_job(job.id)
    db.expire_all()
    job = db.get(GenerationJob, job.id)
    if job is None or job.status != "succeeded" or not isinstance(job.result_json, dict):
        return None
    return job.result_json


# ---------------------------------------------------------------- clips

def clip_flags(result: dict, planned: int | None) -> tuple[list[str], list[str]]:
    """(reasons to reject, things to look at) from the vision answers."""
    reject, notes = [], []
    first, later = result.get("people_start", 0), max(result.get("people_middle", 0), result.get("people_end", 0))
    if result.get("new_person_appears") or later > first:
        reject.append(f"an unplanned person appears during the clip ({first} at the start, {later} later)")
    if result.get("same_faces") is False:
        reject.append("a face changes during the clip")
    if planned is not None and planned >= 0 and first != planned:
        notes.append(f"the frame shows {first} people, the shot plans {planned}")
    return reject, notes


SAMPLE_FPS, MAX_SAMPLES = 1.0, 12
CLIP_SIM_MIN = 0.75        # a sampled frame this far from the first frame: something on screen changed a lot


def sample_times(seconds: float) -> list[float]:
    """One frame per second from start to end (at least start, middle and end; at most MAX_SAMPLES)."""
    end = max(seconds - 0.15, 0.1)
    n = min(MAX_SAMPLES, max(3, int(seconds * SAMPLE_FPS) + 1))
    return [round(0.05 + (end - 0.05) * i / (n - 1), 3) for i in range(n)]


def embedding_review(paths: list[Path], times: list[float]) -> dict | None:
    """Similarity of every sample to the first frame; None without an encoder."""
    vectors = embed_images(paths)
    if not vectors:
        return None
    sims = [round(cosine(vectors[0], v), 3) for v in vectors]
    worst = min(range(1, len(sims)), key=lambda i: sims[i]) if len(sims) > 1 else 0
    flags = [] if sims[worst] >= CLIP_SIM_MIN else [
        f"the picture changes sharply at {times[worst]:.1f} s (similarity {sims[worst]:.2f} to the first frame)"]
    return {"similarity": sims, "times": times, "most_changed": worst, "flags": flags}


def check_clips(asset_ids: list[int], session_factory=SessionLocal) -> None:
    """Run after a video batch: check each new clip, reject the ones that break continuity."""
    with session_factory() as db:
        for asset_id in asset_ids:
            clip = db.get(Asset, asset_id)
            if clip is None or clip.kind != "video":
                continue
            path = DATA_DIR / clip.relative_path
            seconds = float((clip.spec or {}).get("seconds") or 2)
            qa_dir = path.parent / "qa"
            times = sample_times(seconds)
            try:
                samples = [frame_at(path, t, qa_dir / f"{path.stem}_s{n:02d}.png") for n, t in enumerate(times)]
            except (subprocess.SubprocessError, OSError) as exc:
                _store(db, clip, {"status": "unavailable", "detail": f"frames could not be read: {exc}"})
                continue
            emb = embedding_review([DATA_DIR / f["relative_path"] for f in samples], times)
            middle = emb["most_changed"] if emb and emb["most_changed"] not in (0, len(samples) - 1) \
                else len(samples) // 2
            images = [samples[0], samples[middle], samples[-1]]
            extra = {"samples": [{"t": t, **f} for t, f in zip(times, samples)], "embedding": emb,
                     "reviewers": ["vision", "embedding"] if emb else ["vision"]}
            result = _vision(db, CLIP_PROMPT, CLIP_SYSTEM, CLIP_SCHEMA, images, clip.project_id,
                             {"kind": CLIP_KIND, "asset_id": clip.id, "shot_id": clip.shot_id})
            if result is None:
                _store(db, clip, {"status": "unavailable", "detail": "the vision model did not answer",
                                  "frames": images, **extra})
                continue
            reject, notes = clip_flags(result, (clip.spec or {}).get("planned_people"))
            # two reviewers: the vision model's findings reject; the encoder alone only contests
            contested = [] if reject or not emb else emb["flags"]
            _store(db, clip, {"status": "checked", "answers": result, "flags": reject, "notes": notes,
                              "contested": contested, "frames": images, **extra})
            if reject and clip.status == "candidate":
                clip.status = "rejected"
                clip.review_note = "Automatic check: " + "; ".join(reject) + ". Watch it; reset to reconsider."
                clip.reviewed_at = utc_now()
            db.commit()


def _store(db: Session, clip: Asset, qa: dict) -> None:
    clip.generation = {**(clip.generation or {}), "qa": {**qa, "checked_at": utc_now().isoformat()}}
    db.commit()


def approval_problem(clip: Asset) -> str | None:
    """Why a clip should not be approved without a person confirming they watched it (None = fine)."""
    qa = (clip.generation or {}).get("qa")
    if qa is None:
        return "The automatic clip check has not run yet. Wait for it, or watch the clip and confirm."
    if qa.get("status") != "checked":
        return f"The automatic clip check could not run ({qa.get('detail')}). Watch the clip and confirm."
    if qa.get("flags"):
        return "The automatic check found: " + "; ".join(qa["flags"]) + ". Watch the clip and confirm to approve it."
    if qa.get("contested"):
        return ("The two automatic reviewers disagree: the vision model saw nothing wrong, but "
                + "; ".join(qa["contested"]) + ". Watch the clip and confirm to approve it.")
    return None


# ---------------------------------------------------------------- the rendered film

# Film reviews running in this process. A review marked "running" in the database that is not in this set was cut off
# (the app closed, or the process crashed) and is reported as interrupted so it can be run again.
_ACTIVE_FILM_REVIEWS: set[str] = set()

REVIEW_INTERRUPTED = ("The film review (frames at every spoken line) stopped before it finished - the app was closed "
                      "or the check failed. Run it again, or watch every spoken line yourself and confirm.")


def effective_review(job) -> dict | None:
    """The render's film-review record, with a stale "running" reported as "interrupted"."""
    review = (job.output or {}).get("review")
    if review and review.get("status") == "running" and getattr(job, "id", None) not in _ACTIVE_FILM_REVIEWS:
        return {**review, "status": "interrupted", "error": review.get("error") or REVIEW_INTERRUPTED}
    return review


def mark_review_running(job) -> None:
    _ACTIVE_FILM_REVIEWS.add(job.id)
    job.output = {**(job.output or {}), "review": {"status": "running", "started_at": utc_now().isoformat()}}


def film_review(render_id: str, session_factory=SessionLocal) -> None:
    """Check the rendered film at every lip-synced line (see _film_review). Never leaves the review stuck at
    "running": any failure is stored as status "failed" with the reason, so the person can run it again or confirm
    the spoken lines themselves."""
    _ACTIVE_FILM_REVIEWS.add(render_id)
    try:
        _film_review(render_id, session_factory)
    except Exception as exc:  # noqa: BLE001 - recorded on the render, never swallowed silently
        import logging
        logging.getLogger("cineforge.jobs").exception("film review failed for render %s", render_id)
        from app.models import RenderJob
        with session_factory() as db:
            job = db.get(RenderJob, render_id)
            if job is not None:
                job.output = {**(job.output or {}), "review": {
                    "status": "failed", "error": f"{type(exc).__name__}: {str(exc)[:300]}",
                    "checked_at": utc_now().isoformat()}}
                db.commit()
    finally:
        _ACTIVE_FILM_REVIEWS.discard(render_id)


def _film_review(render_id: str, session_factory=SessionLocal) -> None:
    """Check the rendered film at every lip-synced line: someone visibly speaking, of the right presentation, with a
    voice in the right range. Stores the findings on the render; approving then needs them acknowledged."""
    from app.audio.service import character_for
    from app.models import Project, RenderJob
    from app.models.audio import VoiceProfile
    from app.video.dialogue import coverage

    with session_factory() as db:
        job = db.get(RenderJob, render_id)
        if job is None or job.status != "succeeded" or not job.relative_path:
            return
        project = db.get(Project, job.project_id)
        film = DATA_DIR / job.relative_path
        mix_clips = {}
        from app.audio.mix import approved_mix
        mix = approved_mix(db, project)
        intro = job.settings.get("intro_seconds", 0) if job.settings.get("intro_text") else 0
        for c in (mix.content["clips"] if mix else []):
            if c.get("asset_id"):
                mix_clips[c["asset_id"]] = (c["start"] + intro, c["duration"])
        report = coverage(db, project)
        profiles = {p.speaker: p for p in db.scalars(select(VoiceProfile).where(VoiceProfile.project_id == project.id))}
        rows, findings = [], []
        for r in report["lines"]:
            take = r.get("take")
            if not take or take["asset_id"] not in mix_clips:
                continue
            start, duration = mix_clips[take["asset_id"]]
            identity = character_for(db, project.id, r["speaker"])
            expected = (identity.attributes or {}).get("presentation") if identity else None
            audio = db.get(Asset, take["asset_id"])
            hz = pitch_hz(DATA_DIR / audio.relative_path) if audio else None
            heard = voice_range(hz)
            prof = profiles.get(r["speaker"])
            row = {"line_key": r["line_key"], "speaker": r["speaker"], "mode": r["mode"], "at": round(start, 2),
                   "expected_presentation": expected, "voice": prof.voice if prof else None, "pitch_hz": hz,
                   "voice_heard": heard, "flags": []}
            want = EXPECT.get(expected or "")
            if want and heard in ("male", "female") and heard != want:
                row["flags"].append(f"{r['speaker']} is a {expected} but the voice sounds {heard} ({hz:.0f} Hz)")
            if r["mode"] == "lipsync":
                folder = film.parent / "review" / film.stem
                try:
                    images = [frame_at(film, start + min(0.4, duration / 3), folder / f"{r['line_key']}_a.png"),
                              frame_at(film, start + duration / 2, folder / f"{r['line_key']}_b.png")]
                except (subprocess.SubprocessError, OSError):
                    images = []
                answer = _vision(db, FILM_PROMPT, FILM_SYSTEM, FILM_SCHEMA, images, project.id,
                                 {"kind": FILM_KIND, "render_id": render_id, "line_key": r["line_key"]}) \
                    if images else None
                row["frames"], row["seen"] = images, answer
                if answer is None:
                    row["flags"].append("the frame check could not run - watch this line")
                else:
                    if not answer.get("person_speaking_visible"):
                        row["flags"].append(f"no one is seen speaking at {start:.1f} s")
                    seen = answer.get("main_person")
                    if expected in EXPECT and seen in EXPECT and EXPECT[seen] != EXPECT[expected]:
                        row["flags"].append(f"a {seen} is on screen while {r['speaker']} ({expected}) speaks")
            rows.append(row)
            findings += [f"{r['line_key']}: {f}" for f in row["flags"]]
        job.output = {**job.output, "review": {"status": "done", "lines": rows, "findings": findings,
                                               "checked_at": utc_now().isoformat()}}
        db.commit()


def needs_review(db: Session, project) -> bool:
    from app.video.dialogue import is_animated
    return is_animated(db, project)


def review_problem(job) -> str | None:
    review = effective_review(job)
    if review is None:
        return None
    if review.get("status") == "running":
        return "The film review (frames at every spoken line) is still running."
    if review.get("status") in ("interrupted", "failed"):
        return (f"The film review (frames at every spoken line) did not finish ({review.get('error') or 'unknown reason'}). "
                "Run it again, or watch every spoken line yourself and confirm.")
    if review.get("findings"):
        return "The film review found: " + "; ".join(review["findings"][:5]) + ". Watch those moments and confirm."
    return None


def as_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)
