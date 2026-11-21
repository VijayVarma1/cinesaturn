"""
Workflow registry.

Workflows are configuration: one JSON file per workflow in
app/workflows/definitions/. Adding a workflow should normally mean
adding a JSON file plus any domain-specific services - not changing
this module or the shared engines.
"""

import json
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.config import WORKFLOW_DEFINITIONS_DIR
from app.workflows.conditions import CONDITIONS
from app.workflows.stages import CORE_DOMAIN, STAGE_CATALOGUE


class WorkflowRegistryError(Exception):
    pass


class BriefField(BaseModel):
    key: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    label: str
    type: Literal["text", "textarea", "select", "number", "file", "list"] = "text"
    required: bool = False
    options: list[str] = Field(default_factory=list)
    help: str = ""

    @model_validator(mode="after")
    def _select_needs_options(self):
        if self.type == "select" and not self.options:
            raise ValueError(f"brief field '{self.key}' is a select without options")
        return self


class WorkflowStageRef(BaseModel):
    key: str
    requires_approval: bool = False
    optional: bool = False   # may be skipped (e.g. video generation while no provider exists)
    exit_conditions: list[str] = Field(default_factory=list)

    @field_validator("exit_conditions")
    @classmethod
    def _known_conditions(cls, value: list[str]) -> list[str]:
        unknown = [name for name in value if name not in CONDITIONS]
        if unknown:
            raise ValueError(f"unknown exit condition(s): {', '.join(unknown)}")
        return value

    @field_validator("key")
    @classmethod
    def _known_stage(cls, value: str) -> str:
        if value not in STAGE_CATALOGUE:
            raise ValueError(f"unknown stage '{value}'")
        return value


class DirectorConfig(BaseModel):
    """How the shared AI Director engine behaves for one workflow."""

    enabled: bool = True
    concept_stage: str
    guidance: str = ""
    constraints: list[str] = Field(default_factory=list, max_length=12)
    disabled_reason: str = ""
    plan_source: str = ""  # named hook (app.workflows.hooks) that supplies the approved plan instead of the Director


PROVENANCE_TYPES = {"creative", "evidence_reference", "verified_reconstruction", "illustrative"}


class StoryboardConfig(BaseModel):
    """Visual conventions for the shared storyboard engine. Defaults suit fiction film."""

    conventions: str = (
        "Cinematic coverage: establish geography with wide shots, then move closer for emotion. Motivate every "
        "camera move. Vary shot sizes; respect the 180-degree rule; use close-ups for key reveals."
    )
    shot_types: list[str] = Field(default_factory=lambda: [
        "establishing", "wide", "full", "medium", "medium_close_up", "close_up", "extreme_close_up",
        "over_the_shoulder", "two_shot", "insert", "pov", "aerial",
    ])
    provenance: list[str] = Field(default_factory=lambda: ["creative"])
    disclosure_labels: dict[str, str] = Field(default_factory=dict)
    rules: list[str] = Field(default_factory=lambda: [
        "Typical shots last 2 to 8 seconds; hold longer only for deliberate effect.",
        "Every speaking character should be on screen at least once in the scene unless the line is off-screen.",
    ])
    identity_rules: list[str] = Field(default_factory=lambda: [
        "Invent fictional people only; never base a character on a real, identifiable person.",
        "Keep each prompt fragment concrete and visual: age, build, face, hair, wardrobe, colours.",
    ])
    generated_image_label: str = ""          # label for ANY generated image whose provenance has no label
    forbidden_terms: list[str] = Field(default_factory=list)   # shot text that must never be depicted
    reconstruction_requires: str = ""        # hook: is 'verified_reconstruction' allowed yet?
    # Native framing guidance per aspect ratio, added to shot planning and to every image prompt so vertical and
    # square films are composed for their frame instead of being cropped from landscape images.
    composition_guidance: dict[str, str] = Field(default_factory=lambda: {
        "16:9": "landscape 16:9 frame, subject on a rule-of-thirds line, room to see the setting",
        "2.39:1": "wide cinemascope frame, strong horizontal composition, subject off-centre",
        "4:3": "4:3 frame, centred balanced composition",
        "9:16": "vertical 9:16 frame, subject centred in the upper two thirds, full figure or head-and-shoulders, "
                "clear space at the bottom for captions, vertical lines and depth",
        "1:1": "square 1:1 frame, subject centred and filling most of the frame, simple uncluttered background",
    })
    negative_prompt: str = (
        "low quality, blurry, deformed hands, extra limbs, distorted face, text, watermark, logo, signature, "
        "jpeg artifacts, oversaturated"
    )

    @model_validator(mode="after")
    def _check(self):
        from app.storyboard.schemas import SHOT_TYPES

        unknown = [t for t in self.shot_types if t not in SHOT_TYPES]
        if unknown:
            raise ValueError(f"unknown shot types: {', '.join(unknown)}")
        bad = [p for p in self.provenance if p not in PROVENANCE_TYPES]
        if bad or not self.provenance:
            raise ValueError(f"invalid provenance list: {self.provenance}")
        return self


