import type { JobEntry, JobStatus } from "../api/client";
import { bytes, duration } from "../utils/format";

const STATUS_LABEL: Record<JobStatus, string> = {
  queued: "Queued", starting: "Starting", preparing: "Preparing", processing: "Processing", validating: "Validating",
  finalising: "Finalising", completed: "Completed", failed: "Failed", cancelled: "Cancelled",
};

/** Shared progress display. A percentage is drawn only when the backend measured one; otherwise the bar is
 *  indeterminate. Remaining time appears only when the backend computed it from a measured rate. */
export default function ProgressBar({ job, compact = false }: { job: JobEntry; compact?: boolean }) {
  const measured = job.percent !== null && job.percent !== undefined;
  const units = job.total ? (job.unit === "bytes" ? `${bytes(job.done ?? 0)} of ${bytes(job.total)}`
    : `${job.done ?? 0} of ${job.total}${job.unit && job.unit !== "items" ? ` ${job.unit}` : ""}`) : "";
  const running = job.active && job.status !== "queued";
  return (
    <div className={`cf-progress status-${job.status} ${compact ? "compact" : ""}`} data-testid={`progress-${job.id}`}>
      <div className="cf-progress-head">
        <span className={`cf-progress-status s-${job.status}`}>{STATUS_LABEL[job.status]}</span>
        <span className="cf-progress-stage">{job.stage}</span>
        {measured && <strong className="cf-progress-pct">{Math.floor(job.percent!)}%</strong>}
      </div>
      <div className={`cf-progress-track ${measured ? "" : job.active ? "indeterminate" : ""}`}
        role="progressbar" aria-label={`${job.operation} progress`}
        aria-valuemin={0} aria-valuemax={100} aria-valuenow={measured ? Math.floor(job.percent!) : undefined}
        aria-valuetext={measured ? `${Math.floor(job.percent!)}%` : job.active ? "No measurable progress" : STATUS_LABEL[job.status]}>
        <div className="cf-progress-fill" style={measured ? { width: `${job.percent}%` } : job.active ? undefined : { width: "100%" }} />
      </div>
      <div className="cf-progress-meta">
        {units && <span>{units}</span>}
        {job.elapsed_s !== null && <span>Elapsed {duration(job.elapsed_s)}</span>}
        {running && (job.eta_s !== null ? <span>About {duration(job.eta_s)} left</span>
          : measured ? <span>Estimating remaining time</span> : <span>No measurable progress reported</span>)}
        {job.stalled && <span className="cf-progress-warn">No update for a while — it may be stuck</span>}
      </div>
      {job.error && <p className="cf-progress-error">{job.error}</p>}
      {(job.partial || job.retry) && !job.active && (
        <p className="cf-progress-note">{[job.partial, job.retry].filter(Boolean).join(" · ")}</p>)}
    </div>
  );
}
