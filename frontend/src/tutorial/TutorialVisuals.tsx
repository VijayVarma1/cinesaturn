import { useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Maximize2, X } from "lucide-react";

import type { TutorialChart, TutorialDiagram } from "./lessons";
import { THEME_EVENT, tokenValue } from "../theme/theme";

// Mermaid is bundled with the app and loaded only when a diagram is shown: no network access, works offline.
let mermaidReady: Promise<typeof import("mermaid").default> | null = null;
function loadMermaid() {
  if (!mermaidReady) mermaidReady = import("mermaid").then((m) => m.default);
  return mermaidReady;
}

/** Mermaid colours from the active theme's tokens, so diagrams follow the Theme Studio. */
function mermaidConfig() {
  const v = (name: string, fallback: string) => tokenValue(name, fallback);
  const light = document.documentElement.dataset.cfMode === "light";
  return {
    startOnLoad: false,
    securityLevel: "strict" as const,
    theme: "base" as const,
    fontFamily: "DM Sans, system-ui, sans-serif",
    themeVariables: {
      darkMode: !light,
      background: v("surface", "#13111b"), primaryColor: v("accent-bg", "#241d38"), primaryTextColor: v("text", "#ece7f6"),
      primaryBorderColor: v("accent-border", "#8052eb"), lineColor: v("text-faint", "#9d8cc7"),
      secondaryColor: v("info-bg", "#1b2733"), tertiaryColor: v("surface-2", "#17141f"), textColor: v("text", "#ece7f6"),
      mainBkg: v("accent-bg", "#241d38"), nodeBorder: v("accent-border", "#8052eb"), clusterBkg: v("surface-2", "#17141f"),
      clusterBorder: v("border-strong", "#292532"), edgeLabelBackground: v("surface", "#13111b"), fontSize: "13px",
      actorBkg: v("accent-bg", "#241d38"), actorBorder: v("accent-border", "#8052eb"), actorTextColor: v("text", "#ece7f6"),
      signalColor: v("text-secondary", "#c5bfd1"), signalTextColor: v("text", "#ece7f6"), noteBkgColor: v("warning-bg", "#453021"),
      noteTextColor: v("text", "#ece7f6"), labelBoxBkgColor: v("surface-2", "#17141f"),
    },
    flowchart: { htmlLabels: true, curve: "basis" as const },
  };
}

/** Re-render key that changes when the theme changes. */
function useThemeKey(): string {
  const [key, setKey] = useState(() => document.documentElement.dataset.cfTheme ?? "default");
  useEffect(() => {
    const on = () => setKey(document.documentElement.dataset.cfTheme ?? "default");
    window.addEventListener(THEME_EVENT, on);
    return () => window.removeEventListener(THEME_EVENT, on);
  }, []);
  return key;
}

export function MermaidDiagram({ diagram, id }: { diagram: TutorialDiagram; id: string }) {
  const uid = useId().replace(/[^a-zA-Z0-9]/g, "");
  const [svg, setSvg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [zoom, setZoom] = useState(false);
  const themeKey = useThemeKey();
  const enlargeRef = useRef<HTMLButtonElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);

  // Full-screen view: Escape closes it; focus moves to Close and returns to the enlarge button afterwards.
  useEffect(() => {
    if (!zoom) return;
    const trigger = enlargeRef.current;
    closeRef.current?.focus({ preventScroll: true });
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); setZoom(false); }
    };
    window.addEventListener("keydown", onKey, true);
    return () => {
      window.removeEventListener("keydown", onKey, true);
      trigger?.focus({ preventScroll: true });   // back where the reader was; the panel never re-renders or scrolls
    };
  }, [zoom]);

  useEffect(() => {
    let cancelled = false;
    loadMermaid()
      .then((m) => { m.initialize(mermaidConfig()); return m.render(`tut-${id}-${uid}-${themeKey.replace(/[^a-zA-Z0-9]/g, "")}`, diagram.source); })
      .then((r) => { if (!cancelled) { setSvg(r.svg); setError(null); } })
      .catch((e) => { if (!cancelled) setError(e instanceof Error ? e.message : String(e)); });
    return () => { cancelled = true; };
  }, [diagram.source, id, uid, themeKey]);

  return (
    <figure className="cf-tut-figure" data-testid={`tutorial-diagram-${id}`}>
      <figcaption className="cf-tut-figtitle">
        <strong>{diagram.title}</strong>
        {svg && (
          <button ref={enlargeRef} className="icon-button" aria-label={`Enlarge diagram: ${diagram.title}`} onClick={() => setZoom(true)}>
            <Maximize2 size={14} />
          </button>
        )}
      </figcaption>
      {svg ? (
        <div className="cf-tut-diagram" dangerouslySetInnerHTML={{ __html: svg }} />
      ) : error ? (
        <pre className="cf-tut-diagram-src" aria-label="Diagram source">{diagram.source}</pre>
      ) : (
        <div className="cf-tut-diagram loading">Drawing the diagram…</div>
      )}
      <p className="cf-tut-caption">{diagram.caption}</p>
      {/* Rendered at the document root: the glass tutorial panel has a backdrop-filter, which would otherwise make
          it the containing block of this fixed overlay and squeeze the "full-screen" view into the panel. */}
      {zoom && svg && createPortal(
        <div className="cf-tut-zoom" role="dialog" aria-modal="true" aria-label={diagram.title} data-testid="tutorial-diagram-zoom"
          onMouseDown={() => setZoom(false)}>
          <div className="cf-tut-zoom-inner" onMouseDown={(e) => e.stopPropagation()}>
            <div className="cf-tut-zoom-bar">
              <strong>{diagram.title}</strong>
              <button ref={closeRef} className="icon-button cf-tut-zoom-close" aria-label="Close enlarged diagram"
                title="Close (Esc)" onClick={() => setZoom(false)}><X size={18} /></button>
            </div>
            <div className="cf-tut-zoom-diagram" dangerouslySetInnerHTML={{ __html: svg }} />
          </div>
        </div>,
        document.body,
      )}
    </figure>
  );
}

