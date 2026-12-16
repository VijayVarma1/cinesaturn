import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ChevronDown, ChevronRight, Download, Eye, FolderOpen, Info, LoaderCircle, Lock, RefreshCw, Search, Trash2, X,
} from "lucide-react";

import {
  api, type DeleteRef, type InventoryItem, type InventoryProject, type StorageInventory, type WorkspaceTarget,
} from "../api/client";
import { bytes } from "../utils/format";
import DeleteButton, { DeleteDialog } from "./DeleteDialog";

type SortKey = "name" | "size" | "modified" | "created" | "type";
const PAGE = 200;
const fmt = (iso: string | null) => (iso ? new Date(iso).toLocaleString() : "—");
const refKey = (r: DeleteRef) => `${r.kind}:${r.id}`;

/** Unique deletion targets of a selection: several files can belong to one record (a render and its contact sheet). */
function refsOf(items: InventoryItem[]): DeleteRef[] {
  const seen = new Map<string, DeleteRef>();
  for (const i of items) if (i.ok && i.ref) seen.set(refKey(i.ref), i.ref);
  return [...seen.values()];
}

function StatusPill({ item }: { item: InventoryItem }) {
  const tone = item.ok ? "approved" : item.in_use ? "running" : "pending";
  return <span className={`cf-brief-pill ${tone} cf-sm-status`} data-status={item.status}>{item.status_label}</span>;
}

/** Details and preview of one file. Only images, video, audio and PDF are rendered; anything else shows metadata. */
export function FileDetails({ item, onClose, onDelete, onOpenTarget }: {
  item: InventoryItem; onClose: () => void; onDelete: (refs: DeleteRef[]) => void;
  onOpenTarget?: (t: WorkspaceTarget) => void;
}) {
  const url = api.storageFileUrl(item.id);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <aside className="cf-sm-details" role="dialog" aria-label={`Details of ${item.name}`} data-testid="file-details">
      <div className="cf-sm-details-head">
        <strong title={item.name}>{item.name}</strong>
        <button className="icon-button" aria-label="Close details" onClick={onClose}><X size={16} /></button>
      </div>
      <div className="cf-sm-preview" data-testid="file-preview">
        {!item.preview ? <p className="cf-muted"><Info size={14} /> {item.missing ? "The file is missing on disk."
          : "No preview for this file type."}</p>
          : item.media === "image" ? <img src={url} alt={item.name} />
          : item.media === "video" ? <video src={url} controls preload="metadata" />
          : item.media === "audio" ? <audio src={url} controls preload="metadata" />
          : <object data={url} type="application/pdf" aria-label={item.name}><p className="cf-muted">PDF preview is not
            available here; use Download.</p></object>}
      </div>
      <dl className="cf-sm-meta">
        <dt>Type</dt><dd>{item.ext ? `.${item.ext}` : "—"} · {item.media}</dd>
        <dt>Size</dt><dd>{bytes(item.bytes)} ({item.bytes.toLocaleString()} bytes)</dd>
        <dt>Created</dt><dd>{fmt(item.created)}</dd>
        <dt>Modified</dt><dd>{fmt(item.modified)}</dd>
        <dt>Project</dt><dd>{item.project || "—"}</dd>
        <dt>Workflow</dt><dd>{item.workflow || "—"}</dd>
        <dt>Record</dt><dd>{item.record || "—"}</dd>
        <dt>Status</dt><dd><StatusPill item={item} /></dd>
        <dt>Location</dt><dd><code>{item.path}</code></dd>
      </dl>
      {item.note && <p className="cf-muted"><small>{item.note}</small></p>}
      {item.warnings?.map((w) => <p key={w} className="cf-progress-warn"><small>{w}</small></p>)}
      {!item.ok && item.reason && <p className="cf-sm-reason"><Lock size={13} /> {item.reason}</p>}
      <div className="cf-form-actions">
        {!item.missing && <a className="text-button" href={api.storageFileUrl(item.id, true)} download={item.name}>
          <Download size={13} /> Download</a>}
        {item.category === "voice" && onOpenTarget && (
          <button className="cf-stage-btn" onClick={() => onOpenTarget({ page: "voice", project_id: null })}>
            <FolderOpen size={12} /> Open Voice Studio</button>)}
        {item.ok && item.ref && <button className="cf-stage-btn danger" onClick={() => onDelete([item.ref!])}>
          <Trash2 size={12} /> Move to Trash</button>}
      </div>
    </aside>
  );
}

