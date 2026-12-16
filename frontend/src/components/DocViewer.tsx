// In-application document window for About → README / Architecture / Acknowledgements & Credits.
// One window at a time (opening another document replaces the content and brings it back); it floats above the
// current page, so the project and any unsaved work stay exactly as they are. Move it by its title bar, resize it
// from the corner, minimise, maximise, close and reopen it.
//
// Content is the actual current file, fetched from the local service (/api/docs) - no copy is kept in the interface.
// Markdown is rendered with marked and sanitised with DOMPurify; Mermaid blocks are drawn by the tutorial's diagram
// component. Links: #section scrolls, a link to another document opens it here, and web addresses are never opened
// automatically (Cinesaturn has no external-link opener): the address is shown with a Copy button.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { PointerEvent as ReactPointerEvent } from "react";
import { ArrowLeft, Check, Copy, ExternalLink, HeartHandshake, List, Maximize2, Minimize2, Minus, Printer, Search,
  X } from "lucide-react";

import { API_URL } from "../api/client";
import { MermaidDiagram } from "../tutorial/TutorialVisuals";
import { escapeRe, highlight, renderMarkdown } from "./markdown";

export type DocRequest = { kind: "md"; path: string; anchor?: string } | { kind: "credits" };

type Credits = {
  title: string; updated: string; about: string; appreciation: string[];
  categories: { id: number; name: string }[];
  components: { name: string; category: number; author: string; url: string; version: string; licence: string;
    attribution: string; commercial: string; redistribution: string; used_for: string;
    verification: { status: "verified" | "recorded" | "unverified"; source: string } }[];
};

function resolvePath(base: string, href: string): string {
  const parts = base.split("/").slice(0, -1);
  for (const p of href.split("/")) {
    if (p === "..") parts.pop();
    else if (p && p !== ".") parts.push(p);
  }
  return parts.join("/");
}

const TITLES: Record<string, string> = { "README.md": "README", "docs/ARCHITECTURE.md": "Architecture" };

