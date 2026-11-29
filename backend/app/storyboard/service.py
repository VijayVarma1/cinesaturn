"""
Storyboard & shot-planning engine (shared, workflow-independent).

Inputs : approved screenplay (+ its plan, concept, brief) and the
         project's LOCKED visual identities.
Output : versioned storyboard; per scene a validated shot list; per shot
         a deterministic, provider-independent image_spec.

Workflow-specific conventions (shot vocabulary, provenance rules,
disclosure labels, negative prompt) come from the workflow's
`storyboard` block. No image is generated in this engine.
"""

import re

from pydantic import ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.quality.prompt_rules import extra_rules
from app.ai.jobs import create_text_job, run_job
from app.core.database import SessionLocal
from app.director.service import _stage, approved_brief, approved_plan, selected_concept
from app.models import GenerationJob, Project
from app.models.ai_job import JOB_SUCCEEDED
from app.models.project import utc_now
from app.models.screenplay import Screenplay
from app.models.storyboard import Storyboard, StoryboardScene, VisualIdentity
from app.screenplay.schemas import SceneContent
from app.screenplay.service import approved_screenplay
from app.storyboard.schemas import (
    BUDGET,
    IdentitySet,
    Shot,
    ShotList,
    SPEC_ASSEMBLY,
    PRESENTATIONS,
    build_image_spec,
    check_shots,
    identity_json_schema,
    fit,
    shot_json_schema,
)
from app.workflows.registry import StoryboardConfig, get_workflow
from app.workflows.stages import APPROVED as STAGE_APPROVED
from app.workflows.stages import COMPLETED, IN_REVIEW
from app.core.logging import get_logger

_log = get_logger("storyboard.service")

STORYBOARD_STAGE = "storyboard"
LOCKED_STAGES = {IN_REVIEW, STAGE_APPROVED, COMPLETED}
MAX_HISTORY = 10

# A character prompt fragment that never states how the person presents lets the image model guess,
# and the guess differs from shot to shot (Sprint 5 live finding: the Lighthouse Keeper rendered as a
# man in most shots and as a woman in close-ups: its only cue, "his", sat in a sentence that prompt
# assembly trimmed away). Only explicit nouns count, and only within the text that reaches the prompt.
_PRESENTATION = re.compile(
    r"\b(man|men|woman|women|male|female|boy|girl|gentleman|lady|non-binary|nonbinary|androgynous|"
    r"child|infant|baby|teenager|robot|android|creature|animal|object|toy|vehicle)\b", re.IGNORECASE)


_WORDS = {"man": ("man", "male", "gentleman"), "woman": ("woman", "female", "lady"), "boy": ("boy",), "girl": ("girl",),
          "non_human": ("robot", "android", "creature", "animal", "object", "toy", "vehicle")}


def normalise_presentation(value: str, fragment: str = "") -> str:
    """A valid presentation: the given one, else the first presentation word in the character's prompt text."""
    value = (value or "").strip().lower().replace("-", "_").replace(" ", "_")
    if value in PRESENTATIONS:
        return value
    head = " ".join(re.findall(r"[a-z]+", (fragment or "").lower())[:12])
    for key, words in _WORDS.items():
        if any(re.search(rf"\b{w}\b", head) for w in words):
            return key
    return ""


def identity_warnings(identity: VisualIdentity) -> list[str]:
    """Deterministic checks on what an identity's image-prompt text leaves the image model to guess."""
    if identity.kind != "character":
        return []
    presentation = (identity.attributes or {}).get("presentation")
    if presentation and presentation not in ("non_human", "other"):
        said = normalise_presentation("", identity.prompt_fragment)
        if said and said != presentation:
            return [f"{identity.name}: presentation is '{presentation}' but the image prompt says '{said}'. "
                    "Make them agree, or images and the voice will not match."]
    prompt_text = fit(identity.prompt_fragment or "", BUDGET["character"])
    if not _PRESENTATION.search(prompt_text):
        return [f"{identity.name}: the image prompt never states whether this is a man, woman, child or other "
                f"presentation (pronouns are not enough, and only the first {BUDGET['character']} words reach "
                "the prompt). Image models will guess, inconsistently across shots."]
    return []


class StoryboardError(Exception):
    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def config_for(project: Project) -> StoryboardConfig:
    workflow = get_workflow(project.workflow_id)
    return (workflow.storyboard if workflow and workflow.storyboard else StoryboardConfig())


