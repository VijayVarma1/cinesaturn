// Appearance: Glassmorphism or Classic, and the glass intensity. Independent of the colour theme and its mode:
// any of the 201 themes (or a custom theme) can be shown either way. Glass values are DERIVED from the active
// theme's own tokens - a green theme gets green glows, a gold theme gold - so nothing is hard-coded per theme.
//
// How it works: in Glass mode the surface tokens (--cf-surface, --cf-surface-2/3, --cf-surface-modal,
// --cf-surface-input, --cf-bg-sidebar, --cf-bg-header, --cf-selected, --cf-accent-bg) become translucent versions of
// the theme's colours, over a static, low-cost atmospheric background drawn from the theme's accents. Every
// stylesheet already reads those tokens, so every studio, panel and dialog follows without per-component code.
// backdrop-filter is used only on a few large layers (sidebar, toolbar, dialogs, dropdowns, document windows).
//
// Accessibility: for each surface the opacity is raised until every text/background pair the theme checks
// (CONTRAST_PAIRS) is at least as good as WCAG 2.2 AA requires, measured on the colour the surface actually shows
// over the brightest and darkest part of the atmosphere behind it.
import { CONTRAST_PAIRS, contrastRatio, type Theme } from "./theme";

export type Appearance = "glass" | "classic";
export type Intensity = "subtle" | "balanced" | "strong";
export interface AppearanceState { appearance: Appearance; intensity: Intensity }

const KEY = "cineforge.appearance.v1"; // gitleaks:allow (localStorage key name, not a credential)
export const DEFAULT_APPEARANCE: AppearanceState = { appearance: "glass", intensity: "balanced" };
export const APPEARANCE_EVENT = "cineforge-appearance";

export function loadAppearance(): AppearanceState {
  try {
    const raw = window.localStorage.getItem(KEY);
    if (!raw) return { ...DEFAULT_APPEARANCE };
    const s = JSON.parse(raw) as Partial<AppearanceState>;
    return {
      appearance: s.appearance === "classic" ? "classic" : "glass",
      intensity: s.intensity === "subtle" || s.intensity === "strong" ? s.intensity : "balanced",
    };
  } catch {
    return { ...DEFAULT_APPEARANCE };
  }
}

export function saveAppearance(s: AppearanceState): void {
  try {
    window.localStorage.setItem(KEY, JSON.stringify(s));
  } catch {
    /* storage unavailable: applies for this session only */
  }
}

// opacity of each glass surface, blur radii (px), glow strength, border/highlight strength
const LEVELS: Record<Intensity, { surface: number; elevated: number; sidebar: number; toolbar: number; modal: number;
  input: number; glow: number; blur: [number, number, number, number]; border: number; highlight: number }> = {
  subtle: { surface: 0.86, elevated: 0.9, sidebar: 0.84, toolbar: 0.8, modal: 0.94, input: 0.86, glow: 0.16,
    blur: [8, 12, 16, 18], border: 0.1, highlight: 0.05 },
  balanced: { surface: 0.72, elevated: 0.8, sidebar: 0.7, toolbar: 0.64, modal: 0.88, input: 0.76, glow: 0.26,
    blur: [12, 18, 24, 24], border: 0.14, highlight: 0.08 },
  strong: { surface: 0.58, elevated: 0.68, sidebar: 0.56, toolbar: 0.5, modal: 0.82, input: 0.66, glow: 0.34,
    blur: [16, 24, 32, 30], border: 0.18, highlight: 0.11 },
};

type RGB = [number, number, number];
const rgb = (hex: string): RGB => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as RGB;
const hex = (c: RGB): string => "#" + c.map((v) => Math.round(Math.max(0, Math.min(255, v))).toString(16).padStart(2, "0")).join("");
const mix = (a: string, b: string, t: number): string => {
  const x = rgb(a), y = rgb(b);
  return hex([0, 1, 2].map((i) => x[i] * (1 - t) + y[i] * t) as RGB);
};
const rgba = (h: string, a: number): string => {
  const [r, g, b] = rgb(h);
  return `rgba(${r}, ${g}, ${b}, ${Math.round(a * 1000) / 1000})`;
};

/** The colours that can sit behind a glass surface: the plain background and the two glows at full strength. */
export function backdrops(tokens: Record<string, string>, glow: number): string[] {
  const bg = tokens["bg-app"];
  return [bg, mix(bg, tokens.accent, glow), mix(bg, tokens["accent-2"], glow)];
}

/** Lowest opacity >= `start` at which every checked pair on this surface stays at or above its AA minimum (or at
 * least as good as on the opaque theme, for custom themes that already fail it). */
