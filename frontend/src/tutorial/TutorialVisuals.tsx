import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Maximize, Maximize2, Minus, Plus, X } from "lucide-react";

import type { TutorialChart, TutorialDiagram } from "./lessons";
import { THEME_EVENT, tokenValue } from "../theme/theme";
import { MAX_ZOOM, MIN_ZOOM, STEP, actualSize, fitView, svgNaturalSize, type View, zoomAround } from "./zoom";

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

/** Full-screen diagram: zoom in/out, fit, 100 %, mouse-wheel zoom and drag to pan. The SVG itself is resized
 *  (width/height over its viewBox), so text and connectors are redrawn as vectors and stay sharp at every zoom. */
function ZoomedDiagram({ svg, title, closeRef, onClose }: {
  svg: string; title: string; closeRef: React.RefObject<HTMLButtonElement | null>; onClose: () => void;
}) {
  const viewRef = useRef<HTMLDivElement>(null);
  const holderRef = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState<{ w: number; h: number } | null>(null);
  const [view, setView] = useState<View>({ scale: 1, x: 0, y: 0, fit: true });
  const [dragging, setDragging] = useState(false);
  const drag = useRef<{ px: number; py: number; x: number; y: number } | null>(null);
  const fitRef = useRef(true);
  useEffect(() => { fitRef.current = view.fit; }, [view.fit]);

  const box = () => {
    const r = viewRef.current?.getBoundingClientRect();
    return { width: r?.width || window.innerWidth, height: r?.height || window.innerHeight };
  };
  const fit = useCallback(() => { if (size) setView(fitView(box(), size)); }, [size]);

  useLayoutEffect(() => {                                           // every opening starts fitted to the screen
    const el = holderRef.current?.querySelector("svg");
    if (!el) return;
    const natural = svgNaturalSize(el);
    const r = viewRef.current?.getBoundingClientRect();
    const b = { width: r?.width || window.innerWidth, height: r?.height || window.innerHeight };
    setSize(natural);
    setView(fitView(b, natural));
  }, [svg]);
  useLayoutEffect(() => {                                           // resize the vector drawing, not a bitmap
    const el = holderRef.current?.querySelector("svg");
    if (!el || !size) return;
    el.setAttribute("width", String(size.w * view.scale));
    el.setAttribute("height", String(size.h * view.scale));
    el.style.maxWidth = "none";
  }, [size, view.scale]);
  useEffect(() => {                                                 // window resized: stay fitted if fitted
    const on = () => { if (fitRef.current) fit(); };
    window.addEventListener("resize", on);
    return () => window.removeEventListener("resize", on);
  }, [fit]);
  useEffect(() => {                                                 // wheel zoom (non-passive, so the page never scrolls)
    const el = viewRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const r = el.getBoundingClientRect();
      setView((v) => zoomAround(v, e.deltaY < 0 ? 1.1 : 1 / 1.1, e.clientX - r.left, e.clientY - r.top));
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, []);

  const zoomBy = (f: number) => { const b = box(); setView((v) => zoomAround(v, f, b.width / 2, b.height / 2)); };
  const reset = () => { if (size) setView(actualSize(box(), size)); };
  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "+" || e.key === "=") { e.preventDefault(); zoomBy(STEP); }
    else if (e.key === "-" || e.key === "_") { e.preventDefault(); zoomBy(1 / STEP); }
    else if (e.key === "0") { e.preventDefault(); reset(); }
    else if (e.key.toLowerCase() === "f") { e.preventDefault(); fit(); }
  };
  const pct = Math.round(view.scale * 100);

  return (
    <div className="cf-tut-zoom-inner" onMouseDown={(e) => e.stopPropagation()} onKeyDown={onKeyDown}>
      <div className="cf-tut-zoom-bar">
        <strong>{title}</strong>
        <div className="cf-tut-zoom-tools" role="toolbar" aria-label="Diagram zoom">
          <button className="icon-button" aria-label="Zoom out" title="Zoom out (−)" onClick={() => zoomBy(1 / STEP)}
            disabled={view.scale <= MIN_ZOOM}><Minus size={16} /></button>
          <output className="cf-tut-zoom-pct" aria-live="polite" aria-label="Zoom level" data-testid="zoom-level">{pct}%</output>
          <button className="icon-button" aria-label="Zoom in" title="Zoom in (+)" onClick={() => zoomBy(STEP)}
            disabled={view.scale >= MAX_ZOOM}><Plus size={16} /></button>
          <button className="text-button cf-tut-zoom-tool" aria-label="Fit to screen" title="Fit to screen (F)"
            onClick={fit}><Maximize size={14} /> Fit</button>
          <button className="text-button cf-tut-zoom-tool" aria-label="Reset zoom to 100%" title="Actual size (0)"
            onClick={reset}>100%</button>
          <button ref={closeRef} className="icon-button cf-tut-zoom-close" aria-label="Close enlarged diagram"
            title="Close (Esc)" onClick={onClose}><X size={18} /></button>
        </div>
      </div>
      <div ref={viewRef} className={`cf-tut-zoom-view ${dragging ? "dragging" : ""}`} data-testid="zoom-viewport"
        onPointerDown={(e) => {
          if (e.button !== 0) return;
          drag.current = { px: e.clientX, py: e.clientY, x: view.x, y: view.y };
          setDragging(true);
          e.currentTarget.setPointerCapture?.(e.pointerId);
        }}
        onPointerMove={(e) => {
          const d = drag.current;
          if (!d) return;
          setView((v) => ({ ...v, x: d.x + e.clientX - d.px, y: d.y + e.clientY - d.py, fit: false }));
        }}
        onPointerUp={() => { drag.current = null; setDragging(false); }}
        onPointerCancel={() => { drag.current = null; setDragging(false); }}>
        <div ref={holderRef} className="cf-tut-zoom-holder" style={{ transform: `translate(${view.x}px, ${view.y}px)` }}
          dangerouslySetInnerHTML={{ __html: svg }} />
      </div>
    </div>
  );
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
          <ZoomedDiagram svg={svg} title={diagram.title} closeRef={closeRef} onClose={() => setZoom(false)} />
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
