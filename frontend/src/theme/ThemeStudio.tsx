import { useEffect, useMemo, useRef, useState } from "react";
import { Check, Columns3, Copy, Palette, Pencil, RotateCcw, Save, Shuffle, Star, Trash2, X } from "lucide-react";
import {
  accessibilityIssues, allThemes, applyTokens, BUILT_IN, CATEGORIES, contrastRatio, DEFAULT_THEME, effectiveTheme,
  findTheme, isHex, loadState, luminance, matches, newCustomTheme, PRINCIPAL_TOKENS, RECOMMENDED, saveState,
  TOKEN_LABELS, type Theme, type ThemeState,
} from "./theme";
import { loadAppearance, saveAppearance, type AppearanceState } from "./appearance";

type Tab = "all" | "recommended" | "favourites" | "recent" | "custom" | "compare" | "customise";
type ModeFilter = "all" | "dark" | "light" | "amoled";
const PAGE = 48;

export function Swatches({ theme, compact }: { theme: Theme; compact?: boolean }) {
  const t = theme.tokens;
  return (
    <div className={`cf-th-mini ${compact ? "compact" : ""}`} style={{ background: t["bg-app"], borderColor: t.border }} aria-hidden="true">
      <div className="cf-th-mini-side" style={{ background: t["bg-sidebar"], borderColor: t.border }}>
        <i style={{ background: t.accent }} /><i style={{ background: t["text-faint"] }} /><i style={{ background: t["text-faint"] }} />
      </div>
      <div className="cf-th-mini-main">
        <div className="cf-th-mini-card" style={{ background: t.surface, borderColor: t.border }}>
          <b style={{ color: t.text }}>Aa</b>
          <span style={{ color: t["text-muted"] }}>Text</span>
          <em style={{ background: t.accent, color: t["on-accent"] }}>Button</em>
        </div>
        <div className="cf-th-mini-row">
          {["success", "warning", "error", "info"].map((k) => <i key={k} style={{ background: t[k] }} />)}
          <span style={{ background: t.border }} />
          {["chart-1", "chart-2", "chart-3", "chart-4"].map((k) => <i key={k} style={{ background: t[k] }} />)}
        </div>
      </div>
    </div>
  );
}

function aaBadge(theme: Theme) {
  const issues = accessibilityIssues(theme.tokens).length;
  return issues === 0
    ? <span className="cf-th-aa ok" title="All checked text and control colours meet WCAG 2.2 AA"><Check size={11} /> AA</span>
    : <span className="cf-th-aa bad" title={`${issues} colour pair(s) below WCAG 2.2 AA`}>{issues} contrast issue{issues === 1 ? "" : "s"}</span>;
}

