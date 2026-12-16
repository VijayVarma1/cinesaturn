"""Poster & Banner Studio: text shaping and layout, document model, brief guard, presets, QA, artwork jobs (with a
fake image provider), versions and approval, exports and the Asset Library."""
import io
import json
import types

import pytest
from PIL import Image

from app.design import brief as briefs
from app.design import document, fonts, presets, qa, render, service, textlayout


def png(w, h, color=(30, 60, 90), flat=True):
    buf = io.BytesIO()
    im = Image.new("RGB", (w, h), color)
    if not flat:                       # a smooth gradient: passes the technical check like a real picture
        im = Image.linear_gradient("L").resize((w, h)).convert("RGB")
    im.save(buf, "PNG")
    return buf.getvalue()


# ------------------------------------------------------------------ text

def _glyphs(text, family="Noto Sans"):
    lay = textlayout.layout(text, family=family, size=40)
    return lay, lay.paths.count("M")


def test_indic_conjuncts_are_shaped_not_drawn_letter_by_letter():
    # क्ष is three code points (KA, VIRAMA, SSA) but one conjunct glyph; unshaped text would show a visible virama.
    for text in ("क्ष", "प्र", "শ্র", "ક્ષ", "க்ஷ"):
        lay = textlayout.layout(text, size=40)
        assert lay.paths and not lay.missing, text
        assert len(lay.fonts_used) == 1
    hindi = textlayout.layout("सुरक्षा पहले", family="Noto Sans", size=40)
    assert "NotoSansDevanagari-Regular.ttf" in hindi.fonts_used and hindi.fallback  # Noto Sans has no Devanagari
    poppins = textlayout.layout("सुरक्षा पहले", family="Poppins", weight=700, size=40)
    assert poppins.fonts_used == ["Poppins-Bold.ttf"] and not poppins.fallback        # Poppins covers Devanagari


def test_bengali_ra_phala_matches_reference_shaping():
    """resvg's own text engine broke প্র into প্‌র (found in Phase 0); HarfBuzz forms the conjunct: fewer glyph
    outlines than code points."""
    import uharfbuzz as hb
    path = str(fonts.FONT_DIR / "NotoSansBengali-Regular.ttf")
    face = hb.Face(hb.Blob.from_file_path(path))
    buf = hb.Buffer()
    buf.add_str("প্র")
    buf.guess_segment_properties()
    hb.shape(hb.Font(face), buf, {})
    assert len(buf.glyph_infos) < 3


def test_wrapping_alignment_overflow_and_missing_characters():
    lay = textlayout.layout("Safety first every single day", size=60, box_width=400, box_height=1000, align="center")
    assert len(lay.lines) >= 2 and all(l["width"] <= 400.5 for l in lay.lines)
    assert " ".join(l["text"] for l in lay.lines) == "Safety first every single day"
    assert not lay.overflow
    tight = textlayout.layout("Safety first every single day", size=60, box_width=400, box_height=80)
    assert tight.overflow and "height" in tight.overflow_reason
    wide = textlayout.layout("Supercalifragilistic", size=80, box_width=200)
    assert wide.overflow
    snow = textlayout.layout("A ☃ B", size=40)
    assert snow.missing == "☃"
    spaced = textlayout.layout("AB", size=40, letter_spacing=10)
    plain = textlayout.layout("AB", size=40)
    assert abs(spaced.width - plain.width - 10) < 0.01        # spacing between letters, not after the last
    two = textlayout.layout("one\ntwo", size=40, line_height=1.5)
    assert [l["text"] for l in two.lines] == ["one", "two"]
    assert two.lines[1]["baseline"] - two.lines[0]["baseline"] == pytest.approx(60)


