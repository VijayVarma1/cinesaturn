
from pathlib import Path
from datetime import datetime, timezone
import json

from app.services.document_ingestion import ingest_document
from app.services.incident_report_parser import (
    parse_report_sections,
    G7_INCIDENT_REPORT_PROFILE,
)
from app.services.incident_fields import extract_incident_fields
from app.services.incident_findings import extract_incident_findings
from app.services.discrepancy_engine import detect_timing_discrepancies


def analyze_incident_report(file_path: str | Path) -> dict:
    """
    Integrated incident-report extraction pipeline.

    Extracts source content, structured finding candidates,
    and timing discrepancies.

    Does not generate AI conclusions, infer missing facts,
    or automatically correct conflicting source statements.

    Extracted findings remain unverified until human review.
    """

    # 1. Ingest source document
    document = ingest_document(file_path)

    if document["status"] != "extracted":
        return {
            "status": document["status"],
            "filename": document["filename"],
            "message": document.get("message"),
        }

    # 2. Identify report sections
    sections_result = parse_report_sections(
        document["pages"],
        G7_INCIDENT_REPORT_PROFILE,
    )

    # 3. Extract incident identity fields
    identity_result = extract_incident_fields(
        document["pages"]
    )

    # 4. Extract chronology and investigation finding candidates
    findings_result = extract_incident_findings(
        sections_result
    )

    # 5. Detect timing discrepancies
    discrepancy_result = detect_timing_discrepancies(
        findings_result["chronology"],
        sections_result,
    )

    # 6. Build integrated extraction result
    result = {
        "pipeline_version": "0.3.0",

        "analysis_timestamp": datetime.now(
            timezone.utc
        ).isoformat(),

        "status": "extraction_completed",

        "source_document": {
            "filename": document["filename"],
            "format": document["format"],
            "page_count": document["page_count"],
        },

        "identity_extraction": identity_result,

        "section_extraction": sections_result,

        "incident_findings": findings_result,

        "discrepancy_analysis": discrepancy_result,

        "quality_summary": {
            "identity_fields_extracted":
                identity_result["extracted_count"],

            "identity_fields_total":
                identity_result["field_count"],

            "sections_detected":
                sections_result["detected_section_count"],

            "sections_configured":
                sections_result["configured_section_count"],

            "missing_identity_fields":
                identity_result["missing_fields"],

            "missing_sections":
                sections_result["missing_sections"],

            "chronology_events_extracted":
                findings_result["chronology"]["event_count"],

            "technical_finding_blocks":
                len(findings_result["technical_findings"]),

            "root_cause_source_blocks":
                len(findings_result["root_cause_findings"]),

            "contributing_factor_source_blocks":
                len(findings_result["contributing_factors"]),

            "oms_source_blocks":
                len(findings_result["barrier_findings"]),

            "recommendation_source_blocks":
                len(findings_result["recommendations"]),

            "discrepancies_detected":
                discrepancy_result.get(
                    "discrepancy_count", 0
                ),

            "discrepancy_review_required":
                discrepancy_result.get(
                    "human_review_required", True
                ),
        },

        "human_review_required": True,

        "automatic_source_correction": False,
    }

    return result


def save_analysis_result(
    result: dict,
    output_path: str | Path
) -> Path:
    """Save the extraction result as UTF-8 JSON."""

    destination = Path(output_path)

    destination.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with destination.open(
        "w",
        encoding="utf-8"
    ) as output:

        json.dump(
            result,
            output,
            indent=2,
            ensure_ascii=False,
        )

    return destination
