
from dataclasses import dataclass, field


@dataclass
class ReportProfile:
    profile_id: str
    profile_name: str
    supported_formats: list[str] = field(
        default_factory=lambda: ["pdf", "docx"]
    )

    section_aliases: dict[str, list[str]] = field(
        default_factory=dict
    )


G7_INCIDENT_REPORT_PROFILE = ReportProfile(
    profile_id="g7_investigation_v1",
    profile_name="Standard Incident Investigation Final Report",

    section_aliases={
        "incident_identity": [
            "Incident Title",
            "Incident Date/Time",
            "Incident ID",
            "Site",
            "District Area",
        ],

        "incident_description": [
            "Incident Description",
        ],

        "severity": [
            "Actual Severity Ranking",
            "Potential Severity Ranking",
            "Final Severity Rating",
        ],

        "equipment_details": [
            "Equipment / Functional Location and Failure Details",
        ],

        "incident_summary": [
            "Incident Summary",
            "Summary",
        ],

        "chronology": [
            "Sequence of Events",
        ],

        "field_observations": [
            "Field Observation",
        ],

        "interview_findings": [
            "Interview Findings",
        ],

        "technical_analysis": [
            "Analysis",
        ],

        "root_cause_analysis": [
            "Investigation Conclusion",
            "Conclusion of Analysis",
        ],

        "oms_failures": [
            "OMS Elements/Sub Elements Failure",
        ],

        "recommendations": [
            "Recommendations",
        ],

        "attachments": [
            "Attachments",
        ],

        "investigation_team": [
            "Investigation Team",
        ],
    },
)


REPORT_PROFILES = {
    G7_INCIDENT_REPORT_PROFILE.profile_id:
        G7_INCIDENT_REPORT_PROFILE
}


def get_report_profile(profile_id: str) -> ReportProfile:
    if profile_id not in REPORT_PROFILES:
        raise ValueError(
            f"Unknown incident report profile: {profile_id}"
        )

    return REPORT_PROFILES[profile_id]


import re


def normalize_heading(value: str) -> str:
    """Normalize a heading for reliable comparison."""

    value = value.replace("\u00a0", " ")
    value = re.sub(r"\s+", " ", value)
    value = value.strip()

    # Remove common numbering such as 1., 1.2, or 1)
    value = re.sub(
        r"^\d+(?:\.\d+)*[.)]?\s*",
        "",
        value
    )

    return value.casefold().strip()


def match_report_heading(
    line: str,
    profile: ReportProfile
) -> tuple[str, str] | None:
    """
    Return (canonical_section, heading_text) when a line
    matches a configured report heading.

    Matching is limited to a complete heading or a heading
    followed by a recognized separator. This prevents
    'Analysis' from matching 'Conclusion of Analysis'.
    """

    cleaned_line = line.strip()

    if not cleaned_line:
        return None

    normalized_line = normalize_heading(cleaned_line)

    # Check longer aliases first.
    aliases = []

    for section_name, section_aliases in profile.section_aliases.items():
        for alias in section_aliases:
            aliases.append((section_name, alias))

    aliases.sort(
        key=lambda item: len(normalize_heading(item[1])),
        reverse=True
    )

    for section_name, alias in aliases:
        normalized_alias = normalize_heading(alias)

        if normalized_line == normalized_alias:
            return section_name, cleaned_line

        # Allow values following a heading, e.g.
        # "Incident Title: Gasifier hot spot"
        # but not arbitrary text beginning with the alias.
        if normalized_line.startswith(normalized_alias):
            remainder = normalized_line[len(normalized_alias):]

            if remainder.startswith((":", "-", "–", "—", "|")):
                return section_name, cleaned_line

    return None


def parse_report_sections(
    pages: list[dict],
    profile: ReportProfile
) -> dict:
    """
    Identify configured sections in page-level extracted text.

    Expected input:
        [
            {"page_number": 1, "text": "..."},
            {"page_number": 2, "text": "..."}
        ]

    Original extracted wording is preserved.
    No missing content is generated or inferred.
    """

    detected_headings = []
    all_lines = []

    for page in pages:
        page_number = page.get("page_number")
        page_text = page.get("text", "")

        if not isinstance(page_number, int):
            continue

        if not isinstance(page_text, str):
            continue

        for line_number, line in enumerate(
            page_text.splitlines(),
            start=1
        ):
            all_lines.append({
                "page_number": page_number,
                "line_number": line_number,
                "text": line
            })

    # Identify heading positions.
    for index, line_data in enumerate(all_lines):
        match = match_report_heading(
            line_data["text"],
            profile
        )

        if match:
            section_name, heading_text = match

            detected_headings.append({
                "section_name": section_name,
                "heading_text": heading_text,
                "page_number": line_data["page_number"],
                "line_number": line_data["line_number"],
                "line_index": index
            })

    sections = {}

    # Extract content between each recognized heading
    # and the next recognized heading.
    for heading_index, heading in enumerate(detected_headings):
        start_index = heading["line_index"] + 1

        if heading_index + 1 < len(detected_headings):
            end_index = detected_headings[
                heading_index + 1
            ]["line_index"]
        else:
            end_index = len(all_lines)

        content_lines = [
            item["text"]
            for item in all_lines[start_index:end_index]
        ]

        content = "\n".join(content_lines).strip()

        section_name = heading["section_name"]

        if section_name not in sections:
            sections[section_name] = {
                "content": "",
                "source_pages": [],
                "headings": []
            }

        if content:
            if sections[section_name]["content"]:
                sections[section_name]["content"] += "\n\n"

            sections[section_name]["content"] += content

        if heading["page_number"] not in sections[
            section_name
        ]["source_pages"]:
            sections[section_name]["source_pages"].append(
                heading["page_number"]
            )

        sections[section_name]["headings"].append({
            "heading_text": heading["heading_text"],
            "page_number": heading["page_number"],
            "line_number": heading["line_number"]
        })

    configured_sections = list(profile.section_aliases.keys())

    detected_sections = list(sections.keys())

    missing_sections = [
        name
        for name in configured_sections
        if name not in sections
    ]

    return {
        "profile_id": profile.profile_id,
        "profile_name": profile.profile_name,
        "detected_section_count": len(detected_sections),
        "configured_section_count": len(configured_sections),
        "detected_sections": detected_sections,
        "missing_sections": missing_sections,
        "sections": sections,
        "heading_matches": detected_headings
    }

