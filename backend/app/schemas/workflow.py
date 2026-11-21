from datetime import datetime

from pydantic import BaseModel, Field


class WorkflowSummary(BaseModel):
    id: str
    name: str
    category: str
    domain: str
    status: str
    version: str
    description: str
    icon: str
    default_genre: str
    stage_count: int
    required_inputs: list[str]


class ExitConditionStatus(BaseModel):
    name: str
    description: str
    satisfied: bool
    reason: str | None = None


class StageResponse(BaseModel):
    key: str
    label: str
    description: str
    engine: str
    domain: str
    sequence: int
    status: str
    requires_approval: bool
    notes: str
    started_at: datetime | None = None
    completed_at: datetime | None = None
    approved_at: datetime | None = None
    exit_conditions: list[ExitConditionStatus] = Field(default_factory=list)
    manual: bool = False
    optional: bool = False


class ProjectStagesResponse(BaseModel):
    project_id: int
    workflow_id: str
    workflow_name: str
    progress: int
    current_stage: str | None
    stages: list[StageResponse]


class StageTransitionRequest(BaseModel):
    status: str = Field(max_length=32)
    notes: str | None = Field(default=None, max_length=2000)
