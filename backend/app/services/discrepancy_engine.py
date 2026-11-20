
import re
from datetime import datetime


def parse_event_datetime(event: dict):
    """Parse the date and time of a chronology event."""

    date_value = event.get("event_date", "").strip()
    time_value = event.get("event_time", "").strip()

    date_formats = [
        "%B %d, %Y",
        "%B %d %Y",
    ]

    parsed_date = None

    for fmt in date_formats:
        try:
            parsed_date = datetime.strptime(
                date_value, fmt
            ).date()
            break
        except ValueError:
            continue

    if parsed_date is None:
        return None

    parsed_time = None

    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            parsed_time = datetime.strptime(
                time_value, fmt
            ).time()
            break
        except ValueError:
            continue

    if parsed_time is None:
        return None

    return datetime.combine(parsed_date, parsed_time)


def minutes_between(start_event: dict, end_event: dict):
    """Calculate elapsed minutes using both date and time."""

    start = parse_event_datetime(start_event)
    end = parse_event_datetime(end_event)

    if start is None or end is None:
        return None

    return int((end - start).total_seconds() // 60)


def normalize_description(event: dict) -> str:
    """Normalize event text for matching."""

    return re.sub(
        r"\s+",
        " ",
        event.get("event_description", "").lower()
    ).strip()


def find_event_after(
    events: list[dict],
    reference_event: dict,
    required_terms: tuple[str, ...],
    excluded_terms: tuple[str, ...] = (),
):
    """
    Find the first matching event after a reference event.

    Matching is restricted to the same calendar date.
    """

    reference_datetime = parse_event_datetime(
        reference_event
    )

    if reference_datetime is None:
        return None

    reference_index = next(
        (
            index
            for index, event in enumerate(events)
            if event.get("event_id")
            == reference_event.get("event_id")
        ),
        None,
    )

    if reference_index is None:
        return None

    for event in events[reference_index + 1:]:
        event_datetime = parse_event_datetime(event)

        if event_datetime is None:
            continue

        if event_datetime.date() != reference_datetime.date():
            continue

        description = normalize_description(event)

        if not all(
            term.lower() in description
            for term in required_terms
        ):
            continue

        if any(
            term.lower() in description
            for term in excluded_terms
        ):
            continue

        if event_datetime <= reference_datetime:
            continue

        return event

    return None


def extract_duration_claims(sections: dict) -> list[dict]:
    """Identify explicit duration statements in report sections."""

    claims = []

    duration_pattern = re.compile(
        r"(?:(?P<hours>\d+)\s*"
        r"(?:hrs?|hours?)"
        r"(?:\s*(?:and\s*)?"
        r"(?P<minutes>\d+)\s*minutes?)?"
        r"|(?P<plain_minutes>\d+)\s*minutes?)",
        re.IGNORECASE,
    )

    for section_name in [
        "incident_summary",
        "technical_analysis",
    ]:
        section = sections.get(section_name, {})
        content = section.get("content", "")

        for sentence in re.split(
            r"(?<=[.!?])\s+",
            content
        ):
            lowered = sentence.lower()

            if not (
                "alarm" in lowered
                and (
                    "shutdown" in lowered
                    or "slurry cut-off" in lowered
                    or "slurry cutoff" in lowered
                )
            ):
                continue

            match = duration_pattern.search(sentence)

            if not match:
                continue

            groups = match.groupdict()

            if groups.get("plain_minutes"):
                duration = int(groups["plain_minutes"])
            else:
                duration = (
                    int(groups.get("hours") or 0) * 60
                    + int(groups.get("minutes") or 0)
                )

            claims.append({
                "claim_id": f"DUR-{section_name.upper()}",
                "source_section": section_name,
                "source_pages": section.get(
                    "source_pages", []
                ),
                "reported_duration_minutes": duration,
                "original_statement": sentence.strip(),
                "verification_status": "unverified",
            })

            break

    return claims


def detect_timing_discrepancies(
    chronology: dict,
    section_result: dict,
) -> dict:
    """Compare reported durations against chronology events."""

    events = chronology.get("events", [])

    alarm = next(
        (
            event
            for event in events
            if "hot spot alarm" in normalize_description(event)
        ),
        None,
    )

    if alarm is None:
        return {
            "status": "insufficient_chronology",
            "message": "Hot spot alarm event not identified.",
            "discrepancies": [],
        }

    instruction = find_event_after(
        events,
        alarm,
        ("instruction", "cut-off"),
    )

    actual_cutoff = find_event_after(
        events,
        alarm,
        ("slurry cut-off", "reactor pressure"),
    )

    if instruction is None or actual_cutoff is None:
        return {
            "status": "insufficient_chronology",
            "message": (
                "Could not identify both the instruction "
                "and actual slurry cut-off after the alarm."
            ),
            "discrepancies": [],
        }

    alarm_to_instruction = minutes_between(
        alarm,
        instruction,
    )

    alarm_to_cutoff = minutes_between(
        alarm,
        actual_cutoff,
    )

    timeline = {
        "alarm": alarm,
        "instruction_to_cut_off": instruction,
        "actual_slurry_cutoff": actual_cutoff,
        "alarm_to_instruction_minutes": alarm_to_instruction,
        "alarm_to_actual_cutoff_minutes": alarm_to_cutoff,
    }

    sections = section_result.get("sections", {})
    claims = extract_duration_claims(sections)

    discrepancies = []

    for claim in claims:
        reported = claim["reported_duration_minutes"]

        difference = (
            reported - alarm_to_cutoff
            if alarm_to_cutoff is not None
            else None
        )

        if difference is not None and difference != 0:
            discrepancies.append({
                "discrepancy_id": (
                    f"DISC-{len(discrepancies) + 1:03d}"
                ),
                "discrepancy_type": "TIMING_VARIANCE",
                "source_section": claim["source_section"],
                "source_pages": claim["source_pages"],
                "reported_duration_minutes": reported,
                "chronology_duration_minutes": alarm_to_cutoff,
                "difference_minutes": difference,
                "original_statement": claim[
                    "original_statement"
                ],
                "reference_events": [
                    alarm["event_id"],
                    actual_cutoff["event_id"],
                ],
                "review_status": "pending_human_review",
                "automatic_correction": False,
            })

    return {
        "status": "completed",
        "comparison_basis": (
            "Alarm event to actual slurry cut-off event, "
            "using full calendar dates and times."
        ),
        "timeline_calculations": timeline,
        "source_duration_claims": claims,
        "discrepancies": discrepancies,
        "discrepancy_count": len(discrepancies),
        "human_review_required": True,
        "automatic_correction": False,
    }
