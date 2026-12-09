"""
Propagate the product version from the repository's VERSION file (the single authoritative source) to every file
that must carry it: backend version.py, the Tauri config (installer and desktop metadata), Cargo.toml/Cargo.lock
and the frontend package.json. The About screen reads it at build time (vite define), the API health response and
diagnostics read version.py, and the build scripts read tauri.conf.json.

    python scripts/release/set_version.py          # write
    python scripts/release/set_version.py --check  # exit 1 when any file differs (also a backend test)
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def targets(v: str):
    def py(s):
        return re.sub(r'APP_VERSION = "[^"]*"', f'APP_VERSION = "{v}"', s)

    def jsonver(s):
        return re.sub(r'("version":\s*)"[^"]*"', rf'\g<1>"{v}"', s, count=1)

    def cargo_toml(s):
        return re.sub(r'(\[package\][^\[]*?\nversion = )"[^"]*"', rf'\g<1>"{v}"', s, count=1, flags=re.S)

    def cargo_lock(s):
        return re.sub(r'(name = "cineforge-desktop"\nversion = )"[^"]*"', rf'\g<1>"{v}"', s, count=1)

    return {
        "backend/app/core/version.py": py,
        "frontend/src-tauri/tauri.conf.json": jsonver,
        "frontend/package.json": jsonver,
        "frontend/src-tauri/Cargo.toml": cargo_toml,
        "frontend/src-tauri/Cargo.lock": cargo_lock,
    }


def version() -> str:
    v = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+", v):
        raise SystemExit(f"VERSION must be MAJOR.MINOR.PATCH, got {v!r}")
    return v


def main() -> int:
    check = "--check" in sys.argv
    v = version()
    bad = []
    for rel, fix in targets(v).items():
        p = ROOT / rel
        raw = p.read_bytes().decode("utf-8")
        new = fix(raw)
        if new != raw:
            bad.append(rel)
            if not check:
                p.write_bytes(new.encode("utf-8"))
    if check:
        print("version", v, "OK" if not bad else f"differs in: {', '.join(bad)}")
        return 1 if bad else 0
    print("version", v, "written to", ", ".join(bad) or "nothing (already current)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
