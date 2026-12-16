import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { PointerEvent as ReactPointerEvent } from "react";
import { AlertTriangle, ArrowDown, ArrowLeft, ArrowUp, Check, CheckCircle2, Copy, Download, Eye, EyeOff,
  FileImage, GitCompare, ImagePlus, Info, Layers as LayersIcon, LoaderCircle, Lock, Plus, RotateCcw, Save,
  ShieldCheck, Sparkles, Square, Trash2, Type, Unlock, Upload, Wand2, X } from "lucide-react";

import type { Project } from "../types";
import { designApi, fmtBytes } from "../api/design";
import type { Artwork, Brief, BriefResult, Design, DesignDoc, DesignOptions, DesignSummary, Finding, Layer,
  LayoutInfo, QaReport, Version } from "../api/design";
import DeleteButton from "../components/DeleteDialog";

const msg = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong.");
const newId = () => Math.random().toString(16).slice(2, 12);
const GROUPS: { id: string; label: string }[] = [
  { id: "print", label: "Print" }, { id: "digital", label: "Digital poster" }, { id: "banner", label: "Banner" },
  { id: "social", label: "Social media" },
];
const BRIEF_LABELS: Record<string, string> = {
  purpose: "Purpose", audience: "Audience", subject: "Subject", key_message: "Key message", headline: "Headline",
  subheading: "Subheading", body: "Supporting text", cta: "Call to action", date_time: "Date and time", venue: "Venue",
  contact: "Contact", price: "Price / offer", disclaimer: "Disclaimer", language: "Language", style: "Style",
  colours: "Colours", mood: "Mood", layout: "Layout", visual_description: "Picture (no text in it)",
};
const LONG_FIELDS = new Set(["key_message", "body", "visual_description", "disclaimer"]);

function Notice({ error, info }: { error?: string; info?: string }) {
  if (error) return <div className="cf-ps-error" role="alert"><AlertTriangle size={14} /> {error}</div>;
  if (info) return <div className="cf-ps-info" role="status">{info}</div>;
  return null;
}

// ================================================================== list and new design

export default function PosterStudio({ projects }: { projects: Project[] }) {
  const [options, setOptions] = useState<DesignOptions | null>(null);
  const [designs, setDesigns] = useState<DesignSummary[] | null>(null);
  const [openId, setOpenId] = useState<number | null>(null);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");
  const [projectFilter, setProjectFilter] = useState<number | 0>(0);

  useEffect(() => {
    let cancelled = false;
    designApi.options().then((o) => { if (!cancelled) setOptions(o); }).catch((e) => { if (!cancelled) setError(msg(e)); });
    return () => { cancelled = true; };
  }, []);
  useEffect(() => {
    let cancelled = false;
    designApi.list(projectFilter || undefined)
      .then((d) => { if (!cancelled) setDesigns(d); }).catch((e) => { if (!cancelled) setError(msg(e)); });
    return () => { cancelled = true; };
  }, [projectFilter, openId]);

  if (openId !== null && options) {
    return <DesignEditor id={openId} options={options} projects={projects} onBack={() => setOpenId(null)} />;
  }
  const cat = (id: string) => options?.categories.find((c) => c.id === id)?.name ?? id;
  return (
    <section className="content cf-ps" aria-label="Poster & Banner Studio">
      <div className="cf-ps-head">
        <div>
          <div className="eyebrow"><FileImage size={15} /> POSTER & BANNER STUDIO</div>
          <h1>Posters and banners</h1>
          <p className="cf-ps-help">Describe what you need. Cinesaturn drafts a brief, paints text-free artwork with your
            image models, and sets every word as exact, editable text, so spelling is always correct, in any Indian
            language. Works on its own or inside any project.</p>
        </div>
        <button className="primary-button" onClick={() => setCreating(true)} disabled={!options}><Plus size={16} /> New design</button>
      </div>
      <Notice error={error} />
      {creating && options && (
        <NewDesign options={options} projects={projects} onCancel={() => setCreating(false)}
          onCreated={(d) => { setCreating(false); setOpenId(d.id); }} />
      )}
      <div className="cf-ps-filter">
        <label>Show
          <select value={projectFilter} onChange={(e) => setProjectFilter(Number(e.target.value))}>
            <option value={0}>All designs</option>
            {projects.map((p) => <option key={p.id} value={p.id}>{p.title}</option>)}
          </select></label>
        <span className="cf-ps-muted">{options ? `Stored in ${options.storage.folder} · ${fmtBytes(options.storage.bytes)}` : ""}</span>
      </div>
      {designs === null ? <p className="cf-ps-muted"><LoaderCircle className="spin" size={14} /> Loading…</p>
        : designs.length === 0 ? (
          <div className="cf-ps-empty"><FileImage size={28} /><p>No designs yet. Choose <b>New design</b> to start.</p></div>
        ) : (
          <div className="cf-ps-grid" role="list">
            {designs.map((d) => (
              <button key={d.id} role="listitem" className="cf-ps-card" onClick={() => setOpenId(d.id)}>
                <div className="cf-ps-thumb">{d.preview ? <img src={designApi.fileUrl(d.preview)} alt="" /> : <FileImage size={26} />}</div>
                <strong>{d.title}</strong>
                <span>{cat(d.category)} · {d.width} × {d.height}{d.dpi ? ` · ${d.dpi} dpi` : ""}</span>
                <span className={`cf-ps-badge ${d.latest_status ?? "draft"}`}>
                  {d.latest_version ? `v${d.latest_version} ${d.latest_status}` : "draft"}</span>
              </button>
            ))}
          </div>
        )}
    </section>
  );
}