def test_font_check_reports_fallback_and_missing():
    r = fonts.check_text("Bebas Neue", 400, "सुरक्षा ☃")
    assert "☃" in r["missing_characters"] and r["fallback_characters"]
    assert fonts.check_text("Poppins", 700, "Safety")["fallback_characters"] == ""
    assert all(f["licence"] == "OFL-1.1" for f in fonts.catalogue())
    for f in fonts.FAMILIES.values():
        assert (fonts.FONT_DIR / f["licence_file"]).is_file()
        for file in f["weights"].values():
            assert (fonts.FONT_DIR / file).is_file()


# ------------------------------------------------------------------ document

def test_document_validation_and_svg_has_no_live_text():
    doc = document.normalize({"canvas": {"width": 800, "height": 1200}, "layers": [
        {"type": "text", "x": 10, "y": 10, "w": 700, "h": 200, "text": {"content": "नमस्ते Hello", "color": "#ffffff"}},
        {"type": "shape", "shape": {"kind": "gradient"}},
        {"type": "image", "image": {"file": "artwork/a.png", "iw": 10, "ih": 10}}]})
    svg = document.to_svg(doc, href=lambda f: f)
    assert "<text" not in svg and "<path d=" in svg and "linearGradient" in svg and 'href="artwork/a.png"' in svg
    for bad, msg in [({"canvas": {"width": 5, "height": 100}}, "Canvas width"),
                     ({"canvas": {"width": 100, "height": 100}, "layers": [{"type": "video"}]}, "image, text or shape"),
                     ({"canvas": {"width": 100, "height": 100}, "layers": [{"type": "image", "image": {"file": "../x.png"}}]}, "inside"),
                     ({"canvas": {"width": 100, "height": 100}, "layers": [{"type": "image", "image": {"file": "C:/x.png"}}]}, "inside"),
                     ({"canvas": {"width": 100, "height": 100}, "layers": [{"type": "text", "text": {"color": "red"}}]}, "colour")]:
        with pytest.raises(document.DocumentError, match=msg):
            document.normalize(bad)
    assert document.digest(doc) == document.digest(json.loads(json.dumps(doc)))


def test_render_is_deterministic_and_text_sharp_at_any_scale(tmp_path):
    doc = document.normalize({"canvas": {"width": 400, "height": 200, "background": "#000000"}, "layers": [
        {"type": "text", "x": 0, "y": 0, "w": 400, "h": 200, "text": {"content": "सुरक्षा", "size": 80, "color": "#ffffff",
                                                                  "align": "center", "valign": "middle"}}]})
    a, fa = render.rasterize(doc, tmp_path)
    b, _ = render.rasterize(doc, tmp_path)
    assert a == b and fa["width"] == 400
    big, fb = render.rasterize(doc, tmp_path, scale=4)
    assert (fb["width"], fb["height"]) == (1600, 800)
    with pytest.raises(render.RenderError, match="megapixels"):
        render.rasterize(doc, tmp_path, scale=200)


# ------------------------------------------------------------------ brief

def test_brief_guard_removes_invented_facts():
    req = 'Safety week poster, 15/12/2026 at Gate 2 canteen. Call 98250 12345. Headline "Safety starts with me"'
    clean, removed = briefs.guard(req, {
        "headline": "Safety starts with me", "date_time": "15 December 2026", "venue": "Gate 2 canteen",
        "contact": "98250 12345, safety@example.com", "price": "Rs 499", "cta": "Join us on 20 Jan",
        "body": "May everyone stay safe"})
    assert clean["headline"] == "Safety starts with me" and clean["date_time"] == "15 December 2026"
    assert clean["venue"] == "Gate 2 canteen" and clean["body"] == "May everyone stay safe"
    gone = {r["field"] for r in removed}
    assert gone == {"contact", "price", "cta"}
    clean2, removed2 = briefs.guard("Diwali greeting from our team", {"date_time": "1 November", "venue": "Town hall"})
    assert not clean2["date_time"] and not clean2["venue"] and len(removed2) == 2
    q = briefs.quick('Poster for "Fire drill" next week')
    assert q["headline"] == "Fire drill" and q["date_time"] == ""
    assert briefs.required_roles({"headline": "x", "cta": "y"}) == ["cta", "headline"]