# ================================================================ identities

def identities(db: Session, project_id: int) -> list[VisualIdentity]:
    return list(db.scalars(
        select(VisualIdentity).where(VisualIdentity.project_id == project_id)
        .order_by(VisualIdentity.kind, VisualIdentity.name)
    ))


def required_identities(db: Session, project: Project) -> list[tuple[str, str]]:
    plan = approved_plan(db, project)
    if plan is None:
        return []
    return ([("character", c["name"]) for c in plan.content.get("characters", [])]
            + [("location", l["name"]) for l in plan.content.get("locations", [])])


def missing_or_unlocked(db: Session, project: Project) -> list[str]:
    have = {(i.kind, i.name): i for i in identities(db, project.id)}
    return [f"{kind}: {name}" for kind, name in required_identities(db, project)
            if (kind, name) not in have or not have[(kind, name)].locked]


def _active_identity_job(db: Session, project_id: int) -> bool:
    return db.scalar(select(func.count()).select_from(GenerationJob).where(
        GenerationJob.project_id == project_id, GenerationJob.task == "visual_identity",
        GenerationJob.status.in_(["queued", "running"]))) > 0


def start_identities(db: Session, project: Project) -> GenerationJob:
    plan = approved_plan(db, project)
    if plan is None:
        raise StoryboardError("Visual identities are built from an approved production plan. Approve one first.")
    if _active_identity_job(db, project.id):
        raise StoryboardError("Visual identities are already being proposed.")
    config = config_for(project)
    brief = approved_brief(db, project)
    selection = selected_concept(db, project)
    concept = selection[1] if selection else {}
    required = required_identities(db, project)
    locked = {i.name for i in identities(db, project.id) if i.locked}

    screenplay = approved_screenplay(db, project)
    action_text = ""
    if screenplay:
        lines = [e["text"] for s in screenplay.scenes if s.content for e in s.content["elements"] if e["type"] == "action"]
        action_text = " ".join(lines)[:1800]

    characters = "\n".join(f"- {c['name']}: {c['role']}. {c['description']}" for c in plan.content.get("characters", []))
    locations = "\n".join(f"- {l['name']}: {l['description']}" for l in plan.content.get("locations", []))
    prompt = (
        f"Film: {plan.content.get('title')}\nVisual style: {concept.get('visual_style', '')}; "
        f"{(brief.data.get('visual_style') if brief else '') or ''}\n\n"
        f"Characters:\n{characters or '- (none)'}\n\nLocations:\n{locations or '- (none)'}\n\n"
        + (f"Screenplay action (excerpt):\n{action_text}\n\n" if action_text else "")
        + "Define ONE canonical visual identity for EACH character and EACH location listed above, using exactly "
          "those names. Also add up to 4 recurring props that matter visually (kind 'prop').\n"
          "For each: appearance; details (wardrobe and accessories for characters, layout and materials for "
          "locations); palette; distinguishing_features; and prompt_fragment - one compact, image-generator-ready "
          "description (at most 50 words) that will be reused verbatim in every shot.\n"
          "The prompt_fragment must stand alone in ANY scene: a character's describes only the person (age, build, "
          "face, hair, wardrobe) - no setting, lighting, pose or action; a location's describes only the place - no "
          "people. A location's describes permanent physical features only - no lighting, weather, time of day "
          "or state of lights (shots set those). Start each prompt_fragment with the name in capitals, "
          "e.g. 'MARA: ...'.\n"
          # Phase 7.2 live runs: proposals omitted this in 3 of 3 projects, so every image model guessed.
          "A character's prompt_fragment must say right after the name whether this is a man, woman, boy, girl "
          "(or an animal, creature, robot or object), e.g. 'MARA: a woman in her 40s, ...'. Take it from the screenplay; "
          "if the screenplay does not say, choose one and keep it.\n"
          # Phase 11 (owner review of project #22): the keeper was a woman in one shot and a man in the next, and
          # spoke with a male voice. Presentation and age are now structured: images, voices and checks use them.
          "For every character also give presentation (exactly one of: man, woman, boy, girl, non_human, other) "
          "and age (e.g. 'late 70s', 'early 20s'); they must agree with the prompt_fragment. For locations and "
          "props give presentation '' and age ''.\n"
          "Include recurring props that appear in more than one scene (e.g. a logbook, a lantern), if any.\n"
        + (f"Already locked (do not change, but you may omit them): {', '.join(sorted(locked))}\n" if locked else "")
        + "Rules:\n" + "\n".join(f"- {r}" for r in [*config.identity_rules, *extra_rules("visual_identity")])
    )
    return create_text_job(
        db, task="visual_identity",
        system="You are the production designer of CineForge AI Studio. Return only JSON matching the schema.",
        prompt=prompt, json_schema=identity_json_schema([n for _, n in required]), project_id=project.id,
        metadata={"storyboard": {"kind": "identities"}},
    )


