"""Phase 11.8: overnight prompt tuning - PROPOSES extra prompt rules; a person decides whether to use them.

Idea from Karpathy-style "autoresearch" loops (the self-improving agent skills example in awesome-llm-apps),
rebuilt on CineForge's own local models and checks:

  1. Replay real past requests of one task (storyboard scenes or visual identities) from this machine's database,
     read-only, with the currently approved extra rules (config/prompt_rules.json).
  2. Score every answer with the yes/no checks in app.quality.checks.
  3. Ask the local model for ONE new rule that would fix the failures it is shown.
  4. Replay again with that rule added; keep it only if the score improves, otherwise discard it.
  5. Repeat for --rounds or until every case passes.

Output (never applied automatically): <data>/prompt_tuning/<timestamp>-<task>/proposal.json and proposal.md.
To use a kept rule, a person copies it into config/prompt_rules.json under the task's name.
Every model call runs as an ordinary AI job (kind "prompt_tuning"), so it is logged and goes through the GPU
coordinator like any other.

    python -m tools.prompt_tuning.tune --task storyboard --cases 12 --rounds 6
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from app.core.config import DATA_DIR
from app.quality import checks
from app.quality.prompt_rules import load as load_rules

TASKS = {"storyboard": "storyboard", "visual_identity": "visual_identity"}
MUTATE_SCHEMA = {"type": "object", "properties": {
    "diagnosis": {"type": "string", "maxLength": 400},
    "rule": {"type": "string", "maxLength": 300}}, "required": ["diagnosis", "rule"]}


def problems(task: str, data: dict | None) -> list[str]:
    """Check failures for one answer (an empty list = the case passes)."""
    if not data:
        return ["no valid answer"]
    if task == "visual_identity":
        return checks.identity_problems(data.get("identities") or [])
    return checks.shot_problems([{"number": 1, "shots": data.get("shots") or []}])


def with_rules(prompt: str, rules: list[str]) -> str:
    return prompt + ("\n\nAdditional rules:\n" + "\n".join(f"- {r}" for r in rules) if rules else "")


def past_cases(db, task: str, limit: int) -> list[dict]:
    from app.models import GenerationJob

    rows = db.scalars(select(GenerationJob).where(GenerationJob.task == task, GenerationJob.status == "succeeded")
                      .order_by(GenerationJob.created_at.desc()).limit(limit * 4))
    out = []
    for job in rows:
        req = job.request or {}
        if (req.get("metadata") or {}).get("kind") == "prompt_tuning" or not req.get("json_schema"):
            continue
        out.append({"job_id": job.id, "system": req.get("system") or "", "prompt": req["prompt"],
                    "json_schema": req["json_schema"]})
        if len(out) >= limit:
            break
    return out


def job_generate(db, task: str, system: str, prompt: str, schema: dict, options: dict | None = None) -> dict | None:
    """Run one request as an ordinary (logged, GPU-coordinated) AI job; the parsed JSON answer or None."""
    from app.ai.jobs import create_text_job, run_job
    from app.models import GenerationJob

    job = create_text_job(db, task=task, prompt=prompt, system=system, json_schema=schema, project_id=None,
                          options=options or {}, metadata={"kind": "prompt_tuning"})
    run_job(job.id)
    db.expire_all()
    done = db.get(GenerationJob, job.id)
    return done.result_json if done.status == "succeeded" else None


def evaluate(task, cases, rules, generate) -> tuple[float, list[dict]]:
    results = []
    for case in cases:
        data = generate(task, case["system"], with_rules(case["prompt"], rules), case["json_schema"])
        results.append({"job_id": case["job_id"], "problems": problems(task, data)})
    passed = sum(1 for r in results if not r["problems"])
    return (round(passed / len(results), 3) if results else 1.0), results


def propose_rule(task, rules, results, generate) -> dict | None:
    failures = [p for r in results for p in r["problems"]][:12]
    prompt = (f"You improve the instructions of a film-production AI ({task}). Its answers failed these yes/no "
              f"checks:\n" + "\n".join(f"- {f}" for f in failures) +
              "\n\nRules it already has in addition to its built-in instructions:\n" +
              ("\n".join(f"- {r}" for r in rules) or "- (none)") +
              "\n\nWrite exactly ONE new rule (one or two sentences, imperative, concrete, at most 300 characters) "
              "that would make these failures stop. Do not repeat an existing rule. diagnosis: one sentence on why "
              "the answers fail.")
    return generate("storyboard", "You are a careful prompt engineer. Return only JSON matching the schema.",
                    prompt, MUTATE_SCHEMA, {"temperature": 0.4})


def tune(task: str, cases: list[dict], rounds: int, generate, log=print) -> dict:
    rules = list(load_rules().get(task, []))
    baseline, results = evaluate(task, cases, rules, generate)
    log(f"baseline {baseline:.0%} on {len(cases)} cases with {len(rules)} approved extra rule(s)")
    best, kept, rejected = baseline, [], []
    for n in range(1, rounds + 1):
        if best >= 1.0:
            break
        answer = propose_rule(task, rules + kept, results, generate)
        rule = ((answer or {}).get("rule") or "").strip()
        if not rule or rule in rules + kept:
            rejected.append({"round": n, "rule": rule, "reason": "no new rule proposed"})
            continue
        score, trial = evaluate(task, cases, rules + kept + [rule], generate)
        log(f"round {n}: {score:.0%} with '{rule[:70]}'")
        if score > best:
            best, results = score, trial
            kept.append(rule)
        else:
            rejected.append({"round": n, "rule": rule, "score": score, "diagnosis": (answer or {}).get("diagnosis")})
    return {"task": task, "cases": len(cases), "approved_rules": rules, "baseline": baseline, "final": best,
            "proposed_rules": kept, "rejected": rejected, "remaining_problems": [r for r in results if r["problems"]]}


def write_report(report: dict, folder: Path | None = None) -> Path:
    folder = folder or DATA_DIR / "prompt_tuning" / f"{datetime.now():%Y%m%d-%H%M%S}-{report['task']}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "proposal.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = [f"# Prompt tuning proposal - {report['task']}", "",
             f"Cases: {report['cases']} past requests replayed. Score (share of cases passing every check): "
             f"{report['baseline']:.0%} -> {report['final']:.0%}.", "",
             "Nothing has been changed. To use a proposed rule, copy it into `config/prompt_rules.json` under "
             f"`\"{report['task']}\"`, then regenerate and review as usual.", "", "## Proposed rules (kept: they raised the score)"]
    lines += [f"- {r}" for r in report["proposed_rules"]] or ["- none"]
    lines += ["", "## Tried and discarded"] + ([f"- round {r['round']}: {r.get('rule') or '-'} "
                                                 f"({r.get('score', r.get('reason'))})" for r in report["rejected"]]
                                               or ["- none"])
    (folder / "proposal.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return folder


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--task", choices=sorted(TASKS), default="storyboard")
    parser.add_argument("--cases", type=int, default=10)
    parser.add_argument("--rounds", type=int, default=5)
    args = parser.parse_args(argv)
    from app.core.database import SessionLocal

    with SessionLocal() as db:
        cases = past_cases(db, TASKS[args.task], args.cases)
        if not cases:
            print(f"No past '{args.task}' requests in this database yet. Plan a storyboard first.")
            return 1
        report = tune(args.task, cases, args.rounds,
                      lambda task, system, prompt, schema, options=None: job_generate(db, task, system, prompt,
                                                                                       schema, options))
    folder = write_report(report)
    print(f"Proposal written to {folder} (nothing was applied).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
