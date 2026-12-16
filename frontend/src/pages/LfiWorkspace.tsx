import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, BookOpenCheck, Check, FileSearch, FileText, History, LoaderCircle, Plus, RefreshCw, Save, ShieldAlert, Sparkles, Trash2, X } from "lucide-react";

import { api, API_URL } from "../api/client";
import type { LfiEvidence, LfiNarrativeContent, LfiState, Project } from "../types";
import { takeRequestedProject } from "../navigation";

type Props = { projects: Project[]; projectsLoading: boolean; projectsError: string };
type Tab = "documents" | "evidence" | "discrepancies" | "record" | "narrative" | "audit";
type PageView = { documentId: string; page: number; excerpt?: string };

const STATUS_CLASS: Record<string, string> = { VERIFIED: "approved", REJECTED: "pending", UNVERIFIED: "" };
const KINDS = ["fact", "explanation", "barrier", "lesson", "recommendation", "illustrative"];

function PageViewer({ projectId, view, onClose }: { projectId: number; view: PageView; onClose: () => void }) {
  const [data, setData] = useState<{ text: string; filename: string; page_count: number; ocr_required: boolean; page_basis: string } | null>(null);
  const [page, setPage] = useState(view.page);
  useEffect(() => {
    let cancelled = false;
    api.lfiPage(projectId, view.documentId, page).then((d) => { if (!cancelled) setData(d); }).catch(() => { if (!cancelled) setData(null); });
    return () => { cancelled = true; };
  }, [projectId, view.documentId, page]);
  const parts = useMemo(() => {
    if (!data || !view.excerpt || page !== view.page) return null;
    const probe = view.excerpt.slice(0, 60);
    const i = data.text.indexOf(probe);
    return i < 0 ? null : [data.text.slice(0, i), data.text.slice(i, i + view.excerpt.length), data.text.slice(i + view.excerpt.length)];
  }, [data, view, page]);
  return (
    <div className="cf-modal-backdrop" onMouseDown={onClose}>
      <aside className="cf-asset-panel" onMouseDown={(e) => e.stopPropagation()} aria-label="Source page">
        <header>
          <h2>{data?.filename ?? "Source"} · page {page}{data ? ` of ${data.page_count}` : ""}</h2>
          <button className="icon-button" onClick={onClose} aria-label="Close"><X size={18} /></button>
        </header>
        <div className="cf-dir-controls">
          <button className="cf-stage-btn" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous page</button>
          <button className="cf-stage-btn" disabled={!data || page >= data.page_count} onClick={() => setPage(page + 1)}>Next page</button>
          <a className="text-button" href={`${API_URL}/api/projects/${projectId}/lfi/documents/${view.documentId}/file`} target="_blank" rel="noreferrer">Open original</a>
        </div>
        {data?.ocr_required && <div className="cf-dir-notice small warn"><ShieldAlert size={14} /><span>This page has no extractable text (scanned). OCR is required.</span></div>}
        {data?.page_basis === "docx_single_section" && <small className="cf-muted">Word document without page breaks: the whole text is shown as page 1.</small>}
        {view.excerpt && !parts && page === view.page && <p className="cf-ed-warning">Excerpt: “{view.excerpt}” (layout differs from the extracted text; compare manually).</p>}
        <pre className="cf-lfi-page">{parts ? <>{parts[0]}<mark>{parts[1]}</mark>{parts[2]}</> : data?.text}</pre>
      </aside>
    </div>
  );
}

