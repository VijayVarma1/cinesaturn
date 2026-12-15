"""Generate docs/release/THIRD_PARTY_NOTICES.md from what actually ships.

    python scripts/release/make_notices.py [--cargo-metadata metadata.json]

- Python: every distribution installed in the interpreter that runs this script (run it with the packaging
  environment, so the list matches the PyInstaller bundle), minus build/test-only tools.
- npm: the production dependency tree of frontend/ (the only npm code compiled into the app), from node_modules.
- Rust: crates from `cargo metadata` of frontend/src-tauri (optional; added at build time).
Licences are reported as declared by each package. Components NOT bundled are listed separately.
"""

import argparse
import json
import sys
from datetime import date
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOT_SHIPPED_PY = {"pip", "setuptools", "wheel", "pytest", "iniconfig", "pluggy", "pyinstaller",
                  "pyinstaller-hooks-contrib", "altgraph", "pefile", "pywin32-ctypes", "packaging", "macholib",
                  # excluded in backend/packaging/cineforge-backend.spec: the app never imports them (SQLite only)
                  "psycopg", "psycopg-binary"}


# Packages whose metadata declares no licence, checked by hand against the LICENSE file they ship.
VERIFIED_LICENCES = {"resvg-py": "MIT (LICENSE file in the wheel; resvg itself: Apache-2.0 OR MIT)"}


def py_license(dist) -> str:
    name = (dist.metadata.get("Name") or "").lower().replace("_", "-")
    if name in VERIFIED_LICENCES:
        return VERIFIED_LICENCES[name]
    meta = dist.metadata
    expr = meta.get("License-Expression")
    if expr:
        return expr
    classifiers = [c.split(" :: ")[-1] for c in meta.get_all("Classifier") or [] if c.startswith("License ::")]
    if classifiers:
        return "; ".join(sorted(set(classifiers)))
    lic = (meta.get("License") or "").strip().splitlines()
    return lic[0][:80] if lic else "see package"


def _inside_environment(dist) -> bool:
    """Only packages of this interpreter's environment ship; per-user site-packages never do."""
    try:
        location = Path(dist.locate_file("")).resolve()
    except (TypeError, OSError):
        return False
    return Path(sys.prefix).resolve() in (location, *location.parents)


def python_rows():
    rows = {}
    for d in metadata.distributions():
        if not _inside_environment(d):
            continue
        name = d.metadata["Name"]
        if name and name.lower() not in NOT_SHIPPED_PY:
            rows[name.lower()] = (name, d.version, py_license(d))
    return sorted(rows.values(), key=lambda r: r[0].lower())


def npm_rows():
    front = ROOT / "frontend"
    lock = json.loads((front / "package-lock.json").read_text(encoding="utf-8"))
    rows = []
    for path, info in lock["packages"].items():
        if not path or info.get("dev") or info.get("devOptional") or info.get("optional"):
            continue
        rows.append((path.removeprefix("node_modules/"), info.get("version", "?"), info.get("license", "see package")))
    return sorted(rows)


def rust_rows(metadata_file):
    data = json.loads(Path(metadata_file).read_text(encoding="utf-8-sig"))   # PowerShell 5.1 writes a BOM
    by_id = {p["id"]: p for p in data["packages"]}
    resolve = data.get("resolve")
    if resolve and resolve.get("root"):
        # Follow the dependency graph from the desktop shell (cargo metadata --filter-platform keeps only the
        # Windows target's edges), so crates for Linux/macOS/Android that are never compiled are not listed.
        nodes = {n["id"]: n for n in resolve["nodes"]}
        seen, todo = set(), [resolve["root"]]
        while todo:
            node = nodes.get(todo.pop())
            if node is None or node["id"] in seen:
                continue
            seen.add(node["id"])
            todo += [d["pkg"] for d in node.get("deps", [])]
        ids = seen
    else:
        ids = set(by_id)
    rows = {(by_id[i]["name"], by_id[i]["version"], by_id[i].get("license") or "see crate") for i in ids
            if i in by_id and by_id[i]["name"] != "cineforge-desktop"}
    return sorted(rows)