export default function DocViewer({ request, onClose }: { request: DocRequest; onClose: () => void }) {
  // the caller keys this component by request, so each About choice starts here (one window at a time)
  const [current, setCurrent] = useState<DocRequest>(request);
  const [history, setHistory] = useState<{ req: DocRequest; scroll: number }[]>([]);
  const [loaded, setLoaded] = useState<{ key: string; doc?: { path: string; title: string; markdown: string };
    credits?: Credits; error?: string } | null>(null);
  const [query, setQuery] = useState("");
  const [hit, setHit] = useState(0);
  const [toc, setToc] = useState(true);
  const [mode, setMode] = useState<"normal" | "max" | "min">("normal");
  const [pos, setPos] = useState({ x: 0, y: 0 });
  const [external, setExternal] = useState<string | null>(null);
  const [copied, setCopied] = useState("");
  const body = useRef<HTMLDivElement>(null);
  const drag = useRef<{ sx: number; sy: number; x: number; y: number } | null>(null);
  const key = JSON.stringify(current);

  useEffect(() => {
    let cancelled = false;
    const done = (v: { doc?: { path: string; title: string; markdown: string }; credits?: Credits; error?: string }) => {
      if (!cancelled) setLoaded({ key, ...v });
    };
    if (current.kind === "credits") {
      fetch(`${API_URL}/api/docs/credits`).then((r) => (r.ok ? r.json() : Promise.reject(new Error(`Server returned ${r.status}`))))
        .then((c) => done({ credits: c }))
        .catch((e) => done({ error: `The credits could not be loaded: ${e.message}` }));
    } else {
      fetch(`${API_URL}/api/docs/file?path=${encodeURIComponent(current.path)}`)
        .then((r) => (r.ok ? r.json() : r.json().then((b) => Promise.reject(new Error(b?.detail ?? `Server returned ${r.status}`)))))
        .then((d) => done({ doc: d }))
        .catch((e) => done({ error: `${current.path} could not be opened: ${e.message}` }));
    }
    return () => { cancelled = true; };
  }, [current, key]);

  const fresh = loaded?.key === key ? loaded : null;
  const doc = fresh?.doc ?? null;
  const credits = fresh?.credits ?? null;
  const error = fresh?.error ?? "";
  const rendered = useMemo(() => (doc ? renderMarkdown(doc.markdown) : null), [doc]);
  const hits = useMemo(() => {
    if (!rendered || !query.trim()) return 0;
    const re = new RegExp(escapeRe(query.trim()), "gi");
    return rendered.segments.reduce((n, s) => n + (s.kind === "html"
      ? s.html.split(/(<[^>]+>)/g).filter((p) => !p.startsWith("<")).join(" ").match(re)?.length ?? 0 : 0), 0);
  }, [rendered, query]);

  // scroll to the anchor once the document is shown
  useEffect(() => {
    if (!rendered || !body.current || current.kind !== "md") return;
    const anchor = current.anchor;
    const el = anchor ? body.current.querySelector(`#${CSS.escape(anchor)}`) : null;
    if (el) el.scrollIntoView({ block: "start" });
    else body.current.scrollTop = 0;
  }, [rendered, current]);

  useEffect(() => {
    if (!hits || !body.current) return;
    const marks = body.current.querySelectorAll("mark.cf-doc-hit");
    marks.forEach((m, i) => m.classList.toggle("current", i === hit % marks.length));
    marks[hit % marks.length]?.scrollIntoView({ block: "center" });
  }, [hit, hits, query]);

  const open = useCallback((req: DocRequest) => {
    setHistory((h) => [...h, { req: current, scroll: body.current?.scrollTop ?? 0 }]);
    setQuery("");
    setCurrent(req);
  }, [current]);

  function back() {
    const last = history[history.length - 1];
    if (!last) return;
    setHistory((h) => h.slice(0, -1));
    setQuery("");
    setCurrent(last.req);
    window.setTimeout(() => { if (body.current) body.current.scrollTop = last.scroll; }, 60);
  }

  function onLinkClick(e: React.MouseEvent) {
    const a = (e.target as HTMLElement).closest("a");
    if (!a) return;
    const href = a.getAttribute("href") ?? "";
    e.preventDefault();
    if (/^(https?:|mailto:)/i.test(href)) { setExternal(href); return; }
    if (href.startsWith("#")) {
      const el = body.current?.querySelector(`#${CSS.escape(decodeURIComponent(href.slice(1)))}`);
      if (el) { setHistory((h) => [...h, { req: current, scroll: body.current?.scrollTop ?? 0 }]); el.scrollIntoView({ block: "start" }); }
      return;
    }
    if (current.kind !== "md") return;
    const [file, anchor] = href.split("#");
    const target = resolvePath(current.path, decodeURIComponent(file));
    if (target === "README.md" || (target.startsWith("docs/") && /\.(md|json)$/.test(target))) {
      open({ kind: "md", path: target, anchor: anchor ? decodeURIComponent(anchor) : undefined });
    } else {
      setExternal(target);
    }
  }

  async function copy(text: string, what: string) {
    try { await navigator.clipboard.writeText(text); setCopied(what); window.setTimeout(() => setCopied(""), 1600); }
    catch { setCopied("Copy is not available here; select the text and press Ctrl+C."); }
  }

  function print() {
    document.documentElement.classList.add("cf-printing-doc");
    const done = () => { document.documentElement.classList.remove("cf-printing-doc"); window.removeEventListener("afterprint", done); };
    window.addEventListener("afterprint", done);
    window.print();
    window.setTimeout(done, 1500);
  }

  function dragStart(e: ReactPointerEvent) {
    if (mode !== "normal" || (e.target as HTMLElement).closest("button, input")) return;
    drag.current = { sx: e.clientX, sy: e.clientY, x: pos.x, y: pos.y };
    (e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId);
  }
  function dragMove(e: ReactPointerEvent) {
    const d = drag.current;
    if (!d) return;
    setPos({ x: d.x + e.clientX - d.sx, y: Math.max(-40, d.y + e.clientY - d.sy) });
  }

  const title = current.kind === "credits" ? "Acknowledgements & Credits" : TITLES[current.path] ?? doc?.title ?? current.path;

  if (mode === "min") {
    return (
      <button className="cf-doc-chip" onClick={() => setMode("normal")} aria-label={`Restore document window: ${title}`}>
        {current.kind === "credits" ? <HeartHandshake size={14} /> : <List size={14} />} {title}
      </button>
    );
  }
  return (
    <section className={`cf-doc-window ${mode === "max" ? "max" : ""}`} role="dialog" aria-label={`Document: ${title}`}
      style={mode === "normal" ? { transform: `translate(${pos.x}px, ${pos.y}px)` } : undefined}
      onKeyDown={(e) => { if (e.key === "Escape" && !(e.target as HTMLElement).closest("input")) onClose(); }}>
      <header className="cf-doc-title" onPointerDown={dragStart} onPointerMove={dragMove} onPointerUp={() => { drag.current = null; }}
        onDoubleClick={() => setMode((m) => (m === "max" ? "normal" : "max"))}>
        <button className="icon-button" onClick={back} disabled={!history.length} aria-label="Back" title="Back"><ArrowLeft size={15} /></button>
        <strong>{title}</strong>
        <span className="cf-doc-path">{current.kind === "md" ? current.path : "docs/credits/credits.json"}</span>
        <div className="cf-doc-win-buttons">
          <button className="icon-button" onClick={() => setMode("min")} aria-label="Minimise" title="Minimise"><Minus size={15} /></button>
          <button className="icon-button" onClick={() => setMode((m) => (m === "max" ? "normal" : "max"))}
            aria-label={mode === "max" ? "Restore size" : "Maximise"} title={mode === "max" ? "Restore size" : "Maximise"}>
            {mode === "max" ? <Minimize2 size={15} /> : <Maximize2 size={15} />}</button>
          <button className="icon-button" onClick={onClose} aria-label="Close document window" title="Close"><X size={15} /></button>
        </div>
      </header>
      <div className="cf-doc-tools">
        {current.kind === "md" && <button className={`icon-button ${toc ? "active" : ""}`} onClick={() => setToc((t) => !t)}
          aria-label="Contents" aria-pressed={toc} title="Contents"><List size={15} /></button>}
        <label className="cf-doc-search"><Search size={14} />
          <input value={query} placeholder="Search in this document" aria-label="Search in this document"
            onChange={(e) => { setQuery(e.target.value); setHit(0); }}
            onKeyDown={(e) => { if (e.key === "Enter") setHit((h) => (e.shiftKey ? h - 1 + Math.max(hits, 1) : h + 1)); }} />
        </label>
        {query.trim() && current.kind === "md" && <span className="cf-doc-count" role="status">{hits ? `${(hit % hits) + 1} of ${hits}` : "No matches"}</span>}
        <button className="icon-button" onClick={() => copy(window.getSelection()?.toString() ?? "", "Selection copied")}
          aria-label="Copy selected text" title="Copy selected text"><Copy size={15} /></button>
        <button className="icon-button" onClick={print} aria-label="Print" title="Print"><Printer size={15} /></button>
        {copied && <span className="cf-doc-count" role="status">{copied}</span>}
      </div>
      {external && (
        <div className="cf-doc-external" role="alert">
          <ExternalLink size={14} /> <span>Cinesaturn does not open web pages. Address: <code>{external}</code></span>
          <button className="cf-stage-btn" onClick={() => copy(external, "Address copied")}><Copy size={12} /> Copy</button>
          <button className="icon-button" onClick={() => setExternal(null)} aria-label="Dismiss"><X size={13} /></button>
        </div>
      )}
      <div className="cf-doc-content">
        {toc && rendered && current.kind === "md" && (
          <nav className="cf-doc-toc" aria-label="Contents">
            {rendered.headings.filter((h) => h.depth >= 2 && h.depth <= 3).map((h) => (
              <a key={h.id} href={`#${h.id}`} className={`d${h.depth}`} onClick={(e) => {
                e.preventDefault();
                body.current?.querySelector(`#${CSS.escape(h.id)}`)?.scrollIntoView({ block: "start" });
              }}>{h.text}</a>
            ))}
          </nav>
        )}
        <div className="cf-doc-body" ref={body} onClick={onLinkClick} tabIndex={0}>
          {error && <p className="cf-stage-error" role="alert">{error}</p>}
          {!error && !rendered && !credits && <p className="cf-doc-muted">Loading…</p>}
          {rendered && rendered.segments.map((s, i) => (s.kind === "html"
            ? <div key={i} className="cf-doc-md" dangerouslySetInnerHTML={{ __html: highlight(s.html, query) }} />
            : <MermaidDiagram key={i} id={`doc-${i}`} diagram={{ title: "Diagram", caption: "", source: s.source }} />))}
          {credits && <CreditsView credits={credits} query={query}
            onOpen={(path) => open({ kind: "md", path })} onExternal={setExternal} />}
        </div>
      </div>
    </section>
  );
}

