"""CI: the LICENSE file is the official, unmodified Apache License 2.0 text; NOTICE and DCO are present."""
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# SHA-256 of the official https://www.apache.org/licenses/LICENSE-2.0.txt (LF line endings), as distributed
# verbatim by many independent projects.
OFFICIAL = "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"
problems = []
lic = ROOT / "LICENSE"
if not lic.exists():
    problems.append("LICENSE is missing")
else:
    digest = hashlib.sha256(lic.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    if digest != OFFICIAL:
        problems.append(f"LICENSE is not the unmodified Apache-2.0 text (sha256 {digest})")
for name in ("NOTICE", "DCO", "docs/release/THIRD_PARTY_NOTICES.md", "docs/release/ACKNOWLEDGEMENTS.md"):
    if not (ROOT / name).exists():
        problems.append(f"{name} is missing")
notice = (ROOT / "NOTICE").read_text(encoding="utf-8") if (ROOT / "NOTICE").exists() else ""
if "Apache License, Version 2.0" not in notice:
    problems.append("NOTICE does not name the Apache License 2.0")
for font_dir in (ROOT / "backend/app/design/fonts",):
    if font_dir.exists() and not list(font_dir.glob("OFL*.txt")):
        problems.append("bundled fonts have no OFL licence files")
print("\n".join(problems) or "licence files ok")
sys.exit(1 if problems else 0)