def _name_key(name: str) -> str:
    key = re.sub(r"\(.*?\)", " ", name.lower())
    key = re.sub(r"[^a-z0-9 ]+", " ", key)
    return " ".join(w for w in key.split() if w not in ("the", "a", "an"))


def canonical_names(proposals: list, required: list[tuple[str, str]]) -> None:
    """Rename proposals that differ from a required screenplay name only by article, punctuation or case
    (Phase 7.2 live: 'The Woman' was proposed for the screenplay's 'Woman', so the storyboard stayed blocked)."""
    wanted = {(kind, _name_key(name)): name for kind, name in required}
    for p in proposals:
        exact = (p.kind, p.name) in set(required)
        match = wanted.get((p.kind, _name_key(p.name)))
        if not exact and match:
            p.name = match


def run_identity_job(job_id: str, session_factory=SessionLocal) -> None:
    run_job(job_id, session_factory)
    with session_factory() as db:
        job = db.get(GenerationJob, job_id)
        if job is None or job.status != JOB_SUCCEEDED or job.project_id is None:
            return
        try:
            proposals = IdentitySet.model_validate(job.result_json).identities
        except ValidationError as exc:
            job.status, job.error_code = "failed", "invalid_output"
            job.error_message = f"Identity proposals did not match the required format: {exc.errors()[0]['msg']}"
            db.commit()
            return
        project = db.get(Project, job.project_id)
        if project is not None:
            canonical_names(proposals, required_identities(db, project))
        existing = {(i.kind, i.name): i for i in identities(db, job.project_id)}
        for p in proposals:
            current = existing.get((p.kind, p.name))
            attributes = {"appearance": p.appearance, "details": p.details, "palette": p.palette,
                          "distinguishing_features": p.distinguishing_features}
            if p.kind == "character":
                attributes["presentation"] = normalise_presentation(p.presentation, p.prompt_fragment)
                attributes["age"] = p.age.strip()[:40]
            if current is None:
                db.add(VisualIdentity(project_id=job.project_id, kind=p.kind, name=p.name, attributes=attributes,
                                      prompt_fragment=p.prompt_fragment, reference_asset_ids=[], source="ai"))
            elif not current.locked:  # never overwrite a locked identity
                if current.prompt_fragment != p.prompt_fragment or current.attributes != attributes:
                    current.version += 1
                current.attributes, current.prompt_fragment, current.source = attributes, p.prompt_fragment, "ai"
        db.commit()


def _identity(db: Session, project: Project, identity_id: int) -> VisualIdentity:
    identity = db.get(VisualIdentity, identity_id)
    if identity is None or identity.project_id != project.id:
        raise StoryboardError("Visual identity not found.", 404)
    return identity


def update_identity(db: Session, project: Project, identity_id: int, data: dict) -> VisualIdentity:
    identity = _identity(db, project, identity_id)
    if identity.locked:
        raise StoryboardError("Unlock this identity before editing it.")
    fragment = (data.get("prompt_fragment") or "").strip()
    if not 5 <= len(fragment) <= 600:
        raise StoryboardError("The prompt fragment must be 5–600 characters.", 422)
    attributes = {k: str(data.get(k, identity.attributes.get(k, "")))[:500]
                  for k in ("appearance", "details", "palette", "distinguishing_features")}
    if identity.kind == "character":
        presentation = data.get("presentation", identity.attributes.get("presentation", ""))
        if presentation and presentation not in PRESENTATIONS:
            raise StoryboardError(f"presentation must be one of: {', '.join(PRESENTATIONS)}.", 422)
        attributes["presentation"] = presentation or normalise_presentation("", fragment)
        attributes["age"] = str(data.get("age", identity.attributes.get("age", "")))[:40]
    identity.attributes, identity.prompt_fragment = attributes, fragment
    identity.version += 1
    identity.source = "user"
    db.commit()
    db.refresh(identity)
    return identity