const STATUS_TEXT = { verified: "verified", recorded: "from Cinesaturn's licence records", unverified: "not yet verified" };

function CreditsView({ credits, query, onOpen, onExternal }: { credits: Credits; query: string;
  onOpen: (path: string) => void; onExternal: (url: string) => void }) {
  const [cat, setCat] = useState(0);
  const q = query.trim().toLowerCase();
  const items = credits.components.filter((c) => (!cat || c.category === cat)
    && (!q || `${c.name} ${c.author} ${c.licence} ${c.used_for}`.toLowerCase().includes(q)));
  return (
    <div className="cf-credits">
      <div className="cf-credits-thanks">
        <HeartHandshake size={22} />
        {credits.appreciation.map((p, i) => <p key={i}>{p}</p>)}
      </div>
      <p className="cf-doc-muted">{credits.about}</p>
      <div className="cf-credits-filter" role="group" aria-label="Category">
        <button className={!cat ? "active" : ""} onClick={() => setCat(0)}>All ({credits.components.length})</button>
        {credits.categories.filter((c) => credits.components.some((x) => x.category === c.id)).map((c) => (
          <button key={c.id} className={cat === c.id ? "active" : ""} onClick={() => setCat(c.id)}>
            {c.name} ({credits.components.filter((x) => x.category === c.id).length})</button>
        ))}
      </div>
      <ul className="cf-credits-list">
        {items.map((c) => (
          <li key={c.name}>
            <div className="cf-credits-head">
              <strong>{c.name}</strong>
              <span className={`cf-credits-badge ${c.verification.status}`}>
                {c.verification.status === "verified" && <Check size={11} />} {STATUS_TEXT[c.verification.status]}</span>
            </div>
            <span className="cf-credits-by">{c.author}{c.version ? ` · ${c.version}` : ""}</span>
            <dl>
              <dt>Licence</dt><dd>{c.licence}</dd>
              <dt>Used for</dt><dd>{c.used_for}</dd>
              {c.attribution && <><dt>Attribution</dt><dd>{c.attribution}</dd></>}
              {c.commercial && <><dt>Commercial use</dt><dd>{c.commercial}</dd></>}
              {c.redistribution && <><dt>Distribution</dt><dd>{c.redistribution}</dd></>}
              <dt>Checked</dt><dd>{c.verification.source}</dd>
            </dl>
            {c.url && <button className="cf-ps-link" onClick={() => onExternal(c.url)}>{c.url}</button>}
          </li>
        ))}
      </ul>
      <p className="cf-doc-muted">Legal notices and full licence texts:{" "}
        <button className="cf-ps-link" onClick={() => onOpen("docs/release/THIRD_PARTY_NOTICES.md")}>Third-party notices</button>{" · "}
        <button className="cf-ps-link" onClick={() => onOpen("docs/release/ACKNOWLEDGEMENTS.md")}>This list as a document</button></p>
    </div>
  );
}
