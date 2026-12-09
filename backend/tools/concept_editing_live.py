"""
Live acceptance of AI Director concept editing against the real local text model (Qwen3 14B through Ollama).

Runs the acceptance scenario end to end in a fresh, isolated database and data folder under
backend/data/test_output/concepts/<run>/ - it never opens the studio's own database or projects:

  generate 3 concepts -> edit C1 (title, narrative, tone, visual style) = v2 -> Improve with AI (ending) = proposed v3
  -> accept -> compare v1/v2/v3 -> approve v3 -> generate the production plan -> check the plan was made from v3
  -> regenerate C2 and check C1 and C3 are unchanged -> restart the app and check every version is still there.

    python -s tools/concept_editing_live.py        (from backend/, with Ollama running and qwen3:14b installed)

Writes report.json and REPORT.md in the run folder; exit code 0 only if every check passed.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
RUN = BACKEND / "data" / "test_output" / "concepts" / datetime.now().strftime("run_%Y%m%d_%H%M%S")
RUN.mkdir(parents=True, exist_ok=True)
os.environ["CINEFORGE_DATABASE_URL"] = f"sqlite:///{(RUN / 'acceptance.db').as_posix()}"
os.environ["CINEFORGE_BACKUP_DIR"] = str(RUN / "backups")
os.environ["CINEFORGE_DATA_DIR"] = str(RUN / "data")
os.environ["CINEFORGE_COMFYUI_AUTOSTART"] = "0"
sys.path.insert(0, str(BACKEND))

from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402

BRIEF = {
    "story_idea": ("An oil refinery at sunrise, celebrating engineering excellence and the people who keep industrial "
                   "operations running."),
    "form": "Short story",
    "audience": "Adults",
    "themes": ["engineering excellence", "the people behind industry", "dawn"],
    "visual_style": "Cinematic realism",
    "duration": "3 minutes",
    "aspect_ratio": "16:9",
    "language": "English",
}

checks: list[dict] = []
timings: dict[str, float] = {}
log: list[str] = []


def note(text: str) -> None:
    line = f"{datetime.now():%H:%M:%S} {text}"
    log.append(line)
    print(line, flush=True)


def check(name: str, ok: bool, detail: str = "") -> bool:
    checks.append({"check": name, "passed": bool(ok), "detail": detail})
    note(("PASS " if ok else "FAIL ") + name + (f" - {detail}" if detail else ""))
    return ok


def ok(response, what: str):
    if response.status_code >= 400:
        raise RuntimeError(f"{what}: HTTP {response.status_code} {response.text[:400]}")
    return response.json()


def run_job(client, pid: int, path: str, body: dict, label: str) -> dict:
    started = time.time()
    job = ok(client.post(f"/api/projects/{pid}/director/{path}", json=body), label)
    job = ok(client.get(f"/api/ai/jobs/{job['id']}"), label)  # TestClient ran the background task already
    timings[label] = round(time.time() - started, 1)
    note(f"{label}: {job['status']} in {timings[label]} s with {job.get('model_id')}"
         + (f" ({job.get('error_message')})" if job["status"] != "succeeded" else ""))
    if job["status"] != "succeeded":
        raise RuntimeError(f"{label} failed: {job.get('error_message')}")
    return job


def item(state: dict, cid: str) -> dict:
    return next(c for c in state["concept_versions"] if c["concept_id"] == cid)


def job_prompt(job_id: str) -> str:
    from app.core.database import SessionLocal
    from app.models import GenerationJob
    with SessionLocal() as db:
        job = db.get(GenerationJob, job_id)
        return json.dumps(job.request)


def scenario() -> None:
    with TestClient(main.app) as client:
        project = ok(client.post("/api/projects", json={"title": "The Last Sunrise", "workflow_id": "creative_storytelling"}), "project")
        pid = project["id"]
        ok(client.put(f"/api/projects/{pid}/brief", json={"data": BRIEF}), "brief")
        for status in ("in_progress", "in_review", "approved"):
            ok(client.patch(f"/api/projects/{pid}/stages/creative_brief", json={"status": status}), f"brief {status}")
        ok(client.patch(f"/api/projects/{pid}/stages/story_development", json={"status": "in_progress"}), "story stage")
        note(f"project {pid} 'The Last Sunrise' (Creative Storytelling), brief approved")

        run_job(client, pid, "concepts", {"count": 3}, "generate 3 concepts")
        s = ok(client.get(f"/api/projects/{pid}/director"), "state")
        oid = s["concepts"]["id"]
        check("three concepts generated as version 1", [c["concept_id"] for c in s["concept_versions"]] == ["C1", "C2", "C3"]
              and all(c["current"]["version"] == 1 and c["current"]["source"] == "ai_generated" for c in s["concept_versions"]),
              "; ".join(f"{c['concept_id']}: {c['current']['content']['title']}" for c in s["concept_versions"]))
        original = {c["concept_id"]: c["current"]["content"] for c in s["concept_versions"]}

        # 1-4: open C1, edit title + narrative + tone + visual direction, save as v2
        c1 = item(s, "C1")
        v1 = c1["current"]
        content = dict(v1["content"])
        content.update({
            "title": "The Last Sunrise: Hands of the Night Shift",
            "synopsis": (
                "At 4:40 a.m. the crude unit at Kavir Refinery has run for 1,200 days without a lost-time incident. "
                "Shift engineer Asha Rao walks the pipe racks with a torch, listening to pumps the way a doctor "
                "listens to a heartbeat. In the control room, veteran operator Ravi watches the trend lines settle "
                "after a night of careful adjustments to the furnace. A pressure alarm flickers on a heat exchanger; "
                "the team traces it together, checks the permit, isolates the line and makes it safe without "
                "drama. As the sky turns from steel blue to amber, the night crew hands over to the day crew - names, "
                "readings and a cup of tea passed across the console. The film ends on the flare stack catching the "
                "first light while Asha signs the logbook: another night where engineering excellence meant everyone "
                "went home."),
            "logline": ("Through one night shift at a refinery, two operators keep the plant safe and hand it over "
                        "as the sun rises."),
            "characters": [
                {"name": "Asha Rao", "description": "Shift engineer; calm, precise, listens to the plant."},
                {"name": "Ravi", "description": "Veteran control-room operator who has seen a thousand dawns."},
            ],
            "tone": "Quiet pride and warmth; respectful, human, never heroic for its own sake",
            "visual_style": "Cinematic realism: blue-hour practical lights giving way to golden sunrise; slow dolly moves along pipe racks; close-ups of hands, gauges and faces",
        })
        s = ok(client.put(f"/api/projects/{pid}/director/concepts/{oid}/C1",
                          json={"content": content, "summary": "New title, full narrative, tone and visual direction",
                                "base_version_id": v1["id"]}), "edit C1")
        v2 = item(s, "C1")["current"]
        check("C1 saved as version 2 (user-edited)", v2["version"] == 2 and v2["source"] == "user_edited"
              and v2["content"]["title"] == content["title"], v2["summary"])
        check("C2 and C3 untouched by the C1 edit",
              all(item(s, cid)["current"]["version"] == 1 for cid in ("C2", "C3")))

        # 5-7: Improve with AI -> proposed v3 -> accept
        run_job(client, pid, f"concepts/{oid}/C1/refine",
                {"instruction": "Make the ending more impactful, keeping the characters, setting and storyline."},
                "improve C1 with AI (ending)")
        s = ok(client.get(f"/api/projects/{pid}/director"), "state")
        c1 = item(s, "C1")
        proposal = c1["proposal"]
        check("AI revision arrives as proposed version 3, current stays version 2",
              proposal is not None and proposal["version"] == 3 and proposal["status"] == "proposed"
              and c1["current"]["id"] == v2["id"], proposal["summary"] if proposal else "no proposal")
        check("AI revision kept the user's characters", "Asha" in json.dumps(proposal["content"]) if proposal else False)
        s = ok(client.post(f"/api/projects/{pid}/director/concepts/{oid}/revisions/{proposal['id']}/accept"), "accept")
        v3 = item(s, "C1")["current"]
        check("accepted revision is the current version 3 (AI-refined)", v3["id"] == proposal["id"] and v3["source"] == "ai_refined")
        check("versions 1 and 2 still stored", [v["version"] for v in item(s, "C1")["versions"]] == [3, 2, 1])

        # 8: compare 1, 2 and 3
        diffs = {}
        for a, b in ((v1, v2), (v2, v3), (v1, v3)):
            d = ok(client.get(f"/api/projects/{pid}/director/concepts/{oid}/compare", params={"a": a["id"], "b": b["id"]}), "compare")
            diffs[f"v{a['version']}->v{b['version']}"] = d["changed_fields"]
        check("compare v1->v2 shows the user's edits", {"title", "synopsis", "tone", "visual_style"} <= set(diffs["v1->v2"]),
              str(diffs["v1->v2"]))
        check("compare v2->v3 shows the AI's narrative change", "synopsis" in diffs["v2->v3"], str(diffs["v2->v3"]))

        # 9: approve version 3
        s = ok(client.post(f"/api/projects/{pid}/director/concepts/{oid}/select",
                           json={"concept_id": "C1", "version_id": v3["id"]}), "approve v3")
        check("version 3 approved", s["selected"]["concept"]["version_id"] == v3["id"] and item(s, "C1")["approved_version_id"] == v3["id"])

        # 10-11: production plan from version 3
        plan_job = run_job(client, pid, "plan", {}, "generate production plan")
        s = ok(client.get(f"/api/projects/{pid}/director"), "state")
        plan = s["plan"]
        made = plan["content"]["concept"]
        check("plan records it was made from C1 version 3", made["id"] == "C1" and made["version"] == 3 and made["version_id"] == v3["id"],
              json.dumps(made))
        prompt = job_prompt(plan_job["id"])
        check("plan request carried version 3's narrative and title",
              v3["content"]["title"] in prompt and v3["content"]["synopsis"][:80] in prompt and "version 3" in prompt)
        check("plan request did not carry the original AI concept",
              original["C1"]["synopsis"][:80] not in prompt or original["C1"]["synopsis"][:80] in v3["content"]["synopsis"])
        plan_text = json.dumps(plan["content"]).lower()
        approved_names = [c["name"].split()[0].lower() for c in v3["content"].get("characters", [])]
        plan_names = [c["name"].lower() for c in plan["content"]["characters"]]
        check("plan uses the approved version's characters",
              bool(approved_names) and all(any(n in p for p in plan_names) for n in approved_names),
              f"approved {approved_names}; plan {plan_names}")
        # named characters of the original C1 that the approved version no longer has; generic roles ("Control Room
        # Operator") are skipped because their words naturally appear in any refinery plan
        roles = {"operator", "crew", "worker", "officer", "engineer", "room", "control", "team", "narrator", "voice"}
        # only person-like names: not a role, not a personified thing ("The Sunrise", "The Refinery")
        dropped = [c["name"] for c in original["C1"].get("characters", [])
                   if not ({w.lower() for w in c["name"].split()} & roles)
                   and c["name"].split()[0].lower() not in {"the", "a", "an"}
                   and c["name"].split()[0].lower() not in approved_names]
        found = [n for n in dropped if n.lower() in plan_text or n.split()[0].lower() in plan_text]
        check("plan does not use characters dropped from the approved version", not found,
              f"dropped {dropped}; found in plan {found}")
        cues = [w for w in ("sunrise", "flare", "handover", "hand over", "logbook", "control room", "night") if w in plan_text]
        check("plan reflects the approved story", len(cues) >= 3, f"cues found: {cues}")
        if not plan["content"]["validation"]["errors"]:
            body = {"acknowledge_warnings": True}
            s = ok(client.post(f"/api/projects/{pid}/director/plan/{plan['id']}/approve", json=body), "approve plan")
            check("plan approved for the approved version", s["approved_plan_id"] == plan["id"],
                  f"{len(plan['content']['validation']['warnings'])} warning(s) acknowledged")
        else:
            check("plan has no blocking errors", False, "; ".join(plan["content"]["validation"]["errors"]))

        # regenerate C2 independently
        before = {cid: item(s, cid)["current"] for cid in ("C1", "C3")}
        run_job(client, pid, f"concepts/{oid}/C2/regenerate", {"direction": ""}, "regenerate C2")
        s = ok(client.get(f"/api/projects/{pid}/director"), "state")
        c2 = item(s, "C2")
        check("C2 regenerated as version 2, original C2 kept",
              c2["current"]["version"] == 2 and c2["current"]["source"] == "ai_regenerated"
              and c2["versions"][-1]["content"] == original["C2"], f"new title: {c2['current']['content']['title']}")
        check("C1 and C3 unchanged by regenerating C2",
              all(item(s, cid)["current"]["id"] == before[cid]["id"] and item(s, cid)["current"]["content"] == before[cid]["content"]
                  for cid in ("C1", "C3")))
        check("approval and plan unaffected by regenerating C2",
              s["selected"]["concept"]["version_id"] == v3["id"] and s["approved_plan_id"] == plan["id"])

        final = {"project_id": pid, "output_id": oid, "versions": {c["concept_id"]: [
            {k: v[k] for k in ("version", "source", "status", "summary", "approved")} | {"title": v["content"]["title"]}
            for v in c["versions"]] for c in s["concept_versions"]},
            "plan": {"id": plan["id"], "title": plan["content"]["title"], "concept": made,
                     "scenes": [sc["title"] for sc in plan["content"]["scenes"]],
                     "characters": [ch["name"] for ch in plan["content"]["characters"]]},
            "diffs": diffs, "v3": v3["content"], "proposal_summary": proposal["summary"]}

    # restart: a new app lifespan over the same database
    with TestClient(main.app) as client:
        s = ok(client.get(f"/api/projects/{pid}/director"), "state after restart")
        check("all versions survive a restart",
              [v["version"] for v in item(s, "C1")["versions"]] == [3, 2, 1] and item(s, "C2")["current"]["version"] == 2
              and s["selected"]["concept"]["version_id"] == v3["id"] and s["approved_plan_id"] == plan["id"])
    return final


def main_() -> int:
    note(f"run folder {RUN}")
    final, error = None, None
    try:
        final = scenario()
    except Exception as exc:  # report what happened, then fail
        error = f"{type(exc).__name__}: {exc}"
        note("ERROR " + error)
    passed = error is None and all(c["passed"] for c in checks)
    report = {"passed": passed, "error": error, "checks": checks, "timings_s": timings, "result": final, "log": log}
    (RUN / "report.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    lines = [f"# Concept editing — live acceptance ({'PASS' if passed else 'FAIL'})", "",
             f"Run: `{RUN.name}` · model: local Qwen3 14B (Ollama) · isolated database", "",
             "| Check | Result | Detail |", "|---|---|---|"]
    lines += [f"| {c['check']} | {'PASS' if c['passed'] else 'FAIL'} | {c['detail'].replace('|', '/')[:300]} |" for c in checks]
    lines += ["", "Timings (s): " + ", ".join(f"{k} {v}" for k, v in timings.items())]
    if error:
        lines += ["", f"Error: {error}"]
    (RUN / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    note(f"{'PASS' if passed else 'FAIL'}: {sum(c['passed'] for c in checks)}/{len(checks)} checks")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main_())