def create_identity(db: Session, project: Project, kind: str, name: str, fragment: str) -> VisualIdentity:
    if kind not in ("character", "location", "prop"):
        raise StoryboardError("kind must be character, location or prop.", 422)
    name = name.strip()[:80]
    if not name or not 5 <= len(fragment.strip()) <= 600:
        raise StoryboardError("A name and a 5–600 character prompt fragment are required.", 422)
    if db.scalar(select(VisualIdentity).where(VisualIdentity.project_id == project.id,
                                              VisualIdentity.kind == kind, VisualIdentity.name == name)):
        raise StoryboardError(f"A {kind} named '{name}' already exists.")
    identity = VisualIdentity(project_id=project.id, kind=kind, name=name, attributes={},
                              prompt_fragment=fragment.strip(), reference_asset_ids=[], source="user")
    db.add(identity)
    db.commit()
    db.refresh(identity)
    return identity


def set_locked(db: Session, project: Project, identity_id: int, locked: bool) -> VisualIdentity:
    identity = _identity(db, project, identity_id)
    identity.locked = locked
    db.commit()
    db.refresh(identity)
    return identity


# ================================================================ storyboards

def _latest(db: Session, project_id: int, status: str | None = None) -> Storyboard | None:
    q = select(Storyboard).where(Storyboard.project_id == project_id)
    if status:
        q = q.where(Storyboard.status == status)
    return db.scalars(q.order_by(Storyboard.version.desc()).limit(1)).first()


def _busy(sb: Storyboard) -> bool:
    return sb.generation_status == "generating" or any(s.status in ("pending", "generating") for s in sb.scenes)


def _require_unlocked(db: Session, project: Project) -> None:
    stage = _stage(db, project.id, STORYBOARD_STAGE)
    if stage is not None and stage.status in LOCKED_STAGES:
        raise StoryboardError("The Storyboard stage is in review or approved. Reopen it to make changes.")


def is_current(db: Session, project: Project, sb: Storyboard) -> bool:
    screenplay = approved_screenplay(db, project)
    if screenplay is None or sb.screenplay_id != screenplay.id:
        return False
    current = {str(i.id): (i.version, i.locked) for i in identities(db, project.id)}
    return all(current.get(k) == (v, True) for k, v in sb.identity_versions.items())


def approved_storyboard(db: Session, project: Project) -> Storyboard | None:
    sb = _latest(db, project.id, "approved")
    return sb if sb and is_current(db, project, sb) else None


def start_storyboard(db: Session, project: Project) -> Storyboard:
    screenplay = approved_screenplay(db, project)
    if screenplay is None:
        raise StoryboardError("A storyboard is planned from an approved screenplay. Approve one in Screenplay Studio first.")
    missing = missing_or_unlocked(db, project)
    if missing:
        raise StoryboardError("Lock a visual identity for every character and location first: " + "; ".join(missing))
    _require_unlocked(db, project)
    latest = _latest(db, project.id)
    if latest is not None and _busy(latest):
        raise StoryboardError("A storyboard is already being planned for this project.")

    version = (db.scalar(select(func.max(Storyboard.version)).where(Storyboard.project_id == project.id)) or 0) + 1
    sb = Storyboard(
        project_id=project.id, version=version, status="draft", generation_status="generating",
        screenplay_id=screenplay.id,
        identity_versions={str(i.id): i.version for i in identities(db, project.id) if i.locked},
        spec_assembly=SPEC_ASSEMBLY,
    )
    for scene in screenplay.scenes:
        content = SceneContent.model_validate(scene.content).model_dump() if scene.content else None
        sb.scenes.append(StoryboardScene(
            number=scene.number, status="pending", history=[],
            source_scene={"plan_scene": scene.plan_scene, "content": content},
        ))
    for old in db.scalars(select(Storyboard).where(Storyboard.project_id == project.id, Storyboard.status == "draft")):
        old.status = "superseded"
    db.add(sb)
    db.commit()
    db.refresh(sb)
    return sb


def _scene_text(content: dict | None) -> str:
    if not content:
        return "(no screenplay text)"
    out = [content["heading"]]
    for e in content["elements"]:
        who = f"{e['character']}{' (V.O.)' if e['type'] == 'narration' else ''}: " if e.get("character") else ""
        out.append(f"[{e['type']}] {who}{e['text']}")
    return "\n".join(out)