/** Sortable, selectable file table shared by every category and by each project in the explorer. */
function FileTable({ items, sel, toggle, onDetails, onDelete, showProject = true }: {
  items: InventoryItem[]; sel: Set<string>; toggle: (id: string) => void; onDetails: (i: InventoryItem) => void;
  onDelete: (refs: DeleteRef[]) => void; showProject?: boolean;
}) {
  const [limit, setLimit] = useState(PAGE);
  if (!items.length) return <p className="cf-muted">No files match.</p>;
  return (
    <>
      <table className="cf-sm-table cf-sm-files" data-testid="inventory-table">
        <thead><tr><th /><th>File name</th><th>Type</th><th>Size</th><th>Created</th><th>Modified</th>
          {showProject && <><th>Project</th><th>Workflow</th></>}<th>Status</th><th>Location</th><th>Actions</th></tr></thead>
        <tbody>{items.slice(0, limit).map((i) => (
          <tr key={i.id} className={i.ok ? "" : "cf-sm-locked"}>
            <td>{i.ok ? <input type="checkbox" checked={sel.has(i.id)} onChange={() => toggle(i.id)}
              aria-label={`Select ${i.name}`} /> : <span title={i.reason} aria-label={`Protected: ${i.reason}`}>
              <Lock size={12} /></span>}</td>
            <td><button className="cf-sm-name" onClick={() => onDetails(i)}>{i.name}</button>
              {i.record && <><br /><small className="cf-muted">{i.record}</small></>}</td>
            <td>{i.ext ? `.${i.ext}` : "—"}<br /><small className="cf-muted">{i.media}</small></td>
            <td>{i.missing ? "missing" : bytes(i.bytes)}</td>
            <td><small>{fmt(i.created)}</small></td><td><small>{fmt(i.modified)}</small></td>
            {showProject && <><td>{i.project || "—"}</td><td><small>{i.workflow || "—"}</small></td></>}
            <td><StatusPill item={i} />{!i.ok && i.reason && <><br /><small className="cf-muted">{i.reason}</small></>}</td>
            <td><small><code className="cf-sm-path" title={i.path}>{i.path}</code></small></td>
            <td className="cf-sm-actions">
              {i.preview && <button className="icon-button" aria-label={`Preview ${i.name}`} title="Preview"
                onClick={() => onDetails(i)}><Eye size={14} /></button>}
              <button className="icon-button" aria-label={`Details of ${i.name}`} title="Details"
                onClick={() => onDetails(i)}><Info size={14} /></button>
              {i.ok && i.ref && <button className="icon-button danger" aria-label={`Delete ${i.name}`}
                title={i.note || "Move to Trash"} onClick={() => onDelete([i.ref!])}><Trash2 size={14} /></button>}
            </td>
          </tr>))}</tbody>
      </table>
      {items.length > limit && <button className="text-button" onClick={() => setLimit((n) => n + PAGE)}>
        Show {Math.min(PAGE, items.length - limit)} more of {items.length - limit}</button>}
    </>
  );
}

function sortItems(items: InventoryItem[], key: SortKey, desc: boolean) {
  const val = (i: InventoryItem): string | number => key === "size" ? i.bytes : key === "name" ? i.name.toLowerCase()
    : key === "type" ? `${i.media}.${i.ext}` : (key === "created" ? i.created : i.modified) ?? "";
  return [...items].sort((a, b) => {
    const x = val(a), y = val(b);
    const c = x < y ? -1 : x > y ? 1 : a.name.localeCompare(b.name);
    return desc ? -c : c;
  });
}

