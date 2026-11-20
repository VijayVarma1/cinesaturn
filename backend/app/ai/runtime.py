"""Runtime status: GPU memory (via nvidia-smi when present) and loaded models."""

import shutil
import subprocess


def gpu_status() -> list[dict] | None:
    exe = shutil.which("nvidia-smi")
    if exe is None:
        return None
    try:
        output = subprocess.run(
            [exe, "--query-gpu=name,memory.used,memory.total,utilization.gpu,temperature.gpu",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5, check=True,
        ).stdout
    except (subprocess.SubprocessError, OSError):
        return None

    gpus = []
    for line in output.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 5:
            continue
        name, used, total, util, temp = parts[:5]

        def num(value):
            try:
                return int(float(value))
            except ValueError:
                return None

        gpus.append({
            "name": name,
            "memory_used_mib": num(used),
            "memory_total_mib": num(total),
            "utilization_percent": num(util),
            "temperature_c": num(temp),
        })
    return gpus
