
import re
from typing import Optional


def clean_value(value: str) -> str:
    """Clean spacing without changing the source meaning."""
    return re.sub(r"\s+", " ", value).strip(" \t:|-–—")


def extract_incident_fields(pages: list[dict]) -> dict:
    """
    Extract structured identity, severity and equipment fields
    from page-level PDF/DOCX extraction.

    Every extracted value retains its source page and source line.
    Values are not inferred when absent.
    """

    rules = {
        "incident_reference": (
            r"Incident ID\s*/\s*Safety District\s*:\s*(.+)"
        ),
        "incident_title": (
            r"Incident Title\s+(.+)"
        ),
        "incident_date_time": (
            r"Incident Date/Time\s+(.+?)\s+Incident Type"
        ),
        "incident_type": (
            r"Incident Type\s+(.+)"
        ),
        "incident_group": (
            r"Incident Group\s+(.+)"
        ),
        "site": (
            r"\bSite\s+(.+?)\s+District Area"
        ),
        "district_area": (
            r"District Area\s+(.+)"
        ),
        "reported_by": (
            r"Reported by\s+(.+?)\s+Final Severity Rating"
        ),
        "final_severity_rating": (
            r"Final Severity Rating\s*(.+)"
        ),
        "investigation_initiated_on": (
            r"Investigation Initiated On\s+(.+?)\s+Report Release Date"
        ),
        "report_release_date": (
            r"Report Release Date\s*(.+)"
        ),
        "equipment_id": (
            r"\bEquipment\s+(\d{5,})\s+Equipment Description"
        ),
        "equipment_description": (
            r"Equipment Description\s*(.+)"
        ),
        "functional_location": (
            r"Functional Location\s*(.+?)\s+Functional Location Description"
        ),
        "functional_location_description": (
            r"Functional Location Description\s*(.+)"
        ),
        "mechanism_group": (
            r"Mechanism Group\s+(.+?)\s+Mechanism Code"
        ),
        "mechanism_code": (
            r"Mechanism Code\s+(.+)"
        ),
        "planner_group": (
            r"Planner Group\s+(.+?)\s+Failure Mode"
        ),
        "failure_mode": (
            r"Failure Mode\s+(.+)"
        ),
        "equipment_class": (
            r"Equipment Class\s+(.+?)\s+Detection"
        ),
        "detection_method": (
            r"Detection\s+(.+)"
        ),
        "manufacturer": (
            r"Manufacturer\s+(.+?)\s+Model No"
        ),
        "model_number": (
            r"Model No\s+(.+)"
        ),
        "plant": (
            r"\bPlant\s+(.+)"
        ),
    }

    extracted = {
        field_name: {
            "value": None,
            "source_page": None,
            "source_text": None,
            "status": "not_found",
        }
        for field_name in rules
    }

    for page in pages:
        page_number = page.get("page_number")
        page_text = page.get("text", "")

        if not isinstance(page_text, str):
            continue

        for line in page_text.splitlines():
            normalized_line = clean_value(line)

            if not normalized_line:
                continue

            for field_name, pattern in rules.items():
                # Do not overwrite an earlier match.
                if extracted[field_name]["value"] is not None:
                    continue

                match = re.search(
                    pattern,
                    normalized_line,
                    flags=re.IGNORECASE
                )

                if not match:
                    continue

                value = clean_value(match.group(1))

                if not value:
                    continue

                extracted[field_name] = {
                    "value": value,
                    "source_page": page_number,
                    "source_text": normalized_line,
                    "status": "extracted",
                }

    found = [
        name for name, item in extracted.items()
        if item["status"] == "extracted"
    ]

    missing = [
        name for name, item in extracted.items()
        if item["status"] == "not_found"
    ]

    return {
        "extraction_type": "incident_identity_and_equipment",
        "field_count": len(rules),
        "extracted_count": len(found),
        "missing_count": len(missing),
        "fields": extracted,
        "missing_fields": missing,
    }
