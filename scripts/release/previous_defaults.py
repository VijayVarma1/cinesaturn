"""Record the SHA-256 of every default settings file ever shipped (from git history).

    python scripts/release/previous_defaults.py

Writes backend/config/previous_defaults.json. The desktop launcher replaces a user's settings file with the new
default only when it is byte-identical to one of these (the user never edited it); edited files are never touched.
Run this (and commit the result) whenever a file in backend/config changes.
"""

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "backend" / "config"


def versions(rel: str) -> list[bytes]:
    commits = subprocess.run(["git", "log", "--format=%H", "--", rel], cwd=ROOT, capture_output=True, text=True,
                             check=True).stdout.split()
    out = []
    for c in commits:
        blob = subprocess.run(["git", "show", f"{c}:{rel}"], cwd=ROOT, capture_output=True, check=True).stdout
        out += [blob, blob.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")]   # as stored and as checked out on Windows
    return out


def main() -> None:
    result = {}
    for f in sorted(CONFIG.glob("*.json")):
        if f.name == "previous_defaults.json":
            continue
        current = {hashlib.sha256(f.read_bytes()).hexdigest(),
                   hashlib.sha256(f.read_bytes().replace(b"\r\n", b"\n")).hexdigest()}
        hashes = {hashlib.sha256(b).hexdigest() for b in versions(f"backend/config/{f.name}")} - current
        result[f.name] = sorted(hashes)
    (CONFIG / "previous_defaults.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print({k: len(v) for k, v in result.items()})


if __name__ == "__main__":
    main()
