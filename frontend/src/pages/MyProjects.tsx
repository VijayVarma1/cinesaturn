import { useCallback, useEffect, useState } from "react";
import { Archive, ArchiveRestore, Film, FolderOpen, LoaderCircle, Play, Plus, RefreshCw } from "lucide-react";

import { api } from "../api/client";
import DeleteButton from "../components/DeleteDialog";
import type { Project, WorkflowSummary } from "../types";

type Props = {
  workflows: WorkflowSummary[];
  refreshKey: number;
  onOpen: (project: Project) => void;
  onCreate: () => void;
  onChanged: () => void;
};

export default function MyProjects({ workflows, refreshKey, onOpen, onCreate, onChanged }: Props) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [workflowFilter, setWorkflowFilter] = useState("");
  const [showArchived, setShowArchived] = useState(false);
  const [busyId, setBusyId] = useState<number | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setProjects(
        await api.listProjects({
          includeArchived: showArchived,
          workflowId: workflowFilter || undefined,
        }),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load projects.");
    } finally {
      setLoading(false);
    }
  }, [showArchived, workflowFilter]);

  // Initial load and reload when filters or the parent's refreshKey change.
  // State is only set in promise callbacks; the previous list stays visible
  // until fresh data arrives.
  useEffect(() => {
    let cancelled = false;
    api
      .listProjects({ includeArchived: showArchived, workflowId: workflowFilter || undefined })
      .then((data) => {
        if (cancelled) return;
        setProjects(data);
        setError("");
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Unable to load projects.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [showArchived, workflowFilter, refreshKey]);

  async function toggleArchive(project: Project) {
    setBusyId(project.id);
    setError("");
    try {
      if (project.archived_at) await api.unarchiveProject(project.id);
      else await api.archiveProject(project.id);
      await load();
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to update project.");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <section className="content">
      <div className="welcome-row">
        <div>
          <div className="eyebrow">
            <Film size={15} /> PRODUCTIONS
          </div>
          <h1>
            My <span>Projects</span>
          </h1>
          <p>Every production, its workflow and where it stands.</p>
        </div>
        <button className="primary-button" onClick={onCreate}>
          <Plus size={18} /> New Project
        </button>
      </div>

      <div className="cf-toolbar">
        <select value={workflowFilter} onChange={(e) => setWorkflowFilter(e.target.value)}>
          <option value="">All workflows</option>
          {workflows.map((w) => (
            <option key={w.id} value={w.id}>{w.name}</option>
          ))}
        </select>
        <label className="cf-checkbox">
          <input type="checkbox" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} />
          Show archived
        </label>
        <button className="text-button" onClick={load}>
          Refresh <RefreshCw size={15} />
        </button>
      </div>

      {error && <div className="cf-alert" role="alert"><span>{error}</span></div>}

      {loading ? (
        <div className="cf-empty-state">
          <LoaderCircle className="cf-spinner" size={25} />
          <p>Loading projects...</p>
        </div>
      ) : projects.length === 0 ? (
        <div className="cf-empty-state">
          <FolderOpen size={32} />
          <h3>No projects here</h3>
          <p>Create a project or change the filters.</p>
        </div>
      ) : (
        <div className="cf-project-table">
          <div className="cf-project-row cf-project-row-head">
            <span>Project</span>
            <span>Workflow</span>
            <span>Current stage</span>
            <span>Progress</span>
            <span />
          </div>
          {projects.map((project) => (
            <div key={project.id} className={`cf-project-row ${project.archived_at ? "archived" : ""}`}>
              <div>
                <strong>{project.title}</strong>
                <small>{project.genre} · {project.status}{project.archived_at ? " · Archived" : ""}</small>
              </div>
              <span className="cf-workflow-pill">{project.workflow_name}</span>
              <span className="cf-muted">{project.current_stage?.replaceAll("_", " ") ?? "Complete"}</span>
              <div className="cf-row-progress">
                <div className="progress-track"><div style={{ width: `${project.progress}%` }} /></div>
                <strong>{project.progress}%</strong>
              </div>
              <div className="cf-row-actions">
                <button
                  className="icon-button"
                  onClick={() => toggleArchive(project)}
                  disabled={busyId === project.id}
                  title={project.archived_at ? "Restore" : "Archive"}
                  aria-label={project.archived_at ? "Restore project" : "Archive project"}
                >
                  {project.archived_at ? <ArchiveRestore size={17} /> : <Archive size={17} />}
                </button>
                <DeleteButton items={[{ kind: "project", id: project.id }]} label="" className="icon-button cf-delete-btn"
                  title={`Delete project ${project.title}`} onDeleted={() => { void load(); onChanged(); }} />
                <button className="cf-stage-btn primary" onClick={() => onOpen(project)}>
                  <Play size={13} /> Open
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
