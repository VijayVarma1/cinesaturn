"""The in-app tutorial's lesson registry matches the product and the written user guide."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONTENT = ROOT / "frontend" / "src" / "tutorial" / "content.json"
DEFINITIONS = ROOT / "backend" / "app" / "workflows" / "definitions"
# the sidebar, top to bottom (frontend/src/App.tsx); "lfi" appears once an Industrial Safety LFI project exists
NAV = ["dashboard", "projects", "workflows", "ai-director", "screenplay", "storyboard", "images", "video", "audio",
       "voice", "editing", "posters", "assets", "production", "lfi", "settings"]
APP = ROOT / "frontend" / "src" / "App.tsx"


def _content() -> dict:
    return json.loads(CONTENT.read_text(encoding="utf-8"))


def test_every_sidebar_item_has_a_reference_lesson_in_sidebar_order():
    lessons = _content()["modules"]
    assert [l["nav"] for l in lessons if l["group"] == "pane"] == NAV
    assert len({l["id"] for l in lessons}) == len(lessons)
    assert [l["number"] for l in lessons] == list(range(len(lessons)))
    app = APP.read_text(encoding="utf-8")
    order = [app.index(f'data-tutorial="nav-{n}"') for n in NAV]
    assert order == sorted(order), "the sidebar order changed: update the tutorial"


def test_learning_path_follows_the_production_lifecycle():
    path = [l for l in _content()["modules"] if l["group"] == "path"]
    assert len(path) == 19
    assert [l["title"].split(" —")[0] for l in path] == [f"Module {i}" for i in range(1, 20)]
    assert [l["nav"] for l in path][:3] == ["dashboard", "workflows", "workflows"]


def test_diagrams_charts_and_links_are_real():
    content = _content()
    pages = set(NAV) | {"theme"}   # "theme" opens the Theme & Colour Palette Studio
    for l in content["modules"]:
        for s in l["steps"]:
            assert s.get("diagram") is None or s["diagram"] in content["diagrams"]
            assert s.get("chart") is None or s["chart"] in content["charts"]
            assert all(x["page"] in pages for x in s.get("links", []))
    for key, c in content["charts"].items():
        assert all(len(s["values"]) == len(c["categories"]) for s in c["series"]), key
        assert c["unit"] and c["conditions"] and c["source"], key
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    assert content["app_version"] == version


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


def test_written_tutorial_and_diagrams_are_generated_from_the_registry():
    spec = importlib.util.spec_from_file_location("export_tutorial_docs", ROOT / "scripts" / "release" / "export_tutorial_docs.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for path, expected in module.render(_content()).items():
        current = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        assert current == expected, f"{path.name}: run scripts/release/export_tutorial_docs.py"
