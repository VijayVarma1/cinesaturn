"""
Output contracts for the AI Director.

Two layers of protection:
1. A JSON schema is sent to the model (Ollama `format`), which constrains
   generation to the expected shape.
2. The parsed output is validated again here with Pydantic, because
   size limits and enums are not always enforced by the runtime.
"""

import re

from pydantic import BaseModel, Field, field_validator

MIN_CONCEPTS = 2
MAX_CONCEPTS = 5
MAX_SCENES = 14


class BriefAlignment(BaseModel):
    brief_field: str = Field(max_length=80)
    how_addressed: str = Field(max_length=400)


class ConceptCharacter(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=600)


# Bounds for concepts. Generation asks the model for the short forms (synopsis <= 1500 characters); a person editing a
# concept may write a much longer narrative, so the stored limit is larger.
SYNOPSIS_MAX = 8000


class Concept(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    logline: str = Field(min_length=1, max_length=600)
    synopsis: str = Field(min_length=1, max_length=SYNOPSIS_MAX)
    tone: str = Field(default="", max_length=400)
    visual_style: str = Field(default="", max_length=600)
    structure: list[str] = Field(min_length=1, max_length=12)
    key_scenes: list[str] = Field(min_length=1, max_length=12)
    characters: list[ConceptCharacter] = Field(default_factory=list, max_length=8)
    brief_alignment: list[BriefAlignment] = Field(default_factory=list, max_length=12)
    risks: list[str] = Field(default_factory=list, max_length=8)

    @field_validator("structure", "key_scenes", "risks")
    @classmethod
    def _trim(cls, items: list[str]) -> list[str]:
        return [item.strip()[:600] for item in items if item and item.strip()]

    @field_validator("title", "logline", "synopsis", "tone", "visual_style")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()


class RefinedConcept(Concept):
    """A single concept returned by 'Improve with AI' or 'Regenerate', with a one-line account of what changed."""
    revision_summary: str = Field(default="", max_length=400)


class ConceptSet(BaseModel):
    concepts: list[Concept] = Field(min_length=MIN_CONCEPTS, max_length=MAX_CONCEPTS)


class PlanScene(BaseModel):
    number: int = Field(ge=1, le=99)
    title: str = Field(max_length=120)
    purpose: str = Field(max_length=400)
    duration_seconds: int = Field(ge=1, le=3600)
    setting: str = Field(max_length=300)
    characters: list[str] = Field(default_factory=list, max_length=12)
    visual_notes: str = Field(default="", max_length=600)
    audio_notes: str = Field(default="", max_length=400)


class PlanCharacter(BaseModel):
    name: str = Field(max_length=80)
    role: str = Field(max_length=120)
    description: str = Field(max_length=500)


class PlanLocation(BaseModel):
    name: str = Field(max_length=80)
    description: str = Field(max_length=500)


class PlanStage(BaseModel):
    stage_key: str = Field(max_length=64)
    objective: str = Field(max_length=400)
    deliverables: list[str] = Field(default_factory=list, max_length=8)


class PlanAudio(BaseModel):
    narration_style: str = Field(default="", max_length=400)
    music_direction: str = Field(default="", max_length=400)


class ProductionPlan(BaseModel):
    title: str = Field(max_length=120)
    summary: str = Field(max_length=1500)
    total_duration_seconds: int = Field(ge=1, le=4 * 3600)
    scenes: list[PlanScene] = Field(min_length=1, max_length=MAX_SCENES)
    characters: list[PlanCharacter] = Field(default_factory=list, max_length=12)
    locations: list[PlanLocation] = Field(default_factory=list, max_length=12)
    stage_plan: list[PlanStage] = Field(default_factory=list, max_length=20)
    audio: PlanAudio = Field(default_factory=PlanAudio)
    risks: list[str] = Field(default_factory=list, max_length=8)


# ---------------------------------------------------------------- JSON schemas

_STR = {"type": "string"}
_STR_LIST = {"type": "array", "items": _STR}


def _concept_item_schema(synopsis_max: int = 1500) -> dict:
    return {
        "type": "object",
        "properties": {
            "title": {"type": "string", "maxLength": 120},
            "logline": {"type": "string", "maxLength": 400},
            "synopsis": {"type": "string", "maxLength": synopsis_max},
            "tone": {"type": "string", "maxLength": 200},
            "visual_style": {"type": "string", "maxLength": 300},
            "structure": _STR_LIST,
            "key_scenes": _STR_LIST,
            "characters": {
                "type": "array",
                "maxItems": 8,
                "items": {
                    "type": "object",
                    "properties": {"name": {"type": "string", "maxLength": 80}, "description": {"type": "string", "maxLength": 600}},
                    "required": ["name", "description"],
                },
            },
            "brief_alignment": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"brief_field": {"type": "string", "maxLength": 80}, "how_addressed": {"type": "string", "maxLength": 400}},
                    "required": ["brief_field", "how_addressed"],
                },
            },
            "risks": _STR_LIST,
        },
        "required": [
            "title", "logline", "synopsis", "tone", "visual_style",
            "structure", "key_scenes", "characters", "brief_alignment", "risks",
        ],
    }


def concept_json_schema(count: int) -> dict:
    return {
        "type": "object",
        "properties": {
            "concepts": {"type": "array", "minItems": count, "maxItems": count, "items": _concept_item_schema()},
        },
        "required": ["concepts"],
    }


