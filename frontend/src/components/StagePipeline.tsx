import { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  Circle,
  CircleDot,
  Eye,
  LoaderCircle,
  RotateCcw,
  ShieldCheck,
  TriangleAlert,
} from "lucide-react";

import { api } from "../api/client";
import type { ProjectStage, ProjectStages, StageStatus } from "../types";

const STATUS_LABEL: Record<StageStatus, string> = {
  not_started: "Not started",
  in_progress: "In progress",
  in_review: "In review",
  approved: "Approved",
  completed: "Completed",
  needs_revision: "Needs revision",
  skipped: "Skipped (optional)",
};

const DONE: StageStatus[] = ["approved", "completed", "skipped"];

type Action = { label: string; status: StageStatus; primary?: boolean };

function actionsFor(stage: ProjectStage, earlierDone: boolean): Action[] {
  switch (stage.status) {
    case "not_started":
    case "needs_revision":
      if (!earlierDone) return [];
      return stage.optional
        ? [{ label: "Start", status: "in_progress", primary: true }, { label: "Skip (optional)", status: "skipped" }]
        : [{ label: "Start", status: "in_progress", primary: true }];
    case "in_progress":
      return [
        ...(stage.requires_approval
          ? [{ label: "Submit for review", status: "in_review" as StageStatus, primary: true }]
          : [{ label: "Mark complete", status: "completed" as StageStatus, primary: true }]),
        ...(stage.optional ? [{ label: "Skip (optional)", status: "skipped" as StageStatus }] : []),
      ];
    case "in_review":
      return [
        { label: "Approve", status: "approved", primary: true },
        { label: "Request changes", status: "in_progress" },
      ];
    case "approved":
    case "completed":
    case "skipped":
      return [{ label: "Reopen", status: "in_progress" }];
  }
}

function StatusIcon({ status }: { status: StageStatus }) {
  if (DONE.includes(status)) return <CheckCircle2 size={18} />;
  if (status === "in_review") return <Eye size={18} />;
  if (status === "in_progress") return <CircleDot size={18} />;
  if (status === "needs_revision") return <TriangleAlert size={18} />;
  return <Circle size={18} />;
}

type Props = {
  projectId: number;
  readOnly?: boolean;
  onChange?: () => void;
};

export default function StagePipeline({ projectId, readOnly = false, onChange }: Props) {
  const [data, setData] = useState<ProjectStages | null>(null);
  const [error, setError] = useState("");
  const [busyKey, setBusyKey] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setError("");
      setData(await api.getProjectStages(projectId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load stages.");
    }
  }, [projectId]);

  useEffect(() => {
    let cancelled = false;
    api
      .getProjectStages(projectId)
      .then((stages) => {
        if (!cancelled) setData(stages);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Unable to load stages.");
      });
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  async function transition(stage: ProjectStage, action: Action) {
    if (action.label === "Reopen") {
      const ok = window.confirm(
        `Reopen "${stage.label}"? Later stages that have started will be marked as needing revision.`,
      );
      if (!ok) return;
    }
    setBusyKey(stage.key);
    setError("");
    try {
      await api.updateStage(projectId, stage.key, action.status);
      await load();
      onChange?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Stage update failed.");
    } finally {
      setBusyKey(null);
    }
  }

  if (!data) {
    return (
      <div className="cf-stage-loading">
        {error ? <span className="cf-stage-error">{error}</span> : <LoaderCircle className="cf-spinner" size={20} />}
      </div>
    );
  }

  return (
    <div className="cf-pipeline">
      <div className="cf-pipeline-header">
        <span>{data.workflow_name}</span>
        <strong>{data.progress}% complete</strong>
      </div>
      <div className="progress-track">
        <div style={{ width: `${data.progress}%` }} />
      </div>

      {error && <div className="cf-stage-error">{error}</div>}

      <ol className="cf-stage-list">
        {data.stages.map((stage, index) => {
          const earlierDone = data.stages
            .slice(0, index)
            .every((s) => DONE.includes(s.status));
          const actions = readOnly ? [] : actionsFor(stage, earlierDone);
          const isCurrent = data.current_stage === stage.key;

          return (
            <li
              key={stage.key}
              className={`cf-stage cf-stage-${stage.status} ${isCurrent ? "cf-stage-current" : ""}`}
            >
              <span className="cf-stage-icon">
                <StatusIcon status={stage.status} />
              </span>
              <div className="cf-stage-body">
                <div className="cf-stage-title">
                  <strong>
                    {stage.sequence}. {stage.label}
                  </strong>
                  {stage.requires_approval && (
                    <span className="cf-stage-gate" title="Requires human approval">
                      <ShieldCheck size={12} /> Approval
                    </span>
                  )}
                  {stage.domain !== "core" && <span className="cf-stage-domain">Domain</span>}
                  {stage.manual && (
                    <span
                      className="cf-stage-manual"
                      title="This stage's engine is not built yet; its status is tracked by hand."
                    >
                      Manual
                    </span>
                  )}
                </div>
                <small>{stage.description}</small>
                {stage.exit_conditions.length > 0 && (
                  <ul className="cf-conditions">
                    {stage.exit_conditions
                      // conditions build on each other, so several can report the same unmet step: show it once
                      .filter((c, i, all) => c.satisfied || all.findIndex((o) => !o.satisfied && o.reason === c.reason) === i)
                      .map((condition) => (
                      <li key={condition.name} className={condition.satisfied ? "ok" : "pending"}>
                        {condition.satisfied ? <CheckCircle2 size={12} /> : <Circle size={12} />}
                        {condition.satisfied ? condition.description : condition.reason}
                      </li>
                    ))}
                  </ul>
                )}
                <span className="cf-stage-status">{STATUS_LABEL[stage.status]}</span>
              </div>
              <div className="cf-stage-actions">
                {busyKey === stage.key ? (
                  <LoaderCircle className="cf-spinner" size={16} />
                ) : (
                  actions.map((action) => (
                    <button
                      key={action.label}
                      className={action.primary ? "cf-stage-btn primary" : "cf-stage-btn"}
                      onClick={() => transition(stage, action)}
                      disabled={busyKey !== null}
                    >
                      {action.label === "Reopen" && <RotateCcw size={13} />}
                      {action.label}
                    </button>
                  ))
                )}
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
