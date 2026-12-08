"""
Audio checks and conversions for Voice Studio (FFmpeg for decoding/encoding; pure Python for measurements).

Quality indicators are reported individually (duration, level, clipping, silence, noise floor, estimated
signal-to-noise, speech ratio). There is deliberately no invented overall "quality score".
"""
import math
import subprocess
import wave
from array import array
from pathlib import Path

from app.editing.ffmpeg import discover

WORK_RATE = 24000
WIN_S = 0.02
SILENCE_DB = -45.0

LIMITS = {
    "max_upload_bytes": 100 * 1024 * 1024,
    "recording_min_s": 1.0,
    "recording_max_s": 600.0,
    "reference_min_s": 3.0,
    "reference_max_s": 15.0,
    "min_sample_rate": 16000,
}


class AudioError(Exception):
    def __init__(self, message: str, code: str = "invalid_audio", status: int = 422):
        super().__init__(message)
        self.message, self.code, self.status = message, code, status


def ffmpeg_paths() -> tuple[str, str]:
    info = discover()
    if not info.get("path") or not info.get("ffprobe"):
        raise AudioError("FFmpeg is required for Voice Studio audio. Set its path in Settings -> Renderer.",
                         "ffmpeg_missing", 503)
    return info["path"], info["ffprobe"]


def probe(path: Path) -> dict:
    import json
    _, ffprobe = ffmpeg_paths()
    out = subprocess.run([ffprobe, "-v", "error", "-show_entries",
                          "format=duration,format_name:stream=codec_type,codec_name,sample_rate,channels",
                          "-of", "json", str(path)], capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        raise AudioError("The file could not be read as audio (damaged or not an audio file).", "corrupt")
    data = json.loads(out.stdout or "{}")
    a = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    if a is None:
        raise AudioError("The file has no audio track.", "no_audio")
    return {"format": data.get("format", {}).get("format_name", ""), "codec": a.get("codec_name"),
            "sample_rate": int(a.get("sample_rate") or 0), "channels": int(a.get("channels") or 0),
            "duration_s": round(float(data.get("format", {}).get("duration", 0) or 0), 3)}


def to_working_wav(src: Path, dst: Path, rate: int = WORK_RATE) -> None:
    """Decode anything FFmpeg reads into mono 16-bit PCM at `rate`. The source is never modified."""
    ffmpeg, _ = ffmpeg_paths()
    dst.parent.mkdir(parents=True, exist_ok=True)
    out = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-map", "0:a:0",
                          "-ac", "1", "-ar", str(rate), "-c:a", "pcm_s16le", str(dst)],
                         capture_output=True, text=True, timeout=300)
    if out.returncode != 0 or not dst.exists():
        raise AudioError("The audio could not be decoded (the file may be damaged).", "corrupt")


def read_pcm(path: Path) -> tuple[array, int]:
    with wave.open(str(path), "rb") as w:
        if w.getsampwidth() != 2:
            raise AudioError("Expected 16-bit PCM.", "format")
        rate, ch = w.getframerate(), w.getnchannels()
        data = array("h")
        data.frombytes(w.readframes(w.getnframes()))
    if ch > 1:
        data = array("h", (int(sum(data[i:i + ch]) / ch) for i in range(0, len(data), ch)))
    return data, rate


