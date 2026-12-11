# Theme & Colour Palette Studio — technical reference (CineForge AI Studio 1.0.0)

Architecture and diagrams: [../ARCHITECTURE.md §22](../ARCHITECTURE.md#22-theme-token-architecture-and-persistence).
User guide: tutorial Module 18 ([../tutorial/02-path.md](../tutorial/02-path.md)).

## Files

| File | Role |
|---|---|
| `scripts/release/theme_seeds.txt` | 200 hand-picked seeds: category, name, background, primary accent, secondary accent |
| `scripts/release/make_themes.py` | expands seeds into full token sets (OKLCH ladders, fixed status hues, chart hues, design-time contrast), adds the default theme, writes `themes.json` with WCAG results |
| `frontend/src/theme/themes.json` | generated registry: 61 tokens × 201 themes |
| `frontend/src/theme/theme.ts` | apply, persistence, contrast checks, search, custom themes |
| `frontend/src/theme/ThemeStudio.tsx` | the drawer (browse, preview, compare, builder, live preview) |
| `frontend/src/styles/theme.css` | Theme Studio styles; global scrollbar, selection and focus tokens |

Regenerate: `python scripts/release/make_themes.py scripts/release/theme_seeds.txt frontend/src/theme/themes.json`.

## Default theme

All stylesheet colours are `var(--cf-<token>, <original>)`. CineForge Violet is applied by *removing* the `--cf-*`
properties, so the 1.0.0 palette renders exactly as before. Its token values in `themes.json` (used for its card,
the builder and the contrast report) are the most used original colour of each token.

## Accessibility method

Checked pairs (WCAG 2.2 contrast ratio): primary text on app background and cards; secondary, muted and hint text on
cards; navigation text on the sidebar; accent text; text on primary buttons; the four status colours on cards and
on their own backgrounds (4.5:1); focus ring on the background and the first two chart colours on cards (3:1).
All 201 built-in themes pass (verified by `theme.test.ts`). Lowest muted-text ratio per category: tutorial chart
"Themes: lowest contrast of muted text". Custom themes are reported, never altered.