def _scene_seconds(source: dict) -> float:
    from app.screenplay.schemas import estimate_seconds

    content = source.get("content")
    planned = source["plan_scene"].get("duration_seconds")
    if content:
        return float(estimate_seconds(SceneContent.model_validate(content)))
    return float(planned or 0)


def run_storyboard_writing(storyboard_id: int, session_factory=SessionLocal) -> None:
    while True:
        with session_factory() as db:
            sb = db.get(Storyboard, storyboard_id)
            if sb is None or sb.status == "superseded":
                return
            scene = next((s for s in sb.scenes if s.status == "pending"), None)
            if scene is None:
                sb.generation_status = "incomplete" if any(s.status == "failed" for s in sb.scenes) else "complete"
                db.commit()
                return
            sb.generation_status = "generating"
            scene.status = "generating"
            db.commit()
            job_id = _create_scene_job(db, sb, scene)
            scene_id = scene.id
        if job_id:
            run_job(job_id, session_factory)
        _store_result(scene_id, job_id, session_factory)


def _create_scene_job(db: Session, sb: Storyboard, scene: StoryboardScene) -> str | None:
    project = db.get(Project, sb.project_id)
    config = config_for(project)
    ids = [i for i in identities(db, project.id) if i.locked]
    by_kind = {k: [i.name for i in ids if i.kind == k] for k in ("character", "location", "prop")}
    ordered = sorted(sb.scenes, key=lambda s: s.number)
    idx = ordered.index(scene)
    prev = ordered[idx - 1] if idx > 0 else None
    prev_last = prev.shots[-1]["description"] if prev and prev.status == "ready" and prev.shots else None
    notes = scene.source_scene.get("_revision_notes")
    target = _scene_seconds(scene.source_scene)

    identity_lines = "\n".join(f"- [{i.kind}] {i.name}" for i in ids)
    _, aspect = _visual_style(db, project)
    frame = (f"Frame format: {aspect}. Compose every shot natively for this frame ({config.composition_guidance[aspect]}); "
             f"do not plan wide landscape compositions that would have to be cropped.\n\n"
             if aspect in ("9:16", "1:1") and aspect in config.composition_guidance else "")
    prompt = (
        f"Visual conventions for this production:\n{config.conventions}\n\n" + frame +
        f"Rules:\n" + "\n".join(f"- {r}" for r in [*config.rules, *extra_rules("storyboard")]) + "\n\n"
        f"Locked visual identities (refer to them ONLY by these exact names; never describe their appearance - "
        f"appearance is added automatically):\n{identity_lines}\n\n"
        f"Scene {scene.number} of {len(ordered)} — {scene.source_scene['plan_scene'].get('title')}\n"
        f"{_scene_text(scene.source_scene.get('content'))}\n\n"
        f"Break this scene into shots that cover all of its action and lines, in order. The shots' durations must "
        f"add up to about {target:.0f} seconds. Describe in each 'description' only what is VISIBLE in the frame - "
        f"no sounds. List under 'props' only props visible in that shot, and name them in the description. Put "
        f"the shot's own lighting state (e.g. 'beam dark', 'lantern lit') in 'lighting'.\n"
        + (f"The previous scene ended on: {prev_last}. Do not repeat that shot.\n" if prev_last else "")
        + (f"\nREVISION requested by the producer: {notes}\nCurrent shots:\n"
           + "\n".join(f"{n}. {s['shot_type']}: {s['description']}" for n, s in enumerate(scene.shots or [], 1))
           if notes else "")
    )
    try:
        job = create_text_job(
            db, task="storyboard",
            system="You are the director of photography and storyboard artist of CineForge AI Studio. "
                   "Return only JSON matching the schema.",
            prompt=prompt,
            json_schema=shot_json_schema(config.shot_types, config.provenance,
                                         by_kind["character"], by_kind["location"], by_kind["prop"]),
            project_id=project.id,
            metadata={"storyboard": {"storyboard_id": sb.id, "scene": scene.number}},
        )
    except Exception as exc:
        _log.exception("Storyboard scene job could not be queued (%s)", type(exc).__name__)
        scene.status, scene.error = "failed", str(exc)[:500]
        db.commit()
        return None
    scene.job_id = job.id
    db.commit()
    return job.id


