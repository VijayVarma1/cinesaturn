import re
from datetime import datetime
from hashlib import sha1
from typing import Any


STRUCTURED_FINDINGS_VERSION = "0.2.0"


def _id(prefix: str, text: str) -> str:
    digest = sha1(text.encode("utf-8")).hexdigest()[:10].upper()
    return f"{prefix}-{digest}"


def _section(sections: dict, name: str) -> dict:
    return sections.get(name, {}) or {}


def _text(sections: dict, name: str) -> str:
    return _section(sections, name).get("content", "") or ""


def _pages(sections: dict, name: str) -> list[int]:
    return _section(sections, name).get("source_pages", []) or []


def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def _record(
    prefix: str,
    category: str,
    original_text: str,
    source_section: str,
    source_pages: list[int],
    **fields,
) -> dict:
    return {
        "record_id": _id(prefix, original_text),
        "record_category": category,
        "original_text": _clean(original_text),
        "source_section": source_section,
        "source_pages": source_pages,
        "verification_status": "unverified",
        "review_required": True,
        **fields,
    }


def map_rca_classifications(code_pairs: list[dict]) -> dict:
    """
    Provisional mapping for the observed RCA code sequence.

    The source sequence is expected to contain:
      REAMC... followed by its cause code,
      REAMD... followed by its damage code,
      MSVE... followed by its part code.

    Unmatched codes are retained. This mapping must be validated
    against the source report's table headings before production use.
    """

    result = {
        "cause_group": None,
        "cause_code": None,
        "damage_group": None,
        "damage_code": None,
        "part_group": None,
        "part_code": None,
        "unmapped_codes": [],
        "mapping_basis": "provisional_prefix_and_sequence",
        "mapping_requires_source_validation": True,
    }

    pairs = [
        (str(item.get("code", "")).strip(),
         _clean(str(item.get("description", ""))))
        for item in code_pairs
        if item.get("code")
    ]

    definitions = [
        ("REAMC", "cause_group", "cause_code"),
        ("REAMD", "damage_group", "damage_code"),
        ("MSVE", "part_group", "part_code"),
    ]

    consumed: set[int] = set()

    for prefix, group_key, code_key in definitions:
        for index, (code, description) in enumerate(pairs):
            if index in consumed or not code.upper().startswith(prefix):
                continue

            result[group_key] = {
                "code": code,
                "description": description,
            }
            consumed.add(index)

            # Pair only with the immediately following code, and only
            # when that code is not another group marker.
            next_index = index + 1
            if next_index < len(pairs):
                next_code, next_description = pairs[next_index]
                is_next_group = any(
                    next_code.upper().startswith(group_prefix)
                    for group_prefix, _, _ in definitions
                )
                if next_index not in consumed and not is_next_group:
                    result[code_key] = {
                        "code": next_code,
                        "description": next_description,
                    }
                    consumed.add(next_index)
            break

    result["unmapped_codes"] = [
        {"code": code, "description": description}
        for index, (code, description) in enumerate(pairs)
        if index not in consumed
    ]

    return result


def extract_narrative_conclusion(sections: dict) -> dict:
    """
    Keep narrative investigation conclusion separate from formal RCA
    classifications. The current G7 parser combines the narrative and
    formal RCA table under root_cause_analysis, so extract the text
    preceding the formal table boundary.
    """

    raw = _text(sections, "root_cause_analysis")
    if not raw:
        return {"records": [], "status": "not_found"}

    formal_start = re.search(
        r"Root Cause Category\s+Root Cause\s+Cause Group",
        raw,
        re.IGNORECASE,
    )

    narrative = raw[:formal_start.start()] if formal_start else raw

    # Remove known report page furniture without inventing a conclusion.
    narrative = re.sub(
        r"Incident ID\s*/\s*Safety District:.*",
        "",
        narrative,
        flags=re.IGNORECASE,
    )
    narrative = re.sub(
        r"Incident Investigation Final Report\s+Page\s+\d+\s+of\s+\d+",
        "",
        narrative,
        flags=re.IGNORECASE,
    )
    narrative = re.sub(
        r"^\s*(?:Investigation Conclusion|Conclusion of Analysis)\s*$",
        "",
        narrative,
        flags=re.IGNORECASE | re.MULTILINE,
    )

    narrative = _clean(narrative)

    # Reject obvious page-header-only extraction.
    if not narrative or narrative.lower() in {
        "incident investigation report",
        "incident investigation final report",
    }:
        return {
            "records": [],
            "status": "narrative_conclusion_not_identified",
            "message": (
                "No substantive narrative conclusion was identified "
                "before the formal RCA table boundary."
            ),
        }

    record = _record(
        "NARR",
        "narrative_investigation_conclusion",
        narrative,
        "Investigation Conclusion",
        _pages(sections, "root_cause_analysis"),
        conclusion_text=narrative,
        extraction_method="heading_boundary_and_source_text",
    )

    return {"records": [record], "status": "extracted"}


