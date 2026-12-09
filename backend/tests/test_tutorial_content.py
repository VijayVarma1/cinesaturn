"""The in-app tutorial's lesson registry matches the product and the written user guide."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONTENT = ROOT / "frontend" / "src" / "tutorial" / "content.json"
DEFINITIONS = ROOT / "backend" / "app" / "workflows" / "definitions"
NAV = ["dashboard", "workflows", "projects", "ai-director", "screenplay", "storyboard", "images", "video", "audio",
       "voice", "editing", "assets", "production", "settings"]


def _content() -> dict:
    return json.loads(CONTENT.read_text(encoding="utf-8"))


def test_every_navigation_module_has_a_lesson_in_order():
    lessons = _content()["modules"]
    assert [l["nav"] for l in lessons if l["nav"]] == NAV
    assert len({l["id"] for l in lessons}) == len(lessons)
    assert [l["number"] for l in lessons] == list(range(len(lessons)))


def test_workflow_guidance_covers_every_installed_workflow():
    installed = {p.stem for p in DEFINITIONS.glob("*.json")}
    assert set(_content()["workflow_guidance"]) == installed
    assert len(installed) == 8


def test_example_project_uses_a_real_workflow_and_valid_brief_options():
    content = _content()
    ex = content["example"]
    definition = json.loads((DEFINITIONS / f"{ex['workflow_id']}.json").read_text(encoding="utf-8"))
    assert definition["name"] == ex["workflow"]
    labels = json.dumps(definition)
    for value in ("Short story", "Adults", "Cinematic realism", "16:9"):
        assert value in labels, value


def test_quick_reference_points_at_real_steps():
    content = _content()
    lessons = {l["id"]: l for l in content["modules"]}
    for f in content["faq"]:
        assert f["step"] < len(lessons[f["lesson"]]["steps"]), f["q"]


def test_written_module_guide_is_generated_from_the_registry():
    spec = importlib.util.spec_from_file_location("export_tutorial_docs", ROOT / "scripts" / "release" / "export_tutorial_docs.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    expected = module.render(_content())
    current = (ROOT / "docs" / "user-guide" / "MODULES.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert current == expected, "run scripts/release/export_tutorial_docs.py"
