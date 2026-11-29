"""Phase 11.8: yes/no checks on AI output, approved extra prompt rules, and the overnight prompt-tuning loop."""

import json

import pytest

from app.quality import checks
from tests.test_images_gpu import engines  # noqa: F401  (fixture)


@pytest.mark.parametrize("text,flagged", [
    ("Screen fades to black.", True),
    ("Dissolve to the next scene", True),
    ("CUT TO:", True),
    ("The keeper climbs the spiral stairs, lantern in hand, as the storm rattles the windows", False),
    ("A wide shot of the harbour at dawn; the picture slowly fades in from black over the fishing boats", False),
    ("Transition to the lighthouse", True),
])
def test_transitions_are_not_pictures(text, flagged):
    assert bool(checks.not_a_picture(text)) is flagged


def test_identity_and_shot_problems():
    ids = [{"kind": "character", "name": "Keeper", "attributes": {"presentation": "man", "age": "late 70s"}},
           {"kind": "character", "name": "Apprentice", "attributes": {"presentation": "", "age": ""}},
           {"kind": "character", "name": "Gull", "attributes": {"presentation": "non_human", "age": ""}},
           {"kind": "location", "name": "Lamp room", "attributes": {}}]
    assert checks.identity_problems(ids) == ["Apprentice: no presentation (man, woman, boy, girl, non_human or other)",
                                             "Apprentice: no age"]
    scenes = [{"number": 1, "shots": [{"shot_type": "wide", "description": "Screen fades to black."},
                                      {"shot_type": "text_card", "description": "Fade to title"},
                                      {"shot_type": "close_up", "description": "The keeper's weathered hands on the rail"}]}]
    assert len(checks.shot_problems(scenes)) == 1
    rows = checks.as_checks(ids, scenes, {"lines": [{"line_key": "1-2", "speaker": "Keeper", "mode": "lipsync",
                                                     "shot_id": None, "reason": "no shot shows the speaker"}]})
    assert [r["passed"] for r in rows] == [False, False, False] and checks.score(rows) == 0


def test_quality_checks_endpoint(client, make_project, engines):  # noqa: F811
    from tests.test_editing import project_with_images

    assert client.get("/api/projects/999999/quality-checks").status_code == 404
    pid, _ = project_with_images(client, make_project, "Quality", approve=False)
    r = client.get(f"/api/projects/{pid}/quality-checks").json()
    assert {c["check"] for c in r["checks"]} >= {"every character has a presentation and an age",
                                                 "every shot describes a picture, not a transition"}
    assert 0 <= r["score"] <= 1 and r["storyboard_version"]


def test_approved_extra_rules_reach_the_prompts(tmp_path, monkeypatch):
    from app.quality import prompt_rules
    from app.workflows.registry import list_workflows

    (tmp_path / "prompt_rules.json").write_text(json.dumps({
        "director": ["Always name the season."], "screenplay": ["Keep every line under 12 words."],
        "storyboard": ["x" * 999], "unknown": ["ignored"]}), encoding="utf-8")
    monkeypatch.setattr(prompt_rules, "CONFIG_DIR", tmp_path)
    rules = prompt_rules.load()
    assert set(rules) == {"director", "screenplay", "storyboard"} and len(rules["storyboard"][0]) == 300
    from app.director.prompts import system_prompt as director
    from app.screenplay.prompts import system_prompt as screenwriter
    workflow = list_workflows(include_planned=False)[0]
    assert "Always name the season." in director(workflow)
    assert "Keep every line under 12 words." in screenwriter(workflow)
    (tmp_path / "prompt_rules.json").write_text("{ broken", encoding="utf-8")
    assert prompt_rules.load() == {}                       # a bad file never breaks production


def test_tuning_keeps_only_rules_that_raise_the_score(tmp_path, monkeypatch):
    from app.quality import prompt_rules
    from tools.prompt_tuning import tune

    monkeypatch.setattr(prompt_rules, "CONFIG_DIR", tmp_path)          # no approved rules yet
    monkeypatch.setattr(tune, "load_rules", prompt_rules.load)
    proposals = iter(["Mention the weather.", "Describe only what is visible; never write a transition as a shot."])

    def generate(task, system, prompt, schema, options=None):
        if "diagnosis" in json.dumps(schema):
            return {"diagnosis": "shots name effects", "rule": next(proposals)}
        good = "never write a transition" in prompt
        return {"shots": [{"shot_type": "wide", "description": "The keeper lights the lamp at dusk"
                           if good else "Screen fades to black."}]}

    cases = [{"job_id": f"j{i}", "system": "s", "prompt": "plan the scene", "json_schema": {"type": "object"}}
             for i in range(3)]
    report = tune.tune("storyboard", cases, rounds=4, generate=generate, log=lambda *_: None)
    assert report["baseline"] == 0 and report["final"] == 1.0
    assert report["proposed_rules"] == ["Describe only what is visible; never write a transition as a shot."]
    assert report["rejected"][0]["rule"] == "Mention the weather."
    folder = tune.write_report(report, tmp_path / "out")
    md = (folder / "proposal.md").read_text(encoding="utf-8")
    assert "Nothing has been changed" in md and "never write a transition" in md
    assert not (tmp_path / "prompt_rules.json").exists()               # proposals are never applied