def table(rows):
    out = ["| Component | Version | Licence (as declared) |", "|---|---|---|"]
    out += [f"| {n} | {v} | {lic} |" for n, v, lic in rows]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cargo-metadata")
    args = ap.parse_args()
    py, npm = python_rows(), npm_rows()
    rust = rust_rows(args.cargo_metadata) if args.cargo_metadata else None
    parts = [
        "# CineForge AI Studio - third-party notices",
        "",
        f"Generated {date.today().isoformat()} by scripts/release/make_notices.py from the components that ship in the "
        "package. Licence identifiers are as declared by each component; full licence texts are in each component's "
        "distribution (for Python packages, in the bundled *.dist-info folders).",
        "",
        "## Bundled fonts (Poster & Banner Studio)",
        "",
        "Shipped in `app/design/fonts` with their licence files: Noto Sans, Noto Serif, Noto Sans Devanagari, Gujarati, "
        "Bengali, Tamil, Telugu, Kannada, Malayalam, Gurmukhi, Oriya, Noto Serif Devanagari and Gujarati (The Noto "
        "Project Authors), Poppins (The Poppins Project Authors), Bebas Neue (Dharma Type), Anton (The Anton Project "
        "Authors) - all SIL Open Font License 1.1.",
        "",
        "## Not bundled (installed separately, under their own licences)",
        "",
        "| Component | Licence | Why not bundled |",
        "|---|---|---|",
        "| FFmpeg | LGPL-2.1+ / GPL-2.0+ (builds with libx264/libx265 are GPL) | Use the copy approved by IT; GPL redistribution not reviewed (operator decision 2026-11-22) |",
        "| Ollama | MIT | Optional local text runtime, installed by the user/IT |",
        "| ComfyUI | GPL-3.0 | Optional image runtime; GPL-3.0 (B-30): not redistributed |",
        "| ComfyUI_IPAdapter_plus | GPL-3.0 | Optional custom node; GPL-3.0 (B-30): not redistributed |",
        "| AI model weights (Qwen, SDXL checkpoints, IP-Adapter, CLIP-ViT-H) | Their own model licences | Large, separately licensed; never bundled |",
        "| Real-ESRGAN x4plus weights (Poster & Banner Studio upscaling; v0.1.0, SHA-256 4fa0d389...d682f1) | BSD-3-Clause (Xintao Wang) | Model file placed in ComfyUI's upscale_models folder by the user; not in the installer |",
        "| Piper runtime (optional; downloaded on request from Settings -> Piper text-to-speech, SHA-256 verified) | see below | Not in the installer; downloaded by the user from python.org and PyPI |",
        "| - piper-tts 1.9.0 | GPL-3.0-or-later | speech engine (github.com/OHF-Voice/piper1-gpl) |",
        "| - Python 3.12.10 embeddable (Windows x64) | PSF-2.0 | interpreter for the engine |",
        "| - onnxruntime 1.32.0 | MIT | inference (CPU) |",
        "| - numpy 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | |",
        "| - protobuf 7.37.0, flatbuffers 25.12.19, packaging 26.4, pathvalidate 3.3.1 | BSD-3-Clause, Apache-2.0, Apache-2.0 OR BSD-2-Clause, MIT | |",
        "| Piper voices | Per-voice dataset licences (shown per voice in Settings, from its MODEL_CARD; some are non-commercial) | Optional; each downloaded only when the user installs it |",
        "| Voice Studio runtime (optional, `install-voice-runtime.ps1`) | see below | Installed by the user into isolated environments; never bundled |",
        "| - Maya 2 Native weights + `maya3` code | Apache-2.0 | voice engine |",
        "| - Kyutai Mimi codec | CC-BY-4.0 (attribution: Kyutai) | used by Maya 2 Native |",
        "| - SpeechBrain ECAPA-TDNN (spkrec-ecapa-voxceleb), speechbrain | Apache-2.0 | speaker embedding |",
        "| - Qwen3-TTS 12Hz 1.7B Base, `qwen-tts` | Apache-2.0 | evaluated engine |",
        "| - Whisper large-v3 (Systran faster-whisper conversion), faster-whisper, CTranslate2 | MIT | local transcription / benchmark scoring |",
        "| - PyTorch, torchaudio | BSD-3-Clause | voice environments |",
        "| - triton-windows | MIT | Maya kernels on Windows |",
        "| - other packages of the voice environments | listed with licences in `<voice runtime>\\envs\\<name>.packages.json` | |",
        "| Microsoft Edge WebView2 Runtime | Microsoft software licence | Part of Windows 11; not redistributed (installer uses `skip`) |",
        "",
        "## Build tools (used to build the package, not shipped)",
        "",
        "PyInstaller 6.22.3 (GPL-2.0-or-later **with the bootloader exception**, which permits distributing the built "
        "executable under any terms), Rust/Cargo (MIT/Apache-2.0), Tauri CLI (MIT/Apache-2.0), Vite, TypeScript, ESLint, "
        "Vitest (MIT/Apache-2.0 family).",
        "",
        f"## Python packages in the local service ({len(py)})",
        "",
        "The Python runtime itself is distributed under the PSF License.",
        "",
        table(py),
        "",
        f"## JavaScript packages compiled into the user interface ({len(npm)})",
        "",
        table(npm),
        "",
        "Fonts: DM Sans and Space Grotesk via @fontsource (SIL Open Font License 1.1).",
        "",
    ]
    if rust is not None:
        parts += [f"## Rust crates in the desktop shell ({len(rust)})", "", table(rust), ""]
    else:
        parts += ["## Rust crates in the desktop shell", "",
                  "Listed at build time (scripts/windows/build/build-desktop.ps1 regenerates this file with "
                  "`cargo metadata`). Direct dependencies: tauri, tauri-build, tauri-plugin-single-instance "
                  "(MIT OR Apache-2.0), serde_json (MIT OR Apache-2.0).", ""]
    out = ROOT / "docs" / "release" / "THIRD_PARTY_NOTICES.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(parts), encoding="utf-8")
    print(f"wrote {out} ({len(py)} Python, {len(npm)} npm, {len(rust) if rust else 0} Rust)")


if __name__ == "__main__":
    main()
