"""
FFmpeg render backend (CLI). Replaceable: the timeline engine only calls build_command()/run()/probe().

Discovery order: CINEFORGE_FFMPEG env var -> backend/config/render.json {"ffmpeg_path": ...} -> PATH.
Nothing is downloaded or installed automatically.

Licensing note: builds that include libx264/libx265 are GPL. Fine for internal use; an installer that
redistributes FFmpeg needs an LGPL build (H.264 via NVENC/openh264) - reviewed in Phase 8.
"""

import json
import os
import re
import shutil
import subprocess
import threading
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

from app.core.config import CONFIG_DIR

CONFIG_FILE = CONFIG_DIR / "render.json"
XFADE = {"dissolve": "fade", "fade_to_black": "fadeblack", "wipe": "wipeleft"}
SUPERSAMPLE = 2  # motion is computed on a 2x image so slow zooms/pans do not jitter


class FFmpegError(Exception):
    pass


def _configured_path() -> str | None:
    env = os.environ.get("CINEFORGE_FFMPEG")
    if env:
        return env
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8")).get("ffmpeg_path") or None
        except (OSError, ValueError):
            return None
    return None


@lru_cache(maxsize=1)
def discover() -> dict:
    """Locate ffmpeg/ffprobe and report version and the encoders this build offers."""
    configured = _configured_path()
    ffmpeg = configured if configured and Path(configured).exists() else shutil.which("ffmpeg")
    if not ffmpeg:
        return {"available": False, "path": None, "configured": configured,
                "detail": "FFmpeg was not found. Install an approved FFmpeg and set its path in "
                          "Settings -> Renderer (stored as ffmpeg_path in render.json in the settings folder), "
                          "or put it on PATH. FFmpeg is not bundled with Cinesaturn."}
    sibling = Path(ffmpeg).with_name("ffprobe" + Path(ffmpeg).suffix)
    ffprobe = str(sibling) if sibling.exists() else shutil.which("ffprobe")
    try:
        version = subprocess.run([ffmpeg, "-hide_banner", "-version"], capture_output=True, text=True,
                                 timeout=15).stdout.splitlines()[0]
        encoders = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True,
                                  timeout=15).stdout
        filters = subprocess.run([ffmpeg, "-hide_banner", "-filters"], capture_output=True, text=True,
                                 timeout=15).stdout
    except (OSError, subprocess.SubprocessError, IndexError) as exc:
        return {"available": False, "path": ffmpeg, "configured": configured, "detail": f"FFmpeg did not run: {exc}"}
    have = {name: bool(re.search(rf"\b{name}\b", encoders)) for name in
            ("libx264", "libx265", "h264_nvenc", "hevc_nvenc", "aac")}
    need = [f for f in ("xfade", "zoompan") if not re.search(rf"\b{f}\b", filters)]
    ok = bool(ffprobe) and have["libx264"] and not need
    detail = "Ready." if ok else ("Missing: " + ", ".join(
        (["ffprobe"] if not ffprobe else []) + (["libx264 encoder"] if not have["libx264"] else []) + need))
    return {"available": ok, "path": ffmpeg, "ffprobe": ffprobe, "configured": configured, "version": version,
            "encoders": have, "detail": detail}


class FFmpegPathError(ValueError):
    pass


def set_configured_path(path: str | None) -> dict:
    """Validate and save the FFmpeg location (None clears it). Merges into render.json; other keys are kept."""
    data = {}
    if CONFIG_FILE.exists():
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise FFmpegPathError(f"render.json could not be read: {exc}") from exc
    if path:
        candidate = Path(path.strip().strip('"')).expanduser()
        if candidate.is_dir():
            candidate = candidate / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
        if not candidate.is_file():
            raise FFmpegPathError(f"No file at {candidate}.")
        if candidate.stem.lower() != "ffmpeg":
            raise FFmpegPathError("Choose the ffmpeg executable (ffmpeg.exe), not another program.")
        try:
            first = subprocess.run([str(candidate), "-hide_banner", "-version"], capture_output=True, text=True,
                                   timeout=15).stdout.splitlines()[:1]
        except (OSError, subprocess.SubprocessError) as exc:
            raise FFmpegPathError(f"The file did not run: {exc}") from exc
        if not first or not first[0].startswith("ffmpeg version"):
            raise FFmpegPathError("The file ran but is not FFmpeg.")
        data["ffmpeg_path"] = str(candidate)
    else:
        data.pop("ffmpeg_path", None)
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(CONFIG_FILE)
    discover.cache_clear()
    return discover()


