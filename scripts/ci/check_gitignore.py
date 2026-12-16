"""Check that .gitignore keeps required files tracked and ignores local clutter.

Uses `git check-ignore --no-index`, so it tests the rules themselves, not the current index. Exit 1 on any mismatch.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

MUST_TRACK = [
    "LICENSE", "NOTICE", "DCO", "README.md", "CHANGELOG.md", "VERSION",
    ".github/workflows/ci.yml", ".github/workflows/security.yml",
    "backend/main.py", "backend/tests/test_version.py",
    "backend/migrations/versions/0017_design_studio.py", "backend/requirements.txt",
    "backend/app/design/fonts/NotoSans-Regular.ttf", "backend/app/design/fonts/OFL-Noto.txt",
    "backend/tools/acceptance/scenarios/documents/INC-2026-117_fictional_report.pdf",
    "frontend/package.json", "frontend/package-lock.json", "frontend/src-tauri/Cargo.lock",
    "frontend/src-tauri/icons/icon.ico", "frontend/src-tauri/icons/icon.png", "frontend/src/assets/hero.png",
    "docs/release/THIRD_PARTY_NOTICES.md", "docs/ARCHITECTURE.md", ".env.example",
]
MUST_IGNORE = [
    ".idea/misc.xml", ".vscode/settings.json", "backend/app/x.py.bak", "x.backup", ".env", ".env.local",
    "models/juggernaut.safetensors", "a/b.ckpt", "voice/model.onnx", "llm.gguf", "backend/data/x.json",
    "backend/cineforge.db", "backend/backups/b.zip", "out/film.mp4", "voice/take.wav", "run.log",
    ".local/toolchains-path.txt", "toolchains/node/x", "Cinesaturn-publication-staging/README.md",
    "frontend/node_modules/x/index.js", "frontend/dist/index.html", "backend/__pycache__/a.pyc", "htmlcov/index.html",
]


def ignored(path: str) -> bool:
    r = subprocess.run(["git", "check-ignore", "--no-index", "-q", path], cwd=ROOT)
    return r.returncode == 0


def main() -> int:
    bad = [f"should be tracked but is ignored: {p}" for p in MUST_TRACK if ignored(p)]
    bad += [f"should be ignored but is not: {p}" for p in MUST_IGNORE if not ignored(p)]
    # Every file git currently tracks must still be trackable under the rules.
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    tracked = [t for t in tracked if t]
    r = subprocess.run(["git", "check-ignore", "--no-index", "--stdin"], cwd=ROOT, input="\n".join(tracked),
                       capture_output=True, text=True)
    bad += [f"tracked file matched by an ignore rule: {p}" for p in r.stdout.split("\n") if p]
    for line in bad:
        print(line)
    print(f"gitignore ok: {len(MUST_TRACK)} required, {len(MUST_IGNORE)} ignored samples, {len(tracked)} tracked files"
          if not bad else f"{len(bad)} problem(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