export function safeAlpha(tokens: Record<string, string>, bgToken: string, start: number, glow: number): number {
  const pairs = CONTRAST_PAIRS.filter(([, bg]) => bg === bgToken);
  const behind = backdrops(tokens, glow);
  let a = start;
  for (; a < 0.985; a = Math.round((a + 0.02) * 1000) / 1000) {
    const ok = pairs.every(([fg, , min]) => {
      const need = Math.min(min, contrastRatio(tokens[fg], tokens[bgToken]));
      return behind.every((b) => contrastRatio(tokens[fg], mix(b, tokens[bgToken], a)) >= need - 0.005);
    });
    if (ok) return a;
  }
  return 1;
}

export interface GlassResult {
  tokens: Record<string, string>;      // token overrides (translucent)
  vars: Record<string, string>;        // --cf-glass-* variables
  alphas: Record<string, number>;      // the opacity used per surface (after the contrast guard)
}

const SURFACES: Array<[string, keyof typeof LEVELS["balanced"]]> = [
  ["surface", "surface"], ["surface-2", "elevated"], ["surface-3", "elevated"], ["surface-modal", "modal"],
  ["surface-input", "input"], ["bg-sidebar", "sidebar"], ["bg-header", "toolbar"], ["selected", "elevated"],
  ["accent-bg", "elevated"],
];

export function glassFor(theme: Theme, intensity: Intensity): GlassResult {
  const t = theme.tokens;
  const L = LEVELS[intensity];
  const light = theme.mode === "light";
  const out: Record<string, string> = {};
  const alphas: Record<string, number> = {};
  for (const [token, level] of SURFACES) {
    const start = L[level] as number;
    const a = safeAlpha(t, token, start, L.glow);
    alphas[token] = a;
    out[token] = rgba(t[token], a);
  }
  const edge = light ? "#ffffff" : t.text;
  const vars: Record<string, string> = {
    "--cf-glass-surface": out.surface,
    "--cf-glass-surface-2": out["surface-2"],
    "--cf-glass-elevated": out["surface-3"],
    "--cf-glass-sidebar": out["bg-sidebar"],
    "--cf-glass-toolbar": out["bg-header"],
    "--cf-glass-modal": out["surface-modal"],
    "--cf-glass-input": out["surface-input"],
    "--cf-glass-selected": out.selected,
    "--cf-glass-border": rgba(edge, light ? L.border * 3.2 : L.border),
    "--cf-glass-border-strong": rgba(edge, (light ? 3.2 : 1) * L.border * 1.6),
    "--cf-glass-border-active": rgba(t.accent, 0.55),
    "--cf-glass-focus": t["focus-ring"],
    "--cf-glass-highlight": rgba(light ? "#ffffff" : t.text, light ? 0.6 : L.highlight),
    "--cf-glass-glow": rgba(t.accent, 0.34),
    "--cf-glass-glow-hover": rgba(t.accent, 0.22),
    "--cf-glass-glow-1": rgba(t.accent, L.glow),
    "--cf-glass-glow-2": rgba(t["accent-2"], L.glow * 0.85),
    "--cf-glass-glow-3": rgba(t["accent-3"], L.glow * 0.5),
    "--cf-glass-overlay": rgba(t["bg-app"], light ? 0.5 : 0.62),
    "--cf-glass-blur-sm": `${L.blur[0]}px`,
    "--cf-glass-blur-md": `${L.blur[1]}px`,
    "--cf-glass-blur-lg": `${L.blur[2]}px`,
    "--cf-glass-blur-modal": `${L.blur[3]}px`,
    "--cf-glass-shadow": light ? `0 8px 24px ${rgba(t.shadow, 0.08)}` : `0 10px 30px ${rgba(t.shadow, 0.35)}`,
    "--cf-glass-shadow-float": light ? `0 16px 40px ${rgba(t.shadow, 0.12)}` : `0 18px 50px ${rgba(t.shadow, 0.5)}`,
    "--cf-glass-shadow-modal": light ? `0 30px 80px ${rgba(t.shadow, 0.18)}` : `0 30px 90px ${rgba(t.shadow, 0.65)}`,
  };
  return { tokens: out, vars, alphas };
}

/** Every glass variable name, so Classic can remove them all (kept static: no work at module load). */
export const GLASS_VARS = ["--cf-glass-surface", "--cf-glass-surface-2", "--cf-glass-elevated", "--cf-glass-sidebar",
  "--cf-glass-toolbar", "--cf-glass-modal", "--cf-glass-input", "--cf-glass-selected", "--cf-glass-border",
  "--cf-glass-border-strong", "--cf-glass-border-active", "--cf-glass-focus", "--cf-glass-highlight", "--cf-glass-glow",
  "--cf-glass-glow-hover", "--cf-glass-glow-1", "--cf-glass-glow-2", "--cf-glass-glow-3", "--cf-glass-overlay",
  "--cf-glass-blur-sm", "--cf-glass-blur-md", "--cf-glass-blur-lg", "--cf-glass-blur-modal", "--cf-glass-shadow",
  "--cf-glass-shadow-float", "--cf-glass-shadow-modal"];
