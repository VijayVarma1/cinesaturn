"""Platform-aware locations: app data folder, storage pointer, and the config/cache folders of a storage root.

Behaviour is unchanged from 1.0.0 on every platform:

* Windows: ``%LOCALAPPDATA%\\CineForgeStudio`` (pointer file ``location.json`` inside it).
* Elsewhere, or when LOCALAPPDATA is unset: ``~/.local/share/CineForgeStudio``.

The folder name is a legacy identifier and is kept on purpose (renaming it would orphan existing installations).
Platform-native locations such as ``~/Library/Application Support`` on macOS are deliberately NOT used yet:
switching would move where an existing installation looks for its data. That is portability phase X4 and needs a
migration with the old location as a fallback.
"""
from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from pathlib import Path

APP_FOLDER = "CineForgeStudio"     # legacy identifier: do not rename (existing pointers and data live here)
POINTER_NAME = "location.json"
CONFIG_SUBDIR = "config"
CACHE_SUBDIR = "temp"              # short-lived files; never copied when storage is relocated
RUNTIME_SUBDIR = "runtime"


def platform_name(os_name: str | None = None, sys_platform: str | None = None) -> str:
    """'windows', 'macos', 'linux' or 'other'. Arguments allow tests to simulate another platform."""
    os_name = os.name if os_name is None else os_name
    sys_platform = sys.platform if sys_platform is None else sys_platform
    if os_name == "nt":
        return "windows"
    if sys_platform == "darwin":
        return "macos"
    if sys_platform.startswith("linux"):
        return "linux"
    return "other"


def local_app_base(env: Mapping[str, str] | None = None, home: Path | None = None) -> Path:
    """The per-user local application folder: LOCALAPPDATA when set, else ~/.local/share (as in 1.0.0)."""
    env = os.environ if env is None else env
    return Path(env.get("LOCALAPPDATA") or str((Path.home() if home is None else home) / ".local" / "share"))


def app_data_dir(env: Mapping[str, str] | None = None, home: Path | None = None) -> Path:
    """Folder that holds the storage pointer; also the default storage root when nothing else is chosen."""
    return local_app_base(env, home) / APP_FOLDER


def storage_pointer_file(env: Mapping[str, str] | None = None, home: Path | None = None) -> Path:
    """The file recording the chosen storage root (written only by an explicit relocation)."""
    return app_data_dir(env, home) / POINTER_NAME


def config_dir(root: Path) -> Path:
    """Editable settings of a storage root."""
    return Path(root) / CONFIG_SUBDIR


def cache_dir(root: Path) -> Path:
    """Short-lived files of a storage root."""
    return Path(root) / CACHE_SUBDIR


def runtime_dir(root: Path) -> Path:
    """Process state of a storage root (locks, PIDs)."""
    return Path(root) / RUNTIME_SUBDIR
