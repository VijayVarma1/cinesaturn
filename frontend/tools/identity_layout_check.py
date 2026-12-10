"""
Layout check for Storyboard Studio visual identity cards in a real browser engine (Chromium).

Builds the identity cards exactly as StoryboardStudio renders them (same class names and button labels), filled with
the Sunrise project's real identities, and loads the application's real stylesheets. For every window width the
desktop app allows, it measures each card and everything inside it:
  - every button, image, figure and caption stays inside its card;
  - cards do not overlap;
  - the page has no horizontal scrollbar;
  - images keep their aspect ratio.
Runs with the stylesheet before and after the fix and writes screenshots + a JSON report.

    python identity_layout_check.py <folder with App.css, production.css, screenplay.css, images.css,
                                     storyboard.css, storyboard_before.css, identities.json> <out folder>
"""
import base64
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

SRC, OUT = Path(sys.argv[1]), Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)
WIDTHS = [1024, 1280, 1440, 1920]   # the desktop window's minimum width is 1024 (min_inner_size)


def svg(w, h, label, color):
    text = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}"><rect width="100%" height="100%" fill="{color}"/>'
            f'<circle cx="{w/2}" cy="{h/2}" r="{min(w, h)/3}" fill="#ffffff55"/>'
            f'<text x="50%" y="52%" font-size="{min(w, h)/8}" text-anchor="middle" fill="#fff" font-family="sans-serif">{label}</text></svg>')
    return "data:image/svg+xml;base64," + base64.b64encode(text.encode()).decode()


PORTRAIT, LANDSCAPE, SQUARE, WIDE = svg(768, 1024, "3:4", "#6b4a2f"), svg(1344, 768, "16:9", "#2f4a6b"), svg(1024, 1024, "1:1", "#3d6b2f"), svg(1536, 640, "12:5", "#6b2f5a")
# per Sunrise identity: reference image, candidate images, locked?  (covers: reference + candidates, missing
# reference, candidates only, unlocked card, character without portrait)
PLAN = {
    "Engineer": (PORTRAIT, [PORTRAIT, LANDSCAPE], True),
    "Refinery Exterior": (LANDSCAPE, [LANDSCAPE, WIDE], True),
    "Refinery Walkway": (None, [], True),
    "Control Room": (WIDE, [], True),
    "Pipeline Corridor": (None, [LANDSCAPE, PORTRAIT], True),
    "High-Visibility Vest": (SQUARE, [SQUARE, PORTRAIT], True),
    "Utility Belt": (None, [], False),
    "Control Panel": (LANDSCAPE, [SQUARE, LANDSCAPE], True),
    "Steel Grating": (SQUARE, [], True),
}


def card(identity, n):
    ref, cands, locked = PLAN.get(identity["name"], (None, [], True))
    kind = identity["kind"]
    character = kind == "character"
    attrs = identity.get("attrs") or {}
    parts = [f'<div class="cf-identity {"locked" if locked else ""}" data-card="{identity["name"]}">',
             '<div class="cf-identity-top">', f'<span class="cf-identity-kind">{kind}</span>',
             f'<strong>{identity["name"]}</strong><small>v1 · proposed</small>',
             '<span class="cf-brief-pill approved">Locked</span>' if locked else '<span class="cf-brief-pill pending">Unlocked</span>', '</div>']
    if attrs.get("appearance"):
        parts.append(f'<p class="cf-muted">{attrs["appearance"]}</p>')
    if character:
        parts.append(f'<p class="cf-identity-who">A {attrs.get("presentation", "woman")}, {attrs.get("age", "30s")}</p>')
    parts.append(f'<p class="cf-identity-fragment">{identity["frag"]}</p>')
    if locked:
        parts.append('<div class="cf-identity-reference">')
        if ref:
            parts.append(f'<figure><img src="{ref}" alt="ref"><figcaption>Reference · uploaded</figcaption></figure>')
        elif character:
            parts.append('<div class="cf-err-count">Portrait required: pick or upload one before this character\'s shots can be drawn, so they look the same in every shot.</div>')
        else:
            parts.append('<small class="cf-muted">No reference image. Shots are generated from the text description only.</small>')
        if cands:
            parts.append('<div class="cf-variants">' + "".join(
                f'<figure class="cf-variant"><img src="{c}" alt="candidate {i + 1}"><button class="cf-stage-btn">Use as reference</button></figure>'
                for i, c in enumerate(cands)) + '</div>')
        parts.append('<div class="cf-sp-actions"><button class="cf-stage-btn">Upload reference</button>'
                     '<button class="cf-stage-btn">Generate candidates</button>'
                     + ('<button class="cf-stage-btn">Remove reference</button>' if ref else '') + '</div></div>')
    parts.append('<div class="cf-sp-actions">' + ('' if locked else '<button class="cf-stage-btn">✎ Edit</button>')
                 + f'<button class="cf-stage-btn {"" if locked else "primary"}">{"Unlock" if locked else "Lock"}</button></div></div>')
    return "".join(parts)