# ------------------------------------------------------------------ presets

def test_presets_formats_and_quality_plan(tmp_path, monkeypatch):
    a4 = presets.find("formats", "a4_p")
    assert (a4["width"], a4["height"], a4["bleed_px"]) == (2480 + 2 * 35, 3508 + 2 * 35, 35)
    data = presets.load()
    assert len(data["categories"]) >= 26 and {q["id"] for q in data["quality_levels"]} == {"sd", "hd", "super_hd", "ultra_hd"}
    plan = presets.artwork_plan(2000, 3000, "ultra_hd")
    assert plan["native"] == [832, 1216] and plan["final"] == [3328, 4864] and "upscaled 4x" in plan["label"]
    assert presets.artwork_plan(1920, 1080, "sd")["native"] == [1344, 768]
    from app.core import config
    (tmp_path / "design_presets.json").write_text(json.dumps({"formats": [{"id": "my_banner", "group": "banner",
                                                                           "name": "Gate banner", "px": [3000, 1000]}]}))
    monkeypatch.setattr(presets, "CONFIG_DIR", tmp_path)
    assert presets.find("formats", "my_banner")["width"] == 3000
    assert config.CONFIG_DIR != tmp_path


# ------------------------------------------------------------------ API: designs, uploads, layout, QA, versions, exports

@pytest.fixture
def design(client):
    r = client.post("/api/design", json={"title": "Fire drill", "category": "safety", "format_id": "ig_post"})
    assert r.status_code == 201, r.text
    return r.json()


def test_options_and_create_validation(client):
    o = client.get("/api/design/options").json()
    assert o["upscaler"]["licence"] == "BSD-3-Clause" and len(o["formats"]) >= 30 and o["fonts"]
    assert client.post("/api/design", json={"title": "x", "category": "nope", "format_id": "ig_post"}).status_code == 422
    assert client.post("/api/design", json={"title": "x"}).status_code == 422
    r = client.post("/api/design", json={"title": "Custom", "width": 1000, "height": 500})
    assert r.status_code == 201 and r.json()["width"] == 1000


