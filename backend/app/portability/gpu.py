"""GPU capability detection.

1.0.0 supports NVIDIA GPUs only, detected with ``nvidia-smi`` (Windows validated; the same query runs wherever
nvidia-smi exists). No other GPU backend (AMD ROCm, Apple MPS, Intel) is detected or claimed: on a machine without
nvidia-smi the capability reports ``supported: False`` with the reason, and the app uses Standard Mode.
"""
from __future__ import annotations

import shutil
import subprocess

from app.portability.paths import platform_name

BACKEND_NVIDIA = "nvidia-smi"
_QUERY = "--query-gpu=name,memory.used,memory.total,utilization.gpu,temperature.gpu"


def _num(value: str) -> int | None:
    try:
        return int(float(value))
    except ValueError:
        return None


def parse_nvidia_smi(output: str) -> list[dict]:
    """Parse ``nvidia-smi --format=csv,noheader,nounits`` output for the query above."""
    gpus = []
    for line in output.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 5:
            continue
        name, used, total, util, temp = parts[:5]
        gpus.append({"name": name, "memory_used_mib": _num(used), "memory_total_mib": _num(total),
                     "utilization_percent": _num(util), "temperature_c": _num(temp)})
    return gpus


def nvidia_devices() -> list[dict] | None:
    """NVIDIA cards with memory readings, or None when nvidia-smi is missing or fails (unchanged from 1.0.0)."""
    exe = shutil.which("nvidia-smi")
    if exe is None:
        return None
    try:
        output = subprocess.run([exe, _QUERY, "--format=csv,noheader,nounits"],
                                capture_output=True, text=True, timeout=5, check=True).stdout
    except (subprocess.SubprocessError, OSError):
        return None
    return parse_nvidia_smi(output)


def capability(devices: list[dict] | None = None, platform: str | None = None) -> dict:
    """What GPU acceleration this machine offers to Cinesaturn. ``devices`` lets tests supply a reading."""
    platform = platform_name() if platform is None else platform
    devices = nvidia_devices() if devices is None else devices
    if devices:
        return {"supported": True, "backend": BACKEND_NVIDIA, "platform": platform, "devices": devices, "reason": None}
    reason = "No NVIDIA GPU detected (nvidia-smi not found or no device)."
    if platform == "macos":
        reason = "GPU acceleration is not supported on macOS in this version (NVIDIA GPUs only)."
    return {"supported": False, "backend": None, "platform": platform, "devices": [], "reason": reason}
