"""Generate the written tutorial (docs/tutorial/) and the diagram sources (docs/diagrams/) from the in-app tutorial.

The interactive tutorial (frontend/src/tutorial/content.json) is the single source: lessons, Mermaid diagrams and
charts of measured data. The written form must say the same thing, so it is generated, never written twice.

    python scripts/release/export_tutorial_docs.py          # write docs/tutorial/*.md and docs/diagrams/*.mmd
    python scripts/release/export_tutorial_docs.py --check  # exit 1 if any generated file is out of date
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONTENT = ROOT / "frontend" / "src" / "tutorial" / "content.json"
TUTORIAL_DIR = ROOT / "docs" / "tutorial"
DIAGRAM_DIR = ROOT / "docs" / "diagrams"
HEADER = "<!-- Generated from frontend/src/tutorial/content.json by scripts/release/export_tutorial_docs.py. Do not edit by hand. -->"

WORKFLOW_NAMES = {
    "ai_filmmaking": "AI Filmmaking", "corporate_films": "Corporate Films", "creative_storytelling": "Creative Storytelling",
    "documentaries": "Documentaries", "education_training": "Education & Training",
    "industrial_safety_lfi": "Industrial Safety LFI", "marketing_promotional": "Marketing & Promotional",
    "product_explainer": "Product Explainer",
}
NAV_LABELS = {
    "dashboard": "Dashboard", "workflows": "Workflow Library", "projects": "My Projects", "ai-director": "AI Director",
    "screenplay": "Screenplay Studio", "storyboard": "Storyboards", "images": "Image Studio", "video": "Video Studio",
    "audio": "Audio Studio", "voice": "Voice Studio", "editing": "Editing Studio", "posters": "Poster & Banner Studio", "assets": "Asset Library",
    "production": "Production", "lfi": "LFI workspace", "settings": "Settings",
}


def group_file(index: int, group: dict) -> str:
    return f"{index + 1:02d}-{group['id']}.md"


def lesson_anchor(lesson: dict) -> str:
    return f"lesson-{lesson['id']}"


def chart_md(chart: dict) -> list[str]:
    out = [f"**{chart['title']}** ({chart['unit']})", "", "| | " + " | ".join(s["name"] for s in chart["series"]) + " |",
           "|---|" + "---|" * len(chart["series"])]
    for i, c in enumerate(chart["categories"]):
        out.append(f"| {c} | " + " | ".join(f"{s['values'][i]:,}" for s in chart["series"]) + " |")
    out += ["", f"*Conditions:* {chart['conditions']}  ", f"*Measured data:* `backend/data/test_output/{chart['source']}`", ""]
    return out


def render(content: dict) -> dict[Path, str]:
    lessons = content["modules"]
    groups = content["groups"]
    by_id = {l["id"]: l for l in lessons}
    where = {}
    for gi, g in enumerate(groups):
        for l in lessons:
            if l["group"] == g["id"]:
                where[l["id"]] = group_file(gi, g)
    files: dict[Path, str] = {}
    ex = content["example"]

    # index
    total = sum(l["minutes"] for l in lessons)
    idx = [f"# CineForge AI Studio {content['app_version']} — tutorial", "", HEADER, "",
           "The written form of the in-app **Help & Tutorial** (the *Tutorial* button in the top bar of every screen, "
           f"next to the search icon). Both come from the same registry. {len(lessons)} lessons, about {total} minutes; "
           "estimates are based on the lessons' length.", "",
           f"Example project used throughout: **{ex['project']}** ({ex['workflow']}) — {ex['concept']}", "", "## Contents", ""]
    for gi, g in enumerate(groups):
        ls = [l for l in lessons if l["group"] == g["id"]]
        idx.append(f"### [{g['title']}]({group_file(gi, g)})")
        idx.append("")
        idx.append(f"{g['description']} ({len(ls)} lessons, about {sum(l['minutes'] for l in ls)} min)")
        idx.append("")
        for l in ls:
            idx.append(f"- [{l['number']}. {l['title']}]({group_file(gi, g)}#{lesson_anchor(l)}) — {l['minutes']} min")
        idx.append("")
    idx += ["## Diagrams", "", "Every diagram is also kept as a Mermaid source file in [../diagrams/](../diagrams/README.md).", ""]
    files[TUTORIAL_DIR / "README.md"] = "\n".join(idx)

    # groups
    for gi, g in enumerate(groups):
        out = [f"# {g['title']}", "", HEADER, "", g["description"], "", "[← Tutorial contents](README.md)", ""]
        for l in [x for x in lessons if x["group"] == g["id"]]:
            out += [f'<a id="{lesson_anchor(l)}"></a>', "", f"## {l['number']}. {l['title']}", "",
                    f"*About {l['minutes']} minutes.*" + (f" Module: **{NAV_LABELS[l['nav']]}**." if l["nav"] else "") +
                    f" {l['purpose']}", ""]
            for si, s in enumerate(l["steps"], 1):
                out += [f"### {l['number']}.{si} {s['title']}", ""]
                for p in s["body"]:
                    out += [p, ""]
                if s.get("workflowTable"):
                    out += ["| Workflow | Choose it when | Special rules | Result |", "|---|---|---|---|"]
                    for wid, wg in content["workflow_guidance"].items():
                        out.append(f"| {WORKFLOW_NAMES.get(wid, wid)} | {wg['choose']} | {wg['special']} | {wg['output']} |")
                    out.append("")
                if s.get("diagram"):
                    dg = content["diagrams"][s["diagram"]]
                    out += [f"**{dg['title']}**", "", "```mermaid", dg["source"], "```", "", f"*{dg['caption']}*", ""]
                if s.get("chart"):
                    out += chart_md(content["charts"][s["chart"]])
                if s.get("example"):
                    out += [f"> **In \"{ex['project']}\":** " + " ".join(s["example"]), ""]
                if s.get("check"):
                    out += [f"**You should see:** {s['check']}", ""]
                extras = [f"open **{x['label'].replace('Open ', '')}** in the app" for x in s.get("links", [])]
                extras += [f"read [{by_id[x]['title']}]({where[x]}#{lesson_anchor(by_id[x])})" for x in s.get("see", [])]
                if extras:
                    out += ["*Next:* " + "; ".join(extras) + ".", ""]
        files[TUTORIAL_DIR / group_file(gi, g)] = "\n".join(out)

    # quick reference
    faq = [f"# Quick reference", "", HEADER, "", "[← Tutorial contents](README.md)", ""]
    for f in content["faq"]:
        l = by_id[f["lesson"]]
        faq.append(f"- **{f['q']}** → [{l['title']} — step {f['step'] + 1}]({where[l['id']]}#{lesson_anchor(l)})")
    files[TUTORIAL_DIR / "QUICK_REFERENCE.md"] = "\n".join(faq) + "\n"

    # diagrams
    dlist = ["# Diagrams (Mermaid sources)", "", HEADER, "",
             "Each file is the source of a diagram shown in the in-app tutorial and in the documentation. Render with any "
             "Mermaid 11 viewer (GitHub renders them inline in the Markdown documents).", "", "| File | Diagram | What it shows |",
             "|---|---|---|"]
    for key, dg in content["diagrams"].items():
        files[DIAGRAM_DIR / f"{key}.mmd"] = f"%% {dg['title']} — {dg['caption']}\n%% {HEADER[5:-4]}\n{dg['source']}\n"
        dlist.append(f"| [{key}.mmd]({key}.mmd) | {dg['title']} | {dg['caption']} |")
    files[DIAGRAM_DIR / "README.md"] = "\n".join(dlist) + "\n"
    return {p: (t if t.endswith("\n") else t + "\n") for p, t in files.items()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if a generated file does not match the registry")
    args = parser.parse_args()
    files = render(json.loads(CONTENT.read_text(encoding="utf-8")))
    if args.check:
        stale = [p for p, t in files.items()
                 if not p.exists() or p.read_text(encoding="utf-8").replace("\r\n", "\n") != t]
        for folder in (TUTORIAL_DIR, DIAGRAM_DIR):
            stale += [p for p in folder.glob("*") if p.is_file() and p not in files]
        for p in stale:
            print(f"out of date: {p.relative_to(ROOT)}", file=sys.stderr)
        if stale:
            print("run scripts/release/export_tutorial_docs.py", file=sys.stderr)
            return 1
        print(f"{len(files)} generated files match the tutorial registry.")
        return 0
    for p, t in files.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(t, encoding="utf-8", newline="\n")
    print(f"wrote {len(files)} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