def test_full_design_flow(client, design, make_project):
    did = design["id"]
    up = client.post(f"/api/design/{did}/upload", files={"file": ("bg.png", png(864, 1080), "image/png")})
    assert up.status_code == 201, up.text
    art = up.json()
    assert client.post(f"/api/design/{did}/upload", files={"file": ("x.txt", b"hello", "text/plain")}).status_code == 415
    b = {"headline": "Fire drill today", "cta": "Assemble at Gate 2", "subheading": "", "request": "Fire drill today, assemble at Gate 2"}
    assert client.patch(f"/api/design/{did}", json={"brief": b}).status_code == 200
    d = client.post(f"/api/design/{did}/layout", json={"artwork_id": art["id"]}).json()
    names = [l["name"] for l in d["document"]["layers"]]
    assert names[0] == "Artwork" and "Headline" in names and "Cta" in names
    pv = client.post(f"/api/design/{did}/preview", json={}).json()
    assert "<svg" in pv["svg"] and f"/api/design/{did}/files/" in pv["svg"] and pv["layouts"]
    report = client.post(f"/api/design/{did}/qa", json={}).json()
    codes = {f["code"] for f in report["findings"]}
    assert "check_artwork" not in codes            # an uploaded picture, not generated artwork
    assert not any(f["code"] == "required_missing" for f in report["findings"])

    v1 = client.post(f"/api/design/{did}/versions", json={"label": "first"})
    assert v1.status_code == 201, v1.text
    v1 = v1.json()
    assert v1["preview"] and v1["status"] == "candidate"
    assert client.post(f"/api/design/{did}/versions", json={}).status_code == 409       # nothing changed

    doc = d["document"]
    head = next(l for l in doc["layers"] if l["name"] == "Headline")
    head["text"]["content"] = "Fire drill at 3 pm"
    head["text"]["color"] = "#203040"                                                    # dark on dark: low contrast
    head["text"]["shadow"] = None                                     # (with a shadow it is only a warning)
    client.patch(f"/api/design/{did}", json={"document": doc})
    v2 = client.post(f"/api/design/{did}/versions", json={"label": "dark"}).json()
    assert v2["number"] == 2 and v2["qa"]["counts"]["error"] >= 1
    r = client.post(f"/api/design/{did}/versions/{v2['id']}/review", json={"decision": "approve"})
    assert r.status_code == 409
    r = client.post(f"/api/design/{did}/versions/{v2['id']}/review", json={"decision": "approve", "acknowledge_qa": True})
    assert r.json()["status"] == "approved"
    cmp = client.get(f"/api/design/{did}/compare", params={"a": v1["id"], "b": v2["id"]}).json()
    assert any(c["layer"] == "Headline" and "text.content" in c["fields"] for c in cmp["changes"])
    restored = client.post(f"/api/design/{did}/versions/{v1['id']}/restore").json()
    assert next(l for l in restored["document"]["layers"] if l["name"] == "Headline")["text"]["content"] == "Fire drill today"

    for fmt in ("png", "jpeg", "webp", "pdf"):
        e = client.post(f"/api/design/{did}/export", json={"format": fmt, "version_id": v2["id"], "scale": 0.5})
        assert e.status_code == 201, e.text
        e = e.json()
        assert e["details"]["verified"]["ok"], e
        assert (e["width"], e["height"]) == (540, 675)
        f = client.get(e["url"])
        assert f.status_code == 200 and len(f.content) == e["bytes"]
    pngx = next(x for x in client.get(f"/api/design/{did}").json()["exports"] if x["format"] == "png")
    with Image.open(service.folder(did) / pngx["file"]) as im:
        assert im.text["CineForge-Version"] == "2" and "sRGB" in im.text["CineForge-Colour"]

    assert client.post(f"/api/design/{did}/exports/{pngx['id']}/asset").status_code == 409   # no project yet
    project = make_project("Poster project")
    client.patch(f"/api/design/{did}", json={"project_id": project["id"]})
    r = client.post(f"/api/design/{did}/exports/{pngx['id']}/asset")
    assert r.status_code == 200 and r.json()["asset_id"]
    lib = client.get("/api/assets", params={"project_id": project["id"]}).json()
    item = next(i for i in lib["items"] if i["id"] == r.json()["asset_id"])
    assert item["kind"] == "image" and item["status"] == "candidate" and item["project_id"] == project["id"]
    assert client.get(f"/api/assets/{item['id']}").status_code == 200
    assert client.post(f"/api/design/{did}/exports/{pngx['id']}/asset").json()["already"] is True
    assert client.get(f"/api/design/{did}/files/%2E%2E/%2E%2E/test.db").status_code == 404
    assert client.get(f"/api/design/{did}/files/..%5C..%5Ctest.db").status_code == 404
    assert client.get(f"/api/design/{did}/files/exports/none.png").status_code == 404
    listing = client.get("/api/design", params={"project_id": project["id"]}).json()
    assert listing[0]["id"] == did and listing[0]["latest_version"] == 2


def test_document_patch_refuses_missing_image_and_bad_layers(client, design):
    did = design["id"]
    bad = {"canvas": design["document"]["canvas"], "layers": [{"type": "image", "image": {"file": "artwork/none.png"}}]}
    assert client.patch(f"/api/design/{did}", json={"document": bad}).status_code == 404
    assert client.patch(f"/api/design/{did}", json={"nonsense": 1}).status_code == 422


# ------------------------------------------------------------------ artwork (fake provider, real job code)