class ScreenplayConfig(BaseModel):
    """Writing conventions added to the shared screenwriter's instructions for this workflow."""

    conventions: list[str] = Field(default_factory=list, max_length=12)


class AudioConfig(BaseModel):
    narration_style: str = ""
    music_direction: str = ""
    require_subtitles: bool = False   # final renders must carry subtitles (accessibility)


class RenderConfig(BaseModel):
    default_format: Literal["16:9", "9:16", "1:1"] = "16:9"
    formats: list[Literal["16:9", "9:16", "1:1"]] = Field(default_factory=lambda: ["16:9", "9:16", "1:1"])
    default_profile: str = "1080p"
    default_codec: Literal["h264", "h265"] = "h264"
    default_subtitles: Literal["none", "soft", "burned"] = "soft"
    # brief field whose approved text must appear in the film (e.g. marketing disclaimers); shown as the outro
    disclaimer_field: str = ""

    @model_validator(mode="after")
    def _check(self):
        if self.default_format not in self.formats:
            raise ValueError("render.default_format must be one of render.formats")
        return self


class ValidationConfig(BaseModel):
    min_film_seconds: int | None = Field(default=None, ge=1)
    max_film_seconds: int | None = Field(default=None, ge=1)


class WorkflowDefinition(BaseModel):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    name: str
    category: str
    domain: str = CORE_DOMAIN
    status: Literal["active", "planned"] = "active"
    version: str = "1.0.0"
    description: str
    icon: str = "clapperboard"
    default_genre: str = "Other"
    brief_fields: list[BriefField] = Field(default_factory=list)
    required_inputs: list[str] = Field(default_factory=list)
    stages: list[WorkflowStageRef] = Field(min_length=1)
    director: DirectorConfig | None = None
    storyboard: StoryboardConfig = Field(default_factory=StoryboardConfig)
    screenplay: ScreenplayConfig = Field(default_factory=ScreenplayConfig)
    audio: AudioConfig = Field(default_factory=AudioConfig)
    render: RenderConfig = Field(default_factory=RenderConfig)
    validation: ValidationConfig = Field(default_factory=ValidationConfig)

    @model_validator(mode="after")
    def _validate_stages(self):
        keys = [stage.key for stage in self.stages]
        if len(keys) != len(set(keys)):
            raise ValueError(f"workflow '{self.id}' lists a stage more than once")

        for key in keys:
            stage_domain = STAGE_CATALOGUE[key].domain
            if stage_domain not in (CORE_DOMAIN, self.domain):
                raise ValueError(
                    f"workflow '{self.id}' (domain '{self.domain}') cannot use "
                    f"'{key}', which belongs to domain '{stage_domain}'"
                )

        if self.director and self.director.concept_stage not in keys:
            raise ValueError(
                f"workflow '{self.id}': director concept_stage '{self.director.concept_stage}' is not one of its stages"
            )

        brief_keys = [field.key for field in self.brief_fields]
        if len(brief_keys) != len(set(brief_keys)):
            raise ValueError(f"workflow '{self.id}' has duplicate brief fields")
        return self


def load_workflows(directory: Path = WORKFLOW_DEFINITIONS_DIR) -> dict[str, WorkflowDefinition]:
    workflows: dict[str, WorkflowDefinition] = {}

    files = sorted(Path(directory).glob("*.json"))
    if not files:
        raise WorkflowRegistryError(f"No workflow definitions found in {directory}")

    for path in files:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            workflow = WorkflowDefinition.model_validate(data)
        except (json.JSONDecodeError, ValueError) as exc:
            raise WorkflowRegistryError(f"Invalid workflow definition {path.name}: {exc}") from exc

        if workflow.id != path.stem:
            raise WorkflowRegistryError(
                f"{path.name}: id '{workflow.id}' must match the file name"
            )
        workflows[workflow.id] = workflow

    return workflows


@lru_cache(maxsize=1)
def _registry() -> dict[str, WorkflowDefinition]:
    return load_workflows()


def list_workflows(include_planned: bool = True) -> list[WorkflowDefinition]:
    items = list(_registry().values())
    if not include_planned:
        items = [workflow for workflow in items if workflow.status == "active"]
    # Active first, then by name
    return sorted(items, key=lambda w: (w.status != "active", w.name))


def get_workflow(workflow_id: str) -> WorkflowDefinition | None:
    return _registry().get(workflow_id)


def reload_workflows() -> None:
    _registry.cache_clear()
    _registry()