export default function LfiWorkspace({ projects, projectsLoading, projectsError }: Props) {
  const lfiProjects = useMemo(() => projects.filter((p) => p.workflow_id === "industrial_safety_lfi"), [projects]);
  const [projectId, setProjectId] = useState<number | null>(() => takeRequestedProject("lfi"));
  const effectiveId = projectId ?? lfiProjects[0]?.id ?? null;
  const project = lfiProjects.find((p) => p.id === effectiveId) ?? null;
  const readOnly = !!project?.archived_at;
  const [state, setState] = useState<LfiState | null>(null);
  const [tab, setTab] = useState<Tab>("evidence");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [working, setWorking] = useState(false);
  const [view, setView] = useState<PageView | null>(null);
  const [filter, setFilter] = useState({ status: "", category: "", text: "" });
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [editing, setEditing] = useState<LfiEvidence | null>(null);
  const [draft, setDraft] = useState<LfiNarrativeContent | null>(null);
  const [summary, setSummary] = useState({ reviewer_summary: "", reviewer_notes: "" });
  const [audit, setAudit] = useState<{ at: string; what: string; detail: string; by: string }[]>([]);
  const [manual, setManual] = useState({ document_id: "", page: 1, excerpt: "", statement: "", evidence_type: "FACT", category: "observation" });

  function load(next: LfiState) {
    setState(next);
    setDraft(next.narrative ? structuredClone(next.narrative.content) : null);
    setSummary({ reviewer_summary: next.record?.content.reviewer_summary ?? "", reviewer_notes: next.record?.content.reviewer_notes ?? "" });
  }

  useEffect(() => {
    if (effectiveId === null) return;
    let cancelled = false;
    api.lfiState(effectiveId).then((s) => { if (!cancelled) { load(s); setError(""); } })
      .catch((err) => { if (!cancelled) setError(err instanceof Error ? err.message : "Unable to load the workspace."); });
    return () => { cancelled = true; };
  }, [effectiveId]);

  async function act(action: () => Promise<unknown>, message?: string) {
    if (effectiveId === null) return;
    setWorking(true);
    setError("");
    setNotice("");
    try {
      await action();
      load(await api.lfiState(effectiveId));
      if (message) setNotice(message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.");
    } finally {
      setWorking(false);
    }
  }

  async function approveWithAck(kind: "record" | "narrative", id: number, warnings: string[]) {
    const note = window.prompt(`Approval note for the ${kind === "record" ? "incident intelligence record" : "learning narrative"}:`, "") ?? null;
    if (note === null) return;
    if (warnings.length && !window.confirm(`Approve with ${warnings.length} warning(s)?\n\n- ${warnings.join("\n- ")}`)) return;
    await act(() => (kind === "record" ? api.lfiApproveRecord(effectiveId!, id, warnings.length > 0, note) : api.lfiApproveNarrative(effectiveId!, id, warnings.length > 0, note)),
      kind === "record" ? "Incident intelligence record approved." : "Learning narrative approved; production plan derived for the shared screenplay engine.");
  }

  const evidence = useMemo(() => (state?.evidence ?? []).filter((e) =>
    (!filter.status || e.status === filter.status) && (!filter.category || e.category === filter.category) &&
    (!filter.text || `${e.statement} ${e.excerpt} ${e.evidence_id}`.toLowerCase().includes(filter.text.toLowerCase()))), [state, filter]);
  const evidenceById = useMemo(() => new Map((state?.evidence ?? []).map((e) => [e.evidence_id, e])), [state]);

  function openEvidence(id: string) {
    const e = evidenceById.get(id);
    if (e?.document_id && e.page) setView({ documentId: e.document_id, page: e.page, excerpt: e.excerpt });
  }

  const tabs: [Tab, string, number | null][] = state ? [
    ["documents", "Documents", state.documents.length],
    ["evidence", "Evidence register", state.counts.UNVERIFIED],
    ["discrepancies", "Discrepancies", state.discrepancies.open],
    ["record", "Incident intelligence", null],
    ["narrative", "Learning narrative", null],
    ["audit", "Approval history", null],
  ] : [];

  return (
    <section className="content">
      <div className="welcome-row">
        <div>
          <div className="eyebrow"><FileSearch size={15} /> INDUSTRIAL SAFETY LFI</div>
          <h1>LFI <span>workspace</span></h1>
          <p>Investigation documents → evidence register → verified incident intelligence → learning narrative → the shared film engines. Nothing is verified or approved without a reviewer.</p>
        </div>
      </div>

      {projectsError ? <div className="cf-alert" role="alert"><span>{projectsError}</span></div>
        : projectsLoading && lfiProjects.length === 0 ? <div className="cf-empty-state"><LoaderCircle className="cf-spinner" size={25} /></div>
        : lfiProjects.length === 0 ? <div className="cf-empty-state"><h3>No Industrial Safety LFI projects</h3><p>Create a project with the Industrial Safety LFI workflow to use this workspace.</p></div> : (
        <>
          <div className="cf-toolbar">
            <select value={effectiveId ?? ""} onChange={(e) => { setState(null); setSelected(new Set()); setProjectId(Number(e.target.value)); }}>
              {lfiProjects.map((p) => <option key={p.id} value={p.id}>{p.title}{p.archived_at ? " (archived)" : ""}</option>)}
            </select>
            <button className="cf-stage-btn primary" disabled={working || readOnly} onClick={() => act(async () => {
              const r = await api.lfiExtract(effectiveId!);
              return r;
            }, "Extraction and discrepancy analysis finished. Everything extracted is UNVERIFIED until reviewed.")}>
              <RefreshCw size={13} /> Extract evidence &amp; analyse
            </button>
            {state && <span className="cf-muted">{state.counts.VERIFIED} verified · {state.counts.UNVERIFIED} unverified · {state.counts.REJECTED} rejected · {state.discrepancies.open} open discrepancies</span>}
          </div>
          {readOnly && <div className="cf-dir-notice small"><ShieldAlert size={14} /><span>Archived project: read-only.</span></div>}
          {error && <div className="cf-alert" role="alert"><span>{error}</span></div>}
          {notice && <div className="cf-dir-notice small"><Check size={14} /><span>{notice}</span></div>}

          {!state ? <div className="cf-empty-state"><LoaderCircle className="cf-spinner" size={25} /></div> : (
            <>
              <div className="cf-asset-tabs cf-lfi-tabs" role="tablist">
                {tabs.map(([key, label, n]) => (
                  <button key={key} role="tab" aria-selected={tab === key} className={tab === key ? "active" : ""} onClick={() => setTab(key)}>
                    {label}{n !== null && n > 0 && <small>{n}</small>}
                  </button>
                ))}
              </div>

              {tab === "documents" && (
                <div className="cf-au-panel">
                  <h2><FileText size={16} /> Document register</h2>
                  <p className="cf-muted">Upload investigation reports and supporting documents from the project page (Documents). Originals are kept unchanged; a new upload with the same file name becomes a new version.</p>
                  <table className="cf-au-table">
                    <thead><tr><th>Document</th><th>Role</th><th>Version</th><th>Status</th><th>Pages</th><th>Fingerprint</th><th /></tr></thead>
                    <tbody>
                      {state.documents.map((d) => (
                        <tr key={d.document_id} className={d.superseded_by ? "cf-lfi-superseded" : ""}>
                          <td>{d.filename}{d.superseded_by && <small> (superseded)</small>}</td>
                          <td>{d.role.replaceAll("_", " ")}</td>
                          <td>v{d.version}</td>
                          <td className={d.status === "extracted" ? "cf-ok" : "cf-ed-warning"}>{d.status.replaceAll("_", " ")}
                            {d.ocr_pages.length > 0 && <small> · OCR needed: p. {d.ocr_pages.join(", ")}</small>}</td>
                          <td>{d.page_count ?? "—"} <small>{d.page_basis?.replaceAll("_", " ")}</small></td>
                          <td><code title={d.sha256 ?? ""}>{d.sha256?.slice(0, 12)}…</code></td>
                          <td><button className="cf-stage-btn" onClick={() => setView({ documentId: d.document_id, page: 1 })}>View</button></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {tab === "evidence" && (
                <div className="cf-au-panel">
                  <h2><BookOpenCheck size={16} /> Evidence register</h2>
                  <div className="cf-dir-controls">
                    <select value={filter.status} onChange={(e) => setFilter({ ...filter, status: e.target.value })}>
                      <option value="">All statuses</option>{["UNVERIFIED", "VERIFIED", "REJECTED"].map((s) => <option key={s}>{s}</option>)}
                    </select>
                    <select value={filter.category} onChange={(e) => setFilter({ ...filter, category: e.target.value })}>
                      <option value="">All categories</option>{state.categories.map((c) => <option key={c} value={c}>{c.replaceAll("_", " ")}</option>)}
                    </select>
                    <input className="cf-ed-note" placeholder="Search statement, excerpt or ID" value={filter.text} onChange={(e) => setFilter({ ...filter, text: e.target.value })} />
                    <button className="cf-stage-btn primary" disabled={working || readOnly || selected.size === 0}
                      onClick={() => act(async () => { await api.lfiBulk(effectiveId!, [...selected], "verify"); setSelected(new Set()); }, `${selected.size} item(s) verified.`)}>
                      <Check size={12} /> Verify selected ({selected.size})
                    </button>
                  </div>
                  <table className="cf-au-table cf-lfi-evidence">
                    <thead><tr><th><input type="checkbox" aria-label="Select all shown" onChange={(e) => setSelected(e.target.checked ? new Set(evidence.filter((x) => x.status === "UNVERIFIED" && !x.superseded).map((x) => x.evidence_id)) : new Set())} /></th>
                      <th>ID</th><th>Type / category</th><th>Statement (and exact source)</th><th>Source</th><th>Status</th><th /></tr></thead>
                    <tbody>
                      {evidence.map((e) => (
                        <tr key={e.evidence_id} className={e.superseded ? "cf-lfi-superseded" : ""}>
                          <td><input type="checkbox" checked={selected.has(e.evidence_id)} disabled={e.superseded || readOnly}
                            onChange={(ev) => setSelected((prev) => { const n = new Set(prev); if (ev.target.checked) n.add(e.evidence_id); else n.delete(e.evidence_id); return n; })} /></td>
                          <td><code>{e.evidence_id}</code></td>
                          <td>{e.evidence_type}<br /><small>{e.category.replaceAll("_", " ")}</small></td>
                          <td>
                            <strong>{e.statement}</strong>
                            {e.excerpt !== e.statement && <blockquote>“{e.excerpt}”</blockquote>}
                            {e.reviewer_comment && <small className="cf-ed-warning">Reviewer: {e.reviewer_comment}</small>}
                            {e.superseded && <small className="cf-stage-error">Source document superseded by a newer version.</small>}
                          </td>
                          <td>
                            <button className="text-button" disabled={!e.page} onClick={() => openEvidence(e.evidence_id)}>{e.filename || "document"} · {e.locator}</button>
                            <br /><small>{e.origin === "ai" ? "AI-proposed" : e.origin === "reviewer" ? "added by reviewer" : "stated in report"}{e.confidence !== null ? ` · ${Math.round(e.confidence * 100)}%` : ""}</small>
                          </td>
                          <td><span className={`cf-brief-pill ${STATUS_CLASS[e.status]}`}>{e.status}</span></td>
                          <td className="cf-lfi-actions">
                            {!readOnly && !e.superseded && e.status !== "VERIFIED" && <button className="cf-stage-btn primary" disabled={working} onClick={() => act(() => api.lfiReview(effectiveId!, e.evidence_id, { action: "verify" }))}><Check size={11} /> Verify</button>}
                            {!readOnly && e.status !== "REJECTED" && <button className="cf-stage-btn" disabled={working} onClick={() => {
                              const reason = window.prompt("Why is this evidence rejected?");
                              if (reason) act(() => api.lfiReview(effectiveId!, e.evidence_id, { action: "reject", comment: reason }));
                            }}><X size={11} /> Reject</button>}
                            {!readOnly && <button className="cf-stage-btn" disabled={working} onClick={() => setEditing(e)}>Edit</button>}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {!readOnly && (
                    <details className="cf-ed-history">
                      <summary><Plus size={12} /> Add evidence from a source page</summary>
                      <div className="cf-ed-settings">
                        <label>Document<select value={manual.document_id} onChange={(e) => setManual({ ...manual, document_id: e.target.value })}>
                          <option value="">Choose…</option>{state.documents.filter((d) => !d.superseded_by).map((d) => <option key={d.document_id} value={d.document_id}>{d.filename}</option>)}
                        </select></label>
                        <label>Page<input type="number" min={1} value={manual.page} onChange={(e) => setManual({ ...manual, page: Number(e.target.value) })} /></label>
                        <label>Type<select value={manual.evidence_type} onChange={(e) => setManual({ ...manual, evidence_type: e.target.value })}>{state.evidence_types.map((t) => <option key={t}>{t}</option>)}</select></label>
                        <label>Category<select value={manual.category} onChange={(e) => setManual({ ...manual, category: e.target.value })}>{state.categories.map((c) => <option key={c} value={c}>{c.replaceAll("_", " ")}</option>)}</select></label>
                        <label>Exact excerpt (copied from the page)<textarea rows={2} value={manual.excerpt} onChange={(e) => setManual({ ...manual, excerpt: e.target.value })} /></label>
                        <label>Statement<textarea rows={2} value={manual.statement} onChange={(e) => setManual({ ...manual, statement: e.target.value })} /></label>
                        <button className="cf-stage-btn primary" disabled={working} onClick={() => act(() => api.lfiAddEvidence(effectiveId!, manual), "Evidence added (unverified).")}>Add</button>
                      </div>
                    </details>
                  )}
                </div>
              )}

              {tab === "discrepancies" && (
                <div className="cf-au-panel">
                  <h2><AlertTriangle size={16} /> Discrepancies <small>{state.discrepancies.open} open · {state.discrepancies.blocking_open} blocking</small></h2>
                  <button className="cf-stage-btn" disabled={working || readOnly} onClick={() => act(() => api.lfiAnalyse(effectiveId!), "Analysis refreshed.")}><RefreshCw size={12} /> Re-run analysis</button>
                  {state.discrepancies.items.length === 0 && <p className="cf-muted">Run the analysis after extracting evidence.</p>}
                  {state.discrepancies.items.map((d) => (
                    <div key={d.id} className={`cf-lfi-disc ${d.status}`}>
                      <div className="cf-ed-job">
                        <span className={`cf-brief-pill ${d.severity === "blocking" ? "pending" : ""}`}>{d.severity}</span>
                        <strong>{d.kind.replaceAll("_", " ")}</strong>
                        <span className={`cf-brief-pill ${d.status === "open" ? "" : "approved"}`}>{d.status}</span>
                        {!d.still_detected && <small>(no longer detected)</small>}
                      </div>
                      <p>{d.description}</p>
                      <div className="cf-dir-controls">{d.evidence_ids.map((id) => <button key={id} className="text-button" onClick={() => openEvidence(id)}><code>{id}</code></button>)}</div>
                      {d.resolution && <small>Resolution: {d.resolution}</small>}
                      {!readOnly && (
                        <div className="cf-dir-controls">
                          {d.status === "open" ? (
                            <>
                              <button className="cf-stage-btn primary" disabled={working} onClick={() => {
                                const note = window.prompt("How was this resolved? (recorded in the audit trail)");
                                if (note) act(() => api.lfiResolve(effectiveId!, d.id, "resolved", note));
                              }}>Resolve</button>
                              <button className="cf-stage-btn" disabled={working} onClick={() => {
                                const note = window.prompt("Why is this not a real discrepancy?");
                                if (note) act(() => api.lfiResolve(effectiveId!, d.id, "dismissed", note));
                              }}>Dismiss</button>
                            </>
                          ) : <button className="cf-stage-btn" disabled={working} onClick={() => act(() => api.lfiResolve(effectiveId!, d.id, "open", ""))}>Reopen</button>}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}

              {tab === "record" && (
                <div className="cf-au-panel">
                  <h2>Incident intelligence record</h2>
                  <div className="cf-dir-controls">
                    <button className="cf-stage-btn primary" disabled={working || readOnly} onClick={() => act(() => api.lfiBuildRecord(effectiveId!), "Record built from VERIFIED evidence only.")}>
                      <RefreshCw size={12} /> {state.record ? "Rebuild from verified evidence" : "Build from verified evidence"}</button>
                    {state.record && <span className={`cf-brief-pill ${state.record.status === "approved" ? "approved" : ""}`}>v{state.record.version} · {state.record.status}</span>}
                    {state.record && !state.record.current && <span className="cf-stage-error">Stale: documents or evidence changed since it was built.</span>}
                  </div>
                  {state.record && (
                    <>
                      {state.record.checks.errors.map((e) => <div key={e} className="cf-stage-error">{e}</div>)}
                      {state.record.checks.warnings.map((w) => <div key={w} className="cf-ed-warning">{w}</div>)}
                      {state.record.content.sections && Object.entries(state.record.content.sections).filter(([, cards]) => cards.length).map(([key, cards]) => (
                        <div key={key} className="cf-lfi-section">
                          <h3>{key.replaceAll("_", " ")}</h3>
                          {cards.map((c) => (
                            <div key={c.evidence_id} className="cf-lfi-card">
                              <span>{c.statement}</span>
                              <small><button className="text-button" onClick={() => openEvidence(c.evidence_id)}>{c.evidence_id} · p.{c.page}</button> · {c.basis}</small>
                            </div>
                          ))}
                        </div>
                      ))}
                      {state.record.content.unknowns.length > 0 && <div className="cf-dir-notice small warn"><ShieldAlert size={14} /><span>Unknown: {state.record.content.unknowns.join(" ")}</span></div>}
                      <label className="cf-lfi-field">Reviewer summary (your words; the narrative may only cite evidence)
                        <textarea rows={3} value={summary.reviewer_summary} disabled={readOnly} onChange={(e) => setSummary({ ...summary, reviewer_summary: e.target.value })} /></label>
                      <label className="cf-lfi-field">Reviewer notes<textarea rows={2} value={summary.reviewer_notes} disabled={readOnly} onChange={(e) => setSummary({ ...summary, reviewer_notes: e.target.value })} /></label>
                      <div className="cf-ed-actions">
                        <button className="cf-stage-btn" disabled={working || readOnly} onClick={() => act(() => api.lfiEditRecord(effectiveId!, state.record!.id, summary), "Saved as a new version.")}><Save size={12} /> Save summary</button>
                        <button className="primary-button" disabled={working || readOnly || state.record.status !== "draft" || state.record.checks.errors.length > 0}
                          onClick={() => approveWithAck("record", state.record!.id, state.record!.checks.warnings)}><Check size={14} /> Approve record</button>
                      </div>
                    </>
                  )}
                </div>
              )}

              {tab === "narrative" && (
                <div className="cf-au-panel">
                  <h2>Learning narrative</h2>
                  <div className="cf-dir-controls">
                    <button className="cf-stage-btn primary" disabled={working || readOnly} onClick={() => act(() => api.lfiDraftNarrative(effectiveId!), "Draft built from the approved record (verbatim statements).")}>Draft from approved record</button>
                    <button className="cf-stage-btn" disabled={working || readOnly} onClick={() => act(() => api.lfiAiNarrative(effectiveId!), "AI draft requested; it appears here when the local model finishes. Citations are checked.")}><Sparkles size={12} /> Write with local AI</button>
                    {state.narrative && <span className={`cf-brief-pill ${state.narrative.status === "approved" ? "approved" : ""}`}>v{state.narrative.version} · {state.narrative.status} · on record v{state.narrative.based_on_version}</span>}
                    {state.plan ? <span className="cf-ok">Production plan v{state.plan.version} ({state.plan.scenes} scenes) feeds Screenplay Studio.</span>
                      : state.narrative?.status === "approved" && <button className="cf-stage-btn" disabled={working} onClick={() => act(() => api.lfiRebuildPlan(effectiveId!), "Plan rebuilt.")}>Rebuild production plan</button>}
                  </div>
                  {state.narrative && draft && (
                    <>
                      {state.narrative.checks.errors.map((e) => <div key={e} className="cf-stage-error">{e}</div>)}
                      {state.narrative.checks.warnings.map((w) => <div key={w} className="cf-ed-warning">{w}</div>)}
                      <p className="cf-muted">{draft.disclosure}</p>
                      {draft.sections.map((s, si) => (
                        <div key={s.id ?? si} className="cf-lfi-section">
                          <input className="cf-lfi-heading" value={s.heading} disabled={readOnly}
                            onChange={(e) => setDraft({ ...draft, sections: draft.sections.map((x, k) => (k === si ? { ...x, heading: e.target.value } : x)) })} />
                          {s.statements.map((st, ti) => {
                            const update = (patch: Partial<typeof st>) => setDraft({ ...draft, sections: draft.sections.map((x, k) => (k === si ? { ...x, statements: x.statements.map((y, j) => (j === ti ? { ...y, ...patch } : y)) } : x)) });
                            return (
                              <div key={ti} className="cf-lfi-statement">
                                <select value={st.kind} disabled={readOnly} onChange={(e) => update({ kind: e.target.value })}>{KINDS.map((k) => <option key={k}>{k}</option>)}</select>
                                <textarea rows={2} value={st.text} disabled={readOnly} onChange={(e) => update({ text: e.target.value })} />
                                <input value={st.evidence_ids.join(", ")} disabled={readOnly} title="Evidence IDs (comma separated)"
                                  onChange={(e) => update({ evidence_ids: e.target.value.split(",").map((x) => x.trim()).filter(Boolean) })} />
                                <span>{st.evidence_ids.map((id) => <button key={id} className="text-button" onClick={() => openEvidence(id)}>{id}</button>)}</span>
                                {!readOnly && <button className="icon-button" aria-label="Remove statement" onClick={() => setDraft({ ...draft, sections: draft.sections.map((x, k) => (k === si ? { ...x, statements: x.statements.filter((_, j) => j !== ti) } : x)) })}><Trash2 size={12} /></button>}
                              </div>
                            );
                          })}
                          {!readOnly && <button className="text-button" onClick={() => setDraft({ ...draft, sections: draft.sections.map((x, k) => (k === si ? { ...x, statements: [...x.statements, { text: "", kind: "lesson", evidence_ids: [] }] } : x)) })}><Plus size={12} /> Statement</button>}
                        </div>
                      ))}
                      <div className="cf-ed-actions">
                        <button className="cf-stage-btn" disabled={working || readOnly || JSON.stringify(draft) === JSON.stringify(state.narrative.content)}
                          onClick={() => act(() => api.lfiEditNarrative(effectiveId!, state.narrative!.id, draft), "Saved as a new version; checks updated.")}><Save size={12} /> Save as new version</button>
                        <button className="primary-button" disabled={working || readOnly || state.narrative.status !== "draft" || state.narrative.checks.errors.length > 0 || JSON.stringify(draft) !== JSON.stringify(state.narrative.content)}
                          onClick={() => approveWithAck("narrative", state.narrative!.id, state.narrative!.checks.warnings)}><Check size={14} /> Approve narrative</button>
                      </div>
                    </>
                  )}
                  <div className="cf-ed-render">
                    <h2>Downstream consistency</h2>
                    {state.consistency.checked ? (state.consistency.unsupported.length === 0 ? <p className="cf-ok">The approved screenplay states no figures absent from the approved record.</p> : (
                      <ul className="cf-ed-issues">{state.consistency.unsupported.map((u, i) => <li key={i} className="cf-stage-error">Scene {u.scene}: “{u.value}” — {u.text}</li>)}</ul>
                    )) : <p className="cf-muted">Checked once a screenplay is approved in Screenplay Studio.</p>}
                  </div>
                </div>
              )}

              {tab === "audit" && (
                <div className="cf-au-panel">
                  <h2><History size={16} /> Approval history and audit trail</h2>
                  <button className="cf-stage-btn" onClick={() => api.lfiAudit(effectiveId!).then(setAudit).catch(() => setAudit([]))}>Load audit trail</button>
                  <ul className="cf-prod-activity">{audit.map((a, i) => <li key={i}><time>{new Date(a.at).toLocaleString()}</time> <strong>{a.what}</strong> <span>{a.detail}{a.by ? ` · ${a.by}` : ""}</span></li>)}</ul>
                </div>
              )}
            </>
          )}
        </>
      )}

      {editing && (
        <div className="cf-modal-backdrop" onMouseDown={() => setEditing(null)}>
          <div className="cf-modal" onMouseDown={(e) => e.stopPropagation()} role="dialog" aria-label="Edit evidence">
            <h2>Edit {editing.evidence_id}</h2>
            <p className="cf-muted">The exact source excerpt never changes. An edited statement returns to UNVERIFIED and must be checked again.</p>
            <blockquote>“{editing.excerpt}”</blockquote>
            <label className="cf-lfi-field">Statement<textarea rows={3} defaultValue={editing.statement} id="cf-ev-statement" /></label>
            <label className="cf-lfi-field">Type<select defaultValue={editing.evidence_type} id="cf-ev-type">{state?.evidence_types.map((t) => <option key={t}>{t}</option>)}</select></label>
            <label className="cf-lfi-field">Reviewer comment<textarea rows={2} defaultValue={editing.reviewer_comment} id="cf-ev-comment" /></label>
            <div className="cf-ed-actions">
              <button className="cf-cancel-button" onClick={() => setEditing(null)}>Cancel</button>
              <button className="cf-stage-btn" onClick={() => { const c = (document.getElementById("cf-ev-comment") as HTMLTextAreaElement).value; act(() => api.lfiReview(effectiveId!, editing.evidence_id, { action: "comment", comment: c })); setEditing(null); }}>Save comment only</button>
              <button className="primary-button" onClick={() => {
                const statement = (document.getElementById("cf-ev-statement") as HTMLTextAreaElement).value;
                const evidenceType = (document.getElementById("cf-ev-type") as HTMLSelectElement).value;
                const comment = (document.getElementById("cf-ev-comment") as HTMLTextAreaElement).value;
                act(() => api.lfiReview(effectiveId!, editing.evidence_id, { action: "edit", statement, evidence_type: evidenceType, comment }));
                setEditing(null);
              }}>Save edit</button>
            </div>
          </div>
        </div>
      )}
      {view && effectiveId !== null && <PageViewer projectId={effectiveId} view={view} onClose={() => setView(null)} />}
    </section>
  );
}