def single_concept_json_schema(synopsis_max: int = 3000) -> dict:
    """One concept (Improve with AI / Regenerate) plus revision_summary."""
    item = _concept_item_schema(synopsis_max)
    item["properties"]["revision_summary"] = {"type": "string", "maxLength": 400}
    item["required"] = [*item["required"], "revision_summary"]
    return item


def plan_json_schema(stage_keys: list[str]) -> dict:
    # the validator's bounds are given to the model too, so constrained decoding cannot exceed them
    # (Phase 11 rework live run: a character role of 121+ characters failed a whole production plan)
    return {
        "type": "object",
        "properties": {
            "title": {"type": "string", "maxLength": 120},
            "summary": {"type": "string", "maxLength": 1500},
            "total_duration_seconds": {"type": "integer"},
            "scenes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "number": {"type": "integer"},
                        "title": {"type": "string", "maxLength": 120},
                        "purpose": {"type": "string", "maxLength": 400},
                        "duration_seconds": {"type": "integer"},
                        "setting": {"type": "string", "maxLength": 300},
                        "characters": {"type": "array", "items": {"type": "string", "maxLength": 80}, "maxItems": 12},
                        "visual_notes": {"type": "string", "maxLength": 600},
                        "audio_notes": {"type": "string", "maxLength": 400},
                    },
                    "required": ["number", "title", "purpose", "duration_seconds", "setting", "characters", "visual_notes", "audio_notes"],
                },
            },
            "characters": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"name": {"type": "string", "maxLength": 80}, "role": {"type": "string", "maxLength": 120}, "description": {"type": "string", "maxLength": 500}},
                    "required": ["name", "role", "description"],
                },
            },
            "locations": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"name": {"type": "string", "maxLength": 80}, "description": {"type": "string", "maxLength": 500}},
                    "required": ["name", "description"],
                },
            },
            "stage_plan": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "stage_key": {"type": "string", "enum": stage_keys},
                        "objective": {"type": "string", "maxLength": 400},
                        "deliverables": {"type": "array", "items": _STR, "maxItems": 8},
                    },
                    "required": ["stage_key", "objective", "deliverables"],
                },
            },
            "audio": {
                "type": "object",
                "properties": {"narration_style": {"type": "string", "maxLength": 400}, "music_direction": {"type": "string", "maxLength": 400}},
                "required": ["narration_style", "music_direction"],
            },
            "risks": {"type": "array", "items": _STR, "maxItems": 8},
        },
        "required": ["title", "summary", "total_duration_seconds", "scenes", "characters", "locations", "stage_plan", "audio", "risks"],
    }


# ---------------------------------------------------------------- helpers

_DURATION = re.compile(r"(\d+(?:\.\d+)?)\s*(second|sec|minute|min|hour|hr)", re.IGNORECASE)


def parse_duration_seconds(value) -> int | None:
    """'10 minutes' -> 600, '90 seconds' -> 90. None if not recognisable."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value)
    if not isinstance(value, str):
        return None
    match = _DURATION.search(value)
    if not match:
        return None
    amount, unit = float(match.group(1)), match.group(2).lower()
    factor = 3600 if unit.startswith("h") else 60 if unit.startswith("m") else 1
    return int(amount * factor)


BLOCKING_DURATION_DEVIATION = 0.5


def plan_errors(plan: ProductionPlan, target_seconds: int | None) -> list[str]:
    """Problems serious enough that the plan cannot be approved; regenerate instead."""
    errors: list[str] = []
    scene_total = sum(scene.duration_seconds for scene in plan.scenes)
    if target_seconds and abs(scene_total - target_seconds) / target_seconds > BLOCKING_DURATION_DEVIATION:
        errors.append(
            f"Scene durations ({scene_total}s) are more than 50% away from the brief's target ({target_seconds}s)."
        )
    if not plan.characters and any(scene.characters for scene in plan.scenes):
        errors.append("Scenes use characters but the plan defines no character profiles.")
    return errors


def check_plan(plan: ProductionPlan, target_seconds: int | None, valid_stage_keys: set[str]) -> list[str]:
    """Deterministic checks the model cannot be trusted to do. Returns warnings."""
    warnings: list[str] = []
    scene_total = sum(scene.duration_seconds for scene in plan.scenes)

    if target_seconds:
        deviation = abs(scene_total - target_seconds) / target_seconds
        if deviation > 0.2:
            warnings.append(
                f"Scene durations add up to {scene_total // 60}m {scene_total % 60}s, "
                f"but the brief targets {target_seconds // 60}m {target_seconds % 60}s."
            )
    if plan.total_duration_seconds != scene_total:
        warnings.append(
            f"The plan states {plan.total_duration_seconds}s in total, but its scenes add up to {scene_total}s."
        )

    numbers = [scene.number for scene in plan.scenes]
    if numbers != list(range(1, len(numbers) + 1)):
        warnings.append("Scene numbers are not sequential from 1.")

    unknown = sorted({stage.stage_key for stage in plan.stage_plan} - valid_stage_keys)
    if unknown:
        warnings.append(f"Plan refers to stages not in this workflow: {', '.join(unknown)}.")

    def base_name(name: str) -> str:
        # "Mara (in vision)" / "Mara (voice)" refer to the profiled "Mara".
        return re.sub(r"\s*\(.*?\)\s*", " ", name).strip().lower()

    named = {base_name(character.name) for character in plan.characters}
    missing = sorted({
        name.strip() for scene in plan.scenes for name in scene.characters
        if name.strip() and base_name(name) not in named
    })
    if missing:
        warnings.append(f"Scenes mention characters without a profile: {', '.join(missing[:6])}.")
    return warnings