function NewDesign({ options, projects, onCancel, onCreated }: { options: DesignOptions; projects: Project[];
  onCancel: () => void; onCreated: (d: Design) => void }) {
  const [f, setF] = useState({ title: "", category: "event", group: "digital", format_id: "poster_2x3", custom: false,
    width: 2000, height: 3000, quality: "sd", style: "", project_id: 0, request: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const formats = options.formats.filter((x) => x.group === f.group);
  const chosen = options.formats.find((x) => x.id === f.format_id);
  async function create() {
    setBusy(true); setError("");
    try {
      const d = await designApi.create({ title: f.title || "Untitled design", category: f.category,
        format_id: f.custom ? null : f.format_id, width: f.custom ? f.width : null, height: f.custom ? f.height : null,
        quality: f.quality, style: f.style || null, project_id: f.project_id || null, request: f.request });
      onCreated(d);
    } catch (e) { setError(msg(e)); setBusy(false); }
  }
  return (
    <div className="cf-ps-card-form" aria-label="New design">
      <h3><Plus size={15} /> New design</h3>
      <div className="cf-ps-form-grid">
        <label>Title<input value={f.title} maxLength={200} onChange={(e) => setF({ ...f, title: e.target.value })}
          placeholder="e.g. Safety week 2026" /></label>
        <label>Category<select value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })}>
          {options.categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
        <label>Format type<select value={f.group} onChange={(e) => {
          const g = e.target.value; setF({ ...f, group: g, format_id: options.formats.find((x) => x.group === g)?.id ?? "" });
        }}>{GROUPS.map((g) => <option key={g.id} value={g.id}>{g.label}</option>)}</select></label>
        <label>Size<select value={f.custom ? "custom" : f.format_id} onChange={(e) =>
          setF(e.target.value === "custom" ? { ...f, custom: true } : { ...f, custom: false, format_id: e.target.value })}>
          {formats.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
          <option value="custom">Custom pixel size…</option></select></label>
        {f.custom ? (
          <>
            <label>Width (px)<input type="number" min={16} max={20000} value={f.width}
              onChange={(e) => setF({ ...f, width: Number(e.target.value) })} /></label>
            <label>Height (px)<input type="number" min={16} max={20000} value={f.height}
              onChange={(e) => setF({ ...f, height: Number(e.target.value) })} /></label>
          </>
        ) : chosen && (
          <p className="cf-ps-muted cf-ps-span">{chosen.width} × {chosen.height} px
            {chosen.dpi ? ` at ${chosen.dpi} dpi` : ""}{chosen.mm ? ` (${chosen.mm[0]} × ${chosen.mm[1]} mm` +
              `${chosen.bleed_px ? " + bleed" : ""})` : ""}{chosen.check ? " · check the platform's current size before publishing" : ""}</p>
        )}
        <label>Artwork quality<select value={f.quality} onChange={(e) => setF({ ...f, quality: e.target.value })}>
          {options.quality_levels.map((q) => <option key={q.id} value={q.id}>{q.name}</option>)}</select></label>
        <label>Style<select value={f.style} onChange={(e) => setF({ ...f, style: e.target.value })}>
          <option value="">Let the brief decide</option>
          {options.styles.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
        <label>Project (optional)<select value={f.project_id} onChange={(e) => setF({ ...f, project_id: Number(e.target.value) })}>
          <option value={0}>Standalone design</option>
          {projects.map((p) => <option key={p.id} value={p.id}>{p.title}</option>)}</select></label>
        <label className="cf-ps-span">What do you need? (optional)
          <textarea rows={3} maxLength={4000} value={f.request} onChange={(e) => setF({ ...f, request: e.target.value })}
            placeholder='e.g. A Hindi and English poster for Safety Week, 15/12/2026, plant canteen. Headline "सुरक्षा पहले".' /></label>
      </div>
      <p className="cf-ps-muted">{options.quality_levels.find((q) => q.id === f.quality)?.note}</p>
      <Notice error={error} />
      <div className="cf-ps-actions">
        <button className="cf-stage-btn" onClick={onCancel}>Cancel</button>
        <button className="primary-button" onClick={create} disabled={busy}>
          {busy ? <LoaderCircle className="spin" size={14} /> : <Check size={14} />} Create</button>
      </div>
    </div>
  );
}

// ================================================================== editor

type Tab = "brief" | "artwork" | "layers";
type Side = "properties" | "qa" | "versions" | "export";

function DesignEditor({ id, options, projects, onBack }: { id: number; options: DesignOptions; projects: Project[];
  onBack: () => void }) {
  const [design, setDesign] = useState<Design | null>(null);
  const [doc, setDoc] = useState<DesignDoc | null>(null);
  const [dirty, setDirty] = useState(false);
  const [svg, setSvg] = useState("");
  const [layouts, setLayouts] = useState<Record<string, LayoutInfo>>({});
  const [selected, setSelected] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("brief");
  const [side, setSide] = useState<Side>("properties");
  const [guides, setGuides] = useState(true);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const [saving, setSaving] = useState(false);

  const refresh = useCallback(async () => {
    const d = await designApi.get(id);
    setDesign(d);
    return d;
  }, [id]);
  useEffect(() => {
    let cancelled = false;
    designApi.get(id).then((d) => { if (!cancelled) { setDesign(d); setDoc(d.document); setDirty(false); } })
      .catch((e) => { if (!cancelled) setError(msg(e)); });
    return () => { cancelled = true; };
  }, [id]);

  // live preview from the same SVG the export uses
  useEffect(() => {
    if (!doc) return;
    let cancelled = false;
    const t = window.setTimeout(() => {
      designApi.preview(id, doc, guides).then((r) => { if (!cancelled) { setSvg(r.svg); setLayouts(r.layouts); } })
        .catch((e) => { if (!cancelled) setError(msg(e)); });
    }, 120);
    return () => { cancelled = true; window.clearTimeout(t); };
  }, [doc, guides, id]);

  // autosave of the working copy
  useEffect(() => {
    if (!doc || !dirty) return;
    const t = window.setTimeout(() => {
      setSaving(true);
      designApi.patch(id, { document: doc }).then((d) => { setDesign(d); setDirty(false); })
        .catch((e) => setError(msg(e))).finally(() => setSaving(false));
    }, 700);
    return () => window.clearTimeout(t);
  }, [doc, dirty, id]);

  // artwork in progress: poll
  const pending = design?.artworks.some((a) => a.status === "queued" || a.status === "running");
  useEffect(() => {
    if (!pending) return;
    const t = window.setInterval(() => { designApi.get(id).then(setDesign).catch(() => undefined); }, 3000);
    return () => window.clearInterval(t);
  }, [pending, id]);

  const edit = useCallback((fn: (d: DesignDoc) => DesignDoc) => {
    setDoc((d) => (d ? fn(structuredClone(d)) : d));
    setDirty(true);
  }, []);
  const editLayer = useCallback((layerId: string, fn: (l: Layer) => void) => {
    edit((d) => { const l = d.layers.find((x) => x.id === layerId); if (l) fn(l); return d; });
  }, [edit]);
  const replaceAll = (d: Design) => { setDesign(d); setDoc(d.document); setDirty(false); };

  if (!design || !doc) return <section className="content cf-ps"><Notice error={error} info={error ? "" : "Loading…"} /></section>;
  const layer = doc.layers.find((l) => l.id === selected) ?? null;
  return (
    <section className="content cf-ps cf-ps-editor" aria-label={`Design ${design.title}`}>
      <div className="cf-ps-toolbar">
        <button className="icon-button" onClick={onBack} aria-label="Back to designs"><ArrowLeft size={16} /></button>
        <DeleteButton items={[{ kind: "design", id }]} title={`Move design "${design.title}" to Trash`}
          className="icon-button cf-delete-btn" label="" onDeleted={onBack} />
        <input className="cf-ps-title" value={design.title} maxLength={200} aria-label="Design title"
          onChange={(e) => setDesign({ ...design, title: e.target.value })}
          onBlur={(e) => designApi.patch(id, { title: e.target.value }).then(setDesign).catch((x) => setError(msg(x)))} />
        <span className="cf-ps-muted">{doc.canvas.width} × {doc.canvas.height} px{doc.canvas.dpi ? ` · ${doc.canvas.dpi} dpi` : ""}
          {" · "}{saving ? "saving…" : dirty ? "unsaved" : "saved"}</span>
        <label className="cf-ps-check"><input type="checkbox" checked={guides} onChange={(e) => setGuides(e.target.checked)} /> Guides</label>
        <select aria-label="Project" value={design.project_id ?? 0} onChange={(e) =>
          designApi.patch(id, { project_id: Number(e.target.value) || null }).then(setDesign).catch((x) => setError(msg(x)))}>
          <option value={0}>Standalone</option>
          {projects.map((p) => <option key={p.id} value={p.id}>{p.title}</option>)}
        </select>
      </div>
      <Notice error={error} info={info} />
      {error && <button className="cf-ps-dismiss" onClick={() => setError("")} aria-label="Dismiss"><X size={12} /></button>}
      <div className="cf-ps-columns">
        <aside className="cf-ps-left">
          <div className="cf-ps-tabs" role="tablist">
            {(["brief", "artwork", "layers"] as Tab[]).map((t) => (
              <button key={t} role="tab" aria-selected={tab === t} className={tab === t ? "active" : ""} onClick={() => setTab(t)}>
                {t === "brief" ? <><Wand2 size={13} /> Brief</> : t === "artwork" ? <><Sparkles size={13} /> Artwork</> : <><LayersIcon size={13} /> Layers</>}
              </button>))}
          </div>
          {tab === "brief" && <BriefPanel design={design} options={options} onSaved={setDesign}
            onLaidOut={(d) => { replaceAll(d); setTab("layers"); setInfo("Layout created. Every text box is editable."); }} />}
          {tab === "artwork" && <ArtworkPanel design={design} options={options} onChanged={refresh}
            onUse={async (a) => {
              if (a.generation_kind === "logo" || a.kind === "logo") {
                edit((d) => { d.layers.push({ id: newId(), type: "image", name: "Logo", x: d.canvas.width * 0.05,
                  y: d.canvas.height * 0.05, w: d.canvas.width * 0.18, h: d.canvas.width * 0.18 * (a.size[1]! / a.size[0]!),
                  rotation: 0, opacity: 1, hidden: false, locked: false,
                  image: { file: a.file!, source: "logo", fit: "contain", iw: a.size[0]!, ih: a.size[1]!, artwork_id: a.id } }); return d; });
                return;
              }
              const has = doc.layers.find((l) => l.type === "image" && l.name === "Artwork");
              if (has) {
                editLayer(has.id, (l) => { l.image = { ...l.image!, file: a.file!, iw: a.size[0]!, ih: a.size[1]!, artwork_id: a.id,
                  source: a.source === "generated" ? "artwork" : "upload" }; });
                setInfo("Artwork replaced; text and other layers are unchanged.");
              } else {
                try { replaceAll(await designApi.layout(id, a.id)); setTab("layers"); } catch (e) { setError(msg(e)); }
              }
            }} />}
          {tab === "layers" && <LayersPanel doc={doc} selected={selected} onSelect={setSelected} edit={edit} />}
        </aside>
        <Canvas doc={doc} svg={svg} layouts={layouts} selected={selected} onSelect={(lid) => { setSelected(lid); if (lid) setSide("properties"); }}
          onMove={(lid, x, y, w, h) => editLayer(lid, (l) => { l.x = x; l.y = y; l.w = w; l.h = h; })} />
        <aside className="cf-ps-right">
          <div className="cf-ps-tabs" role="tablist">
            {(["properties", "qa", "versions", "export"] as Side[]).map((t) => (
              <button key={t} role="tab" aria-selected={side === t} className={side === t ? "active" : ""} onClick={() => setSide(t)}>
                {t === "properties" ? "Properties" : t === "qa" ? "Checks" : t === "versions" ? "Versions" : "Export"}</button>))}
          </div>
          {side === "properties" && (layer
            ? <Properties layer={layer} layout={layouts[layer.id]} options={options} doc={doc}
                onChange={(fn) => editLayer(layer.id, fn)} />
            : <CanvasProps doc={doc} edit={edit} />)}
          {side === "qa" && <QaPanel id={id} doc={doc} onSelect={(lid) => { setSelected(lid); setSide("properties"); }} />}
          {side === "versions" && <VersionsPanel design={design} dirty={dirty} onChanged={refresh}
            onRestore={(d) => { replaceAll(d); setInfo("Version restored into the working copy."); }} />}
          {side === "export" && <ExportPanel design={design} onChanged={refresh} />}
        </aside>
      </div>
    </section>
  );
}

// ------------------------------------------------------------------ canvas

function Canvas({ doc, svg, layouts, selected, onSelect, onMove }: { doc: DesignDoc; svg: string;
  layouts: Record<string, LayoutInfo>; selected: string | null; onSelect: (id: string | null) => void;
  onMove: (id: string, x: number, y: number, w: number, h: number) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ w: 600, h: 600 });
  const [drag, setDrag] = useState<{ id: string; mode: "move" | "size"; sx: number; sy: number; l: Layer; dx: number; dy: number } | null>(null);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setSize({ w: el.clientWidth - 24, h: el.clientHeight - 24 }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const { width: W, height: H } = doc.canvas;
  const scale = Math.max(0.02, Math.min(size.w / W, size.h / H));
  const html = useMemo(() => svg
    .replace(/<svg ([^>]*?)width="\d+" height="\d+"/, `<svg $1width="${W * scale}" height="${H * scale}"`)
    .replace(/href="\/api\/design\//g, `href="${designApi.fileUrl("/api/design/")}`), [svg, W, H, scale]);
  function down(e: ReactPointerEvent, l: Layer, mode: "move" | "size") {
    e.stopPropagation();
    onSelect(l.id);
    if (l.locked) return;
    (e.target as HTMLElement).setPointerCapture?.(e.pointerId);
    setDrag({ id: l.id, mode, sx: e.clientX, sy: e.clientY, l, dx: 0, dy: 0 });
  }
  function move(e: ReactPointerEvent) {
    if (drag) setDrag({ ...drag, dx: (e.clientX - drag.sx) / scale, dy: (e.clientY - drag.sy) / scale });
  }
  function up() {
    if (!drag) return;
    const { l, dx, dy } = drag;
    if (Math.abs(dx) > 0.5 || Math.abs(dy) > 0.5) {
      if (drag.mode === "move") onMove(l.id, Math.round(l.x + dx), Math.round(l.y + dy), l.w, l.h);
      else onMove(l.id, l.x, l.y, Math.max(8, Math.round(l.w + dx)), Math.max(8, Math.round(l.h + dy)));
    }
    setDrag(null);
  }
  return (
    <div className="cf-ps-stage" ref={box} onPointerMove={move} onPointerUp={up} onPointerDown={() => onSelect(null)}>
      <div className="cf-ps-artboard" style={{ width: W * scale, height: H * scale }}>
        <div className="cf-ps-svg" dangerouslySetInnerHTML={{ __html: html }} />
        {doc.layers.map((l) => {
          if (l.hidden) return null;
          const d = drag && drag.id === l.id ? drag : null;
          const x = l.x + (d?.mode === "move" ? d.dx : 0), y = l.y + (d?.mode === "move" ? d.dy : 0);
          const w = l.w + (d?.mode === "size" ? d.dx : 0), h = l.h + (d?.mode === "size" ? d.dy : 0);
          const over = l.type === "text" && layouts[l.id]?.overflow;
          return (
            <div key={l.id} className={`cf-ps-hit ${selected === l.id ? "sel" : ""} ${over ? "over" : ""} ${l.locked ? "locked" : ""}`}
              style={{ left: x * scale, top: y * scale, width: Math.max(4, w * scale), height: Math.max(4, h * scale) }}
              onPointerDown={(e) => down(e, l, "move")} title={l.name} aria-label={`Layer ${l.name}`}>
              {selected === l.id && !l.locked && <span className="cf-ps-handle" onPointerDown={(e) => down(e, l, "size")} />}
            </div>
          );
        })}
      </div>
      <span className="cf-ps-zoom">{Math.round(scale * 100)}%</span>
    </div>
  );
}

// ------------------------------------------------------------------ brief

function BriefPanel({ design, options, onSaved, onLaidOut }: { design: Design; options: DesignOptions;
  onSaved: (d: Design) => void; onLaidOut: (d: Design) => void }) {
  const [request, setRequest] = useState(design.brief.request ?? "");
  const [language, setLanguage] = useState("");
  const [brief, setBrief] = useState<Brief>(() => Object.fromEntries(options.brief_fields.map((f) => [f, design.brief[f] ?? ""])));
  const [removed, setRemoved] = useState(design.brief.removed ?? []);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  async function draft() {
    setBusy("Drafting the brief with the text model…"); setError("");
    try {
      const { job_id } = await designApi.startBrief(request, design.category, language || undefined);
      let r: BriefResult = { state: "queued" };
      for (let i = 0; i < 240 && (r.state === "queued" || r.state === "running"); i++) {
        await new Promise((res) => setTimeout(res, 1500));
        r = await designApi.briefResult(job_id, request);
      }
      if (r.state === "failed") setError(`${r.error ?? "The model did not answer."} A plain brief was filled in instead.`);
      if (r.brief) setBrief({ ...brief, ...r.brief });
      setRemoved(r.removed ?? []);
    } catch (e) { setError(msg(e)); } finally { setBusy(""); }
  }
  async function quick() {
    const r = await designApi.quickBrief(request);
    if (r.brief) setBrief({ ...brief, ...r.brief });
    setRemoved([]);
  }
  async function save(layout: boolean) {
    setBusy(layout ? "Laying out…" : "Saving…"); setError("");
    try {
      const d = await designApi.patch(design.id, { brief: { ...brief, request, removed, accepted: true } });
      onSaved(d);
      if (layout) onLaidOut(await designApi.layout(design.id));
    } catch (e) { setError(msg(e)); } finally { setBusy(""); }
  }
  return (
    <div className="cf-ps-panel" aria-label="Design brief">
      <label>Your request<textarea rows={4} maxLength={4000} value={request} onChange={(e) => setRequest(e.target.value)}
        placeholder="What is the poster for, who reads it, what must it say? Put exact wording in quotes." /></label>
      <label>Poster language<select value={language} onChange={(e) => setLanguage(e.target.value)}>
        <option value="">Same as my request</option>
        {options.languages.map((l) => <option key={l.code} value={l.code}>{l.name}</option>)}</select></label>
      <div className="cf-ps-actions">
        <button className="primary-button" onClick={draft} disabled={!request.trim() || !!busy}><Wand2 size={14} /> Draft brief with AI</button>
        <button className="cf-stage-btn" onClick={quick} disabled={!request.trim() || !!busy}>Write it myself</button>
      </div>
      <p className="cf-ps-muted">The AI only organises what you wrote. Dates, prices, numbers and contact details that are
        not in your request are removed, never invented.</p>
      {busy && <p className="cf-ps-muted"><LoaderCircle className="spin" size={13} /> {busy}</p>}
      <Notice error={error} />
      {removed.length > 0 && (
        <div className="cf-ps-warn" role="status"><strong>Removed (not in your request):</strong>
          <ul>{removed.map((r) => <li key={r.field}>{BRIEF_LABELS[r.field] ?? r.field}: “{r.value}” — {r.reason}</li>)}</ul></div>)}
      <div className="cf-ps-brief">
        {options.brief_fields.map((f) => (
          <label key={f}>{BRIEF_LABELS[f] ?? f}
            {LONG_FIELDS.has(f)
              ? <textarea rows={2} maxLength={600} value={brief[f] ?? ""} onChange={(e) => setBrief({ ...brief, [f]: e.target.value })} />
              : <input maxLength={600} value={brief[f] ?? ""} onChange={(e) => setBrief({ ...brief, [f]: e.target.value })} />}
          </label>))}
      </div>
      <div className="cf-ps-actions">
        <button className="cf-stage-btn" onClick={() => save(false)} disabled={!!busy}><Save size={14} /> Save brief</button>
        <button className="primary-button" onClick={() => save(true)} disabled={!!busy}><Check size={14} /> Accept and lay out</button>
      </div>
      <p className="cf-ps-muted">Laying out replaces the text layers with the brief's text; generate or choose artwork in the Artwork tab.</p>
    </div>
  );
}

// ------------------------------------------------------------------ artwork

type UsableArtwork = Artwork & { generation_kind?: string };

function ArtworkPanel({ design, options, onChanged, onUse }: { design: Design; options: DesignOptions;
  onChanged: () => Promise<Design>; onUse: (a: UsableArtwork) => void }) {
  const selectable = options.models.filter((m) => m.selectable);
  const [f, setF] = useState({ prompt: "", negative: "", model_key: selectable.find((m) => m.default)?.key ?? selectable[0]?.key ?? "",
    profile: "", quality: design.quality, seed: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const q = options.quality_levels.find((x) => x.id === f.quality);
  const native = design.plan.native;
  async function generate() {
    setBusy(true); setError("");
    try {
      await designApi.artwork(design.id, { prompt: f.prompt || null, negative: f.negative, model_key: f.model_key || null,
        profile: f.profile || null, quality: f.quality, seed: f.seed === "" ? null : Number(f.seed) });
      await onChanged();
    } catch (e) { setError(msg(e)); } finally { setBusy(false); }
  }
  async function upload(file: File | undefined, kind: "upload" | "logo") {
    if (!file) return;
    setError("");
    try {
      const a = await designApi.upload(design.id, file, kind);
      await onChanged();
      onUse({ ...a, generation_kind: kind });
    } catch (e) { setError(msg(e)); }
  }
  return (
    <div className="cf-ps-panel" aria-label="Artwork">
      <p className="cf-ps-muted">Artwork is painted <b>without text</b> by your image model; all words stay editable text layers.</p>
      <label>Picture description (empty = from the brief)<textarea rows={3} maxLength={2000} value={f.prompt}
        onChange={(e) => setF({ ...f, prompt: e.target.value })} placeholder={design.brief.visual_description || "From the brief"} /></label>
      <label>Avoid (added to the built-in “no text, no logos” list)<input maxLength={600} value={f.negative}
        onChange={(e) => setF({ ...f, negative: e.target.value })} /></label>
      <div className="cf-ps-form-grid">
        <label>Image model<select value={f.model_key} onChange={(e) => setF({ ...f, model_key: e.target.value })}>
          {selectable.length === 0 && <option value="">Default image model</option>}
          {selectable.map((m) => <option key={m.key} value={m.key}>{m.name}</option>)}</select></label>
        <label>Profile<select value={f.profile} onChange={(e) => setF({ ...f, profile: e.target.value })}>
          <option value="">Default</option>
          {options.profiles.map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}</select></label>
        <label>Quality<select value={f.quality} onChange={(e) => setF({ ...f, quality: e.target.value })}>
          {options.quality_levels.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
        <label>Seed<input inputMode="numeric" value={f.seed} placeholder="random"
          onChange={(e) => setF({ ...f, seed: e.target.value.replace(/\D/g, "") })} /></label>
      </div>
      {q && <p className="cf-ps-muted">Generated at {native[0]} × {native[1]} px
        {q.scale > 1 ? `, then upscaled ${q.scale}× to ${native[0] * q.scale} × ${native[1] * q.scale} px with ${options.upscaler.name} (${options.upscaler.licence}). Upscaling sharpens; it does not add new detail.` : " (native size)."}</p>}
      <Notice error={error} />
      <div className="cf-ps-actions">
        <button className="primary-button" onClick={generate} disabled={busy}><Sparkles size={14} /> Generate artwork</button>
        <label className="cf-stage-btn cf-ps-file"><Upload size={14} /> Use my picture
          <input type="file" accept="image/png,image/jpeg,image/webp" onChange={(e) => upload(e.target.files?.[0], "upload")} /></label>
        <label className="cf-stage-btn cf-ps-file"><ImagePlus size={14} /> Add logo
          <input type="file" accept="image/png,image/jpeg,image/webp" onChange={(e) => upload(e.target.files?.[0], "logo")} /></label>
      </div>
      <div className="cf-ps-arts">
        {design.artworks.map((a) => (
          <div key={a.id} className={`cf-ps-art ${a.status}`}>
            {a.url ? <img src={designApi.fileUrl(a.url)} alt={`Artwork ${a.id}`} /> : <div className="cf-ps-art-wait">
              {a.status === "failed" ? <AlertTriangle size={18} /> : <LoaderCircle className="spin" size={18} />}</div>}
            <div className="cf-ps-art-meta">
              <strong>#{a.id} · {a.source === "upload" ? "your picture" : a.model_name ?? "image model"}</strong>
              {a.status === "succeeded" && <span>{a.size[0]} × {a.size[1]} px · {a.label}</span>}
              {a.timings.generate_ms != null && <span>Generated in {(a.timings.generate_ms / 1000).toFixed(1)} s
                {a.timings.upscale_ms != null ? `, upscaled in ${(a.timings.upscale_ms / 1000).toFixed(1)} s` : ""}{a.seed != null ? ` · seed ${a.seed}` : ""}</span>}
              {a.status === "failed" && <span className="cf-ps-bad">{a.error}</span>}
              {(a.status === "queued" || a.status === "running") && <span>{a.status === "queued" ? "Waiting for the GPU…" : "Generating…"}</span>}
              {a.status === "succeeded" && <button className="cf-stage-btn" onClick={() => onUse(a)}>Use in design</button>}
            </div>
          </div>))}
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ layers

function LayersPanel({ doc, selected, onSelect, edit }: { doc: DesignDoc; selected: string | null;
  onSelect: (id: string | null) => void; edit: (fn: (d: DesignDoc) => DesignDoc) => void }) {
  const W = doc.canvas.width, H = doc.canvas.height;
  const add = (l: Partial<Layer> & Pick<Layer, "type" | "name">) => {
    const layer = { id: newId(), x: W * 0.1, y: H * 0.4, w: W * 0.8, h: H * 0.12, rotation: 0, opacity: 1,
      hidden: false, locked: false, ...l } as Layer;
    edit((d) => { d.layers.push(layer); return d; });
    onSelect(layer.id);
  };
  const move = (i: number, by: number) => edit((d) => {
    const j = i + by;
    if (j < 0 || j >= d.layers.length) return d;
    [d.layers[i], d.layers[j]] = [d.layers[j], d.layers[i]];
    return d;
  });
  return (
    <div className="cf-ps-panel" aria-label="Layers">
      <div className="cf-ps-actions">
        <button className="cf-stage-btn" onClick={() => add({ type: "text", name: "Text", text: { content: "New text", role: "other",
          family: "Poppins", weight: 700, size: Math.round(Math.min(W, H) * 0.05), color: "#ffffff", align: "center", valign: "top",
          line_height: 1.15, letter_spacing: 0, shadow: null, outline: null, required: false } })}><Type size={14} /> Text</button>
        <button className="cf-stage-btn" onClick={() => add({ type: "shape", name: "Panel", shape: { kind: "rect", fill: "#000000",
          stroke: null, stroke_width: 0, radius: Math.round(Math.min(W, H) * 0.02), color: "#000000", from_opacity: 0.8,
          to_opacity: 0, direction: "down" }, opacity: 0.6 })}><Square size={14} /> Panel</button>
        <button className="cf-stage-btn" onClick={() => add({ type: "shape", name: "Shade", x: 0, y: 0, w: W, h: H * 0.45,
          shape: { kind: "gradient", fill: null, stroke: null, stroke_width: 0, radius: 0, color: "#000000", from_opacity: 0.8,
            to_opacity: 0, direction: "down" } })}>Gradient</button>
      </div>
      <p className="cf-ps-muted">Top of the list is drawn last (in front).</p>
      <ol className="cf-ps-layers" reversed>
        {[...doc.layers].map((l, i) => ({ l, i })).reverse().map(({ l, i }) => (
          <li key={l.id} className={selected === l.id ? "sel" : ""}>
            <button className="cf-ps-layer-name" onClick={() => onSelect(l.id)}>
              {l.type === "text" ? <Type size={13} /> : l.type === "image" ? <FileImage size={13} /> : <Square size={13} />}
              {l.name}{l.type === "text" && l.text ? <em> — {l.text.content.slice(0, 24)}</em> : null}</button>
            <span className="cf-ps-layer-tools">
              <button aria-label={l.hidden ? `Show ${l.name}` : `Hide ${l.name}`} onClick={() => edit((d) => { d.layers[i].hidden = !d.layers[i].hidden; return d; })}>
                {l.hidden ? <EyeOff size={13} /> : <Eye size={13} />}</button>
              <button aria-label={l.locked ? `Unlock ${l.name}` : `Lock ${l.name}`} onClick={() => edit((d) => { d.layers[i].locked = !d.layers[i].locked; return d; })}>
                {l.locked ? <Lock size={13} /> : <Unlock size={13} />}</button>
              <button aria-label={`Bring ${l.name} forward`} onClick={() => move(i, 1)}><ArrowUp size={13} /></button>
              <button aria-label={`Send ${l.name} back`} onClick={() => move(i, -1)}><ArrowDown size={13} /></button>
              <button aria-label={`Duplicate ${l.name}`} onClick={() => edit((d) => {
                const c = structuredClone(d.layers[i]); c.id = newId(); c.name = `${c.name} copy`; c.x += 20; c.y += 20;
                d.layers.splice(i + 1, 0, c); return d; })}><Copy size={13} /></button>
              <button aria-label={`Delete ${l.name}`} onClick={() => { edit((d) => { d.layers.splice(i, 1); return d; }); onSelect(null); }}>
                <Trash2 size={13} /></button>
            </span>
          </li>))}
      </ol>
    </div>
  );
}

// ------------------------------------------------------------------ properties

function Num({ label, value, onChange, step = 1, min, max }: { label: string; value: number; onChange: (v: number) => void;
  step?: number; min?: number; max?: number }) {
  return <label>{label}<input type="number" value={Number.isFinite(value) ? Math.round(value * 100) / 100 : 0} step={step}
    min={min} max={max} onChange={(e) => { const v = Number(e.target.value); if (Number.isFinite(v)) onChange(v); }} /></label>;
}
function Color({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  return <label className="cf-ps-color">{label}<input type="color" value={value.slice(0, 7)} onChange={(e) => onChange(e.target.value)} />
    <code>{value}</code></label>;
}

function CanvasProps({ doc, edit }: { doc: DesignDoc; edit: (fn: (d: DesignDoc) => DesignDoc) => void }) {
  const c = doc.canvas;
  return (
    <div className="cf-ps-panel" aria-label="Canvas">
      <h4>Canvas</h4>
      <p className="cf-ps-muted">{c.width} × {c.height} px{c.dpi ? ` · ${c.dpi} dpi (${(c.width / c.dpi * 25.4).toFixed(0)} × ${(c.height / c.dpi * 25.4).toFixed(0)} mm)` : ""}
        {c.bleed ? ` · bleed ${c.bleed} px (red dashed line = trim)` : ""}{c.safe ? ` · safe margin ${c.safe} px (green)` : ""}</p>
      <Color label="Background" value={c.background} onChange={(v) => edit((d) => { d.canvas.background = v; return d; })} />
      <p className="cf-ps-muted">Select a layer on the canvas or in Layers to edit it.</p>
    </div>
  );
}

function Properties({ layer, layout, options, doc, onChange }: { layer: Layer; layout?: LayoutInfo; options: DesignOptions;
  doc: DesignDoc; onChange: (fn: (l: Layer) => void) => void }) {
  const fam = options.fonts.find((x) => x.family === layer.text?.family);
  return (
    <div className="cf-ps-panel" aria-label={`Properties of ${layer.name}`}>
      <label>Name<input value={layer.name} maxLength={80} onChange={(e) => onChange((l) => { l.name = e.target.value; })} /></label>
      <div className="cf-ps-form-grid">
        <Num label="X" value={layer.x} onChange={(v) => onChange((l) => { l.x = v; })} />
        <Num label="Y" value={layer.y} onChange={(v) => onChange((l) => { l.y = v; })} />
        <Num label="Width" value={layer.w} min={1} onChange={(v) => onChange((l) => { l.w = Math.max(1, v); })} />
        <Num label="Height" value={layer.h} min={1} onChange={(v) => onChange((l) => { l.h = Math.max(1, v); })} />
        <Num label="Rotation°" value={layer.rotation} min={-360} max={360} onChange={(v) => onChange((l) => { l.rotation = v; })} />
        <Num label="Opacity" value={layer.opacity} step={0.05} min={0} max={1} onChange={(v) => onChange((l) => { l.opacity = Math.min(1, Math.max(0, v)); })} />
      </div>
      <div className="cf-ps-actions">
        <button className="cf-stage-btn" onClick={() => onChange((l) => { l.x = (doc.canvas.width - l.w) / 2; })}>Centre horizontally</button>
        <button className="cf-stage-btn" onClick={() => onChange((l) => { l.y = (doc.canvas.height - l.h) / 2; })}>Centre vertically</button>
        {layout && layer.type === "text" && <button className="cf-stage-btn" onClick={() => onChange((l) => { l.h = Math.ceil(layout.height + 4); })}>Fit box to text</button>}
      </div>
      {layer.type === "text" && layer.text && (
        <>
          <label>Text<textarea rows={3} maxLength={4000} value={layer.text.content} onChange={(e) => onChange((l) => { l.text!.content = e.target.value; })} /></label>
          {layout?.overflow && <div className="cf-ps-error" role="alert"><AlertTriangle size={13} /> {layout.overflow_reason}</div>}
          {layout?.missing && <div className="cf-ps-error" role="alert"><AlertTriangle size={13} /> No bundled font can draw: {layout.missing}</div>}
          {layout?.fallback && <div className="cf-ps-warn">{layer.text.family} has no glyphs for “{layout.fallback.slice(0, 30)}”; a Noto font draws them.</div>}
          <div className="cf-ps-form-grid">
            <label>Role<select value={layer.text.role} onChange={(e) => onChange((l) => { l.text!.role = e.target.value; })}>
              {options.roles.map((r) => <option key={r} value={r}>{r}</option>)}</select></label>
            <label>Font<select value={layer.text.family} onChange={(e) => onChange((l) => { l.text!.family = e.target.value; })}>
              {options.fonts.map((x) => <option key={x.family} value={x.family}>{x.family}</option>)}</select></label>
            <label>Weight<select value={layer.text.weight} onChange={(e) => onChange((l) => { l.text!.weight = Number(e.target.value); })}>
              {(fam?.weights ?? [400]).map((w) => <option key={w} value={w}>{w}</option>)}</select></label>
            <Num label="Size (px)" value={layer.text.size} min={4} onChange={(v) => onChange((l) => { l.text!.size = Math.max(4, v); })} />
            <Num label="Line height" value={layer.text.line_height} step={0.05} min={0.6} max={4} onChange={(v) => onChange((l) => { l.text!.line_height = v; })} />
            <Num label="Letter spacing" value={layer.text.letter_spacing} onChange={(v) => onChange((l) => { l.text!.letter_spacing = v; })} />
            <label>Align<select value={layer.text.align} onChange={(e) => onChange((l) => { l.text!.align = e.target.value as "left" | "center" | "right"; })}>
              <option value="left">Left</option><option value="center">Centre</option><option value="right">Right</option></select></label>
            <label>Vertical<select value={layer.text.valign} onChange={(e) => onChange((l) => { l.text!.valign = e.target.value as "top" | "middle" | "bottom"; })}>
              <option value="top">Top</option><option value="middle">Middle</option><option value="bottom">Bottom</option></select></label>
          </div>
          <Color label="Colour" value={layer.text.color} onChange={(v) => onChange((l) => { l.text!.color = v; })} />
          <label className="cf-ps-check"><input type="checkbox" checked={!!layer.text.shadow} onChange={(e) => onChange((l) => {
            l.text!.shadow = e.target.checked ? { color: "#000000", blur: Math.round(l.text!.size * 0.12), dx: 0, dy: Math.round(l.text!.size * 0.05), opacity: 0.6 } : null; })} /> Shadow</label>
          {layer.text.shadow && <div className="cf-ps-form-grid">
            <Num label="Blur" value={layer.text.shadow.blur} min={0} onChange={(v) => onChange((l) => { l.text!.shadow!.blur = v; })} />
            <Num label="Opacity" value={layer.text.shadow.opacity} step={0.05} min={0} max={1} onChange={(v) => onChange((l) => { l.text!.shadow!.opacity = v; })} />
          </div>}
          <label className="cf-ps-check"><input type="checkbox" checked={!!layer.text.outline} onChange={(e) => onChange((l) => {
            l.text!.outline = e.target.checked ? { color: "#000000", width: Math.max(1, Math.round(l.text!.size * 0.04)) } : null; })} /> Outline</label>
          {layer.text.outline && <div className="cf-ps-form-grid">
            <Num label="Outline width" value={layer.text.outline.width} min={0.1} onChange={(v) => onChange((l) => { l.text!.outline!.width = v; })} />
            <Color label="Outline colour" value={layer.text.outline.color} onChange={(v) => onChange((l) => { l.text!.outline!.color = v; })} />
          </div>}
          <label className="cf-ps-check"><input type="checkbox" checked={layer.text.required} onChange={(e) => onChange((l) => { l.text!.required = e.target.checked; })} /> Required text (checks fail if empty)</label>
        </>
      )}
      {layer.type === "shape" && layer.shape && (
        <>
          <label>Shape<select value={layer.shape.kind} onChange={(e) => onChange((l) => { l.shape!.kind = e.target.value as "rect"; if (!l.shape!.fill && e.target.value !== "gradient") l.shape!.fill = "#000000"; })}>
            <option value="rect">Rectangle</option><option value="ellipse">Ellipse</option><option value="line">Line</option>
            <option value="gradient">Gradient shade</option></select></label>
          {layer.shape.kind === "gradient" ? (
            <div className="cf-ps-form-grid">
              <Color label="Colour" value={layer.shape.color} onChange={(v) => onChange((l) => { l.shape!.color = v; })} />
              <label>Fades<select value={layer.shape.direction} onChange={(e) => onChange((l) => { l.shape!.direction = e.target.value as "down"; })}>
                <option value="down">downwards</option><option value="up">upwards</option><option value="right">to the right</option><option value="left">to the left</option></select></label>
              <Num label="Start opacity" value={layer.shape.from_opacity} step={0.05} min={0} max={1} onChange={(v) => onChange((l) => { l.shape!.from_opacity = v; })} />
              <Num label="End opacity" value={layer.shape.to_opacity} step={0.05} min={0} max={1} onChange={(v) => onChange((l) => { l.shape!.to_opacity = v; })} />
            </div>
          ) : (
            <div className="cf-ps-form-grid">
              {layer.shape.kind !== "line" && <Color label="Fill" value={layer.shape.fill ?? "#000000"} onChange={(v) => onChange((l) => { l.shape!.fill = v; })} />}
              <Color label="Line colour" value={layer.shape.stroke ?? "#ffffff"} onChange={(v) => onChange((l) => { l.shape!.stroke = v; })} />
              <Num label="Line width" value={layer.shape.stroke_width} min={0} onChange={(v) => onChange((l) => { l.shape!.stroke_width = v; if (!l.shape!.stroke) l.shape!.stroke = "#ffffff"; })} />
              {layer.shape.kind === "rect" && <Num label="Corner radius" value={layer.shape.radius} min={0} onChange={(v) => onChange((l) => { l.shape!.radius = v; })} />}
            </div>
          )}
        </>
      )}
      {layer.type === "image" && layer.image && (
        <>
          <label>Fit<select value={layer.image.fit} onChange={(e) => onChange((l) => { l.image!.fit = e.target.value as "cover"; })}>
            <option value="cover">Fill the box (crop)</option><option value="contain">Fit inside the box</option>
            <option value="fill">Stretch (distorts)</option></select></label>
          <p className="cf-ps-muted">{layer.image.iw} × {layer.image.ih} px source · {layer.image.source}</p>
          {layer.image.source === "logo" && <button className="cf-stage-btn" onClick={() => onChange((l) => { l.h = Math.round(l.w * l.image!.ih / l.image!.iw); })}>Restore proportions</button>}
        </>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ QA

function QaPanel({ id, doc, onSelect }: { id: number; doc: DesignDoc; onSelect: (layer: string) => void }) {
  const [report, setReport] = useState<QaReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const run = useCallback(() => {
    setBusy(true); setError("");
    designApi.qa(id, doc).then(setReport).catch((e) => setError(msg(e))).finally(() => setBusy(false));
  }, [id, doc]);
  return (
    <div className="cf-ps-panel" aria-label="Design checks">
      <button className="primary-button" onClick={run} disabled={busy}>
        {busy ? <LoaderCircle className="spin" size={14} /> : <ShieldCheck size={14} />} Run checks</button>
      <p className="cf-ps-muted">Overflow, missing letters, edges, bleed and safe margin, overlaps, contrast measured from the
        rendered pixels, image resolution and stretching. Checks never change or approve the design.</p>
      <Notice error={error} />
      {report && (
        <>
          <p className={report.passed ? "cf-ps-good" : "cf-ps-bad"}>
            {report.passed ? <CheckCircle2 size={14} /> : <AlertTriangle size={14} />} {report.counts.error} errors ·
            {" "}{report.counts.warning} warnings · {report.counts.info} notes</p>
          <FindingList findings={report.findings} onSelect={onSelect} />
        </>
      )}
    </div>
  );
}

function FindingList({ findings, onSelect }: { findings: Finding[]; onSelect?: (layer: string) => void }) {
  const order = { error: 0, warning: 1, info: 2 };
  return (
    <ul className="cf-ps-findings">
      {[...findings].sort((a, b) => order[a.level] - order[b.level]).map((f, i) => (
        <li key={i} className={f.level}>
          {f.level === "info" ? <Info size={13} /> : <AlertTriangle size={13} />}
          <div><span>{f.message}</span>{f.fix && <small>{f.fix}</small>}
            {f.layer && onSelect && <button className="cf-ps-link" onClick={() => onSelect(f.layer!)}>Select layer</button>}</div>
        </li>))}
    </ul>
  );
}

// ------------------------------------------------------------------ versions

function VersionsPanel({ design, dirty, onChanged, onRestore }: { design: Design; dirty: boolean;
  onChanged: () => Promise<Design>; onRestore: (d: Design) => void }) {
  const [label, setLabel] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [cmp, setCmp] = useState<number[]>([]);
  const [diff, setDiff] = useState<{ layer: string; change: string; fields?: string[] }[] | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  async function save() {
    setBusy(true); setError("");
    try { await designApi.saveVersion(design.id, label); setLabel(""); await onChanged(); } catch (e) { setError(msg(e)); }
    finally { setBusy(false); }
  }
  const [ackFor, setAckFor] = useState<number | null>(null);
  async function review(v: Version, decision: string, ack = false) {
    setError("");
    if (decision === "approve" && (v.qa.counts?.error ?? 0) > 0 && !ack) { setAckFor(v.id); return; }
    try {
      await designApi.review(design.id, v.id, decision, "", ack);
      setAckFor(null);
      await onChanged();
    } catch (e) { setError(msg(e)); }
  }
  async function compare() {
    if (cmp.length !== 2) return;
    try { setDiff((await designApi.compare(design.id, cmp[0], cmp[1])).changes); } catch (e) { setError(msg(e)); }
  }
  return (
    <div className="cf-ps-panel" aria-label="Versions">
      <label>Label (optional)<input value={label} maxLength={200} onChange={(e) => setLabel(e.target.value)} /></label>
      <button className="primary-button" onClick={save} disabled={busy || dirty}><Save size={14} /> Save version</button>
      {dirty && <p className="cf-ps-muted">Saving your latest changes first…</p>}
      <Notice error={error} />
      <ul className="cf-ps-versions">
        {design.versions.map((v) => (
          <li key={v.id} className={v.status}>
            <label className="cf-ps-check"><input type="checkbox" checked={cmp.includes(v.id)} aria-label={`Compare version ${v.number}`}
              onChange={(e) => setCmp(e.target.checked ? [...cmp, v.id].slice(-2) : cmp.filter((x) => x !== v.id))} /></label>
            {v.preview && <img src={designApi.fileUrl(v.preview)} alt={`Version ${v.number}`} onClick={() => setOpen(open === v.id ? null : v.id)} />}
            <div>
              <strong>v{v.number}{v.label ? ` · ${v.label}` : ""}</strong>
              <span className={`cf-ps-badge ${v.status}`}>{v.status}</span>
              <small>{v.qa.counts ? `${v.qa.counts.error} errors, ${v.qa.counts.warning} warnings` : ""}</small>
              <div className="cf-ps-actions">
                {v.status !== "approved" && <button className="cf-stage-btn" onClick={() => review(v, "approve")}><Check size={12} /> Approve</button>}
                {v.status !== "rejected" && <button className="cf-stage-btn" onClick={() => review(v, "reject")}><X size={12} /> Reject</button>}
                {v.status !== "candidate" && <button className="cf-stage-btn" onClick={() => review(v, "reopen")}>Reopen</button>}
                <button className="cf-stage-btn" onClick={async () => { try { onRestore(await designApi.restore(design.id, v.id)); } catch (e) { setError(msg(e)); } }}>
                  <RotateCcw size={12} /> Restore</button>
              </div>
              {ackFor === v.id && (
                <div className="cf-ps-warn" role="alert">This version has {v.qa.counts?.error} check error(s).
                  <div className="cf-ps-actions">
                    <button className="cf-stage-btn" onClick={() => review(v, "approve", true)}>I have checked them — approve</button>
                    <button className="cf-stage-btn" onClick={() => setAckFor(null)}>Cancel</button></div></div>)}
              {open === v.id && v.qa.findings && <FindingList findings={v.qa.findings.filter((f) => f.level !== "info")} />}
            </div>
          </li>))}
      </ul>
      {design.versions.length > 1 && <button className="cf-stage-btn" onClick={compare} disabled={cmp.length !== 2}>
        <GitCompare size={14} /> Compare the two ticked versions</button>}
      {diff && (diff.length === 0 ? <p className="cf-ps-muted">No differences.</p> : (
        <ul className="cf-ps-diff">{diff.map((c, i) => <li key={i}><b>{c.layer}</b> {c.change}{c.fields ? `: ${c.fields.join(", ")}` : ""}</li>)}</ul>))}
    </div>
  );
}

// ------------------------------------------------------------------ export

function ExportPanel({ design, onChanged }: { design: Design; onChanged: () => Promise<Design> }) {
  const approved = design.versions.filter((v) => v.status === "approved");
  const [f, setF] = useState({ format: "png", version_id: approved[0]?.id ?? 0, scale: 1, quality: 92, add: false });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const c = design.document.canvas;
  async function go() {
    setBusy(true); setError("");
    try {
      await designApi.export(design.id, { format: f.format, version_id: f.version_id || null, scale: f.scale,
        quality: f.quality, add_to_project: f.add && !!design.project_id && f.format !== "pdf" });
      await onChanged();
    } catch (e) { setError(msg(e)); } finally { setBusy(false); }
  }
  return (
    <div className="cf-ps-panel" aria-label="Export">
      <div className="cf-ps-form-grid">
        <label>Format<select value={f.format} onChange={(e) => setF({ ...f, format: e.target.value })}>
          <option value="png">PNG</option><option value="jpeg">JPEG</option><option value="webp">WebP</option><option value="pdf">PDF</option></select></label>
        <label>From<select value={f.version_id} onChange={(e) => setF({ ...f, version_id: Number(e.target.value) })}>
          <option value={0}>Working copy</option>
          {design.versions.map((v) => <option key={v.id} value={v.id}>v{v.number} ({v.status})</option>)}</select></label>
        <label>Size<select value={f.scale} onChange={(e) => setF({ ...f, scale: Number(e.target.value) })}>
          {[0.25, 0.5, 1, 2].map((s) => <option key={s} value={s}>{s === 1 ? "Full" : `${s}×`} — {Math.round(c.width * s)} × {Math.round(c.height * s)} px</option>)}</select></label>
        {(f.format === "jpeg" || f.format === "webp") && <Num label="Quality" value={f.quality} min={40} max={100} onChange={(v) => setF({ ...f, quality: v })} />}
      </div>
      {design.project_id && f.format !== "pdf" && <label className="cf-ps-check"><input type="checkbox" checked={f.add}
        onChange={(e) => setF({ ...f, add: e.target.checked })} /> Add to {design.project?.title ?? "the project"}'s Asset Library</label>}
      {!f.version_id && <p className="cf-ps-warn">Exporting the working copy: it has not been reviewed. Approve a version for final use.</p>}
      <p className="cf-ps-muted">Colours are sRGB (screen). Text and shapes are rendered at full size; the artwork's own resolution is shown in Checks.
        PDF contains the rendered image at the design's DPI.</p>
      <Notice error={error} />
      <button className="primary-button" onClick={go} disabled={busy}>{busy ? <LoaderCircle className="spin" size={14} /> : <Download size={14} />} Export</button>
      <ul className="cf-ps-exports">
        {design.exports.map((e) => (
          <li key={e.id}>
            <a href={designApi.fileUrl(e.url)} target="_blank" rel="noreferrer" download>{e.format.toUpperCase()} · {e.width} × {e.height}
              {e.dpi ? ` · ${e.dpi} dpi` : ""} · {fmtBytes(e.bytes)}</a>
            <small>{e.version_id ? `version ${design.versions.find((v) => v.id === e.version_id)?.number ?? "?"}` : "working copy"}
              {e.details.approved_version ? " (approved)" : ""} · rendered in {(e.details.render_ms / 1000).toFixed(1)} s ·
              {e.details.verified.ok ? " verified" : " NOT verified"}{e.asset_id ? ` · in Asset Library (#${e.asset_id})` : ""}</small>
            {design.project_id && !e.asset_id && e.format !== "pdf" && <button className="cf-ps-link" onClick={async () => {
              try { await designApi.toAsset(design.id, e.id); await onChanged(); } catch (x) { setError(msg(x)); } }}>Add to Asset Library</button>}
            <DeleteButton items={[{ kind: "design_export", id: e.id }]} title="Move this exported file to Trash"
              onDeleted={() => void onChanged()} />
          </li>))}
      </ul>
    </div>
  );
}
