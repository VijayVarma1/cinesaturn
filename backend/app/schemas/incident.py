
from datetime import date, datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from app.schemas.evidence import EvidenceRecord


class IncidentType(str, Enum):
    PERSONAL_INJURY = "personal_injury"
    PROCESS_SAFETY = "process_safety"
    EQUIPMENT_FAILURE = "equipment_failure"
    ENVIRONMENTAL = "environmental"
    FIRE_EXPLOSION = "fire_explosion"
    PROPERTY_DAMAGE = "property_damage"
    OTHER = "other"
    NOT_CLASSIFIED = "not_classified"


class AnalysisStatus(str, Enum):
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"


class IncidentIdentity(BaseModel):
    incident_id: Optional[str] = None
    incident_title: str
    incident_date: Optional[date] = None
    incident_time: Optional[str] = None
    incident_type: IncidentType = IncidentType.NOT_CLASSIFIED

    site: Optional[str] = None
    district: Optional[str] = None
    plant: Optional[str] = None
    equipment: Optional[str] = None
    functional_location: Optional[str] = None


class IncidentSeverity(BaseModel):
    actual_severity: Optional[str] = None
    potential_severity: Optional[str] = None

    health_and_safety: Optional[str] = None
    financial: Optional[str] = None
    environmental: Optional[str] = None
    non_financial: Optional[str] = None
    process_safety_event: Optional[str] = None

    actual_consequences: list[str] = Field(default_factory=list)
    potential_consequences: list[str] = Field(default_factory=list)


class ChronologyEvent(BaseModel):
    event_id: str
    event_date: Optional[date] = None
    event_time: Optional[str] = None

    event_description: str

    source_evidence_ids: list[str] = Field(default_factory=list)


class TechnicalFinding(BaseModel):
    finding_id: str
    description: str

    mechanism: Optional[str] = None
    equipment_condition: Optional[str] = None
    operating_conditions: list[str] = Field(default_factory=list)

    source_evidence_ids: list[str] = Field(default_factory=list)


class RootCauseFinding(BaseModel):
    root_cause_id: str
    category: Optional[str] = None
    description: str

    cause_group: Optional[str] = None
    cause_code: Optional[str] = None

    source: str = "investigation_report"
    source_evidence_ids: list[str] = Field(default_factory=list)


class ContributingFactor(BaseModel):
    factor_id: str
    description: str

    factor_category: Optional[str] = None
    source_evidence_ids: list[str] = Field(default_factory=list)


class BarrierFinding(BaseModel):
    barrier_id: str
    barrier_name: str

    expected_performance: Optional[str] = None
    actual_performance: Optional[str] = None
    barrier_status: Optional[str] = None

    source_evidence_ids: list[str] = Field(default_factory=list)


class Recommendation(BaseModel):
    recommendation_id: str
    description: str

    responsible_person: Optional[str] = None
    target_date: Optional[date] = None
    discipline: Optional[str] = None
    status: Optional[str] = None

    source_evidence_ids: list[str] = Field(default_factory=list)


class IncidentIntelligenceRecord(BaseModel):
    record_id: str

    source_filename: str
    source_document_id: Optional[str] = None

    identity: IncidentIdentity
    severity: IncidentSeverity = Field(
        default_factory=IncidentSeverity
    )

    incident_description: Optional[str] = None
    incident_summary: Optional[str] = None

    chronology: list[ChronologyEvent] = Field(default_factory=list)

    technical_findings: list[TechnicalFinding] = Field(
        default_factory=list
    )

    root_causes: list[RootCauseFinding] = Field(default_factory=list)

    contributing_factors: list[ContributingFactor] = Field(
        default_factory=list
    )

    barriers: list[BarrierFinding] = Field(default_factory=list)

    recommendations: list[Recommendation] = Field(
        default_factory=list
    )

    evidence_register: list[EvidenceRecord] = Field(
        default_factory=list
    )

    investigation_conclusion: Optional[str] = None

    ai_analysis_status: AnalysisStatus = AnalysisStatus.NOT_STARTED
    human_review_status: AnalysisStatus = AnalysisStatus.PENDING_REVIEW

    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
