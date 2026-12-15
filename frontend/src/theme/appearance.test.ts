import { afterEach, describe, expect, it } from "vitest";
import { backdrops, DEFAULT_APPEARANCE, GLASS_VARS, glassFor, loadAppearance, saveAppearance, type Intensity } from "./appearance";
import { applyTokens, BUILT_IN, CONTRAST_PAIRS, contrastRatio, DEFAULT_THEME, loadState, newCustomTheme, saveState } from "./theme";

const INTENSITIES: Intensity[] = ["subtle", "balanced", "strong"];
const rgbOf = (s: string) => s.match(/rgba\((\d+), (\d+), (\d+), ([\d.]+)\)/)!.slice(1).map(Number);
const toHex = (c: number[]) => "#" + c.slice(0, 3).map((v) => Math.round(v).toString(16).padStart(2, "0")).join("");
const over = (top: string, back: string) => {
  const [r, g, b, a] = rgbOf(top);
  const k = [1, 3, 5].map((i) => parseInt(back.slice(i, i + 2), 16));
  return toHex([r * a + k[0] * (1 - a), g * a + k[1] * (1 - a), b * a + k[2] * (1 - a)]);
};

afterEach(() => { window.localStorage.clear(); document.documentElement.removeAttribute("style"); });

describe("glass appearance", () => {
  it("keeps every checked text pair at WCAG 2.2 AA on glass, for all 201 themes and all three intensities", () => {
    expect(BUILT_IN).toHaveLength(201);
    const failures: string[] = [];
    for (const theme of BUILT_IN) {
      for (const level of INTENSITIES) {
        const g = glassFor(theme, level);
        const glow = { subtle: 0.16, balanced: 0.26, strong: 0.34 }[level];
        for (const [fg, bg, min] of CONTRAST_PAIRS) {
          if (!g.tokens[bg]) continue;
          const need = Math.min(min, contrastRatio(theme.tokens[fg], theme.tokens[bg]));
          for (const back of backdrops(theme.tokens, glow)) {
            const ratio = contrastRatio(theme.tokens[fg], over(g.tokens[bg], back));
            if (ratio < need - 0.02) failures.push(`${theme.id}/${level}: ${fg} on ${bg} ${ratio.toFixed(2)} < ${need}`);
          }
        }
      }
    }
    expect(failures).toEqual([]);
  });

  it("derives glows from each theme's own accents (no fixed cyan or purple)", () => {
    const greens = BUILT_IN.filter((t) => /forest|emerald|jade|green/i.test(t.name)).slice(0, 3);
    expect(greens.length).toBeGreaterThan(0);
    for (const t of greens) {
      const g = glassFor(t, "balanced");
      expect(toHex(rgbOf(g.vars["--cf-glass-glow-1"]))).toBe(t.tokens.accent);
      expect(toHex(rgbOf(g.vars["--cf-glass-glow-2"]))).toBe(t.tokens["accent-2"]);
    }
    // stronger glass is more see-through; the contrast guard only raises opacity where a theme needs it
    const median = (lv: Intensity) => BUILT_IN.map((t) => glassFor(t, lv).alphas.surface).sort((x, y) => x - y)[100];
    expect(median("subtle")).toBeGreaterThan(median("balanced"));
    expect(median("balanced")).toBeGreaterThan(median("strong"));
  });

  it("defaults to Glass / Balanced, persists, and is independent of the colour theme", () => {
    expect(loadAppearance()).toEqual(DEFAULT_APPEARANCE);
    const state = loadState();
    const custom = newCustomTheme(BUILT_IN[5], "Rainforest");
    saveState({ ...state, custom: [custom], active: custom.id });
    const before = JSON.stringify(loadState());

    saveAppearance({ appearance: "glass", intensity: "strong" });
    applyTokens(custom);
    const root = document.documentElement;
    expect(root.dataset.cfAppearance).toBe("glass");
    expect(root.dataset.cfIntensity).toBe("strong");
    expect(root.style.getPropertyValue("--cf-surface")).toMatch(/^rgba\(/);
    expect(root.style.getPropertyValue("--cf-solid-surface")).toBe(custom.tokens.surface);
    expect(root.style.getPropertyValue("--cf-text")).toBe(custom.tokens.text);   // text colours stay opaque

    saveAppearance({ appearance: "classic", intensity: "strong" });
    applyTokens(custom);
    expect(root.dataset.cfAppearance).toBe("classic");
    expect(root.style.getPropertyValue("--cf-surface")).toBe(custom.tokens.surface);
    for (const v of GLASS_VARS) expect(root.style.getPropertyValue(v)).toBe("");
    expect(JSON.stringify(loadState())).toBe(before);        // the custom theme itself is never modified

    applyTokens(DEFAULT_THEME);                              // classic default theme: stylesheet colours, as before
    expect(root.style.getPropertyValue("--cf-surface")).toBe("");
  });
});
