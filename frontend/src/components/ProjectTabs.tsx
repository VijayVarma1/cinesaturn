import { useState } from "react";
import { FileText, ListChecks, NotebookPen } from "lucide-react";

import BriefEditor from "./BriefEditor";
import DocumentPanel from "./DocumentPanel";
import StagePipeline from "./StagePipeline";
import type { Project, WorkflowSummary } from "../types";

type Tab = "pipeline" | "brief" | "documents";

type Props = {
  project: Project;
  workflow: WorkflowSummary | undefined;
  onChange: () => void;
  /** Tab to open first (global search opens a document's project on Documents). */
  initialTab?: Tab;
};

export default function ProjectTabs({ project, workflow, onChange, initialTab }: Props) {
  const [tab, setTab] = useState<Tab>(initialTab ?? "pipeline");
  const readOnly = project.archived_at !== null;
  const needsReport = workflow?.required_inputs.includes("incident_investigation_report") ?? false;

  const tabs: { id: Tab; label: string; icon: typeof ListChecks }[] = [
    { id: "pipeline", label: "Pipeline", icon: ListChecks },
    { id: "brief", label: "Creative brief", icon: NotebookPen },
    { id: "documents", label: needsReport ? "Incident report" : "Documents", icon: FileText },
  ];

  return (
    <div className="cf-project-tabs">
      <div className="cf-tab-bar" role="tablist" data-tutorial="project-tabs">
        {tabs.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            role="tab"
            aria-selected={tab === id}
            className={tab === id ? "active" : ""}
            onClick={() => setTab(id)}
          >
            <Icon size={15} /> {label}
          </button>
        ))}
      </div>

      {/* Each panel remounts when shown, so the pipeline re-checks exit
          conditions after a brief is saved or a document uploaded. */}
      {tab === "pipeline" && <StagePipeline projectId={project.id} readOnly={readOnly} onChange={onChange} />}
      {tab === "brief" && <BriefEditor projectId={project.id} readOnly={readOnly} onSaved={onChange} />}
      {tab === "documents" && (
        <DocumentPanel
          projectId={project.id}
          defaultRole={needsReport ? "incident_investigation_report" : "source_document"}
          readOnly={readOnly}
          onUploaded={onChange}
        />
      )}
    </div>
  );
}