def extract_formal_root_causes(sections: dict) -> dict:
    raw = _text(sections, "root_cause_analysis")

    table_match = re.search(
        r"Root Cause Category\s+Root Cause\s+Cause Group",
        raw,
        re.IGNORECASE,
    )

    if not table_match:
        return {
            "records": [],
            "status": "formal_rca_table_not_found",
            "record_count": 0,
        }

    table_text = raw[table_match.start():]

    anchors = list(re.finditer(
        r"\b(Latent|Physical|Human|Organizational|Procedural)"
        r"\s+(\d+)\b",
        table_text,
        re.IGNORECASE,
    ))

    records = []

    for index, anchor in enumerate(anchors):
        start = anchor.start()
        end = (
            anchors[index + 1].start()
            if index + 1 < len(anchors)
            else len(table_text)
        )

        row = _clean(table_text[start:end])
        row_category_end = len(anchor.group(0))

        first_code = re.search(
            r"\bREAMC\d+\s*-",
            row,
            re.IGNORECASE,
        )

        description_part = (
            row[row_category_end:first_code.start()]
            if first_code
            else row[row_category_end:]
        )
        description = _clean(description_part)

        code_values = re.findall(
            r"\b([A-Z]{3,}\d{0,4})\s*-\s*"
            r"([A-Z0-9][A-Z0-9 /&-]*?)"
            r"(?=\s+[A-Z]{3,}\d{0,4}\s*-|$)",
            row,
            re.IGNORECASE,
        )

        code_pairs = [
            (code.upper(), _clean(label))
            for code, label in code_values
        ]

        classification_pairs = [
            {"code": code, "description": label}
            for code, label in code_pairs
        ]

        classification_mapping = map_rca_classifications(
            classification_pairs
        )

        records.append(_record(
            "RCA",
            "formal_root_cause",
            row,
            "Conclusion of Analysis",
            _pages(sections, "root_cause_analysis"),
            root_cause_category=anchor.group(1).title(),
            sequence_number=int(anchor.group(2)),
            root_cause_description=description,
            all_classification_codes=dict(code_pairs),
            classification_code_pairs=classification_pairs,
            classification_mapping=classification_mapping,
            raw_row=row,
        ))

    return {
        "records": records,
        "status": "extracted" if records else "no_rows_extracted",
        "record_count": len(records),
    }


def extract_contributing_factors(sections: dict) -> dict:
    raw = _text(sections, "technical_analysis")
    if not raw:
        return {"records": [], "status": "not_found", "record_count": 0}

    marker = re.search(
        r"The contributing causes of the ash deposition were determined to be:",
        raw,
        re.IGNORECASE,
    )

    if not marker:
        return {
            "records": [],
            "status": "no_explicit_contributing_cause_list",
            "record_count": 0,
        }

    cause_text = raw[marker.end():]

    # Stop before a subsequent report section or page furniture if present.
    stop = re.search(
        r"\b(?:Investigation Conclusion|Conclusion of Analysis|"
        r"OMS Elements/Sub Elements Failure|Recommendations)\b",
        cause_text,
        re.IGNORECASE,
    )
    if stop:
        cause_text = cause_text[:stop.start()]

    matches = list(re.finditer(
        r"(?m)^\s*(\d+)\)\s*",
        cause_text,
    ))

    records = []

    for index, match in enumerate(matches):
        start = match.start()
        end = (
            matches[index + 1].start()
            if index + 1 < len(matches)
            else len(cause_text)
        )

        block = _clean(cause_text[start:end])
        number = int(match.group(1))
        body = _clean(re.sub(r"^\d+\)\s*", "", block))

        # Capture lettered sub-factors without swallowing the next
        # numbered factor. The source block is retained in full.
        sub_matches = list(re.finditer(
            r"(?<!\w)([a-z])\)\s*",
            body,
            re.IGNORECASE,
        ))

        description = body
        sub_factors = []

        if sub_matches:
            description = _clean(body[:sub_matches[0].start()])
            for sub_index, sub_match in enumerate(sub_matches):
                sub_start = sub_match.end()
                sub_end = (
                    sub_matches[sub_index + 1].start()
                    if sub_index + 1 < len(sub_matches)
                    else len(body)
                )
                sub_description = _clean(body[sub_start:sub_end])
                if sub_description:
                    sub_factors.append({
                        "label": sub_match.group(1).lower(),
                        "description": sub_description,
                    })

        records.append(_record(
            "CONTRIB",
            "contributing_factor",
            block,
            "Analysis",
            _pages(sections, "technical_analysis"),
            sequence_number=number,
            description=description or body,
            sub_factors=sub_factors,
        ))

    return {
        "records": records,
        "status": "extracted" if records else "no_records",
        "record_count": len(records),
    }