def page(css_names, identities):
    css = "\n".join((SRC / n).read_text(encoding="utf-8") for n in css_names)
    cards = "".join(card(i, n) for n, i in enumerate(identities))
    return (f"<!doctype html><html><head><meta charset='utf-8'><style>{css}</style></head><body>"
            "<div class='studio'><aside class='sidebar'></aside><main class='main'><div class='content'>"
            "<section class='cf-dir-step'><header><h2>Visual identities</h2></header>"
            f"<div class='cf-identity-grid'>{cards}</div></section></div></main></div></body></html>")


MEASURE = """() => {
  const out = {cards: [], problems: [], overlap: [], scroll: document.documentElement.scrollWidth - document.documentElement.clientWidth};
  const cards = [...document.querySelectorAll('.cf-identity')];
  const rects = cards.map(c => c.getBoundingClientRect());
  cards.forEach((c, i) => {
    const r = rects[i];
    const items = [...c.querySelectorAll('button, img, figure, figcaption, .cf-variants, .cf-sp-actions, input, select, textarea')];
    let worst = 0;
    for (const el of items) {
      const e = el.getBoundingClientRect();
      const over = Math.max(r.left - e.left, e.right - r.right, r.top - e.top, e.bottom - r.bottom);
      if (over > 0.5) { out.problems.push({card: c.dataset.card, element: el.tagName + (el.textContent ? ' "' + el.textContent.trim().slice(0, 30) + '"' : ''), overflow_px: Math.round(over)}); }
      worst = Math.max(worst, over);
      if (el.tagName === 'IMG' && el.naturalWidth) {
        const natural = el.naturalWidth / el.naturalHeight;
        const drawn = e.width / e.height;
        const style = getComputedStyle(el).objectFit;
        if (style !== 'contain' && Math.abs(drawn - natural) / natural > 0.02) out.problems.push({card: c.dataset.card, element: 'IMG distorted', natural, drawn});
      }
      if (el.tagName === 'BUTTON' && (e.width < 20 || e.height < 16)) out.problems.push({card: c.dataset.card, element: 'BUTTON too small', w: e.width, h: e.height});
    }
    out.cards.push({card: c.dataset.card, width: Math.round(r.width), buttons: c.querySelectorAll('button').length, worst_overflow_px: Math.max(0, Math.round(worst))});
  });
  for (let i = 0; i < rects.length; i++) for (let j = i + 1; j < rects.length; j++) {
    const a = rects[i], b = rects[j];
    if (a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5)
      out.overlap.push([cards[i].dataset.card, cards[j].dataset.card]);
  }
  return out;
}"""


def main():
    identities = json.loads((SRC / "identities.json").read_text(encoding="utf-8"))
    report = {}
    base = ["App.css", "production.css", "screenplay.css"]
    variants = {"before": base + ["storyboard_before.css", "images.css"], "after": base + ["storyboard.css", "images.css"]}
    # App.tsx imports storyboard.css before images.css; the order is kept
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        for name, css in variants.items():
            html = page(css, identities)
            for width in WIDTHS:
                pg = browser.new_page(viewport={"width": width, "height": 900})
                pg.set_content(html, wait_until="load")
                pg.wait_for_timeout(200)
                result = pg.evaluate(MEASURE)
                pg.screenshot(path=str(OUT / f"identities_{name}_{width}.png"), full_page=True)
                report[f"{name}_{width}"] = {**result, "passed": not result["problems"] and not result["overlap"] and result["scroll"] <= 0}
                pg.close()
        browser.close()
    (OUT / "layout_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    for key, r in report.items():
        print(f"{key:12} {'PASS' if r['passed'] else 'FAIL'}  problems={len(r['problems'])} overlap={len(r['overlap'])} "
              f"hscroll={r['scroll']} cards={len(r['cards'])} widths={sorted({c['width'] for c in r['cards']})}")
        for prob in r["problems"][:4]:
            print("     ", prob)


if __name__ == "__main__":
    main()
