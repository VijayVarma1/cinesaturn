"""Generate docs/release/ACKNOWLEDGEMENTS.md from the credits inventory (docs/credits/credits.json) and check the
inventory. Usage: python scripts/release/make_credits.py [--check]"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "docs" / "credits" / "credits.json"
OUT = ROOT / "docs" / "release" / "ACKNOWLEDGEMENTS.md"
FIELDS = ("name", "category", "author", "url", "version", "licence", "attribution", "commercial", "redistribution",
          "used_for", "verification")
STATUSES = ("verified", "recorded", "unverified")


def validate(data: dict) -> list[str]:
    problems = []
    cats = {c["id"] for c in data["categories"]}
    if sorted(cats) != list(range(1, 13)):
        problems.append("categories must be 1-12")
    names = set()
    for c in data["components"]:
        missing = [f for f in FIELDS if f not in c]
        if missing:
            problems.append(f"{c.get('name')}: missing {missing}")
        if c.get("category") not in cats:
            problems.append(f"{c.get('name')}: unknown category")
        if (c.get("verification") or {}).get("status") not in STATUSES:
            problems.append(f"{c.get('name')}: verification status must be one of {STATUSES}")
        if not (c.get("verification") or {}).get("source"):
            problems.append(f"{c.get('name')}: say where it was verified")
        if c.get("name") in names:
            problems.append(f"{c.get('name')}: duplicate")
        names.add(c.get("name"))
    if not data.get("appreciation"):
        problems.append("appreciation text missing")
    return problems


def render(data: dict) -> str:
    out = [f"# {data['title']}", "",
           f"*Generated from `docs/credits/credits.json` by `scripts/release/make_credits.py` (inventory updated "
           f"{data['updated']}). The same inventory drives About → Acknowledgements & Credits in the app.*", ""]
    out += [p + "\n" for p in data["appreciation"]]
    out += ["## Credits", "",
            "Verification: **verified** = checked against the component's own licence file, model card or "
            "download manifest; **recorded** = taken from Cinesaturn's licensing records (THIRD_PARTY_NOTICES.md, "
            "LICENSING_REVIEW.md, lockfiles, model catalogue); **unverified** = not yet checked. Legal notices and "
            "full licence texts: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).", ""]
    for cat in data["categories"]:
        items = [c for c in data["components"] if c["category"] == cat["id"]]
        if not items:
            continue
        out += [f"### {cat['id']}. {cat['name']}", "",
                "| Component | Author / organisation | Version | Licence | Attribution · commercial use · redistribution | Used for | Verification |",
                "|---|---|---|---|---|---|---|"]
        for c in items:
            name = f"[{c['name']}]({c['url']})" if c["url"] else c["name"]
            terms = " · ".join(x for x in (c["attribution"], c["commercial"], c["redistribution"]) if x) or "—"
            v = c["verification"]
            out.append(f"| {name} | {c['author']} | {c['version'] or '—'} | {c['licence']} | {terms} | "
                       f"{c['used_for']} | {v['status']}: {v['source']} |")
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def main() -> int:
    data = json.loads(SRC.read_text(encoding="utf-8"))
    problems = validate(data)
    if problems:
        print("\n".join(problems))
        return 1
    text = render(data)
    if "--check" in sys.argv:
        current = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if current != text:
            print("ACKNOWLEDGEMENTS.md is out of date: run scripts/release/make_credits.py")
            return 1
        print("ok")
        return 0
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(data['components'])} components)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
