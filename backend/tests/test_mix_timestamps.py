"""Regression tests: the audio mix is always padded to the full timeline.

With FFmpeg 8.0.x, amix can emit frames without timestamps, depending on thread timing, and in 8.0 and 8.1 adelay
can do the same before a trimmed clip. apad then gave its padding invalid timestamps, atrim discarded it, and the
mix ended early instead of at the end of the timeline.
build_mix_command rebuilds the timestamps from the sample count before padding, which these tests pin down.
"""
import struct
import subprocess
import wave

import pytest

from app.audio.mix import build_mix_command
from app.editing import ffmpeg

TOOL = ffmpeg.discover()
needs_ffmpeg = pytest.mark.skipif(not TOOL["available"], reason="FFmpeg not installed")
RATE = 48000
CLIP = 1.333                      # the clip length the acceptance scenarios produce


def _tone(path, seconds=CLIP, freq=330.0):
    """A mono 48 kHz tone with no silence at either end, so clip boundaries can be found in the mix."""
    n = int(seconds * RATE)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", 9000 if (i * freq * 2 // RATE) % 2 else -9000) for i in range(n)))
    return str(path)


def _content(ducking=False):
    return {"tracks": {t: {"volume_db": 0.0, "mute": False, "solo": False}
                       for t in ("narration", "dialogue", "music", "ambience", "sfx")},
            "ducking_enabled": ducking, "ducking_db": 12.0 if ducking else 0.0}


def _clip(start, track="narration"):
    return {"track": track, "start": start, "trim_in": 0.0, "duration": CLIP, "loop": False, "gain_db": 0.0,
            "fade_in": 0.0, "fade_out": 0.0}


def _clips(tmp_path, starts, tracks=None):
    tracks = tracks or ["narration"] * len(starts)
    return [(_clip(s, t), _tone(tmp_path / f"clip{i}.wav", freq=220.0 + 40 * i))
            for i, (s, t) in enumerate(zip(starts, tracks))]


def _graph(args):
    return args[args.index("-filter_complex") + 1]


def _render(args):
    result = subprocess.run(args, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    assert result.returncode == 0, result.stderr[-800:]
    with wave.open(args[-1], "rb") as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (RATE, 2, 2)
        return w.getnframes(), w.readframes(w.getnframes())


def _left(pcm):
    return struct.unpack(f"<{len(pcm) // 2}h", pcm)[::2]


def _without_timestamps(args):
    """The same command with every frame leaving the mixer stripped of its timestamp (asetpts=0/0 -> NOPTS)."""
    graph = _graph(args)
    assert graph.count("[mix];[mix]") == 1
    args = list(args)
    args[args.index("-filter_complex") + 1] = graph.replace("[mix];[mix]", "[mixraw];[mixraw]asetpts=0/0[mix];[mix]")
    return args


# B. command construction -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("starts,tracks,ducking", [
    ([], None, False),                                           # no clips: silent anullsrc
    ([0.5], None, False),                                        # one clip: anull
    ([0.5, 5.5, 10.5], None, False),                             # one group: amix
    ([0.5, 2.0, 4.0], ["narration", "music", "sfx"], False),     # outer amix of speech, bed and sfx
    ([0.5, 2.0, 4.0], ["narration", "music", "sfx"], True),      # outer amix after ducking
])
def test_timestamps_are_rebuilt_immediately_before_padding_and_trimming(tmp_path, starts, tracks, ducking):
    args = build_mix_command("ffmpeg", _clips(tmp_path, starts, tracks), _content(ducking), 15.0, tmp_path / "o.wav")
    final = _graph(args).split(";")[-1]
    assert final == "[mix]asetpts=N/SR/TB,apad=whole_dur=15.000,atrim=duration=15.000[out]"
    assert args[-9:] == ["-map", "[out]", "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(tmp_path / "o.wav")]


# A. deterministic: frames without timestamps reach the padding --------------------------------------------------

@needs_ffmpeg
@pytest.mark.parametrize("starts,tracks,length", [
    ([0.5, 5.5, 10.5], None, 15.0),
    ([0.5, 20.5, 40.5, 60.5, 80.5], None, 100.0),
    ([0.5, 2.0, 4.0], ["narration", "music", "sfx"], 15.0),
])
def test_mix_is_padded_to_the_timeline_even_when_mixer_timestamps_are_missing(tmp_path, starts, tracks, length):
    args = _without_timestamps(build_mix_command(TOOL["path"], _clips(tmp_path, starts, tracks), _content(),
                                                 length, tmp_path / "o.wav"))
    frames, _ = _render(args)
    assert frames == round(length * RATE)


# C + D. exact sample counts over repeated real renders ----------------------------------------------------------

@needs_ffmpeg
@pytest.mark.parametrize("starts,length,expected,repeats", [
    ([0.5, 5.5, 10.5], 15.0, 720_000, 40),
    ([0.5, 20.5, 40.5, 60.5, 80.5], 100.0, 4_800_000, 20),
])
def test_repeated_renders_have_the_exact_sample_count_and_clip_timing(tmp_path, starts, length, expected, repeats):
    args = build_mix_command(TOOL["path"], _clips(tmp_path, starts), _content(), length, tmp_path / "o.wav")
    renders = set()
    for _ in range(repeats):
        frames, pcm = _render(args)
        assert frames == expected
        renders.add(pcm)
    assert len(renders) == 1                                     # identical audio every time
    left = _left(renders.pop())
    assert max(abs(v) for v in left) < 32767                     # no clipping
    for start in starts:                                         # each clip starts on its sample, no added delay
        first = round(start * RATE)
        assert not any(left[first - 480:first])
        assert any(left[first:first + 480])
        end = first + int(CLIP * RATE)
        assert not any(left[end + 1:end + 480])
    assert not any(left[round((starts[-1] + CLIP) * RATE) + 1:])  # the padding is silence to the end


@needs_ffmpeg
def test_mix_whose_first_clip_is_trimmed_and_faded_reaches_the_end_of_the_timeline(tmp_path):
    # FFmpeg 8.x adelay can give the delay before such a clip no timestamp, which every later mixed frame inherits;
    # before the timestamps were rebuilt this mix ended after 0.25 s of silence, every time, with FFmpeg 8.0 and 8.1
    first = {**_clip(0.25), "trim_in": 0.2, "duration": 1.0, "fade_in": 0.3, "fade_out": 0.5, "gain_db": -3.0}
    clips = [(first, _tone(tmp_path / "a.wav")), (_clip(3.0), _tone(tmp_path / "b.wav", freq=440.0))]
    frames, pcm = _render(build_mix_command(TOOL["path"], clips, _content(), 9.0, tmp_path / "o.wav"))
    assert frames == 432_000
    left = _left(pcm)
    assert not any(left[:12_000]) and any(left[12_000:12_480])       # first clip starts at 0.25 s
    assert any(left[144_000:144_480]) and not any(left[144_000 + 63_985:])  # second at 3.0 s, then silence