def write_pcm(path: Path, samples, rate: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = array("h", (max(-32768, min(32767, int(s))) for s in samples))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(buf.tobytes())


def _db(x: float) -> float:
    return 20 * math.log10(max(x, 1e-9))


def window_levels(samples: array, rate: int) -> list[float]:
    n = max(1, int(rate * WIN_S))
    out = []
    for i in range(0, len(samples) - n + 1, n):
        seg = samples[i:i + n]
        out.append(_db(math.sqrt(sum(s * s for s in seg) / n) / 32768.0))
    return out


def measure(path: Path) -> dict:
    """Indicators for a mono 16-bit WAV."""
    s, rate = read_pcm(path)
    if not s:
        return {"duration_s": 0.0, "empty": True}
    peak = max(abs(min(s)), abs(max(s)))
    clipped = sum(1 for x in s if x >= 32766 or x <= -32767) / len(s)
    lv = sorted(window_levels(s, rate))
    if not lv:
        lv = [-120.0]
    floor = lv[int(0.1 * (len(lv) - 1))]
    loud = lv[int(0.9 * (len(lv) - 1))]
    speech_thr = max(SILENCE_DB, floor + 12)
    speech = sum(1 for v in lv if v > speech_thr) / len(lv)
    silent = sum(1 for v in lv if v <= SILENCE_DB) / len(lv)
    rms = math.sqrt(sum(x * x for x in s) / len(s)) / 32768.0
    return {"duration_s": round(len(s) / rate, 3), "sample_rate": rate, "peak_dbfs": round(_db(peak / 32768.0), 1),
            "rms_dbfs": round(_db(rms), 1), "clipped_fraction": round(clipped, 5),
            "noise_floor_dbfs": round(floor, 1), "snr_estimate_db": round(loud - floor, 1),
            "speech_ratio": round(speech, 3), "silence_ratio": round(silent, 3)}


def assess(m: dict, probe_info: dict, *, for_reference: bool) -> tuple[str, list[str]]:
    """-> (status ok|warning|rejected, reasons). Thresholds are documented in VOICE_TRAINER_GUIDE.md."""
    bad, warn = [], []
    d = m.get("duration_s", 0)
    lo, hi = ((LIMITS["reference_min_s"], LIMITS["reference_max_s"]) if for_reference
              else (LIMITS["recording_min_s"], LIMITS["recording_max_s"]))
    if m.get("empty") or d < lo:
        bad.append(f"too short ({d:.1f} s; at least {lo:.0f} s)")
    if d > hi:
        (bad if not for_reference else warn).append(f"longer than {hi:.0f} s ({d:.1f} s)")
    if probe_info.get("sample_rate", 0) and probe_info["sample_rate"] < LIMITS["min_sample_rate"]:
        bad.append(f"sample rate {probe_info['sample_rate']} Hz is below {LIMITS['min_sample_rate']} Hz")
    elif probe_info.get("sample_rate", 0) and probe_info["sample_rate"] < 22050:
        warn.append(f"low sample rate ({probe_info['sample_rate']} Hz)")
    if not m.get("empty"):
        if m["speech_ratio"] < 0.25 or m["rms_dbfs"] < -50:
            bad.append("little or no speech detected (mostly silence)")
        if m["clipped_fraction"] > 0.01:
            bad.append(f"heavily clipped ({m['clipped_fraction'] * 100:.1f} % of samples at full scale)")
        elif m["clipped_fraction"] > 0.001:
            warn.append("some clipping")
        if m["snr_estimate_db"] < 10:
            bad.append(f"too noisy (speech only {m['snr_estimate_db']:.0f} dB above the background)")
        elif m["snr_estimate_db"] < 20:
            warn.append(f"background noise ({m['snr_estimate_db']:.0f} dB signal-to-noise)")
        if m["peak_dbfs"] < -30:
            warn.append("very quiet recording")
    status = "rejected" if bad else "warning" if warn else "ok"
    return status, bad + warn


def trim_and_level(src: Path, dst: Path, target_rms_dbfs: float = -20.0) -> dict:
    """Prepared reference: trim leading/trailing silence (keep 0.15 s), bring RMS to the target without clipping."""
    s, rate = read_pcm(src)
    n = max(1, int(rate * WIN_S))
    lv = window_levels(s, rate)
    active = [i for i, v in enumerate(lv) if v > SILENCE_DB]
    if not active:
        raise AudioError("No speech found to build a reference from.", "silent")
    pad = int(0.15 * rate)
    a, b = max(0, active[0] * n - pad), min(len(s), (active[-1] + 1) * n + pad)
    seg = s[a:b]
    rms = math.sqrt(sum(x * x for x in seg) / len(seg)) / 32768.0
    peak = max(abs(min(seg)), abs(max(seg))) / 32768.0
    gain = min(10 ** ((target_rms_dbfs - _db(rms)) / 20), 0.97 / max(peak, 1e-6))
    write_pcm(dst, (x * gain for x in seg), rate)
    return {"duration_s": round(len(seg) / rate, 3), "gain_db": round(_db(gain), 1)}


def concat_with_silence(parts: list[Path], dst: Path, gap_s: float, rate: int) -> float:
    """Stitch WAV segments in order with `gap_s` of silence between them (all resampled to `rate` first)."""
    out = array("h")
    gap = array("h", [0]) * int(gap_s * rate)
    for i, p in enumerate(parts):
        s, r = read_pcm(p)
        if r != rate:
            tmp = p.with_suffix(f".{rate}.wav")
            to_working_wav(p, tmp, rate)
            s, r = read_pcm(tmp)
            tmp.unlink(missing_ok=True)
        if i:
            out.extend(gap)
        out.extend(s)
    write_pcm(dst, out, rate)
    return round(len(out) / rate, 3)


def finish(src: Path, dst: Path, fmt: str = "wav", rate: int = 48000, channels: int = 1, loudness: float | None = -16.0,
           fade_ms: int = 10) -> Path:
    """Delivery file from the stitched original: resample, channels, EBU R128 loudness, short fades, WAV or MP3."""
    ffmpeg, _ = ffmpeg_paths()
    if fmt not in ("wav", "mp3"):
        raise AudioError("Format must be wav or mp3.", "format", 400)
    if rate not in (22050, 24000, 44100, 48000) or channels not in (1, 2):
        raise AudioError("Unsupported sample rate or channel count.", "format", 400)
    dur = measure(src)["duration_s"]
    flt = []
    if loudness is not None:
        flt.append(f"loudnorm=I={float(loudness):.1f}:TP=-1.5:LRA=11")
    f = fade_ms / 1000
    flt += [f"afade=t=in:st=0:d={f:.3f}", f"afade=t=out:st={max(0.0, dur - f):.3f}:d={f:.3f}"]
    codec = ["-c:a", "pcm_s16le"] if fmt == "wav" else ["-c:a", "libmp3lame", "-b:a", "192k"]
    dst.parent.mkdir(parents=True, exist_ok=True)
    out = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-af", ",".join(flt),
                          "-ar", str(rate), "-ac", str(channels), *codec, str(dst)],
                         capture_output=True, text=True, timeout=600)
    if out.returncode != 0:
        raise AudioError(f"FFmpeg could not write the {fmt.upper()} file: {out.stderr.strip()[-300:]}", "ffmpeg", 500)
    return dst