const COLORS = ["var(--cf-chart-1, #8f6cf2)", "var(--cf-chart-2, #3fb6a8)", "var(--cf-chart-3, #e0a84b)", "var(--cf-chart-4, #e06c8f)"];

/** Small, dependency-free SVG chart for measured data. */
export function TutorialChartView({ chart, id }: { chart: TutorialChart; id: string }) {
  const W = 400;
  const H = 210;
  const pad = { l: 44, r: 8, t: 10, b: 58 };
  const iw = W - pad.l - pad.r;
  const ih = H - pad.t - pad.b;
  const all = chart.series.flatMap((s) => s.values);
  const top = chart.max ?? Math.max(...all) * 1.1;
  const y = (v: number) => pad.t + ih - (v / top) * ih;
  const n = chart.categories.length;
  const band = iw / n;
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(top * f));

  return (
    <figure className="cf-tut-figure" data-testid={`tutorial-chart-${id}`}>
      <figcaption className="cf-tut-figtitle"><strong>{chart.title}</strong></figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} className="cf-tut-chart" role="img" aria-label={`${chart.title} (${chart.unit})`}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} style={{ stroke: "var(--cf-border, #2d2939)" }} />
            <text x={pad.l - 4} y={y(t) + 3} textAnchor="end" className="cf-tut-axis">{t.toLocaleString()}</text>
          </g>
        ))}
        {chart.type === "bar" && chart.series.map((s, si) => {
          const bw = (band * 0.8) / chart.series.length;
          return s.values.map((v, i) => (
            <rect key={`${si}-${i}`} x={pad.l + i * band + band * 0.1 + si * bw} y={y(v)} width={Math.max(1, bw - 1)}
              height={pad.t + ih - y(v)} style={{ fill: COLORS[si % COLORS.length] }}>
              <title>{`${chart.categories[i]} — ${s.name}: ${v.toLocaleString()} ${chart.unit}`}</title>
            </rect>
          ));
        })}
        {chart.type === "line" && chart.series.map((s, si) => (
          <g key={si}>
            <polyline fill="none" style={{ stroke: COLORS[si % COLORS.length] }} strokeWidth={2}
              points={s.values.map((v, i) => `${pad.l + i * band + band / 2},${y(v)}`).join(" ")} />
            {s.values.map((v, i) => (
              <circle key={i} cx={pad.l + i * band + band / 2} cy={y(v)} r={2.5} style={{ fill: COLORS[si % COLORS.length] }}>
                <title>{`${chart.categories[i]} — ${s.name}: ${v.toLocaleString()} ${chart.unit}`}</title>
              </circle>
            ))}
          </g>
        ))}
        {chart.categories.map((c, i) => (
          <text key={c} className="cf-tut-axis" textAnchor="end"
            transform={`translate(${pad.l + i * band + band / 2},${pad.t + ih + 8}) rotate(-35)`}>{c}</text>
        ))}
      </svg>
      <div className="cf-tut-legend">
        {chart.series.map((s, si) => (
          <span key={s.name}><i style={{ background: COLORS[si % COLORS.length] }} /> {s.name}</span>
        ))}
      </div>
      <p className="cf-tut-caption"><strong>Unit:</strong> {chart.unit}. <strong>Conditions:</strong> {chart.conditions}</p>
      <p className="cf-tut-caption">Measured data: {chart.source}</p>
      <details className="cf-tut-datawrap">
      <summary>Measured values</summary>
      <table className="cf-tut-data" aria-label={`${chart.title} data`}>
        <thead><tr><th />{chart.series.map((s) => <th key={s.name}>{s.name}</th>)}</tr></thead>
        <tbody>
          {chart.categories.map((c, i) => (
            <tr key={c}><td>{c}</td>{chart.series.map((s) => <td key={s.name}>{s.values[i].toLocaleString()}</td>)}</tr>
          ))}
        </tbody>
      </table>
      </details>
    </figure>
  );
}