def extract_oms_failures(sections: dict) -> dict:
    raw = _text(sections, "oms_failures")
    if not raw:
        return {"records": [], "status": "not_found", "record_count": 0}

    # Match the common OMS table row structure:
    # contributing factor | element number/name |
    # sub-element number/name | priority.
    pattern = re.compile(
        r"(?P<factor>.*?)\s+"
        r"(?P<element>\d+\.\s*[A-Za-z][A-Za-z &/-]*?)\s+"
        r"(?P<sub_element>\d+\.\d+\s+[A-Za-z][A-Za-z &/-]*?)\s+"
        r"(?P<priority>0[1-9])(?=\s|$)",
        re.IGNORECASE,
    )

    records = []

    for match in pattern.finditer(raw):
        factor = _clean(match.group("factor"))

        if "contributing factor" in factor.lower():
            continue

        records.append(_record(
            "OMS",
            "oms_failure",
            match.group(0),
            "OMS Elements/Sub Elements Failure",
            _pages(sections, "oms_failures"),
            contributing_factor=factor,
            oms_element=_clean(match.group("element")),
            oms_sub_element=_clean(match.group("sub_element")),
            priority=int(match.group("priority")),
        ))

    return {
        "records": records,
        "status": "extracted" if records else "manual_table_review_required",
        "record_count": len(records),
    }


def extract_recommendations(sections: dict) -> dict:
    raw = _text(sections, "recommendations")
    if not raw:
        return {"records": [], "status": "not_found", "record_count": 0}

    # Split candidate rows using source target dates. Preserve raw row
    # text; do not infer owner, discipline, or action from table layout.
    date_pattern = re.compile(r"\b\d{2}-\d{2}-\d{4}\b")
    dates = list(date_pattern.finditer(raw))

    records = []

    for index, date_match in enumerate(dates):
        previous_end = dates[index - 1].end() if index > 0 else 0
        preceding = raw[previous_end:date_match.start()]

        serial_matches = list(re.finditer(
            r"(?m)^\s*(\d+)\s*$",
            preceding,
        ))

        if not serial_matches:
            continue

        serial_match = serial_matches[-1]
        row_start = previous_end + serial_match.start()
        row_text = _clean(raw[row_start:date_match.end()])
        serial = int(serial_match.group(1))

        target_date_text = date_match.group(0)
        try:
            target_date = datetime.strptime(
                target_date_text, "%d-%m-%Y"
            ).date().isoformat()
        except ValueError:
            target_date = None

        factor_match = re.search(
            r"\b(Latent|Physical|Human|Organizational|Procedural)"
            r"\s+(\d+)\b",
            row_text,
            re.IGNORECASE,
        )

        factor_category = (
            factor_match.group(1).title()
            if factor_match else None
        )
        factor_number = (
            int(factor_match.group(2))
            if factor_match else None
        )

        records.append(_record(
            "REC",
            "recommendation",
            row_text,
            "Recommendations",
            _pages(sections, "recommendations"),
            sequence_number=serial,
            contributing_factor_category=factor_category,
            contributing_factor_number=factor_number,
            target_date=target_date,
            target_date_source_text=target_date_text,
            responsible_person=None,
            discipline=None,
            description=None,
            extraction_note=(
                "Raw row retained. Description, discipline and "
                "responsible person require table-aware validation."
            ),
        ))

    return {
        "records": records,
        "status": "extracted" if records else "manual_table_review_required",
        "record_count": len(records),
    }


def extract_structured_findings(sections: dict) -> dict:
    narrative = extract_narrative_conclusion(sections)
    root_causes = extract_formal_root_causes(sections)
    contributing = extract_contributing_factors(sections)
    oms = extract_oms_failures(sections)
    recommendations = extract_recommendations(sections)

    return {
        "structured_findings_version": STRUCTURED_FINDINGS_VERSION,
        "narrative_conclusions": narrative,
        "formal_root_causes": root_causes,
        "contributing_factors": contributing,
        "oms_failures": oms,
        "recommendations": recommendations,
        "review_required": True,
        "automatic_source_correction": False,
        "interpretation_note": (
            "Structured records are extraction candidates only. "
            "Source wording is retained. No finding is approved "
            "or automatically corrected. RCA classification mapping "
            "is provisional until checked against source table headings."
        ),
    }
