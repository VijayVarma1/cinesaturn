import { useEffect, useState } from "react";
import {
  BookOpen,
  Building2,
  Camera,
  GraduationCap,
  Megaphone,
  ChevronDown,
  ChevronUp,
  Clapperboard,
  Layers,
  LoaderCircle,
  Package,
  Plus,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";

import { api } from "../api/client";
import type { WorkflowDetail, WorkflowSummary } from "../types";

const ICONS: Record<string, typeof Clapperboard> = {
  clapperboard: Clapperboard,
  "shield-alert": ShieldAlert,
  package: Package,
  building: Building2,
  "graduation-cap": GraduationCap,
  camera: Camera,
  megaphone: Megaphone,
  "book-open": BookOpen,
};

type Props = {
  workflows: WorkflowSummary[];
  loading: boolean;
  error: string;
  onStartProject: (workflowId: string) => void;
};

export default function WorkflowLibrary({ workflows, loading, error, onStartProject }: Props) {
  const [expanded, setExpanded] = useState<string | null>(null);
  const [details, setDetails] = useState<Record<string, WorkflowDetail>>({});
  const [detailError, setDetailError] = useState("");

  useEffect(() => {
    if (!expanded || details[expanded]) return;
    api
      .getWorkflow(expanded)
      .then((detail) => setDetails((prev) => ({ ...prev, [detail.id]: detail })))
      .catch((err) => setDetailError(err instanceof Error ? err.message : "Unable to load workflow."));
  }, [expanded, details]);

  return (
    <section className="content">
      <div className="welcome-row">
        <div>
          <div className="eyebrow">
            <Layers size={15} /> PRODUCTION WORKFLOWS
          </div>
          <h1>
            Workflow <span>Library</span>
          </h1>
          <p>Each workflow reuses the same production engine with its own inputs, rules and approval gates.</p>
        </div>
      </div>

      {error && <div className="cf-alert" role="alert"><span>{error}</span></div>}

      {loading ? (
        <div className="cf-empty-state">
          <LoaderCircle className="cf-spinner" size={25} />
          <p>Loading workflows...</p>
        </div>
      ) : (
        <div className="cf-workflow-grid">
          {workflows.map((workflow) => {
            const Icon = ICONS[workflow.icon] ?? Clapperboard;
            const isOpen = expanded === workflow.id;
            const detail = details[workflow.id];
            const planned = workflow.status === "planned";

            return (
              <article key={workflow.id} className={`cf-workflow-card ${planned ? "planned" : ""}`}>
                <div className="cf-workflow-top">
                  <div className="cf-workflow-icon">
                    <Icon size={22} />
                  </div>
                  <span className={`cf-workflow-badge ${planned ? "planned" : "active"}`}>
                    {planned ? "Planned" : "Available"}
                  </span>
                </div>

                <h3>{workflow.name}</h3>
                <span className="cf-workflow-category">{workflow.category}</span>
                <p>{workflow.description}</p>

                <div className="cf-workflow-meta">
                  <span>{workflow.stage_count} stages</span>
                  {workflow.required_inputs.length > 0 && (
                    <span>Needs: {workflow.required_inputs.map((i) => i.replaceAll("_", " ")).join(", ")}</span>
                  )}
                </div>

                <div className="cf-workflow-actions">
                  <button
                    className="text-button"
                    onClick={() => setExpanded(isOpen ? null : workflow.id)}
                  >
                    {isOpen ? <ChevronUp size={15} /> : <ChevronDown size={15} />} Stages
                  </button>
                  <button
                    className="primary-button"
                    disabled={planned}
                    data-tutorial={`workflow-start-${workflow.id}`}
                    onClick={() => onStartProject(workflow.id)}
                    title={planned ? "This workflow is planned and not yet available" : undefined}
                  >
                    <Plus size={16} /> Start project
                  </button>
                </div>

                {isOpen && (
                  <ol className="cf-workflow-stages">
                    {detailError && !detail && <li>{detailError}</li>}
                    {!detail && !detailError && <li><LoaderCircle className="cf-spinner" size={16} /></li>}
                    {detail?.stages.map((stage) => (
                      <li key={stage.key}>
                        <span>{stage.sequence}</span>
                        {stage.label}
                        {stage.requires_approval && <ShieldCheck size={13} aria-label="Approval gate" />}
                      </li>
                    ))}
                  </ol>
                )}
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
