# PyInstaller spec for the packaged CineForge local service (Phase 9).
# Build on Windows with scripts\windows\build\build-backend.ps1 (never by hand into a development environment).
# Output: backend\dist\cineforge-backend\  (onedir: faster start, friendlier to endpoint protection than onefile)
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

BACKEND = Path(SPECPATH).resolve().parent

hidden = (
    ["main"]
    + collect_submodules("app")
    + collect_submodules("uvicorn")
    + collect_submodules("alembic")
    + ["sqlalchemy.dialects.sqlite", "multipart", "python_multipart"]
    + collect_submodules("uharfbuzz") + ["resvg_py"]          # Poster & Banner Studio: text shaping, rendering
)
datas = [
    (str(BACKEND / "migrations" / "env.py"), "migrations"),
    (str(BACKEND / "migrations" / "script.py.mako"), "migrations"),
    (str(BACKEND / "migrations" / "versions"), "migrations/versions"),
    (str(BACKEND / "app" / "workflows" / "definitions"), "app/workflows/definitions"),
    (str(BACKEND / "config" / "ai_providers.json"), "config"),
    (str(BACKEND / "config" / "previous_defaults.json"), "config"),   # lets the launcher refresh unedited settings
    (str(BACKEND / "config" / "voice_engines.json"), "config"),       # Voice Studio: measured language matrix
    (str(BACKEND / "config" / "image_models.json"), "config"),        # image-model catalogue (calibrated settings, licences)
    (str(BACKEND / "voice_runtime"), "voice_runtime"),                # Voice Studio worker; runs in the separate voice env
    (str(BACKEND / "app" / "design" / "fonts"), "app/design/fonts"),          # Poster & Banner Studio: OFL fonts
    (str(BACKEND / "app" / "design" / "presets.json"), "app/design"),         # formats, categories, quality levels
    # About → README / Architecture / Acknowledgements: the real documents, shown by /api/docs
    (str(BACKEND.parent / "README.md"), "docs_bundle"),
    (str(BACKEND.parent / "docs"), "docs_bundle/docs"),
]
datas += collect_data_files("reportlab") + collect_data_files("docx") + collect_data_files("alembic")

a = Analysis(
    [str(BACKEND / "cineforge_desktop.py")],
    pathex=[str(BACKEND)],
    hiddenimports=hidden,
    datas=datas,
    # Not used by CineForge. numpy/websockets were picked up from a per-user site-packages in the first build;
    # the build script now disables user site-packages as well.
    excludes=["pytest", "_pytest", "tkinter", "psycopg", "psycopg_binary", "IPython", "matplotlib", "numpy",
              "websockets"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="cineforge-backend",
    console=True,            # stdout carries the READY line; the desktop shell hides the window (CREATE_NO_WINDOW)
    upx=False,               # compressed executables trigger endpoint-protection heuristics
    icon=str(BACKEND.parent / "frontend" / "src-tauri" / "icons" / "icon.ico"),
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="cineforge-backend")
