
import re
import hashlib


DATE_PATTERN = (
    r"(?:January|February|March|April|May|June|July|August|"
    r"September|October|November|December)\s+"
    r"\d{1,2},?\s+\d{4}"
)

TIME_PATTERN = r"\d{1,2}:\d{2}(?::\d{2})?\s*(?:AM|PM|am|pm)?"


def make_finding_id(prefix: str, text: str) -> str:
    digest = hashlib.sha1(
        text.encode("utf-8")
    ).hexdigest()[:10].upper()

    return f"{prefix}-{digest}"


def extract_chronology_events(section: dict) -> dict:
    """Extract dated chronology candidates without rewriting them."""

    raw_text = section.get("content", "")
    source_pages = section.get("source_pages", [])

    events = []

    # Match date/time candidates in extracted chronology text.
    pattern = re.compile(
        rf"(?P<date>{DATE_PATTERN})\s+"
        rf"(?P<time>{TIME_PATTERN})\s+"
        rf"(?P<description>.+)",
        re.IGNORECASE
    )

    for line in raw_text.splitlines():
        cleaned = re.sub(r"\s+", " ", line).strip()

        if not cleaned:
            continue

        match = pattern.search(cleaned)

        if not match:
            continue

        description = match.group("description").strip()

        event_text = cleaned

        events.append({
            "event_id": make_finding_id("EVT", event_text),
            "event_date": match.group("date"),
            "event_time": match.group("time"),
            "event_description": description,
            "original_text": cleaned,
            "source_pages": source_pages,
            "verification_status": "unverified",
        })

    return {
        "raw_source_text": raw_text,
        "events": events,
        "event_count": len(events),
        "unparsed_source_preserved": True,
    }


def extract_section_findings(
    sections: dict,
    section_names: list[str],
    prefix: str
) -> list[dict]:
    """Create source-backed finding candidates from sections."""

    findings = []

    for section_name in section_names:
        section = sections.get(section_name)

        if not section:
            continue

        original_text = section.get("content", "").strip()

        if not original_text:
            continue

        findings.append({
            "finding_id": make_finding_id(
                prefix,
                section_name + original_text
            ),
            "finding_category": section_name,
            "finding_text": original_text,
            "source_pages": section.get("source_pages", []),
            "source_headings": section.get("headings", []),
            "verification_status": "unverified",
            "source": "investigation_report",
        })

    return findings


def extract_incident_findings(section_result: dict) -> dict:
    """Build the first structured findings register."""

    sections = section_result.get("sections", {})

    chronology_section = sections.get("chronology", {})

    chronology = extract_chronology_events(
        chronology_section
    )

    technical_findings = extract_section_findings(
        sections,
        ["technical_analysis", "field_observations"],
        "TECH"
    )

    root_cause_findings = extract_section_findings(
        sections,
        ["root_cause_analysis"],
        "ROOT"
    )

    contributing_factors = extract_section_findings(
        sections,
        ["technical_analysis"],
        "CONTRIB"
    )

    barrier_findings = extract_section_findings(
        sections,
        ["oms_failures"],
        "BARRIER"
    )

    recommendations = extract_section_findings(
        sections,
        ["recommendations"],
        "REC"
    )

    return {
        "chronology": chronology,
        "technical_findings": technical_findings,
        "root_cause_findings": root_cause_findings,
        "contributing_factors": contributing_factors,
        "barrier_findings": barrier_findings,
        "recommendations": recommendations,
        "review_required": True,
        "interpretation_note": (
            "These are source-backed extraction candidates. "
            "They are not approved investigation conclusions. "
            "Root cause classifications, contributing factors "
            "and barrier interpretations require structured "
            "review before approval."
        ),
    }
