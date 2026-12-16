import { useEffect, useMemo, useState } from "react";
import { Archive, ArchiveRestore, CheckCircle2, CircleDashed, Copy, Download, Gauge, LoaderCircle, RefreshCw, ShieldAlert } from "lucide-react";

import { api, API_URL } from "../api/client";
import type { ProductionOverview, Project } from "../types";
import { bytes } from "../utils/format";
import { takeRequestedProject } from "../navigation";

type Props = {
  projects: Project[];
  projectsLoading: boolean;
  projectsError: string;
  onProjectsChanged: () => void;
  onOpenProject: (project: Project) => void;
};


export default function Production({ projects, projectsLoading, projectsError, onProjectsChanged, onOpenProject }: Props) {
  const [projectId, setProjectId] = useState<number | null>(() => takeRequestedProject("production"));
  const effectiveId = projectId ?? projects[0]?.id ?? null;
  const project = useMemo(() => projects.find((p) => p.id === effectiveId) ?? null, [projects, effectiveId]);
  const [ov, setOv] = useState<ProductionOverview | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [working, setWorking] = useState(false);

  useEffect(() => {
    if (effectiveId === null) return;
    let cancelled = false;
    api.overview(effectiveId)
      .then((o) => { if (!cancelled) { setOv(o); setError(""); } })
      .catch((err) => { if (!cancelled) setError(err instanceof Error ? err.message : "Unable to load the overview."); });
    return () => { cancelled = true; };
  }, [effectiveId]);

  async function act(action: () => Promise<string | void>) {
    if (effectiveId === null) return;
    setWorking(true);
    setError("");
    setNotice("");
    try {
      const message = await action();
      if (message) setNotice(message);
      setOv(await api.overview(effectiveId));
      onProjectsChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.");
    } finally {
      setWorking(false);
    }
  }

  return (
    <section className="content">
      <div className="welcome-row">
        <div>
          <div className="eyebrow"><Gauge size={15} /> PRODUCTION</div>
          <h1>Production <span>overview</span></h1>
          <p>Stage progress, pending approvals, assets, jobs, renders, storage and the project's history in one place.</p>
        </div>
      </div>

      {projectsError ? <div className="cf-alert" role="alert"><span>{projectsError}</span></div>
        : projectsLoading && projects.length === 0 ? <div className="cf-empty-state"><LoaderCircle className="cf-spinner" size={25} /></div>
        : projects.length === 0 ? <div className="cf-empty-state"><h3>No projects yet</h3></div> : (
        <>
          <div className="cf-toolbar">
            <select value={effectiveId ?? ""} onChange={(e) => { setOv(null); setProjectId(Number(e.target.value)); }}>
              {projects.map((p) => <option key={p.id} value={p.id}>{p.title}{p.archived_at ? " (archived)" : ""} · {p.workflow_name}</option>)}
            </select>
            {project && <button className="text-button" onClick={() => onOpenProject(project)}>Open project</button>}
            {project && (
              <button className="cf-stage-btn" disabled={working} onClick={() => act(async () => {
                const title = window.prompt("Title for the copy (same workflow and brief; no creative work is copied):", `${project.title} (copy)`);
                if (!title) return;
                const copy = await api.duplicateProject(project.id, title);
                return `Created "${copy.title}" (project #${copy.id}).`;
              })}><Copy size={13} /> Duplicate setup</button>
            )}
            {project && <a className="cf-stage-btn" data-tutorial="production-export" href={`${API_URL}/api/projects/${project.id}/export`}><Download size={13} /> Export package</a>}
            {project && <a className="cf-stage-btn" href={`${API_URL}/api/projects/${project.id}/export?media=false`}><Download size={13} /> Manifest only</a>}
            {project && (project.archived_at
              ? <button className="cf-stage-btn" disabled={working} onClick={() => act(async () => { await api.unarchiveProject(project.id); return "Project restored from the archive."; })}><ArchiveRestore size={13} /> Restore</button>
              : <button className="cf-stage-btn" disabled={working} onClick={() => act(async () => {
                if (!window.confirm(`Archive "${project.title}"? It becomes read-only; nothing is deleted and it can be restored.`)) return;
                await api.archiveProject(project.id);
                return "Project archived (read-only).";
              })}><Archive size={13} /> Archive</button>)}
          </div>
          {error && <div className="cf-alert" role="alert"><span>{error}</span></div>}
          {notice && <div className="cf-dir-notice small"><CheckCircle2 size={16} /><span>{notice}</span></div>}

          {!ov ? <div className="cf-empty-state"><LoaderCircle className="cf-spinner" size={25} /></div> : (
            <div className="cf-prod-grid">
              <div className="cf-au-panel cf-prod-wide">
                <h2>Stages <small>{ov.project.progress}% · current: {ov.project.current_stage?.replaceAll("_", " ") ?? "done"}</small></h2>
                {ov.warnings.map((w) => <div key={w} className="cf-dir-notice small warn"><ShieldAlert size={14} /><span>{w}</span></div>)}
                <div className="cf-prod-stages">
                  {ov.stages.map((s) => (
                    <div key={s.key} className={`cf-prod-stage ${s.status}`}>
                      {["approved", "completed"].includes(s.status) ? <CheckCircle2 size={14} /> : <CircleDashed size={14} />}
                      <strong>{s.key.replaceAll("_", " ")}</strong>
                      <span className="cf-brief-pill">{s.status.replaceAll("_", " ")}</span>
                      {s.conditions.filter((c) => !c.satisfied).map((c) => <small key={c.name}>{c.reason}</small>)}
                      {s.conditions.length === 0 && !["approved", "completed"].includes(s.status) && <small>No automatic check — complete it yourself.</small>}
                    </div>
                  ))}
                </div>
                <button className="cf-stage-btn primary" disabled={working || !!project?.archived_at}
                  title="Marks stages done, in order, where the approved work already meets their exit conditions"
                  onClick={() => act(async () => {
                    const r = await api.syncStages(effectiveId!);
                    return r.changes.length ? `Updated: ${r.changes.map((c) => `${c.stage.replaceAll("_", " ")} → ${c.result}`).join(", ")}` : "Stages are already up to date.";
                  })}><RefreshCw size={13} /> Bring stages up to date</button>
              </div>

              <div className="cf-au-panel">
                <h2>Pending approvals</h2>
                {ov.pending_approvals.length === 0 ? <p className="cf-muted">Nothing is waiting for a decision.</p>
                  : <ul className="cf-ed-issues">{ov.pending_approvals.map((p) => <li key={p.item}>{p.item} <small>— {p.where}</small></li>)}</ul>}
              </div>

              <div className="cf-au-panel">
                <h2>Assets &amp; storage</h2>
                {Object.entries(ov.asset_counts).map(([kind, c]) => (
                  <p key={kind}><strong>{kind}</strong>: {c.approved ?? 0} approved · {c.candidate ?? 0} candidate · {c.rejected ?? 0} rejected</p>
                ))}
                <p className="cf-muted">Images {bytes(ov.storage.images)} · audio {bytes(ov.storage.audio)} · renders {bytes(ov.storage.renders)} · total {bytes(ov.storage.total)}</p>
              </div>

              <div className="cf-au-panel">
                <h2>AI jobs</h2>
                {Object.keys(ov.jobs).length === 0 ? <p className="cf-muted">No jobs yet.</p>
                  : <ul className="cf-ed-issues">{Object.entries(ov.jobs).map(([k, n]) => <li key={k} className={k.endsWith(":failed") ? "cf-stage-error" : ""}>{k.replace(":", " · ")}: {n}</li>)}</ul>}
              </div>

              <div className="cf-au-panel">
                <h2>Renders</h2>
                {ov.renders.length === 0 ? <p className="cf-muted">No renders yet.</p> : (
                  <ul className="cf-ed-issues">
                    {ov.renders.map((r) => (
                      <li key={r.id}>{r.kind}{r.profile ? ` ${r.profile}` : ""} · {r.status}
                        {r.qa_passed !== null && r.qa_passed !== undefined && ` · QA ${r.qa_passed ? "passed" : "failed"}`}
                        {r.approved_at && " · approved"} · {new Date(r.created_at).toLocaleString()}</li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="cf-au-panel cf-prod-wide">
                <h2>Production history</h2>
                <ul className="cf-prod-activity">
                  {ov.activity.map((e, i) => (
                    <li key={`${e.at}-${i}`}><time>{new Date(e.at).toLocaleString()}</time> <strong>{e.event}</strong> <span>{e.detail}</span></li>
                  ))}
                </ul>
              </div>
            </div>
          )}
        </>
      )}
    </section>
  );
}