function ProjectExplorer({ inv, filtered, sel, toggle, setSel, onDetails, onDelete, reload }: {
  inv: StorageInventory; filtered: InventoryItem[]; sel: Set<string>; toggle: (id: string) => void;
  setSel: (ids: string[]) => void; onDetails: (i: InventoryItem) => void; onDelete: (refs: DeleteRef[]) => void;
  reload: () => void;
}) {
  const [open, setOpen] = useState<Set<number>>(new Set());
  const flip = (id: number) => setOpen((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  const byProject = useMemo(() => {
    const m = new Map<number, InventoryItem[]>();
    for (const i of filtered) if (i.project_id !== null) m.set(i.project_id, [...(m.get(i.project_id) ?? []), i]);
    return m;
  }, [filtered]);
  if (!inv.projects?.length) return <p className="cf-muted">No projects.</p>;
  return (
    <div className="cf-sm-projects" data-testid="project-explorer">
      {inv.projects.map((p: InventoryProject) => {
        const files = byProject.get(p.id) ?? [];
        const expanded = open.has(p.id);
        return (
          <section key={p.id} className="cf-sm-project glass-panel">
            <div className="cf-sm-project-head">
              <button className="cf-sm-expand" aria-expanded={expanded} onClick={() => flip(p.id)}
                aria-label={`${expanded ? "Collapse" : "Expand"} ${p.title}`}>
                {expanded ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
                <strong>{p.title}</strong>{p.archived && <small className="cf-muted"> (archived)</small>}
              </button>
              <span className="cf-muted"><small>{p.workflow || "—"}</small></span>
              <span><strong>{p.files}</strong> file(s) · <strong>{bytes(p.bytes)}</strong></span>
              {p.approved > 0 && <span className="cf-brief-pill approved">{p.approved} approved</span>}
              <DeleteButton items={[{ kind: "project", id: p.id }]} label="Delete project" title={`Delete project ${p.title}`}
                onDeleted={reload} className="cf-stage-btn danger" />
            </div>
            {expanded && <>
              <p className="cf-muted"><small>{p.sections.map((s) => `${s.label}: ${s.files} (${bytes(s.bytes)})`).join(" · ")
                || "No files."}</small></p>
              {p.sections.map((s) => {
                const part = files.filter((f) => f.section === s.key);
                if (!part.length) return null;
                return (
                  <div key={s.key} className="cf-sm-section">
                    <h4>{s.label} <small className="cf-muted">{part.length} shown</small>
                      <button className="text-button" onClick={() => setSel([...sel, ...part.filter((f) => f.ok).map((f) => f.id)])}>
                        Select eligible</button></h4>
                    <FileTable items={part} sel={sel} toggle={toggle} onDetails={onDetails} onDelete={onDelete}
                      showProject={false} />
                  </div>
                );
              })}
            </>}
          </section>
        );
      })}
    </div>
  );
}

/** One category's file-level inventory: search, sort, filters, multi-select, details/preview and safe deletion. */
export default function CategoryInventory({ category, onChanged, onOpenTarget }: {
  category: string; onChanged: () => void; onOpenTarget?: (t: WorkspaceTarget) => void;
}) {
  const [inv, setInv] = useState<StorageInventory | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [q, setQ] = useState("");
  const [sort, setSort] = useState<SortKey>("name");
  const [desc, setDesc] = useState(false);
  const [project, setProject] = useState("");
  const [workflow, setWorkflow] = useState("");
  const [status, setStatus] = useState("");
  const [sel, setSelState] = useState<Set<string>>(new Set());
  const [details, setDetails] = useState<InventoryItem | null>(null);
  const [del, setDel] = useState<DeleteRef[] | null>(null);

  const fetchInventory = useCallback((alive: () => boolean) =>
    api.storageInventory(category).then((r) => { if (alive()) { setInv(r); setError(null); } })
      .catch((e) => { if (alive()) setError(e instanceof Error ? e.message : String(e)); }), [category]);
  useEffect(() => {
    let live = true;
    void fetchInventory(() => live);
    return () => { live = false; };
  }, [fetchInventory]);
  const load = () => { setLoading(true); void fetchInventory(() => true).finally(() => setLoading(false)); };
  const reload = () => { setSelState(new Set()); setDetails(null); load(); onChanged(); };

  const items = useMemo(() => inv?.items ?? [], [inv]);
  const options = useMemo(() => ({
    projects: [...new Set(items.map((i) => i.project).filter(Boolean))].sort(),
    workflows: [...new Set(items.map((i) => i.workflow).filter(Boolean))].sort(),
    statuses: [...new Map(items.map((i) => [i.status, i.status_label])).entries()].sort((a, b) => a[1].localeCompare(b[1])),
  }), [items]);
  const filtered = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return sortItems(items.filter((i) => (!needle || i.name.toLowerCase().includes(needle))
      && (!project || i.project === project) && (!workflow || i.workflow === workflow) && (!status || i.status === status)),
    sort, desc);
  }, [items, q, project, workflow, status, sort, desc]);
  const toggle = (id: string) => setSelState((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  const selected = items.filter((i) => sel.has(i.id));
  const selBytes = selected.reduce((n, i) => n + i.bytes, 0);

  if (error) return <p className="cf-alert" role="alert">{error}</p>;
  if (!inv) return <p className="cf-muted"><LoaderCircle className="cf-spinner" size={16} /> Measuring every file…</p>;
  const t = inv.totals;
  return (
    <div className="cf-sm-inventory" data-testid={`inventory-${category}`}>
      <div className="cf-sm-chips" aria-label="Category totals">
        <span><strong>{t.files}</strong> file(s)</span><span><strong>{bytes(t.bytes)}</strong> on disk</span>
        <span className="ok"><strong>{t.eligible}</strong> can be deleted</span>
        <span className="locked"><strong>{t.protected}</strong> protected</span>
        <span className="busy"><strong>{t.in_use}</strong> in use</span>
        {t.missing > 0 && <span className="warn"><strong>{t.missing}</strong> missing on disk</span>}
        <button className="text-button" onClick={load} disabled={loading}>
          {loading ? <LoaderCircle className="cf-spinner" size={14} /> : <RefreshCw size={14} />} Refresh</button>
      </div>
      {category === "voice" && <p className="cf-muted">Voice recordings, reference samples and generated speech are shown
        here for inspection. They are deleted only in Voice Studio, which applies the consent and audit rules.
        {onOpenTarget && <> <button className="text-button" onClick={() => onOpenTarget({ page: "voice", project_id: null })}>
          Open Voice Studio</button></>}</p>}
      {category === "backups" && <p className="cf-muted">The newest backup and the only backup of each kind are always
        kept, and upgrade reports are audit records. A backup moved to Trash needs a second confirmation before it is
        deleted for good.</p>}
      <div className="cf-sm-filters">
        <label className="cf-sm-search"><Search size={14} /><input value={q} onChange={(e) => setQ(e.target.value)}
          placeholder="Search file names" aria-label="Search file names" /></label>
        <label>Sort <select value={sort} onChange={(e) => setSort(e.target.value as SortKey)} aria-label="Sort by">
          <option value="name">Name</option><option value="size">Size</option><option value="modified">Modified date</option>
          <option value="created">Created date</option><option value="type">Type</option></select></label>
        <button className="text-button" onClick={() => setDesc((d) => !d)} aria-label="Reverse sort order">
          {desc ? "Descending" : "Ascending"}</button>
        {options.projects.length > 0 && <label>Project <select value={project} onChange={(e) => setProject(e.target.value)}
          aria-label="Filter by project"><option value="">All</option>
          {options.projects.map((p) => <option key={p} value={p}>{p}</option>)}</select></label>}
        {options.workflows.length > 0 && <label>Workflow <select value={workflow} onChange={(e) => setWorkflow(e.target.value)}
          aria-label="Filter by workflow"><option value="">All</option>
          {options.workflows.map((w) => <option key={w} value={w}>{w}</option>)}</select></label>}
        <label>Status <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filter by status">
          <option value="">All</option>{options.statuses.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
      </div>
      <div className="cf-sm-toolbar">
        <button className="text-button" onClick={() => setSelState(new Set(filtered.filter((i) => i.ok).map((i) => i.id)))}
          disabled={!filtered.some((i) => i.ok)}>Select all eligible ({filtered.filter((i) => i.ok).length})</button>
        <button className="text-button" onClick={() => setSelState(new Set())} disabled={!sel.size}>Deselect all</button>
        <span className="cf-sm-sel" data-testid="selection-summary">{sel.size} selected · {bytes(selBytes)}</span>
        <button className="cf-stage-btn danger" disabled={!sel.size} onClick={() => setDel(refsOf(selected))}>
          <Trash2 size={12} /> Move selected to Trash</button>
        <span className="cf-muted"><small>{filtered.length} of {items.length} shown</small></span>
      </div>
      {category === "projects"
        ? <ProjectExplorer inv={inv} filtered={filtered} sel={sel} toggle={toggle}
          setSel={(ids) => setSelState(new Set(ids))} onDetails={setDetails} onDelete={setDel} reload={reload} />
        : <FileTable items={filtered} sel={sel} toggle={toggle} onDetails={setDetails} onDelete={setDel} />}
      <p className="cf-muted"><small>Location: <code>{inv.root}</code></small></p>
      {details && <FileDetails item={details} onClose={() => setDetails(null)} onDelete={setDel} onOpenTarget={onOpenTarget} />}
      {del && <DeleteDialog items={del} title={del.length === 1 ? "Move to Trash" : `Move ${del.length} items to Trash`}
        onClose={() => setDel(null)} onDeleted={reload} />}
    </div>
  );
}
