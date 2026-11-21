"""Phase 8 (H-03/H-04, B-34): card and label text measured in the drawing font, checked in QA and in real frames.

Runs with whatever FFmpeg is installed: 4.4 in the dev VM, 8.1 on the Windows workstation
(scripts/windows/run-tests.ps1). The Phase 7.2 defects (overflow, box glyphs) were Windows-only."""

import subprocess

import pytest
from PIL import Image

from app.editing import ffmpeg, final
from tests.test_audio import speech  # noqa: F401  (fixture)
from tests.test_final import ready_project
from tests.test_images_gpu import engines  # noqa: F401  (fixture)

pytestmark = pytest.mark.skipif(not ffmpeg.discover()["available"] or not final.font_path(),
                                reason="FFmpeg or a font is not installed")
DISCLAIMER = "Fictional product used for acceptance testing. Terms and conditions apply to every subscription."


@pytest.fixture(autouse=True)
def small_profiles(monkeypatch):
    for name, (aspect, w, h) in {"1080p": ("16:9", 480, 270), "vertical_1080": ("9:16", 270, 480),
                                 "square_1080": ("1:1", 360, 360)}.items():
        monkeypatch.setitem(final.PROFILES, name, (aspect, w, h))


def test_wrap_is_measured_in_the_font():
    font = final.font_path()
    for w, h in ((1920, 1080), (1080, 1920), (1080, 1080)):
        size = final.text_size(w, h, 14, 24)
        for line in final.wrap_text(DISCLAIMER, size, w, final.CARD_FILL, font).split("\n"):
            assert final.text_width(line, size, font) <= w * final.CARD_FILL


def test_layout_check_flags_overflow_and_control_characters():
    font = final.font_path()
    s = {"outro_text": "Antidisestablishmentarianismsupercalifragilistic", "intro_text": "Bad\x07bell"}
    layout = final.text_layout(s, {"clips": []}, 270, 480, font)
    assert any(not x["fits"] for x in layout if x["kind"] == "outro card")
    assert any(x["bad_chars"] == ["0x7"] for x in layout if x["kind"] == "intro card")
    ok = final.text_layout({"outro_text": DISCLAIMER}, {"clips": [{"disclosure_label": "ILLUSTRATIVE — AI-GENERATED"}]},
                           1080, 1920, font)
    assert ok and all(x["fits"] and not x["bad_chars"] for x in ok)


def _white_columns(png_path):
    img = Image.open(png_path).convert("L")
    w, h = img.size
    px = img.load()
    cols = [x for x in range(w) if any(px[x, y] > 200 for y in range(h))]
    return w, cols


@pytest.mark.parametrize("fmt,profile", [("16:9", "1080p"), ("9:16", "vertical_1080"), ("1:1", "square_1080")])
def test_outro_card_renders_inside_the_frame(client, make_project, engines, speech, tmp_path, fmt, profile):  # noqa: F811
    pid, tl = ready_project(client, make_project, f"Text {fmt}", fmt)
    client.post(f"/api/projects/{pid}/timeline/{tl['id']}/approve", json={"acknowledge_warnings": True})
    r = client.post(f"/api/projects/{pid}/timeline/{tl['id']}/final",
                    json={"profile": profile, "subtitles": "none", "outro_text": DISCLAIMER})
    assert r.status_code == 202, r.text
    job = next(x for x in client.get(f"/api/projects/{pid}/timeline").json()["renders"] if x["id"] == r.json()["id"])
    assert job["status"] == "succeeded", job.get("error")
    qa = {c["check"]: c for c in job["output"]["qa"]["checks"]}
    assert qa["text fits the frame"]["passed"], qa["text fits the frame"]["detail"]
    from app.core.config import DATA_DIR
    film = next((DATA_DIR / "renders" / f"project_{pid}" / "final").glob("*.mp4"))
    frame = tmp_path / "outro.png"
    t = job["output"]["duration"] - 2.0          # middle of the 4 s outro card
    subprocess.run([ffmpeg.discover()["path"], "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(film),
                    "-frames:v", "1", str(frame)], check=True)
    w, cols = _white_columns(frame)
    assert cols, "no text visible on the outro card"
    assert min(cols) > w * 0.04 and max(cols) < w * 0.96, (min(cols), max(cols), w)   # nothing touches the edges