def _store_result(scene_id: int, job_id: str | None, session_factory) -> None:
    with session_factory() as db:
        scene = db.get(StoryboardScene, scene_id)
        if scene is None or scene.status != "generating":
            return
        job = db.get(GenerationJob, job_id) if job_id else None
        reason = None
        if job is None or job.status != JOB_SUCCEEDED:
            reason = (job.error_message if job else None) or "Generation failed."
        else:
            try:
                shots = ShotList.model_validate(job.result_json).shots
            except ValidationError as exc:
                first = exc.errors()[0]
                reason = f"Shots did not match the shot contract: {'.'.join(map(str, first['loc']))}: {first['msg']}"
            else:
                scene.shots = [s.model_dump() for s in shots]
                scene.status, scene.error = "ready", None
                scene.revision += 1
        if reason:
            if scene.shots:
                scene.status, scene.error = "ready", f"Revision failed, previous version kept: {reason}"
            else:
                scene.status, scene.error = "failed", reason
        scene.source_scene = {k: v for k, v in scene.source_scene.items() if not k.startswith("_")}
        db.commit()


def _storyboard(db: Session, project: Project, storyboard_id: int) -> Storyboard:
    sb = db.get(Storyboard, storyboard_id)
    if sb is None or sb.project_id != project.id:
        raise StoryboardError("Storyboard not found.", 404)
    return sb


def revise_scene(db: Session, project: Project, storyboard_id: int, number: int, notes: str) -> None:
    _require_unlocked(db, project)
    sb = _storyboard(db, project, storyboard_id)
    if sb.status != "draft" or _busy(sb):
        raise StoryboardError("Only an idle draft storyboard can be revised.")
    if not notes.strip():
        raise StoryboardError("Describe what should change.", 422)
    scene = next((s for s in sb.scenes if s.number == number), None)
    if scene is None:
        raise StoryboardError(f"Scene {number} not found.", 404)
    if scene.shots:
        scene.history = ([{"revision": scene.revision, "shots": scene.shots, "saved_at": utc_now().isoformat()}]
                         + list(scene.history or []))[:MAX_HISTORY]
    scene.status, scene.error = "pending", None
    scene.source_scene = {**scene.source_scene, "_revision_notes": notes.strip()[:2000]}
    db.commit()


def regenerate_failed(db: Session, project: Project, storyboard_id: int) -> None:
    _require_unlocked(db, project)
    sb = _storyboard(db, project, storyboard_id)
    if sb.status != "draft" or _busy(sb):
        raise StoryboardError("Only an idle draft storyboard can be regenerated.")
    failed = [s for s in sb.scenes if s.status == "failed"]
    if not failed:
        raise StoryboardError("No failed scenes to regenerate.")
    for s in failed:
        s.status, s.error = "pending", None
    db.commit()


# ----------------------------------------------------------------- views

def _identity_map(db: Session, project_id: int) -> dict[str, dict]:
    return {i.name: {"id": i.id, "kind": i.kind, "name": i.name, "version": i.version,
                     "prompt_fragment": i.prompt_fragment, "reference_asset_ids": i.reference_asset_ids or [],
                     "presentation": (i.attributes or {}).get("presentation", ""), "age": (i.attributes or {}).get("age", "")}
            for i in identities(db, project_id) if i.locked}


def _visual_style(db: Session, project: Project) -> tuple[str, str]:
    # Only the brief's short style label. The concept's visual_style is narrative prose about specific
    # scenes (e.g. "the beam casting shadows... the sea as a ghostly presence") and must not be appended
    # to every prompt.
    brief = approved_brief(db, project)
    style = (brief.data.get("visual_style") if brief else "") or ""
    aspect = (brief.data.get("aspect_ratio") if brief else None) or "16:9"
    return style, aspect


