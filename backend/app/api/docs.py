"""Product documentation for the in-app viewer (/api/docs): README.md, the Markdown under docs/ and the credits
inventory, read from the files themselves - never a copy kept in the interface. In development the files come from
the repository; the packaged service carries them as data (docs_bundle/, see cineforge-backend.spec)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from fastapi import APIRouter, HTTPException

from app.core.config import BACKEND_DIR

router = APIRouter(prefix="/api/docs", tags=["Documentation"])

NAMED = {"readme": "README.md", "architecture": "docs/ARCHITECTURE.md",
         "notices": "docs/release/THIRD_PARTY_NOTICES.md", "acknowledgements": "docs/release/ACKNOWLEDGEMENTS.md"}
CREDITS = "docs/credits/credits.json"
MAX_BYTES = 2 * 1024 * 1024


def roots() -> list[Path]:
    out = []
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        out.append(Path(bundle) / "docs_bundle")
    out.append(Path(BACKEND_DIR).parent)          # the repository (development)
    return [r for r in out if (r / "README.md").is_file()]


def resolve(relative: str) -> Path:
    rel = relative.replace("\\", "/").lstrip("/")
    if not rel or ".." in rel.split("/") or ":" in rel:
        raise HTTPException(status_code=404, detail="Document not found")
    if not (rel == "README.md" or (rel.startswith("docs/") and rel.endswith((".md", ".json")))):
        raise HTTPException(status_code=404, detail="Only README.md and the documentation folder can be shown")
    for root in roots():
        p = (root / rel).resolve()
        if root.resolve() in p.parents and p.is_file():
            return p
    raise HTTPException(status_code=404, detail="Document not found")


@router.get("")
def index():
    found = roots()
    if not found:
        return {"root": None, "documents": []}
    root = found[0]
    docs = [{"name": k, "path": v, "available": (root / v).is_file()} for k, v in NAMED.items()]
    return {"root": str(root), "documents": docs}


@router.get("/file")
def file(path: str):
    p = resolve(path)
    if p.stat().st_size > MAX_BYTES:
        raise HTTPException(status_code=413, detail="Document too large to show")
    text = p.read_text(encoding="utf-8", errors="replace")
    return {"path": path.replace("\\", "/").lstrip("/"), "title": _title(text, p.name), "markdown": text,
            "bytes": p.stat().st_size, "modified": p.stat().st_mtime}


@router.get("/named/{name}")
def named(name: str):
    if name not in NAMED:
        raise HTTPException(status_code=404, detail="Unknown document")
    return file(NAMED[name])


@router.get("/credits")
def credits():
    p = resolve(CREDITS)
    return json.loads(p.read_text(encoding="utf-8"))


def _title(text: str, fallback: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return fallback
