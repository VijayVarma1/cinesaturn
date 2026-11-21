"""
Catalogue of production stages.

Core stages belong to the shared filmmaking engine and may be used by
any workflow. Domain stages belong to one domain and may only be used
by workflows of that domain (enforced by the registry), which keeps
domain logic such as LFI evidence review out of other workflows.
"""

from dataclasses import dataclass

CORE_DOMAIN = "core"


@dataclass(frozen=True)
class StageType:
    key: str
    label: str
    description: str
    engine: str
    domain: str = CORE_DOMAIN


_STAGES = [
    # ---- Shared filmmaking engine -------------------------------------
    StageType("creative_brief", "Creative brief", "Objective, audience, tone, duration and output requirements.", "creative_briefs"),
    StageType("story_development", "Story development", "Concept, story structure and narrative arc.", "screenplay"),
    StageType("screenplay", "Screenplay", "Scenes, action, dialogue and narration.", "screenplay"),
    StageType("characters_locations", "Characters & locations", "Character and location profiles with visual references.", "characters"),
    StageType("storyboard", "Storyboard & shot plan", "Shots, camera, lighting, composition and duration.", "storyboards"),
    StageType("image_generation", "Image generation", "Key frames and reference images for each shot.", "image_generation"),
    StageType("video_generation", "Video generation", "Shot-level video clips.", "video_generation"),
    StageType("audio_production", "Audio production", "Narration, dialogue, music and sound effects.", "audio"),
    StageType("editing", "Editing & assembly", "Timeline, transitions, subtitles and mix.", "rendering"),
    StageType("quality_review", "Quality review", "Visual, audio, continuity and content review.", "quality"),
    StageType("final_export", "Render & export", "Final render in the chosen export profile.", "rendering"),
    StageType("key_messaging", "Key messaging", "Value proposition, features and benefits to communicate.", "creative_briefs"),
    StageType("learning_design", "Learning design", "Learning objectives, structure and knowledge checks.", "screenplay"),
    # ---- Industrial Safety LFI domain ---------------------------------
    StageType("report_ingestion", "Report ingestion", "Upload and extract the incident investigation report.", "industrial_safety_lfi.ingestion", "industrial_safety_lfi"),
    StageType("incident_extraction", "Incident intelligence", "Metadata, chronology, findings, root causes, barriers and recommendations.", "industrial_safety_lfi.incident_intelligence", "industrial_safety_lfi"),
    StageType("discrepancy_review", "Discrepancy review", "Inconsistencies detected in the source report.", "industrial_safety_lfi.discrepancy", "industrial_safety_lfi"),
    StageType("evidence_verification", "Evidence verification", "Human verification of every extracted fact before it is used.", "industrial_safety_lfi.evidence", "industrial_safety_lfi"),
    StageType("learning_narrative", "Learning narrative", "Evidence-traceable learning story built from verified facts.", "industrial_safety_lfi.learning_narrative", "industrial_safety_lfi"),
    StageType("factual_review", "Factual review", "Every claim in the film checked against source evidence.", "industrial_safety_lfi.evidence", "industrial_safety_lfi"),
]

STAGE_CATALOGUE: dict[str, StageType] = {stage.key: stage for stage in _STAGES}


# ---- Stage status model ------------------------------------------------

NOT_STARTED = "not_started"
IN_PROGRESS = "in_progress"
IN_REVIEW = "in_review"
APPROVED = "approved"
COMPLETED = "completed"
NEEDS_REVISION = "needs_revision"
SKIPPED = "skipped"  # only for stages a workflow marks optional (e.g. video generation without a provider)

STAGE_STATUSES = [NOT_STARTED, IN_PROGRESS, IN_REVIEW, APPROVED, COMPLETED, NEEDS_REVISION, SKIPPED]

DONE_STATUSES = {APPROVED, COMPLETED, SKIPPED}
