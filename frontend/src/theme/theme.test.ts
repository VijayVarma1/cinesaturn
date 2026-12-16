import { beforeEach, describe, expect, it } from "vitest";
import {
  accessibilityIssues, applyTokens, BUILT_IN, CATEGORIES, contrastRatio, DEFAULT_THEME, effectiveTheme, findTheme,
  loadState, matches, newCustomTheme, saveState, TOKENS,
} from "./theme";

beforeEach(() => {
  window.localStorage.clear();
  document.documentElement.removeAttribute("style");
});

describe("built-in theme registry", () => {
  it("has at least 200 themes besides the default, in at least 20 categories of at least 10", () => {
    expect(BUILT_IN.filter((t) => !t.default).length).toBeGreaterThanOrEqual(200);
    expect(CATEGORIES.length).toBeGreaterThanOrEqual(20);
    for (const c of CATEGORIES) expect(BUILT_IN.filter((t) => t.category === c && !t.default).length, c).toBeGreaterThanOrEqual(10);
  });

  it("has unique ids and names, and every theme defines every token as a colour", () => {
    expect(new Set(BUILT_IN.map((t) => t.id)).size).toBe(BUILT_IN.length);
    expect(new Set(BUILT_IN.map((t) => t.name)).size).toBe(BUILT_IN.length);
    expect(TOKENS.length).toBeGreaterThanOrEqual(50);
    for (const t of BUILT_IN) {
      for (const k of TOKENS) expect(t.tokens[k], `${t.id} ${k}`).toMatch(/^#[0-9a-f]{6}$/i);
    }
  });

  it("keeps the original Cinesaturn Violet palette as the one default", () => {
    expect(BUILT_IN.filter((t) => t.default)).toHaveLength(1);
    expect(DEFAULT_THEME.tokens.accent).toBe("#8052eb");
    expect(DEFAULT_THEME.tokens["bg-app"]).toBe("#0b0a10");
  });

  it("covers dark, light and AMOLED themes; AMOLED backgrounds are true black", () => {
    const modes = new Set(BUILT_IN.map((t) => t.mode));
    expect(modes).toEqual(new Set(["dark", "light", "amoled"]));
    for (const t of BUILT_IN.filter((x) => x.mode === "amoled")) expect(t.tokens["bg-app"]).toBe("#000000");
  });

  it("meets WCAG 2.2 AA for every checked text and control pair in every built-in theme", () => {
    for (const t of BUILT_IN) expect(accessibilityIssues(t.tokens), t.id).toEqual([]);
  });

  it("keeps status meaning: success is green, warning amber, error red, info blue in every theme", () => {
    const hue = (hex: string) => {
      const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
      const max = Math.max(r, g, b), d = max - Math.min(r, g, b);
      const h = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
      return (h * 60 + 360) % 360;
    };
    for (const t of BUILT_IN.filter((x) => !x.default)) {
      expect(hue(t.tokens.success), t.id).toBeGreaterThan(90);
      expect(hue(t.tokens.success), t.id).toBeLessThan(180);
      expect(hue(t.tokens.error) < 30 || hue(t.tokens.error) > 330, t.id).toBe(true);
      expect(hue(t.tokens.info), t.id).toBeGreaterThan(190);
      expect(hue(t.tokens.info), t.id).toBeLessThan(240);
      expect(hue(t.tokens.warning), t.id).toBeGreaterThan(25);
      expect(hue(t.tokens.warning), t.id).toBeLessThan(65);
    }
  });

  it("gives every theme eight distinguishable chart colours", () => {
    for (const t of BUILT_IN) {
      const charts = [1, 2, 3, 4, 5, 6, 7, 8].map((i) => t.tokens[`chart-${i}`]);
      expect(new Set(charts).size, t.id).toBe(8);
      for (const c of charts.slice(0, 2)) expect(contrastRatio(c, t.tokens.surface), t.id).toBeGreaterThanOrEqual(3);
    }
  });
});

describe("applying and persistence", () => {
  it("sets the tokens on <html>; the default theme removes them so the original stylesheet colours show", () => {
    const t = findTheme(loadState(), "midnight-navy-electric-blue");
    applyTokens(t);
    expect(document.documentElement.style.getPropertyValue("--cf-accent")).toBe(t.tokens.accent);
    expect(document.documentElement.dataset.cfMode).toBe("dark");
    applyTokens(DEFAULT_THEME);
    expect(document.documentElement.style.getPropertyValue("--cf-accent")).toBe("");
  });

  it("saves and restores the active theme, favourites and custom themes", () => {
    const custom = newCustomTheme(DEFAULT_THEME, "Mine");
    saveState({ active: custom.id, followSystem: false, favourites: ["slate-cyan"], recent: ["slate-cyan"], custom: [custom] });
    const s = loadState();
    expect(s.favourites).toEqual(["slate-cyan"]);
    expect(effectiveTheme(s).name).toBe("Mine");
  });

  it("ignores damaged storage and falls back to the default", () => {
    window.localStorage.setItem("cineforge.theme.v1", "{not json");
    expect(effectiveTheme(loadState()).id).toBe(DEFAULT_THEME.id);
    window.localStorage.setItem("cineforge.theme.v1", JSON.stringify({ active: "x", custom: [{ id: "custom-1", name: "bad", tokens: { accent: "red" } }] }));
    expect(loadState().custom).toEqual([]);
    expect(effectiveTheme(loadState()).id).toBe(DEFAULT_THEME.id);
  });
});

describe("search and accessibility checks", () => {
  it("finds themes by name, category, colour family and mode", () => {
    const find = (q: string) => BUILT_IN.filter((t) => matches(t, q)).map((t) => t.id);
    expect(find("champagne")).toContain("obsidian-black-champagne-gold");
    expect(find("gold")).toContain("obsidian-black-champagne-gold");
    expect(find("ocean")).toContain("ocean-blue-turquoise");
    expect(find("amoled").length).toBeGreaterThanOrEqual(10);
    expect(find("light pastel").length).toBeGreaterThanOrEqual(10);
  });

  it("reports a failing token pair with a suggestion and changes nothing", () => {
    const tokens: Record<string, string> = { ...DEFAULT_THEME.tokens, "on-accent": "#8a5cf0" };
    const issues = accessibilityIssues(tokens);
    expect(issues.map((i) => i.fg)).toContain("on-accent");
    const fix = issues.find((i) => i.fg === "on-accent")!;
    expect(contrastRatio(fix.suggestion, tokens.accent)).toBeGreaterThanOrEqual(4.5);
    expect(tokens["on-accent"]).toBe("#8a5cf0");
  });
});
