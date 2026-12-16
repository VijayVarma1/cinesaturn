"""Draft transcripts with the local transcription tool (tools environment, CPU). Optional: without it the user
types the transcript. Nothing is sent over the network; the audio path stays on this computer."""
import json
import os
import subprocess

from app.core.config import BACKEND_DIR
from app.voice import runtime, storage
from app.portability.process import NO_WINDOW as _NO_WINDOW   # 0 outside Windows

SCRIPT = BACKEND_DIR / "voice_runtime" / "transcribe.py"


def available() -> bool:
    return bool(runtime.env_python("tools")) and "Systran/faster-whisper-large-v3" in runtime.manifest().get("models", {})


def transcribe(wav, language: str | None = None, timeout: float = 600) -> dict:
    py = runtime.env_python("tools")
    if not available():
        raise runtime.RuntimeUnavailable("Local transcription is not installed (voice runtime 'tools'). Type the transcript.")
    root = storage.runtime_dir()
    env = dict(os.environ, HF_HUB_OFFLINE="1", PYTHONUTF8="1", PYTHONIOENCODING="utf-8",
               HF_HOME=str(root / "cache" / "hf"))
    args = [str(py), str(SCRIPT), "--models", str(runtime.models_dir()), "--wav", str(wav)]
    if language:
        args += ["--lang", language]
    out = subprocess.run(args, capture_output=True, timeout=timeout, env=env, creationflags=_NO_WINDOW)
    if out.returncode != 0:
        raise runtime.RuntimeUnavailable("Transcription failed: " + out.stderr.decode("utf-8", "replace")[-300:])
    return json.loads(out.stdout.decode("utf-8"))
