"""
Local text-to-speech providers. Both run as local processes on the CPU (they never take the GPU).

- windows_sapi: Windows' built-in speech engine (System.Speech) via PowerShell. No install, no admin rights.
- piper: Piper voices installed and validated through Settings -> Piper text-to-speech (app.voice.piper).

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
from app.portability import system_tts
from app.portability.process import NO_WINDOW as _NO_WINDOW   # 0 outside Windows

AUDIO_CONFIG = CONFIG_DIR / "audio.json"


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
        if not system_tts.supported() or not exe:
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
    """Piper voices managed by Cinesaturn (app.voice.piper: runtime and voice library in Settings). CPU only.
    Conventional text-to-speech with pre-trained voices - not voice cloning."""

    supports = {"rate": True, "pitch": False, "volume": True}

    def health(self) -> dict:
        from app.voice import piper
        rt = piper.runtime_status()
        ready = [v for v in piper.installed_voices() if v["selectable"]]
        if rt["state"] != "ready" and not rt.get("legacy_exe"):
            detail = {"not_installed": "Piper is not installed (optional). Install it in Settings -> Piper "
                                       "text-to-speech. Windows SAPI works without it.",
                      "damaged": "The Piper runtime is damaged: " + "; ".join(rt["problems"]) + ". Use Repair.",
                      "not_validated": "The Piper runtime is installed but not validated yet.",
                      "failed": f"The Piper runtime failed validation: {rt.get('validation_error') or ''}"}
            return {"status": "offline", "detail": detail.get(rt["state"], rt["state"])}
        return {"status": "online" if ready else "offline", "voices": len(ready),
                "detail": f"{len(ready)} validated voice(s), CPU" if ready else
                          "No validated Piper voice. Install a voice in Settings -> Piper text-to-speech."}

    def voices(self) -> list[dict]:
        from app.voice import piper
        out = []
        for v in piper.installed_voices():
            if v["selectable"]:
                culture = (v.get("language_code") or "").replace("_", "-")
                out.append({"id": v["key"], "name": f"{v.get('name')} ({v.get('language_name')}, {v.get('quality')})",
                            "culture": culture, "gender": ""})   # Piper catalogues do not state a gender
        return out

    def synthesize(self, text: str, voice: str | None, settings: dict, out_path: Path) -> dict:
        from app.voice import piper
        ready = self.voices()
        if not ready:
            raise ProviderUnavailableError("No validated Piper voice is installed.", code="unavailable")
        key = voice if any(v["id"] == voice for v in ready) else ready[0]["id"]
        started = time.monotonic()
        try:
            res = piper.synthesize_items(key, [{"text": text, "out": str(out_path)}],
                                         {"speed": settings.get("speed", 1.0), "volume": settings.get("volume", 1.0)})
        except piper.PiperError as exc:
            if exc.code in ("not_installed", "voice_missing"):
                raise ProviderUnavailableError(exc.message, code="unavailable") from exc
            raise ProviderError(exc.message, code=exc.code, retryable=exc.code == "timeout") from exc
        return {"engine": "piper", "voice_model": key, "sample_rate": res.get("sample_rate"),
                "pitch_applied": False, "elapsed_ms": int((time.monotonic() - started) * 1000)}
