"""Runtime status: GPU memory (via nvidia-smi when present) and loaded models."""

from app.portability.gpu import nvidia_devices


def gpu_status() -> list[dict] | None:
    """NVIDIA cards with memory readings, or None when nvidia-smi is missing or fails.

    The query itself lives in app.portability.gpu (portability X1); output is unchanged from 1.0.0."""
    return nvidia_devices()