export default function ThemeStudio({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [state, setState] = useState<ThemeState>(() => loadState());
  const [previous, setPrevious] = useState<string | null>(null);
  const [preview, setPreview] = useState<Theme | null>(null);
  const [tab, setTab] = useState<Tab>("all");
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("all");
  const [mode, setMode] = useState<ModeFilter>("all");
  const [shown, setShown] = useState({ key: "", n: PAGE });
  const [compare, setCompare] = useState<string[]>([]);
  const [draft, setDraft] = useState<Theme | null>(null);
  const [message, setMessage] = useState("");
  const [look, setLook] = useState<AppearanceState>(() => loadAppearance());
  const panelRef = useRef<HTMLElement>(null);

  const themes = useMemo(() => allThemes(state), [state]);
  function changeLook(next: AppearanceState) {
    setLook(next);
    saveAppearance(next);
    applyTokens(preview ?? effectiveTheme(state));     // same colour theme, new appearance
  }
  const active = findTheme(state, state.active);
  useEffect(() => {
    if (open) panelRef.current?.focus();
  }, [open]);

  const filtered = useMemo(() => {
    let list: Theme[] = themes;
    if (tab === "recommended") list = RECOMMENDED.map((id) => themes.find((t) => t.id === id)).filter(Boolean) as Theme[];
    if (tab === "favourites") list = themes.filter((t) => state.favourites.includes(t.id));
    if (tab === "recent") list = state.recent.map((id) => themes.find((t) => t.id === id)).filter(Boolean) as Theme[];
    if (tab === "custom") list = state.custom;
    if (category !== "all") list = list.filter((t) => t.category === category);
    if (mode !== "all") list = list.filter((t) => t.mode === mode);
    if (query.trim()) list = list.filter((t) => matches(t, query));
    return list;
  }, [themes, tab, category, mode, query, state]);

  const filterKey = `${tab}|${category}|${mode}|${query}`;
  const visible = shown.key === filterKey ? shown.n : PAGE;

  function persist(next: ThemeState) {
    setState(next);
    saveState(next);
  }
  function show(theme: Theme | null) {
    applyTokens(theme ?? effectiveTheme(state));
  }
  function startPreview(theme: Theme) {
    setPreview(theme);
    show(theme);
  }
  function cancelPreview() {
    setPreview(null);
    if (draft) setDraft(null);
    show(null);
  }
  function apply(theme: Theme) {
    const next: ThemeState = {
      ...state, active: theme.id, followSystem: false,
      recent: [theme.id, ...state.recent.filter((x) => x !== theme.id)].slice(0, 12),
    };
    if (theme.id !== state.active) setPrevious(state.active);
    persist(next);
    setPreview(null);
    applyTokens(theme);
    setMessage(`Applied ${theme.name}.`);
  }
  function toggleFavourite(id: string) {
    const fav = state.favourites.includes(id) ? state.favourites.filter((x) => x !== id) : [...state.favourites, id];
    persist({ ...state, favourites: fav });
  }
  function toggleCompare(id: string) {
    setCompare((c) => (c.includes(id) ? c.filter((x) => x !== id) : [...c, id].slice(-4)));
  }
  function shuffle() {
    const pool = filtered.length ? filtered : BUILT_IN;
    const pick = pool[Math.floor(Math.random() * pool.length)];
    startPreview(pick);
    setMessage(`Previewing ${pick.name} - not applied. Apply it or cancel the preview.`);
  }
  function customise(base: Theme) {
    const d = base.custom ? { ...base, tokens: { ...base.tokens } } : newCustomTheme(base, `${base.name} (custom)`);
    setDraft(d);
    setTab("customise");
    startPreview(d);
  }
  function setDraftToken(key: string, value: string) {
    if (!draft) return;
    const next = { ...draft, tokens: { ...draft.tokens, [key]: value } };
    if (key === "accent") next.tokens["accent-hover"] = value;
    if (key === "text") next.tokens.heading = value;
    if (key === "accent-text") { next.tokens.link = value; next.tokens["focus-ring"] = value; }
    if (key === "accent-bg") next.tokens.selected = value;
    if (key === "surface") next.tokens["surface-modal"] = value;
    if (key === "border") next.tokens.divider = value;
    next.mode = next.tokens["bg-app"] === "#000000" ? "amoled" : luminance(next.tokens["bg-app"]) > 0.4 ? "light" : "dark";
    setDraft(next);
    if (isHex(value)) startPreview(next);
  }
  function saveDraft(asNew: boolean) {
    if (!draft) return;
    const bad = Object.values(draft.tokens).some((v) => !isHex(v));
    if (bad) { setMessage("Every colour must be a 6-digit HEX value such as #1a2b3c."); return; }
    const fresh = asNew || !state.custom.some((c) => c.id === draft.id);
    const theme: Theme = fresh ? { ...newCustomTheme(draft, draft.name, draft.tokens), mode: draft.mode } : draft;
    const custom = [...state.custom.filter((c) => c.id !== theme.id), theme];
    const next = { ...state, custom };
    persist(next);
    setDraft(theme);
    setPreview(theme);
    setMessage(`Saved "${theme.name}". Apply it to use it.`);
  }
  function deleteCustom(id: string) {
    const next = { ...state, custom: state.custom.filter((c) => c.id !== id), favourites: state.favourites.filter((f) => f !== id),
      recent: state.recent.filter((r) => r !== id), active: state.active === id ? DEFAULT_THEME.id : state.active };
    persist(next);
    if (state.active === id) applyTokens(DEFAULT_THEME);
    if (draft?.id === id) setDraft(null);
    setMessage("Custom theme deleted.");
  }
  function duplicate(theme: Theme) {
    const copy: Theme = { ...newCustomTheme(theme, `${theme.name} copy`, theme.tokens), mode: theme.mode };
    persist({ ...state, custom: [...state.custom, copy] });
    setMessage(`Duplicated as "${copy.name}".`);
  }
  // close: drop an unapplied preview, keep everything else
  function close() {
    if (preview) cancelPreview();
    onClose();
  }
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") close(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, preview, draft]);


  if (!open) return null;
  const compareThemes = compare.map((id) => themes.find((t) => t.id === id)).filter(Boolean) as Theme[];
  const issues = draft ? accessibilityIssues(draft.tokens) : [];

  return (
    <aside className="cf-th-panel" role="dialog" aria-label="Theme & Colour Palette Studio" ref={panelRef} tabIndex={-1}>
      <header className="cf-th-head">
        <div>
          <h2><Palette size={18} /> Theme &amp; Colour Palette Studio</h2>
          <p data-testid="theme-count">{BUILT_IN.length} built-in themes · {CATEGORIES.length} categories{state.custom.length ? ` · ${state.custom.length} custom` : ""}</p>
        </div>
        <button className="icon-button" aria-label="Close theme studio" onClick={close}><X size={18} /></button>
      </header>

      <div className="cf-th-active" data-testid="theme-active">
        <Swatches theme={active} compact />
        <div><small>Active theme</small><strong>{active.name}</strong><span>{active.category} · {active.mode}</span></div>
        <div className="cf-th-active-actions">
          {previous && previous !== state.active && (
            <button className="cf-stage-btn" onClick={() => apply(findTheme(state, previous))}><RotateCcw size={13} /> Restore previous</button>
          )}
          {!active.default && <button className="cf-stage-btn" onClick={() => apply(DEFAULT_THEME)}>Restore default</button>}
        </div>
      </div>

      <div className="cf-th-look" data-testid="appearance-controls">
        <div className="cf-th-seg" role="group" aria-label="Interface appearance">
          {(["glass", "classic"] as const).map((a) => (
            <button key={a} aria-pressed={look.appearance === a} className={look.appearance === a ? "active" : ""}
              onClick={() => changeLook({ ...look, appearance: a })}>
              {a === "glass" ? "Glassmorphism (recommended)" : "Classic"}</button>
          ))}
        </div>
        <div className="cf-th-seg" role="group" aria-label="Glass intensity">
          {(["subtle", "balanced", "strong"] as const).map((i) => (
            <button key={i} aria-pressed={look.intensity === i} className={look.intensity === i ? "active" : ""}
              disabled={look.appearance !== "glass"} onClick={() => changeLook({ ...look, intensity: i })}>
              {i[0].toUpperCase() + i.slice(1)}</button>
          ))}
        </div>
        <small>Appearance works with every colour theme and with Dark, Light and AMOLED. Glass keeps text at WCAG 2.2 AA
          contrast by making a surface more opaque where needed.</small>
      </div>

      {preview && (
        <div className="cf-th-previewbar" role="status" data-testid="theme-previewbar">
          <span>Previewing <strong>{preview.name}</strong> on the whole application - not applied yet.</span>
          <button className="primary-button" onClick={() => apply(preview)}
            disabled={Boolean(preview.custom && !state.custom.some((c) => c.id === preview.id))}
            title={preview.custom && !state.custom.some((c) => c.id === preview.id) ? "Save the custom theme first" : undefined}>Apply</button>
          <button className="cf-stage-btn" onClick={cancelPreview}>Cancel preview</button>
        </div>
      )}
      {message && <p className="cf-th-message" role="status">{message}</p>}

      <nav className="cf-th-tabs" aria-label="Theme collections">
        {([["all", "All"], ["recommended", "Recommended"], ["favourites", `Favourites (${state.favourites.length})`],
          ["recent", "Recently used"], ["custom", `Custom (${state.custom.length})`], ["compare", `Compare (${compare.length})`],
          ["customise", "Customise"]] as Array<[Tab, string]>).map(([id, label]) => (
          <button key={id} className={tab === id ? "active" : ""} aria-pressed={tab === id} onClick={() => setTab(id)}>{label}</button>
        ))}
      </nav>

      {tab !== "compare" && tab !== "customise" && (
        <>
          <div className="cf-th-filters">
            <input type="search" aria-label="Search themes" placeholder="Search by name, category or colour (e.g. gold, ocean, light)"
              value={query} onChange={(e) => setQuery(e.target.value)} />
            <select aria-label="Category" value={category} onChange={(e) => setCategory(e.target.value)}>
              <option value="all">All categories</option>
              {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
              {state.custom.length > 0 && <option value="Custom">Custom</option>}
            </select>
            <div className="cf-th-seg" role="group" aria-label="Appearance">
              {(["all", "dark", "light", "amoled"] as ModeFilter[]).map((m) => (
                <button key={m} aria-pressed={mode === m} className={mode === m ? "active" : ""} onClick={() => setMode(m)}>
                  {m === "all" ? "All" : m === "amoled" ? "AMOLED" : m[0].toUpperCase() + m.slice(1)}
                </button>
              ))}
            </div>
            <button className="cf-stage-btn" onClick={shuffle} title="Preview a random theme without applying it"><Shuffle size={13} /> Shuffle</button>
            <label className="cf-th-system">
              <input type="checkbox" checked={state.followSystem} onChange={(e) => {
                const next = { ...state, followSystem: e.target.checked };
                persist(next); applyTokens(effectiveTheme(next));
              }} /> Follow Windows light/dark
            </label>
          </div>
          <p className="cf-th-resultcount" data-testid="theme-results">{filtered.length} theme{filtered.length === 1 ? "" : "s"}</p>
          <div className="cf-th-grid" data-testid="theme-grid">
            {filtered.slice(0, visible).map((t) => (
              <article key={t.id} className={`cf-th-card ${t.id === state.active ? "is-active" : ""} ${preview?.id === t.id ? "is-preview" : ""}`} data-testid={`theme-card-${t.id}`}>
                <Swatches theme={t} />
                <div className="cf-th-card-title">
                  <strong>{t.name}</strong>
                  <button className={`cf-th-star ${state.favourites.includes(t.id) ? "on" : ""}`} aria-pressed={state.favourites.includes(t.id)}
                    aria-label={`Favourite ${t.name}`} onClick={() => toggleFavourite(t.id)}><Star size={14} /></button>
                </div>
                <span className="cf-th-meta">{t.category} · {t.mode === "amoled" ? "AMOLED" : t.mode} {aaBadge(t)}</span>
                <div className="cf-th-card-actions">
                  <button className="cf-stage-btn" onClick={() => startPreview(t)} aria-label={`Preview ${t.name}`}>Preview</button>
                  <button className="primary-button" onClick={() => apply(t)} aria-label={`Apply ${t.name}`} disabled={t.id === state.active}>
                    {t.id === state.active ? "Active" : "Apply"}
                  </button>
                  <button className={`icon-button ${compare.includes(t.id) ? "active" : ""}`} aria-pressed={compare.includes(t.id)}
                    aria-label={`Compare ${t.name}`} title="Add to comparison" onClick={() => toggleCompare(t.id)}><Columns3 size={14} /></button>
                  <button className="icon-button" aria-label={`Customise ${t.name}`} title="Customise (makes a custom copy)" onClick={() => customise(t)}><Pencil size={14} /></button>
                  {t.custom && <>
                    <button className="icon-button" aria-label={`Duplicate ${t.name}`} onClick={() => duplicate(t)}><Copy size={14} /></button>
                    <button className="icon-button" aria-label={`Delete ${t.name}`} onClick={() => deleteCustom(t.id)}><Trash2 size={14} /></button>
                  </>}
                </div>
              </article>
            ))}
          </div>
          {filtered.length > visible && (
            <button className="cf-stage-btn cf-th-more" onClick={() => setShown({ key: filterKey, n: visible + PAGE })}>Show {Math.min(PAGE, filtered.length - visible)} more</button>
          )}
          {filtered.length === 0 && <p className="cf-th-empty">{tab === "favourites" ? "No favourites yet - use the star on a theme." : tab === "custom" ? "No custom themes yet - use Customise on any theme." : "No theme matches."}</p>}
          <LivePreview />
        </>
      )}

      {tab === "compare" && (
        <section className="cf-th-compare" data-testid="theme-compare">
          {compareThemes.length === 0 && <p className="cf-th-empty">Add up to four themes with the compare button on their cards.</p>}
          <div className="cf-th-compare-row">
            {compareThemes.map((t) => (
              <div key={t.id} className="cf-th-compare-col">
                <Swatches theme={t} />
                <strong>{t.name}</strong>
                <span className="cf-th-meta">{t.category} · {t.mode}</span>
                <table className="cf-th-ctable"><tbody>
                  {["text", "text-muted", "on-accent", "error"].map((k) => {
                    const bg = k === "on-accent" ? "accent" : "surface";
                    return <tr key={k}><td>{TOKEN_LABELS[k] ?? k}</td><td>{contrastRatio(t.tokens[k], t.tokens[bg]).toFixed(1)}:1</td></tr>;
                  })}
                </tbody></table>
                {aaBadge(t)}
                <div className="cf-th-card-actions">
                  <button className="cf-stage-btn" onClick={() => startPreview(t)}>Preview</button>
                  <button className="primary-button" onClick={() => apply(t)} disabled={t.id === state.active}>Apply</button>
                  <button className="icon-button" aria-label={`Remove ${t.name} from comparison`} onClick={() => toggleCompare(t.id)}><X size={14} /></button>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {tab === "customise" && (
        <section className="cf-th-builder" data-testid="theme-builder">
          {!draft ? (
            <div className="cf-th-empty">
              <p>Start from any theme: use <strong>Customise</strong> on a theme card, or start from the active theme.</p>
              <button className="primary-button" onClick={() => customise(active)}>Customise {active.name}</button>
            </div>
          ) : (
            <>
              <label className="cf-th-name">Theme name (edit it and use Save changes to rename)
                <input value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} aria-label="Theme name" />
              </label>
              <div className="cf-th-tokens">
                {PRINCIPAL_TOKENS.map((k) => (
                  <label key={k} className="cf-th-token">
                    <span>{TOKEN_LABELS[k] ?? k}</span>
                    <input type="color" value={isHex(draft.tokens[k]) ? draft.tokens[k] : "#000000"} aria-label={`${TOKEN_LABELS[k] ?? k} colour`}
                      onChange={(e) => setDraftToken(k, e.target.value)} />
                    <input className={isHex(draft.tokens[k]) ? "" : "invalid"} value={draft.tokens[k]} aria-label={`${TOKEN_LABELS[k] ?? k} HEX`}
                      onChange={(e) => setDraftToken(k, e.target.value.trim())} maxLength={7} />
                  </label>
                ))}
              </div>
              <div className="cf-th-a11y" data-testid="theme-a11y">
                <h3>Accessibility (WCAG 2.2 AA)</h3>
                {issues.length === 0 ? <p className="ok"><Check size={13} /> Every checked pair meets its minimum contrast.</p> : (
                  <ul>
                    {issues.map((i) => (
                      <li key={`${i.fg}-${i.bg}`}>
                        <strong>{TOKEN_LABELS[i.fg] ?? i.fg}</strong> on {TOKEN_LABELS[i.bg] ?? i.bg}: {i.ratio}:1 (needs {i.min}:1) - {i.use}.
                        Suggested: <code>{i.suggestion}</code>{" "}
                        <button className="cf-stage-btn" onClick={() => setDraftToken(i.fg, i.suggestion)}>Use suggestion</button>
                      </li>
                    ))}
                  </ul>
                )}
                <p className="hint">The theme is never changed for you; failing pairs are only reported. Status is also shown with icons and words, never by colour alone.</p>
              </div>
              <div className="cf-th-builder-actions">
                <button className="primary-button" onClick={() => saveDraft(false)}><Save size={13} /> {state.custom.some((c) => c.id === draft.id) ? "Save changes" : "Save"}</button>
                <button className="cf-stage-btn" onClick={() => saveDraft(true)}>Save as new</button>
                {state.custom.some((c) => c.id === draft.id) && <>
                  <button className="cf-stage-btn" onClick={() => duplicate(draft)}>Duplicate</button>
                  <button className="cf-stage-btn" onClick={() => apply(state.custom.find((c) => c.id === draft.id)!)}>Apply</button>
                  <button className="cf-stage-btn danger" onClick={() => deleteCustom(draft.id)}>Delete</button>
                </>}
                <button className="cf-stage-btn" onClick={() => { const base = findTheme(state, state.active); setDraft({ ...draft, tokens: { ...base.tokens } }); startPreview({ ...draft, tokens: { ...base.tokens } }); }}>Reset to active theme</button>
                <button className="cf-stage-btn" onClick={cancelPreview}>Close builder</button>
              </div>
              <LivePreview />
            </>
          )}
        </section>
      )}
    </aside>
  );
}

/** Representative interface elements drawn with the live tokens (whatever theme is shown right now). */
function LivePreview() {
  return (
    <section className="cf-th-live" aria-label="Live preview of interface elements" data-testid="theme-live">
      <h3>Live preview</h3>
      <div className="cf-th-live-app">
        <div className="cf-th-live-side">
          <span className="active">Dashboard</span><span>My Projects</span><span>Image Studio</span>
        </div>
        <div className="cf-th-live-main">
          <div className="cf-th-live-bar"><strong>Toolbar</strong><span className="cf-th-live-chip">Tutorial</span></div>
          <div className="cf-th-live-cards">
            <div className="cf-th-live-card"><small>Total projects</small><b>12</b><div className="cf-th-live-progress"><i style={{ width: "64%" }} /></div></div>
            <div className="cf-th-live-card">
              <small>Status</small>
              <span className="cf-th-pill ok">✓ Completed</span><span className="cf-th-pill warn">! Needs review</span>
              <span className="cf-th-pill err">✕ Rejected</span><span className="cf-th-pill info">i In progress</span>
            </div>
            <div className="cf-th-live-card cf-th-live-chart" aria-label="Chart colours">
              {[62, 85, 44, 70, 52, 90, 35, 58].map((h, i) => <i key={i} style={{ height: `${h}%`, background: `var(--cf-chart-${i + 1}, #8f6cf2)` }} />)}
            </div>
          </div>
          <div className="cf-th-live-form">
            <input aria-label="Sample input" defaultValue="Sample input" />
            <select aria-label="Sample dropdown" defaultValue="a"><option value="a">Dropdown</option></select>
            <button className="primary-button" type="button">Primary</button>
            <button className="cf-stage-btn" type="button">Secondary</button>
            <button className="cf-stage-btn" type="button" disabled>Disabled</button>
            <a href="#theme" onClick={(e) => e.preventDefault()}>Link</a>
          </div>
          <table className="cf-th-live-table"><thead><tr><th>Shot</th><th>Model</th><th>State</th></tr></thead>
            <tbody><tr><td>1A</td><td>Juggernaut XL</td><td>Approved</td></tr><tr className="sel"><td>1B</td><td>RealVisXL V5.0</td><td>Candidate</td></tr></tbody></table>
          <div className="cf-th-live-dialog"><strong>Dialog</strong><span>Approve this image?</span></div>
        </div>
      </div>
    </section>
  );
}