def _scene_views(db: Session, project: Project, sb: Storyboard) -> list[dict]:
    config = config_for(project)
    reconstruction_allowed = True
    if config.reconstruction_requires:
        from app.workflows.hooks import resolve

        reconstruction_allowed = bool(resolve(config.reconstruction_requires)(db, project))
    id_map = _identity_map(db, project.id)
    kinds = {k: {n for n, v in id_map.items() if v["kind"] == k} for k in ("character", "location", "prop")}
    style, aspect = _visual_style(db, project)
    negative = config.negative_prompt
    views, previous_last = [], None
    for scene in sorted(sb.scenes, key=lambda s: s.number):
        shots = [Shot.model_validate(s) for s in (scene.shots or [])]
        content = scene.source_scene.get("content") or {}
        speakers = {e["character"] for e in content.get("elements", []) if e["type"] == "dialogue" and e.get("character")}
        checks = (check_shots(
            shots, target_seconds=_scene_seconds(scene.source_scene), speaking_characters=speakers,
            identities=kinds, allowed_shot_types=config.shot_types, allowed_provenance=config.provenance,
            evidence_available=False, previous_last_shot=previous_last,
            forbidden_terms=config.forbidden_terms, reconstruction_allowed=reconstruction_allowed,
            people=({n: v.get("presentation") or "" for n, v in id_map.items() if v["kind"] == "character"}
                    if (sb.spec_assembly or "") >= "1.4" else None),
        ) if shots else {"errors": [], "warnings": [], "total_seconds": 0})
        views.append({
            "number": scene.number,
            "title": scene.source_scene["plan_scene"].get("title"),
            "heading": content.get("heading"),
            "status": scene.status,
            "error": scene.error,
            "revision": scene.revision,
            "history_count": len(scene.history or []),
            "target_seconds": round(_scene_seconds(scene.source_scene)),
            "checks": checks,
            "shots": [
                {**s.model_dump(), "shot_id": f"P{project.id}-SB{sb.version}-S{scene.number:02d}-{i:02d}",
                 "image_spec": build_image_spec(
                     shot=s, shot_id=f"P{project.id}-SB{sb.version}-S{scene.number:02d}-{i:02d}",
                     identities=id_map, style=style, aspect_ratio=aspect,
                     negative_prompt=negative, disclosure_labels=config.disclosure_labels,
                     generated_image_label=config.generated_image_label,
                     composition_guidance=config.composition_guidance.get(aspect, ""),
                     assembly=sb.spec_assembly or "1.1")}
                for i, s in enumerate(shots, start=1)
            ],
        })
        previous_last = shots[-1] if shots else previous_last
    return views


def serialize(db: Session, project: Project, sb: Storyboard | None) -> dict | None:
    if sb is None:
        return None
    scenes = _scene_views(db, project, sb)
    return {
        "id": sb.id, "version": sb.version, "status": sb.status, "generation_status": sb.generation_status,
        "screenplay_id": sb.screenplay_id, "current": is_current(db, project, sb),
        "created_at": sb.created_at, "approved_at": sb.approved_at, "approval": sb.approval,
        "shot_count": sum(len(s["shots"]) for s in scenes),
        "total_seconds": round(sum(s["checks"]["total_seconds"] for s in scenes)),
        "error_count": sum(len(s["checks"]["errors"]) for s in scenes),
        "warning_count": sum(len(s["checks"]["warnings"]) for s in scenes),
        "scenes": scenes,
    }


def approve(db: Session, project: Project, storyboard_id: int, acknowledge: bool) -> None:
    _require_unlocked(db, project)
    sb = _storyboard(db, project, storyboard_id)
    if sb.status != "draft":
        raise StoryboardError("Only a draft storyboard can be approved.")
    if not is_current(db, project, sb):
        raise StoryboardError("The screenplay or a visual identity changed since this storyboard was planned. "
                              "Plan a new version.")
    if _busy(sb):
        raise StoryboardError("Wait for planning to finish.")
    not_ready = [s.number for s in sb.scenes if s.status != "ready"]
    if not_ready:
        raise StoryboardError(f"Scenes without shots: {', '.join(map(str, not_ready))}.")
    views = _scene_views(db, project, sb)
    errors = [f"Scene {v['number']}: {e}" for v in views for e in v["checks"]["errors"]]
    warnings = [f"Identity {w}" for i in identities(db, project.id) if i.locked for w in identity_warnings(i)]
    warnings += [f"Scene {v['number']}: {w}" for v in views for w in v["checks"]["warnings"]]
    if errors:
        raise StoryboardError("Blocking problems: " + " ".join(errors[:5]))
    if warnings and not acknowledge:
        raise StoryboardError(f"The storyboard has {len(warnings)} warning(s). Review them and confirm you accept "
                              "them to approve.", 428)
    for other in db.scalars(select(Storyboard).where(Storyboard.project_id == project.id,
                                                     Storyboard.status == "approved", Storyboard.id != sb.id)):
        other.status = "superseded"
    sb.status, sb.approved_at = "approved", utc_now()
    sb.approval = {"warnings_acknowledged": warnings,
                   "acknowledged_at": sb.approved_at.isoformat() if warnings else None}
    db.commit()


