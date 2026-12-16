"""CI: relative Markdown links and #anchors in tracked documentation resolve."""
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
files = [ROOT / f for f in subprocess.run(["git", "ls-files", "*.md"], cwd=ROOT, capture_output=True, text=True).stdout.split("\n")
         if f and not f.startswith("docs/internal/")]   # private records and snapshots, never published


def slug(h):
    h = h.strip().lower()
    h = re.sub(r"[`*_]", "", h)
    h = "".join(c for c in h if unicodedata.category(c)[0] in "LN" or c in " -")
    return h.replace(" ", "-")


anchors = {}
for f in files:
    s = f.read_text(encoding="utf-8", errors="replace")
    a = {slug(m.group(1)) for m in re.finditer(r"^#{1,6} (.+)$", s, re.M)}
    a |= set(re.findall(r'id="([^"]+)"', s))
    anchors[f.resolve()] = a

bad, n = [], 0
for f in files:
    s = re.sub(r"```.*?```", "", f.read_text(encoding="utf-8", errors="replace"), flags=re.S)
    s = re.sub(r"`[^`\n]*`", "", s)
    for m in re.finditer(r"\]\(([^)\s]+)\)", s):
        t = m.group(1)
        if re.match(r"^[a-z]+:", t):
            continue
        n += 1
        path, _, anchor = t.partition("#")
        target = (f.parent / path).resolve() if path else f.resolve()
        if path and not target.exists():
            bad.append(f"{f.relative_to(ROOT)}: missing {t}")
        elif anchor and target.suffix == ".md" and anchor not in anchors.get(target, set()):
            bad.append(f"{f.relative_to(ROOT)}: missing anchor {t}")
print(f"{len(files)} files, {n} links, {len(bad)} broken")
print("\n".join(bad[:100]))
sys.exit(1 if bad else 0)
