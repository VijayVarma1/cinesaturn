"""
Local text-to-speech providers. Both run as local processes on the CPU (they never take the GPU).

- windows_sapi: Windows' built-in speech engine (System.Speech) via PowerShell. No install, no admin rights.
- piper: rhasspy/piper (MIT). Needs piper.exe and *.onnx voices placed by the user/IT; never downloaded here.

base_url is "process://localhost" for both: they are local processes, not HTTP services.
"""

import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from app.ai.base import BaseProvider, ProviderError, ProviderUnavailableError
from app.core.config import CONFIG_DIR

AUDIO_CONFIG = CONFIG_DIR / "audio.json"
_NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def audio_settings() -> dict:
    if AUDIO_CONFIG.exists():
        try:
            return json.loads(AUDIO_CONFIG.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    return {}


class SpeechProvider(BaseProvider):
    """Common interface: synthesize(text, voice, settings, out_path) -> {"duration_ms", "sample_rate", ...}."""

    supports = {"rate": False, "pitch": False, "volume": False}

    def voices(self) -> list[dict]:
        raise NotImplementedError

    def list_models(self) -> list[str]:
        return [v["id"] for v in self.voices()]

    def synthesize(self, text: str, voice: str | None, settings: dict, out_path: Path) -> dict:
        raise NotImplementedError


_SAPI_VOICES = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$v = $s.GetInstalledVoices() | Where-Object { $_.Enabled } | ForEach-Object {
  @{ id = $_.VoiceInfo.Name; gender = "$($_.VoiceInfo.Gender)"; age = "$($_.VoiceInfo.Age)"; culture = "$($_.VoiceInfo.Culture)" } }
$s.Dispose()
ConvertTo-Json -InputObject @($v) -Compress
"""

_SAPI_SPEAK = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
if ($env:CF_VOICE) { $s.SelectVoice($env:CF_VOICE) }
$s.Rate = [int]$env:CF_RATE
$s.Volume = [int]$env:CF_VOLUME
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(48000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
$s.SetOutputToWaveFile($env:CF_OUT, $fmt)
$s.Speak([System.IO.File]::ReadAllText($env:CF_TEXT, [System.Text.Encoding]::UTF8))
$s.Dispose()
"""


def powershell_exe() -> str | None:
    """Windows PowerShell at its fixed system location first: it works when PATH is trimmed (locked-down
    computers) and cannot be shadowed by another powershell.exe earlier on PATH. PATH is only a fallback."""
    root = os.environ.get("SystemRoot") or os.environ.get("windir")
    if root:
        fixed = Path(root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        if fixed.is_file():
            return str(fixed)
    return shutil.which("powershell.exe") or shutil.which("powershell")


class WindowsSapiProvider(SpeechProvider):
    supports = {"rate": True, "pitch": False, "volume": True}

    def _powershell(self, script: str, env: dict | None = None, timeout: float = 120) -> str:
        exe = powershell_exe()
        if os.name != "nt" or not exe:
            raise ProviderUnavailableError("Windows speech (SAPI) is only available on Windows.", code="unavailable")
        try:
            out = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
                                 capture_output=True, text=True, timeout=timeout, env={**os.environ, **(env or {})},
                                 creationflags=_NO_WINDOW)
        except subprocess.TimeoutExpired as exc:
            raise ProviderError("Windows speech timed out.", code="timeout", retryable=True) from exc
        if out.returncode != 0:
            raise ProviderError(f"Windows speech failed: {out.stderr.strip()[-400:]}", code="provider_error")
        return out.stdout

    def health(self) -> dict:
        try:
            voices = self.voices()
        except ProviderError as exc:
            return {"status": "offline", "detail": exc.args[0] if exc.args else str(exc)}
        return {"status": "online" if voices else "offline", "voices": len(voices),
                "detail": f"{len(voices)} installed voice(s)" if voices else "No voices installed"}

    def voices(self) -> list[dict]:
        raw = self._powershell(_SAPI_VOICES, timeout=60).strip()
        data = json.loads(raw) if raw else []
        return data if isinstance(data, list) else [data]

    def synthesize(self, text: str, voice: str | None, settings: dict, out_path: Path) -> dict:
        # speed multiplier 0.5..2.0 -> SAPI rate -10..10 (approx. log2 scale x5); volume 0..1 -> 0..100
        import math

        speed = min(max(float(settings.get("speed", 1.0)), 0.5), 2.0)
        rate = max(-10, min(10, round(math.log2(speed) * 10)))
        volume = max(0, min(100, round(float(settings.get("volume", 1.0)) * 100)))
        with tempfile.TemporaryDirectory() as tmp:
            text_file = Path(tmp) / "line.txt"
            text_file.write_text(text, encoding="utf-8")
            started = time.monotonic()
            self._powershell(_SAPI_SPEAK, {"CF_VOICE": voice or "", "CF_RATE": str(rate), "CF_VOLUME": str(volume),
                                           "CF_OUT": str(out_path), "CF_TEXT": str(text_file)})
        if not out_path.exists() or out_path.stat().st_size < 100:
            raise ProviderError("Windows speech produced no audio.", code="invalid_output")
        return {"engine": "windows_sapi", "rate": rate, "volume": volume, "pitch_applied": False,
                "elapsed_ms": int((time.monotonic() - started) * 1000)}


class PiperProvider(SpeechProvider):
    supports = {"rate": True, "pitch": False, "volume": False}

    def _paths(self) -> tuple[str | None, Path | None]:
        cfg = audio_settings()
        exe = cfg.get("piper_path") or shutil.which("piper")
        voices = Path(cfg["piper_voices_dir"]) if cfg.get("piper_voices_dir") else None
        return (exe if exe and Path(exe).exists() else None), voices

    def health(self) -> dict:
        exe, folder = self._paths()
        if not exe:
            return {"status": "offline", "detail": "Piper is not installed (optional). To use it, place piper.exe and its "
                                                    "voices in a folder and set piper_path in audio.json in the settings "
                                                    "folder (Settings -> Storage locations). Windows SAPI works without it."}
        voices = self.voices()
        return {"status": "online" if voices else "offline", "voices": len(voices),
                "detail": f"{len(voices)} voice(s) in {folder}" if voices else "No *.onnx voices found"}

    def voices(self) -> list[dict]:
        _, folder = self._paths()
        if not folder or not folder.exists():
            return []
        return [{"id": p.stem, "path": str(p)} for p in sorted(folder.glob("*.onnx")) if p.with_suffix(".onnx.json").exists()
                or Path(str(p) + ".json").exists()]

    def synthesize(self, text: str, voice: str | None, settings: dict, out_path: Path) -> dict:
        exe, _ = self._paths()
        if not exe:
            raise ProviderUnavailableError("Piper is not installed.", code="unavailable")
        match = next((v for v in self.voices() if v["id"] == voice), None) or (self.voices() or [None])[0]
        if match is None:
            raise ProviderUnavailableError("No Piper voice is installed.", code="unavailable")
        speed = min(max(float(settings.get("speed", 1.0)), 0.5), 2.0)
        started = time.monotonic()
        try:
            out = subprocess.run([exe, "--model", match["path"], "--output_file", str(out_path),
                                  "--length_scale", f"{1 / speed:.3f}"], input=text, capture_output=True, text=True,
                                 timeout=300, creationflags=_NO_WINDOW, encoding="utf-8")
        except subprocess.TimeoutExpired as exc:
            raise ProviderError("Piper timed out.", code="timeout", retryable=True) from exc
        if out.returncode != 0 or not out_path.exists():
            raise ProviderError(f"Piper failed: {out.stderr.strip()[-400:]}", code="provider_error")
        return {"engine": "piper", "voice_model": match["path"], "length_scale": round(1 / speed, 3),
                "pitch_applied": False, "elapsed_ms": int((time.monotonic() - started) * 1000)}
