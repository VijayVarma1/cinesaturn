import json

import pytest

from app.workflows.registry import WorkflowRegistryError, list_workflows, load_workflows
from app.workflows.stages import CORE_DOMAIN, STAGE_CATALOGUE


def test_all_definitions_load():
    ids = {w.id for w in list_workflows()}
    assert {"ai_filmmaking", "industrial_safety_lfi", "product_explainer"} <= ids


def test_planned_workflows_can_be_hidden(monkeypatch):
    import app.workflows.registry as registry

    real = registry._registry()
    planned = real["product_explainer"].model_copy(update={"id": "future_workflow", "status": "planned"})
    monkeypatch.setattr(registry, "_registry", lambda: {**real, "future_workflow": planned})
    active = {w.id for w in list_workflows(include_planned=False)}
    assert "future_workflow" not in active
    assert {"ai_filmmaking", "product_explainer"} <= active


def test_lfi_workflow_keeps_human_verification_gates():
    lfi = next(w for w in list_workflows() if w.id == "industrial_safety_lfi")
    gates = {s.key: s.requires_approval for s in lfi.stages}
    assert gates["evidence_verification"] is True
    assert gates["discrepancy_review"] is True
    assert gates["factual_review"] is True
    keys = [s.key for s in lfi.stages]
    assert keys.index("evidence_verification") < keys.index("learning_narrative") < keys.index("screenplay")


def test_lfi_reuses_shared_engine_stages():
    lfi = next(w for w in list_workflows() if w.id == "industrial_safety_lfi")
    shared = {s.key for s in lfi.stages if STAGE_CATALOGUE[s.key].domain == CORE_DOMAIN}
    assert {"screenplay", "storyboard", "image_generation", "video_generation",
            "audio_production", "editing", "final_export"} <= shared


def test_non_lfi_workflows_contain_no_lfi_stages():
    for workflow in list_workflows():
        if workflow.domain == CORE_DOMAIN:
            assert all(STAGE_CATALOGUE[s.key].domain == CORE_DOMAIN for s in workflow.stages), workflow.id


def _write(tmp_path, data):
    (tmp_path / f"{data['id']}.json").write_text(json.dumps(data), encoding="utf-8")


BASE = {
    "id": "custom", "name": "Custom", "category": "Test", "description": "x",
    "stages": [{"key": "creative_brief"}],
}


def test_rejects_domain_stage_in_core_workflow(tmp_path):
    _write(tmp_path, {**BASE, "stages": [{"key": "evidence_verification"}]})
    with pytest.raises(WorkflowRegistryError, match="belongs to domain"):
        load_workflows(tmp_path)


def test_rejects_unknown_stage(tmp_path):
    _write(tmp_path, {**BASE, "stages": [{"key": "teleportation"}]})
    with pytest.raises(WorkflowRegistryError, match="unknown stage"):
        load_workflows(tmp_path)


def test_rejects_duplicate_stage(tmp_path):
    _write(tmp_path, {**BASE, "stages": [{"key": "screenplay"}, {"key": "screenplay"}]})
    with pytest.raises(WorkflowRegistryError, match="more than once"):
        load_workflows(tmp_path)


def test_file_name_must_match_id(tmp_path):
    (tmp_path / "other.json").write_text(json.dumps(BASE), encoding="utf-8")
    with pytest.raises(WorkflowRegistryError, match="must match"):
        load_workflows(tmp_path)


def test_new_workflow_needs_only_configuration(tmp_path):
    _write(tmp_path, {**BASE, "stages": [{"key": "creative_brief", "requires_approval": True},
                                         {"key": "screenplay"}, {"key": "final_export"}]})
    loaded = load_workflows(tmp_path)
    assert loaded["custom"].stages[0].requires_approval is True
