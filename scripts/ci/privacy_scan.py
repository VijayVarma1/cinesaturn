"""CI: tracked files contain no personal data, private paths, credentials or excluded material.

Generic rules are built in. Project-specific words (for example a maintainer's real name) are supplied at run time
through the PRIVACY_DENYLIST environment variable (comma-separated) or a CI secret, so they are never committed.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEXT = {".py", ".ts", ".tsx", ".js", ".mjs", ".json", ".md", ".txt", ".ps1", ".bat", ".yml", ".yaml", ".toml", ".ini",
        ".html", ".css", ".rs", ".mmd", ".spec", ".cfg", ".xml", ".iml", ".mako", ""}
ALLOWED_MAIL = re.compile(r"@(example\.(com|org|net)|users\.noreply\.github\.com|noreply\.github\.com)$|^\d+x\d+@\dx\.png$", re.I)
RULES = [
    ("e-mail address", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("Windows user profile path", re.compile(r"[A-Za-z]:\\{1,2}Users\\{1,2}(?!Example\b|x\\|<|%|\$|Public\b|example\b)[^\\\s\"']+", re.I)),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("token", re.compile(r"\b(sk-[A-Za-z0-9]{20,}|hf_[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16})\b")),
]
EXCLUDED_PATHS = ("docs/cleanup/", "backend/data/", ".idea/", ".local/")
EXCLUDED_SUFFIXES = (".bak", ".backup", ".db", ".sqlite", ".safetensors", ".ckpt", ".onnx", ".pth", ".wav", ".mp3", ".mp4")
deny = [w.strip() for w in os.environ.get("PRIVACY_DENYLIST", "").split(",") if w.strip()]

files = [f for f in subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split("\n") if f]
problems = []
for rel in files:
    if rel.startswith(EXCLUDED_PATHS) or rel.lower().endswith(EXCLUDED_SUFFIXES) or rel == ".env" or rel.endswith("/.env"):
        problems.append(f"{rel}: file must not be published")
        continue
    p = ROOT / rel
    if p.suffix.lower() not in TEXT or rel.endswith(("package-lock.json", "Cargo.lock")) or rel.startswith("scripts/ci/privacy_scan.py"):
        continue
    try:
        text = p.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    for no, line in enumerate(text.splitlines(), 1):
        for name, rx in RULES:
            for m in rx.finditer(line):
                if name == "e-mail address" and ALLOWED_MAIL.search(m.group(0)):
                    continue
                problems.append(f"{rel}:{no}: {name}: {m.group(0)[:60]}")
        for w in deny:
            if w.lower() in line.lower():
                problems.append(f"{rel}:{no}: deny-listed word")
print(f"{len(files)} tracked files scanned, {len(problems)} problem(s)")
print("\n".join(problems[:200]))
sys.exit(1 if problems else 0)
