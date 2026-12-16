"""The operating system's built-in speech engine.

Windows: Windows SAPI (System.Speech via Windows PowerShell), provider id ``windows_sapi`` — unchanged.
Other platforms: no system engine is integrated in 1.0.0; Piper (provider ``piper``) is the offline engine there
and stays available everywhere, independently of this module.
"""
from __future__ import annotations

from app.portability.paths import platform_name

_ENGINES = {"windows": "windows_sapi"}


def provider_id(platform: str | None = None) -> str | None:
    """Provider id of the system speech engine on this platform, or None when there is none."""
    return _ENGINES.get(platform_name() if platform is None else platform)


def supported(platform: str | None = None) -> bool:
    return provider_id(platform) is not None


def describe(platform: str | None = None) -> dict:
    platform = platform_name() if platform is None else platform
    pid = provider_id(platform)
    return {"platform": platform, "provider": pid, "supported": pid is not None,
            "reason": None if pid else "No system speech engine is integrated on this platform; use Piper."}
