"""Generate docs/user-guide/MODULES.md from the in-app tutorial's lesson registry.

The interactive tutorial (frontend/src/tutorial/content.json) and the written module guide must say the same thing,
so the guide is generated from the registry rather than written twice.

    python scripts/release/export_tutorial_docs.py          # write docs/user-guide/MODULES.md
    python scripts/release/export_tutorial_docs.py --check  # exit 1 if the file is out of date
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONTENT = ROOT / "frontend" / "src" / "tutorial" / "content.json"
OUTPUT = ROOT / "docs" / "user-guide" / "MODULES.md"

WORKFLOW_NAMES = {
    "ai_filmmaking": "AI Filmmaking",
    "corporate_films": "Corporate Films",
    "creative_storytelling": "Creative Storytelling",
    "documentaries": "Documentaries",
    "education_training": "Education & Training",
    "industrial_safety_lfi": "Industrial Safety LFI",
    "marketing_promotional": "Marketing & Promotional",
    "product_explainer": "Product Explainer",
}


def render(content: dict) -> str:
    ex = content["example"]
    lessons = content["modules"]
    total = sum(l["minutes"] for l in lessons)
    out: list[str] = []
    w = out.append
    w("# CineForge AI Studio 1.0.0 — module-by-module tutorial")
    w("")
    w("<!-- Generated from frontend/src/tutorial/content.json by scripts/release/export_tutorial_docs.py. Do not edit by hand. -->")
    w("")
    w("This is the written form of the in-app **Help & Tutorial** (the *Tutorial* button at the top right of every screen). "
      f"Both come from the same lesson registry, so they always match. {len(lessons)} lessons, about {total} minutes.")
    w("")
    w(f"## The example project: {ex['project']}")
    w("")
    w(f"- **Workflow:** {ex['workflow']}")
    w(f"- **Concept:** {ex['concept']}")
    w(f"- **Characters and places:** {ex['characters']}")
    w("- **Creative brief:**")
    for k, v in ex["brief"].items():
        w(f"  - {k}: {v}")
    w(f"- {ex['note']}")
    w("")
    w("## Contents")
    w("")
    for l in lessons:
        anchor = f"lesson-{l['number']}"
        w(f"{l['number']}. [{l['title']}](#{anchor}) — about {l['minutes']} min")
    w("")
    for l in lessons:
        w(f'<a id="lesson-{l["number"]}"></a>')
        w("")
        w(f"## {l['number']}. {l['title']}")
        w("")
        w(f"*About {l['minutes']} minutes.* {l['purpose']}")
        w("")
        if l.get("showWorkflowTable"):
            w("| Workflow | Choose it when | Special rules | Result |")
            w("|---|---|---|---|")
            for wid, g in content["workflow_guidance"].items():
                w(f"| {WORKFLOW_NAMES.get(wid, wid)} | {g['choose']} | {g['special']} | {g['output']} |")
            w("")
        for i, s in enumerate(l["steps"], 1):
            w(f"### {l['number']}.{i} {s['title']}")
            w("")
            for p in s["body"]:
                w(p)
                w("")
            if s.get("example"):
                w(f"> **In \"{ex['project']}\":**")
                for e in s["example"]:
                    w(f"> {e}")
                    w(">")
                out.pop()
                w("")
            if s.get("check"):
                w(f"**You should see:** {s['check']}")
                w("")
    w("## Quick reference")
    w("")
    by_id = {l["id"]: l for l in lessons}
    for f in content["faq"]:
        l = by_id[f["lesson"]]
        step = l["steps"][f["step"]]
        w(f"- **{f['q']}** → lesson {l['number']}.{f['step'] + 1}, [{l['title']} — {step['title']}](#lesson-{l['number']})")
    w("")
    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if MODULES.md does not match the registry")
    args = parser.parse_args()
    text = render(json.loads(CONTENT.read_text(encoding="utf-8")))
    if args.check:
        current = OUTPUT.read_text(encoding="utf-8").replace("\r\n", "\n") if OUTPUT.exists() else ""
        if current != text:
            print(f"{OUTPUT.relative_to(ROOT)} is out of date; run scripts/release/export_tutorial_docs.py", file=sys.stderr)
            return 1
        print("MODULES.md matches the tutorial registry.")
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
