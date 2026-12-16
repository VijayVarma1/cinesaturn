import { useEffect, useMemo, useState } from "react";
import { CheckCircle2, ExternalLink, FolderOpen, LoaderCircle, Search, ShieldAlert, ShieldCheck, X } from "lucide-react";

import { api, API_URL } from "../api/client";
import type { AssetDetail, AssetLibraryPage, Project } from "../types";
import { takeRequestedProject } from "../navigation";
import DeleteButton from "../components/DeleteDialog";

type Props = {
  projects: Project[];
  onOpenImages: () => void;
};

const PAGE = 60;
const STATUSES = [
  { value: "", label: "All" },
  { value: "approved", label: "Approved" },
  { value: "candidate", label: "Candidates" },
  { value: "rejected", label: "Rejected" },
] as const;

function fmtDate(value: string | null) {
  return value ? new Date(value).toLocaleString() : "—";
}

function fmtBytes(n: number | null) {
  if (n === null) return "—";
  return n > 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(2)} MB` : `${Math.round(n / 1024)} KB`;
}

export default function AssetLibrary({ projects, onOpenImages }: Props) {
  const [projectId, setProjectId] = useState<number | "">(() => takeRequestedProject("assets") ?? "");
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState<AssetLibraryPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [openId, setOpenId] = useState<number | null>(null);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [reloadKey, setReloadKey] = useState(0);

  const filters = useMemo(() => ({ projectId: projectId === "" ? undefined : projectId, status, search: query, reloadKey }),
    [projectId, status, query, reloadKey]);
  const toggle = (id: number) => setSelected((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });

  useEffect(() => {
    let cancelled = false;
    api.assets({ projectId: filters.projectId, status: filters.status, search: filters.search, limit: PAGE, offset: 0 })
      .then((next) => { if (!cancelled) { setPage(next); setError(""); } })
      .catch((err) => { if (!cancelled) setError(err instanceof Error ? err.message : "Unable to load assets."); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [filters]);

  function change(apply: () => void) {
    setLoading(true);
    apply();
  }

  async function loadMore() {
    if (!page) return;
    setLoading(true);
    try {
      const next = await api.assets({ projectId: filters.projectId, status: filters.status, search: filters.search,
        limit: PAGE, offset: page.items.length });
      setPage({ ...next, items: [...page.items, ...next.items] });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load assets.");
    } finally {
      setLoading(false);
    }
  }

  const counts = page?.counts;
  const all = counts ? counts.approved + counts.candidate + counts.rejected : 0;

  return (
    <section className="content">
      <div className="welcome-row">
        <div>
          <div className="eyebrow"><FolderOpen size={15} /> ASSET LIBRARY</div>
          <h1>Asset <span>Library</span></h1>
          <p>Every generated file with the exact specification, seed and settings that produced it. Review decisions are made in Image Studio.</p>
        </div>
      </div>

      <div className="cf-toolbar">
        <select value={projectId} onChange={(e) => change(() => setProjectId(e.target.value ? Number(e.target.value) : ""))}>
          <option value="">All projects</option>
          {projects.map((p) => <option key={p.id} value={p.id}>{p.title}{p.archived_at ? " (archived)" : ""}</option>)}
        </select>
        <form className="cf-asset-search" onSubmit={(e) => { e.preventDefault(); change(() => setQuery(search)); }}>
          <Search size={14} />
          <input value={search} placeholder="Shot ID, e.g. S10-05" onChange={(e) => setSearch(e.target.value)} />
        </form>
        <div className="cf-asset-tabs" role="tablist">
          {STATUSES.map((s) => (
            <button key={s.value} role="tab" aria-selected={status === s.value}
              className={status === s.value ? "active" : ""} onClick={() => change(() => setStatus(s.value))}>
              {s.label}
              {counts && <small>{s.value === "" ? all : counts[s.value as keyof typeof counts]}</small>}
            </button>
          ))}
        </div>
      </div>

      {error && <div className="cf-alert" role="alert"><span>{error}</span></div>}

      {!page ? <div className="cf-empty-state"><LoaderCircle className="cf-spinner" size={25} /></div>
        : page.items.length === 0 ? (
          <div className="cf-empty-state">
            <h3>No assets match</h3>
            <p>Generated images appear here once Image Studio produces them.</p>
            <button className="text-button" onClick={onOpenImages}>Open Image Studio</button>
          </div>
        ) : (
          <>
            <div className="cf-asset-select" role="toolbar" aria-label="Selection">
              <button className="text-button" onClick={() => setSelected(new Set(page.items.filter((a) => a.status !== "approved").map((a) => a.id)))}>
                Select all shown (not approved)</button>
              <button className="text-button" onClick={() => setSelected(new Set())} disabled={!selected.size}>Deselect all</button>
              <span className="cf-muted" data-testid="asset-selection-count">{selected.size} selected</span>
              <DeleteButton items={[...selected].map((id) => ({ kind: "asset" as const, id }))}
                label={`Delete selected (${selected.size})`} title="Move the selected assets to Trash"
                onDeleted={() => { setSelected(new Set()); setReloadKey((k) => k + 1); }} />
            </div>
            <div className="cf-asset-grid">
              {page.items.map((a) => (
                <div key={a.id} className="cf-asset-cell">
                <input type="checkbox" className="cf-asset-check" checked={selected.has(a.id)} onChange={() => toggle(a.id)}
                  aria-label={`Select ${a.shot_id} v${a.variant}`} />
                <button className={`cf-asset-card ${a.status}`} onClick={() => setOpenId(a.id)}>
                  {a.kind === "audio" ? <span className="cf-asset-audio">♪ {String((a as unknown as { spec?: Record<string, unknown> }).spec?.category ?? "audio")}</span>
                    : <img src={`${API_URL}/api/assets/${a.id}/file`} alt={`${a.shot_id} v${a.variant}`} loading="lazy" />}
                  <span className="cf-asset-meta">
                    <strong>{a.shot_id} · v{a.variant}</strong>
                    <span className={`cf-brief-pill ${a.status === "approved" ? "approved" : a.status === "rejected" ? "pending" : ""}`}>{a.status}</span>
                  </span>
                  <small>{a.project_title}</small>
                </button>
                </div>
              ))}
            </div>
            <div className="cf-asset-footer">
              <span className="cf-muted">Showing {page.items.length} of {page.total}</span>
              {page.items.length < page.total && (
                <button className="cf-stage-btn" onClick={loadMore} disabled={loading}>
                  {loading ? <LoaderCircle className="cf-spinner" size={13} /> : null} Load more
                </button>
              )}
            </div>
          </>
        )}

      {openId !== null && <AssetPanel id={openId} onClose={() => setOpenId(null)} />}
    </section>
  );
}

function AssetPanel({ id, onClose }: { id: number; onClose: () => void }) {
  const [detail, setDetail] = useState<AssetDetail | null>(null);
  const [error, setError] = useState("");
  const [verifying, setVerifying] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api.asset(id)
      .then((d) => { if (!cancelled) setDetail(d); })
      .catch((err) => { if (!cancelled) setError(err instanceof Error ? err.message : "Unable to load asset."); });
    return () => { cancelled = true; };
  }, [id]);

  async function verify() {
    setVerifying(true);
    try {
      setDetail(await api.asset(id, true));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification failed.");
    } finally {
      setVerifying(false);
    }
  }

  const g = detail?.generation as { checkpoint?: string; settings?: Record<string, unknown>; duration_ms?: number; comfy_prompt_id?: string; provider?: string } | undefined;
  const spec = detail?.spec as { negative_prompt?: string; identity_refs?: string[] } | undefined;

  return (
    <div className="cf-modal-backdrop" onMouseDown={onClose}>
      <aside className="cf-asset-panel" onMouseDown={(e) => e.stopPropagation()} aria-label="Asset details">
        <header>
          <h2>{detail ? `${detail.shot_id} · v${detail.variant}` : "Asset"}</h2>
          <button className="icon-button" onClick={onClose} aria-label="Close"><X size={18} /></button>
        </header>
        {error && <div className="cf-alert" role="alert"><span>{error}</span></div>}
        {!detail ? <LoaderCircle className="cf-spinner" size={22} /> : (
          <>
            {detail.kind === "audio" ? <audio controls src={`${API_URL}/api/assets/${id}/file`} /> : (
              <a href={`${API_URL}/api/assets/${id}/file`} target="_blank" rel="noreferrer">
                <img className="cf-asset-preview" src={`${API_URL}/api/assets/${id}/file`} alt={`${detail.shot_id} v${detail.variant}`} />
              </a>
            )}
            <div className="cf-asset-status">
              <span className={`cf-brief-pill ${detail.status === "approved" ? "approved" : detail.status === "rejected" ? "pending" : ""}`}>{detail.status}</span>
              {detail.disclosure_label && <span className="cf-disclosure"><ShieldAlert size={12} /> {detail.disclosure_label}</span>}
            </div>
            {detail.review_note && <p className="cf-asset-note">Review note: {detail.review_note}</p>}

            <dl className="cf-asset-dl">
              <dt>Project</dt><dd>{detail.project_title}</dd>
              <dt>Storyboard</dt><dd>#{detail.storyboard_id}</dd>
              <dt>Size</dt><dd>{detail.width}×{detail.height} · {fmtBytes(detail.file_bytes)}</dd>
              <dt>Seed</dt><dd>{detail.seed}</dd>
              <dt>Spec version</dt><dd>{detail.spec_version}</dd>
              <dt>Checkpoint</dt><dd>{g?.checkpoint ?? "—"}</dd>
              <dt>Settings</dt><dd>{g?.settings ? Object.entries(g.settings).map(([k, v]) => `${k} ${String(v)}`).join(" · ") : "—"}</dd>
              <dt>Render time</dt><dd>{g?.duration_ms ? `${(g.duration_ms / 1000).toFixed(1)} s` : "—"}</dd>
              <dt>Created</dt><dd>{fmtDate(detail.created_at)}</dd>
              <dt>Reviewed</dt><dd>{fmtDate(detail.reviewed_at)}</dd>
              <dt>File</dt><dd><code>data/{detail.relative_path}</code></dd>
              <dt>SHA-256</dt><dd><code>{detail.sha256}</code></dd>
            </dl>

            <div className="cf-asset-verify">
              <button className="cf-stage-btn" onClick={verify} disabled={verifying}>
                {verifying ? <LoaderCircle className="cf-spinner" size={13} /> : <ShieldCheck size={13} />} Verify file integrity
              </button>
              {detail.integrity && (
                <span className={detail.integrity.ok ? "cf-ok" : "cf-stage-error"}>
                  {detail.integrity.ok ? <CheckCircle2 size={13} /> : <ShieldAlert size={13} />} {detail.integrity.detail}
                </span>
              )}
              {!detail.file_exists && <span className="cf-stage-error">The file is missing from disk.</span>}
            </div>

            <h3>Prompt (frozen)</h3>
            <p className="cf-asset-prompt">{detail.prompt}</p>
            {spec?.negative_prompt && (<><h3>Negative prompt</h3><p className="cf-asset-prompt">{spec.negative_prompt}</p></>)}
            <a className="text-button" href={`${API_URL}/api/assets/${id}/file`} target="_blank" rel="noreferrer">
              Open full image <ExternalLink size={13} />
            </a>
          </>
        )}
      </aside>
    </div>
  );
}