def _even(n: float) -> int:
    v = int(round(n))
    return v if v % 2 == 0 else v - 1


def _motion_exprs(motion: str, strength: float, frames: int) -> tuple[str, str, str]:
    """zoompan z/x/y expressions. 'on' is the output frame index."""
    n = max(frames - 1, 1)
    s = strength
    centre_x, centre_y = "(iw-iw/zoom)/2", "(ih-ih/zoom)/2"
    if motion == "zoom_in":
        return f"1+{s}*on/{n}", centre_x, centre_y
    if motion == "zoom_out":
        return f"1+{s}-{s}*on/{n}", centre_x, centre_y
    if motion == "pan_right":
        return f"1+{s}", f"(iw-iw/zoom)*on/{n}", centre_y
    if motion == "pan_left":
        return f"1+{s}", f"(iw-iw/zoom)*(1-on/{n})", centre_y
    if motion == "pan_down":
        return f"1+{s}", centre_x, f"(ih-ih/zoom)*on/{n}"
    if motion == "pan_up":
        return f"1+{s}", centre_x, f"(ih-ih/zoom)*(1-on/{n})"
    return "1", "0", "0"


MAX_STRETCH = 1.25   # a movement clip may play up to 25 % slower to fill its shot; then it holds its last frame


def _video_timing(clip: dict, fps: int) -> list[str]:
    """Filters that fit an animated clip to the shot's duration. A lip-sync clip is never re-timed: it holds its
    first frame until its line starts (video_offset, from the approved mix) and its last frame after it ends."""
    duration, seconds = clip["duration"], max(float(clip.get("video_seconds") or 0.1), 0.1)
    offset = max(0.0, min(float(clip.get("video_offset") or 0.0), duration))
    steps = []
    if clip.get("video_mode") != "lipsync" and seconds < duration:
        factor = min(duration / seconds, MAX_STRETCH)
        if factor > 1.001:
            steps.append(f"setpts={factor:.4f}*PTS")
    steps.append(f"fps={fps}")
    pad = f"tpad=stop_mode=clone:stop_duration={duration:.3f}"
    if offset > 0.001:
        pad += f":start_mode=clone:start_duration={offset:.3f}"
    steps.append(pad)
    return steps


