from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    genre: str = Field(default="Other", max_length=100)
    description: str = Field(default="", max_length=2000)
    # Optional for backward compatibility with v0.2 clients.
    workflow_id: str = Field(default="ai_filmmaking", max_length=64)


class ProjectUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    genre: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    status: str | None = Field(default=None, min_length=1, max_length=50)

    @field_validator("title")
    @classmethod
    def _title_not_blank(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Project title cannot be blank")
        return value.strip() if value else value


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    # v0.2 fields (unchanged)
    id: int
    title: str
    genre: str
    description: str
    status: str
    created_at: datetime

    # Sprint 1
    workflow_id: str
    workflow_name: str
    updated_at: datetime | None = None
    archived_at: datetime | None = None
    progress: int = 0
    current_stage: str | None = None