class FakeComfy:
    def __init__(self, upscaler=True):
        self.calls = []
        self.upscaler = upscaler
        self.good = True

    def upscale_models(self):
        return [service.UPSCALER["file"]] if self.upscaler else []

    def generate_image(self, spec, checkpoint, settings, filename_prefix, sleep=None, **kw):
        self.calls.append(("generate", spec, checkpoint, settings))
        assert "reference" not in settings and "text" in spec["negative_prompt"]
        return {"image": png(spec["width"], spec["height"], flat=not self.good), "prompt_id": "p1", "duration_ms": 5,
                "graph": {}}

    def upscale_image(self, data, model_name, filename_prefix, sleep=None):
        self.calls.append(("upscale", model_name))
        w, h = Image.open(io.BytesIO(data)).size
        return {"image": png(w * 4, h * 4, flat=False), "prompt_id": "p2", "duration_ms": 3, "graph": {}}


@pytest.fixture
def fake_engine(monkeypatch):
    from app.ai import gpu, registry
    from app.images import model_registry
    fake = FakeComfy()
    model = types.SimpleNamespace(provider="comfyui", model_name="juggernaut.safetensors", vram_gb=8)
    monkeypatch.setattr(registry, "resolve_task", lambda task: ({}, [model]))
    monkeypatch.setattr(registry, "get_provider", lambda pid: fake)
    monkeypatch.setattr(model_registry, "generation_config",
                        lambda key: ({"key": key, "display_name": "Juggernaut XL"},
                                     {"steps": 30, "cfg": 4.5, "reference": {"x": 1}}))
    monkeypatch.setattr(model_registry, "default_model", lambda records=None: "juggernaut.safetensors")
    monkeypatch.setattr(gpu, "acquire", lambda db, engine, **kw: None)
    monkeypatch.setattr(service.threading, "Thread", lambda target, args, daemon: types.SimpleNamespace(start=lambda: None))
    return fake


def test_artwork_generation_and_upscale(client, design, fake_engine):
    did = design["id"]
    r = client.post(f"/api/design/{did}/artwork", json={"quality": "super_hd", "seed": 7})
    assert r.status_code == 202, r.text
    a = r.json()
    assert a["status"] == "queued" and a["native"] == [896, 1152] and "no text" in a["prompt"]
    assert client.post(f"/api/design/{did}/artwork", json={}).status_code == 409     # one at a time
    service.run_artwork(a["id"])
    art = next(x for x in client.get(f"/api/design/{did}").json()["artworks"] if x["id"] == a["id"])
    assert art["status"] == "succeeded", art["error"]
    assert art["size"] == [2688, 3456] and art["upscale"]["applied_scale"] == 3
    assert art["upscale"]["licence"] == "BSD-3-Clause" and "upscaled 3x" in art["label"]
    assert [c[0] for c in fake_engine.calls] == ["generate", "upscale"]
    assert (service.folder(did) / art["native_file"]).is_file() and (service.folder(did) / art["file"]).is_file()
    d = client.post(f"/api/design/{did}/layout", json={"artwork_id": a["id"]}).json()
    report = client.post(f"/api/design/{did}/qa", json={}).json()
    assert any(f["code"] == "check_artwork" for f in report["findings"])
    assert d["document"]["layers"][0]["image"]["iw"] == 2688


def test_artwork_fails_clearly_without_the_upscaler(client, design, fake_engine):
    fake_engine.upscaler = False
    did = design["id"]
    a = client.post(f"/api/design/{did}/artwork", json={"quality": "hd"}).json()
    service.run_artwork(a["id"])
    art = next(x for x in client.get(f"/api/design/{did}").json()["artworks"] if x["id"] == a["id"])
    assert art["status"] == "failed" and "upscale_models" in art["error"] and fake_engine.calls == []
    a = client.post(f"/api/design/{did}/artwork", json={"quality": "sd"}).json()
    service.run_artwork(a["id"])
    art = next(x for x in client.get(f"/api/design/{did}").json()["artworks"] if x["id"] == a["id"])
    assert art["status"] == "succeeded" and art["upscale"] is None and art["size"] == art["native"]