def _clip_filter(i: int, clip: dict, src_w: int, src_h: int, out_w: int, out_h: int, framing: str, fps: int) -> str:
    frames = max(int(round(clip["duration"] * fps)), 1)
    z, x, y = _motion_exprs(clip["motion"], clip["motion_strength"], frames)
    steps = []
    if framing == "fill":  # crop the source to the output aspect around the focus point, then fill the frame
        target = out_w / out_h
        if src_w / src_h > target:
            cw, ch = _even(src_h * target), _even(src_h)
        else:
            cw, ch = _even(src_w), _even(src_w / target)
        cx = int(round((src_w - cw) * clip.get("focus_x", 0.5)))
        cy = int(round((src_h - ch) * clip.get("focus_y", 0.5)))
        steps.append(f"crop={cw}:{ch}:{cx}:{cy}")
        frame_w, frame_h = out_w, out_h
    else:  # fit: keep the whole composition, letterbox/pillarbox
        scale = min(out_w / src_w, out_h / src_h)
        frame_w, frame_h = _even(src_w * scale), _even(src_h * scale)
    if clip.get("source") == "video":   # Phase 11: an approved animated clip plays instead of the still
        steps = _video_timing(clip, fps) + steps + [f"scale={frame_w}:{frame_h}:flags=lanczos"]
    else:
        steps.append(f"scale={frame_w * SUPERSAMPLE}:{frame_h * SUPERSAMPLE}:flags=lanczos")
        steps.append(f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={frame_w}x{frame_h}:fps={fps}")
    if framing != "fill":
        steps.append(f"pad={out_w}:{out_h}:(ow-iw)/2:(oh-ih)/2:black")
    steps.append(f"setsar=1,format=yuv420p,trim=duration={clip['duration']},setpts=PTS-STARTPTS,settb=1/{fps}")
    return f"[{i}:v]" + ",".join(steps) + f"[v{i}]"


def build_command(ffmpeg: str, clips: list[dict], sources: list[tuple[str, int, int]], content: dict,
                  out_path: Path, out_w: int, out_h: int, quality: str = "preview") -> tuple[list[str], float]:
    """Return (argv, expected duration). sources[i] = (image path, width, height) for clips[i]."""
    fps, framing = content["fps"], content["framing"]
    args = [ffmpeg, "-hide_banner", "-y", "-nostdin", "-loglevel", "error", "-progress", "pipe:1", "-nostats"]
    for path, _, _ in sources:
        args += ["-i", path]
    parts = [_clip_filter(i, c, w, h, out_w, out_h, framing, fps) for i, (c, (_, w, h)) in enumerate(zip(clips, sources))]
    acc, length = "v0", clips[0]["duration"]
    for i in range(1, len(clips)):
        prev = clips[i - 1]
        label = f"a{i}"
        if prev["transition"] == "cut":
            # concat switches to a 1/1000000 timebase; xfade needs matching timebases (live Windows finding)
            parts.append(f"[{acc}][v{i}]concat=n=2:v=1:a=0,settb=1/{fps}[{label}]")
            length += clips[i]["duration"]
        else:
            d = prev["transition_duration"]
            parts.append(f"[{acc}][v{i}]xfade=transition={XFADE[prev['transition']]}:duration={d}:"
                         f"offset={length - d:.3f},settb=1/{fps}[{label}]")
            length += clips[i]["duration"] - d
        acc = label
    fades = []
    if content.get("fade_in"):
        fades.append(f"fade=t=in:st=0:d={content['fade_duration']}")
    if content.get("fade_out"):
        fades.append(f"fade=t=out:st={length - content['fade_duration']:.3f}:d={content['fade_duration']}")
    parts.append(f"[{acc}]" + (",".join(fades) + "," if fades else "") + "format=yuv420p[out]")
    args += ["-filter_complex", ";".join(parts), "-map", "[out]", "-an", "-r", str(fps)]
    if quality == "preview":
        args += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "28"]
    else:
        args += ["-c:v", "libx264", "-preset", "medium", "-crf", "18"]
    args += ["-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_path)]
    return args, round(length, 3)


def major_version(version: str | None) -> int:
    m = re.search(r"version n?(\d+)\.", version or "")
    return int(m.group(1)) if m else 99  # git/nightly builds ("N-...") are recent


def externalize_graph(args: list[str], graph_file: Path, version: str | None, threshold: int = 20000) -> list[str]:
    """Move a long filter graph into a file: Windows limits a command line to 32,767 characters."""
    if len(subprocess.list2cmdline(args)) <= threshold:
        return args
    i = args.index("-filter_complex")
    graph_file.write_text(args[i + 1], encoding="utf-8")
    flag = "-/filter_complex" if major_version(version) >= 7 else "-filter_complex_script"
    return args[:i] + [flag, str(graph_file)] + args[i + 2:]


def run(args: list[str], expected_seconds: float, on_progress: Callable[[float], None],
        register: Callable[[subprocess.Popen], None] | None = None) -> str:
    """Run FFmpeg, reporting progress (0..1). Returns stderr. Raises FFmpegError on failure."""
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, creationflags=flags)
    if register:
        register(proc)
    stderr_chunks: list[str] = []
    reader = threading.Thread(target=lambda: stderr_chunks.append(proc.stderr.read()), daemon=True)
    reader.start()
    for line in proc.stdout:
        key, _, value = line.strip().partition("=")
        if key == "out_time_us" and value.isdigit() and expected_seconds > 0:
            on_progress(min(int(value) / 1_000_000 / expected_seconds, 0.99))
    code = proc.wait()
    reader.join(timeout=5)
    stderr = "".join(stderr_chunks)
    if code != 0:
        raise FFmpegError(stderr.strip()[-1500:] or f"FFmpeg exited with code {code}")
    return stderr


def probe(ffprobe: str, path: Path) -> dict:
    out = subprocess.run([ffprobe, "-v", "error", "-show_entries",
                          "format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate,pix_fmt",
                          "-of", "json", str(path)], capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        raise FFmpegError(f"ffprobe could not read the output: {out.stderr.strip()[-500:]}")
    data = json.loads(out.stdout)
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    return {"duration": float(data.get("format", {}).get("duration", 0) or 0),
            "size": int(data.get("format", {}).get("size", 0) or 0),
            "video": video}


def probe_audio(ffprobe: str, path: Path) -> dict:
    out = subprocess.run([ffprobe, "-v", "error", "-show_entries",
                          "format=duration:stream=codec_type,codec_name,sample_rate,channels", "-of", "json", str(path)],
                         capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        raise FFmpegError(out.stderr.strip()[-300:] or "ffprobe failed")
    data = json.loads(out.stdout)
    audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    if audio is None:
        raise FFmpegError("no audio stream")
    return {"duration": round(float(data.get("format", {}).get("duration", 0) or 0), 3), "codec": audio.get("codec_name"),
            "sample_rate": int(audio.get("sample_rate") or 0), "channels": audio.get("channels")}
