"""
Guards the retained Industrial Safety LFI baseline. These tests fail if
structured_findings.py is replaced by a shorter or reduced version.
"""

import inspect as pyinspect
from pathlib import Path

from app.services import structured_findings

REQUIRED_FUNCTIONS = [
    "map_rca_classifications",
    "extract_narrative_conclusion",
    "extract_formal_root_causes",
    "extract_contributing_factors",
    "extract_oms_failures",
    "extract_recommendations",
    "extract_structured_findings",
]


def test_structured_findings_version():
    assert structured_findings.STRUCTURED_FINDINGS_VERSION == "0.2.0"


def test_structured_findings_function_parity():
    for name in REQUIRED_FUNCTIONS:
        assert callable(getattr(structured_findings, name, None)), f"missing {name}()"


def test_structured_findings_not_shortened():
    source = Path(pyinspect.getfile(structured_findings)).read_text(encoding="utf-8")
    assert len(source.splitlines()) >= 531


def test_structured_findings_handles_empty_input():
    result = structured_findings.extract_structured_findings({})
    assert result["structured_findings_version"] == "0.2.0"


def test_lfi_modules_import():
    from app.services import (  # noqa: F401
        discrepancy_engine,
        document_ingestion,
        incident_fields,
        incident_findings,
        incident_report_parser,
        incident_report_pipeline,
    )