# ------------------------------------------------------------------ QA details

def test_qa_findings(tmp_path):
    (tmp_path / "artwork").mkdir()
    (tmp_path / "artwork" / "logo.png").write_bytes(png(100, 50, (250, 250, 250)))
    doc = document.normalize({"canvas": {"width": 1000, "height": 1000, "background": "#ffffff", "dpi": 300,
                                         "bleed": 20, "safe": 40}, "layers": [
        {"type": "image", "name": "Logo", "x": 100, "y": 100, "w": 400, "h": 400,
         "image": {"file": "artwork/logo.png", "fit": "fill", "iw": 100, "ih": 50, "source": "logo"}},
        {"type": "text", "name": "Edge", "x": 5, "y": 300, "w": 600, "h": 100,
         "text": {"content": "Near the edge", "size": 40, "color": "#000000"}},
        {"type": "text", "name": "Pale", "x": 100, "y": 600, "w": 800, "h": 100,
         "text": {"content": "Pale text", "size": 20, "color": "#eeeeee"}},
        {"type": "text", "name": "Over", "x": 100, "y": 610, "w": 800, "h": 100,
         "text": {"content": "Overlap", "size": 20, "color": "#000000"}},
        {"type": "text", "name": "Req", "x": 100, "y": 800, "w": 800, "h": 100, "text": {"content": "", "required": True}}]})
    r = qa.check(doc, tmp_path, required_roles=["headline"], print_format=True)
    codes = {(f["code"], f["layer"]) for f in r["findings"]}
    layer = {l["name"]: l["id"] for l in doc["layers"]}
    assert ("distorted", layer["Logo"]) in codes
    assert ("low_dpi", layer["Logo"]) in codes
    assert ("in_bleed", layer["Edge"]) in codes
    assert ("low_contrast", layer["Pale"]) in codes
    assert ("text_overlap", layer["Pale"]) in codes
    assert ("required_empty", layer["Req"]) in codes
    assert any(c == "required_missing" for c, _ in codes)
    assert not r["passed"]
    assert qa.contrast((0, 0, 0), (255, 255, 255)) == pytest.approx(21.0)


def test_auto_layout_drops_repeated_details_and_scales_type_for_banners(client):
    wide = client.post("/api/design", json={"title": "Banner", "category": "announcement", "format_id": "banner_horizontal"}).json()
    tall = client.post("/api/design", json={"title": "Poster", "category": "sale", "format_id": "poster_2x3"}).json()
    brief = {"headline": "Monsoon Sale", "body": "20 to 27 July 2026 | Ring Road showroom",
             "date_time": "20 to 27 July 2026", "venue": "Ring Road showroom", "cta": "Visit us"}
    size = {}
    for d in (wide, tall):
        client.patch(f"/api/design/{d['id']}", json={"brief": brief})
        doc = client.post(f"/api/design/{d['id']}/layout", json={}).json()["document"]
        names = [l["name"] for l in doc["layers"] if l["type"] == "text"]
        assert names == ["Headline", "Body", "Cta"]                      # date and venue already in the body
        head = next(l for l in doc["layers"] if l["name"] == "Headline")
        size[d["id"]] = head["text"]["size"] / doc["canvas"]["height"]
    assert size[wide["id"]] > 0.12 and 0.05 < size[tall["id"]] < 0.07


def test_a_corrupted_or_blank_generation_is_never_offered(client, design, fake_engine):
    fake_engine.good = False                       # a flat colour frame, like a failed generation
    did = design["id"]
    a = client.post(f"/api/design/{did}/artwork", json={"quality": "sd"}).json()
    service.run_artwork(a["id"])
    art = next(x for x in client.get(f"/api/design/{did}").json()["artworks"] if x["id"] == a["id"])
    assert art["status"] == "failed" and "technical check" in art["error"] and art["file"] is None
