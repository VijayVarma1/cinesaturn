
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class EvidenceType(str, Enum):
    FACT = "fact"
    OBSERVATION = "observation"
    INTERVIEW = "interview"
    ANALYSIS = "analysis"
    ROOT_CAUSE = "root_cause"
    RECOMMENDATION = "recommendation"
    ATTACHMENT = "attachment"


class VerificationStatus(str, Enum):
    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    REJECTED = "rejected"


class EvidenceRecord(BaseModel):
    finding_id: str = Field(
        description="Unique identifier for this finding"
    )

    finding_text: str = Field(
        min_length=1,
        description="Original extracted finding or statement"
    )

    source_filename: str
    source_page: int = Field(ge=1)

    source_section: Optional[str] = None
    source_table: Optional[str] = None

    evidence_type: EvidenceType

    verification_status: VerificationStatus = (
        VerificationStatus.UNVERIFIED
    )

    extraction_confidence: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=1.0
    )

    ai_interpretation: Optional[str] = None

    reviewer_comment: Optional[str] = None