def state(db: Session, project: Project) -> dict:
    from app.images.references import candidates as reference_candidates
    from app.images.references import current_reference, serialize_reference

    config = config_for(project)
    stage = _stage(db, project.id, STORYBOARD_STAGE)
    screenplay = approved_screenplay(db, project)
    last_identity_job = db.scalars(
        select(GenerationJob).where(GenerationJob.project_id == project.id, GenerationJob.task == "visual_identity")
        .order_by(GenerationJob.created_at.desc()).limit(1)).first()
    return {
        "project_id": project.id,
        "conventions": config.model_dump(),
        "plan_approved": approved_plan(db, project) is not None,
        "screenplay": {"id": screenplay.id, "version": screenplay.version} if screenplay else None,
        "required_identities": [f"{k}: {n}" for k, n in required_identities(db, project)],
        "missing_or_unlocked": missing_or_unlocked(db, project),
        "identities": [{"id": i.id, "kind": i.kind, "name": i.name, "attributes": i.attributes,
                        "prompt_fragment": i.prompt_fragment, "locked": i.locked, "version": i.version,
                        "warnings": identity_warnings(i),
                        "reference": serialize_reference(current_reference(db, i)),
                        "reference_candidates": [{"asset_id": a.id, "variant": a.variant, "width": a.width,
                                                  "height": a.height, "status": a.status}
                                                 for a in reference_candidates(db, project.id, i.id)],
                        "source": i.source} for i in identities(db, project.id)],
        "identity_job": ({"id": last_identity_job.id, "status": last_identity_job.status,
                          "error": last_identity_job.error_message} if last_identity_job else None),
        "stage_status": stage.status if stage else None,
        "locked": bool(stage and stage.status in LOCKED_STAGES),
        "storyboard": serialize(db, project, _latest(db, project.id)),
        "approved_id": (sb.id if (sb := approved_storyboard(db, project)) else None),
        "reference_jobs_running": sum(1 for j in db.scalars(select(GenerationJob).where(
            GenerationJob.project_id == project.id, GenerationJob.task == "storyboard_image",
            GenerationJob.status.in_(["queued", "running"]))) if (j.request or {}).get("reference_for")),
    }


def export_specs(db: Session, project: Project, storyboard_id: int) -> dict:
    sb = _storyboard(db, project, storyboard_id)
    view = serialize(db, project, sb)
    return {
        "format": "cineforge.image_generation_specs",
        "spec_version": "1.0",
        "project_id": project.id,
        "storyboard_id": sb.id,
        "storyboard_version": sb.version,
        "status": sb.status,
        "shots": [{"scene": s["number"], **shot["image_spec"],
                   "shot": {k: shot.get(k, "") for k in ("shot_type", "camera_angle", "movement", "lens",
                                                  "duration_seconds", "transition", "description",
                                                  "on_screen_text")}}
                  for s in view["scenes"] for shot in s["shots"]],
    }


def export_csv(db: Session, project: Project, storyboard_id: int) -> str:
    import csv
    import io

    sb = _storyboard(db, project, storyboard_id)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["shot_id", "scene", "shot_type", "angle", "movement", "lens", "framing", "duration_s",
                     "characters", "location", "props", "provenance", "description", "lighting", "transition"])
    for s in serialize(db, project, sb)["scenes"]:
        for shot in s["shots"]:
            writer.writerow([shot["shot_id"], s["number"], shot["shot_type"], shot["camera_angle"], shot["movement"],
                             shot["lens"], shot["framing"], shot["duration_seconds"], "; ".join(shot["characters"]),
                             shot["location"], "; ".join(shot["props"]), shot["provenance"], shot["description"],
                             shot["lighting"], shot["transition"]])
    return buffer.getvalue()


def recover_interrupted(db: Session) -> None:
    db.execute(update(StoryboardScene).where(StoryboardScene.status.in_(["pending", "generating"]))
               .values(status="failed", error="The backend restarted before this scene was planned. Regenerate it."))
    db.execute(update(Storyboard).where(Storyboard.generation_status == "generating")
               .values(generation_status="incomplete"))
    db.commit()
