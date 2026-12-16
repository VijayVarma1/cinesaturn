import { useEffect, useRef, useState, type ReactNode } from "react";
import { Check, CheckCircle2, CircleDashed, Download, Film, Grid3x3, LoaderCircle, PlayCircle, RefreshCw, ShieldCheck, TriangleAlert, X } from "lucide-react";

import { api, API_URL } from "../api/client";
import type { EditingState, RenderJobView } from "../types";
import ContactSheet from "./ContactSheet";
import DeleteButton from "./DeleteDialog";

type Props = {
  projectId: number;
  state: EditingState;
  working: boolean;
  act: (action: () => Promise<unknown>, keepDraft?: boolean) => Promise<void>;
};

const PROFILE_FORMAT: Record<string, string> = { "1080p": "16:9", "2160p": "16:9", vertical_1080: "9:16", square_1080: "1:1" };

const FULL_REVIEW_STATEMENT =
  "I have watched the complete final film and reviewed it for visual quality, audio, continuity and content.";
/** Share of the film the player must have played before the full-film review can be confirmed (as the backend). */
const MIN_WATCHED_SHARE = 0.95;

const STATE_LABEL: Record<string, { text: string; tone: "ok" | "warn" | "bad" | "info" }> = {
  rendering: { text: "Rendering…", tone: "info" },
  render_failed: { text: "Render failed", tone: "bad" },
  qa_failed: { text: "QA failed — approval blocked", tone: "bad" },
  superseded: { text: "Older render — a newer render exists", tone: "info" },
  approval_invalidated: { text: "Approval invalidated because a newer render exists", tone: "warn" },
  film_review_running: { text: "Render completed — checking spoken lines", tone: "info" },
  awaiting_full_review: { text: "Render completed — awaiting full-film review", tone: "info" },
  ready_for_approval: { text: "Ready for approval", tone: "ok" },
  approved: { text: "Final Film Approved", tone: "ok" },
};

function clock(seconds: number) {
  const s = Math.max(0, Math.round(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function when(iso: string | null | undefined) {
  return iso ? new Date(iso).toLocaleString() : "";
}

/** Total seconds the player has actually played (union of played ranges, so re-watching does not add up). */
function playedSeconds(video: HTMLVideoElement) {
  let total = 0;
  for (let i = 0; i < video.played.length; i++) total += video.played.end(i) - video.played.start(i);
  return total;
}

/** The final film in the player; reports how much of it has really been played (player events, not clicks). */
function FilmPlayer({ src, onProgress, onUnavailable }: {
  src: string; onProgress: (played: number, duration: number) => void; onUnavailable: () => void;
}) {
  const ref = useRef<HTMLVideoElement>(null);
  const callbacks = useRef({ onProgress, onUnavailable });
  useEffect(() => { callbacks.current = { onProgress, onUnavailable }; });
  useEffect(() => {
    const video = ref.current;
    if (!video) return;
    const update = () => callbacks.current.onProgress(playedSeconds(video), Number.isFinite(video.duration) ? video.duration : 0);
    const failed = () => callbacks.current.onUnavailable();
    const events = ["timeupdate", "pause", "ended", "seeked", "loadedmetadata"];
    events.forEach((e) => video.addEventListener(e, update));
    video.addEventListener("error", failed);
    return () => {
      events.forEach((e) => video.removeEventListener(e, update));
      video.removeEventListener("error", failed);
    };
  }, [src]);
  return <video ref={ref} className="cf-ed-player" controls preload="metadata" src={src} data-testid="final-film-player" />;
}

function Step({ done, label, children, testId }: { done: boolean; label: string; children?: ReactNode; testId: string }) {
  return (
    <section className={`cf-film-step ${done ? "done" : ""}`} data-testid={testId}>
      <h4>{done ? <CheckCircle2 size={15} /> : <CircleDashed size={15} />} {label}</h4>
      {children}
    </section>
  );
}

/** One final render: QA, the three separate review activities, and the explicit approval of this exact render. */
export function FinalRenderCard({ projectId, render: r, working, refresh }: {
  projectId: number;
  render: RenderJobView;
  working: boolean;
  refresh: () => Promise<void>;
}) {
  const qa = r.output.qa;
  const review = r.output.review;
  const full = r.output.full_review;
  const sheet = r.output.contact_sheet_review;
  const approval = r.output.approval;
  const state = r.approval_state ?? (r.approved_at ? "approved" : "awaiting_full_review");
  const label = STATE_LABEL[state] ?? { text: state, tone: "info" as const };
  const current = r.is_latest_final !== false;

  const [sheetOpen, setSheetOpen] = useState(false);
  const [watched, setWatched] = useState({ played: 0, duration: r.output.duration ?? 0 });
  const [trackingUnavailable, setTrackingUnavailable] = useState(false);
  const [statement, setStatement] = useState(false);
  const [ack, setAck] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [stageResult, setStageResult] = useState("");

  const duration = watched.duration || r.output.duration || 0;
  const share = duration ? Math.min(1, watched.played / duration) : 0;
  const watchedEnough = share >= MIN_WATCHED_SHARE;
  const reviewRunning = review?.status === "running";
  const reviewIncomplete = review?.status === "interrupted" || review?.status === "failed";
  const findings = review?.findings ?? [];
  const warnings = qa?.warnings ?? [];
  const needsAck = warnings.length > 0 || findings.length > 0 || reviewIncomplete;
  const missing = [
    !qa?.passed && "Production QA must pass (no critical problems)",
    reviewRunning && "Wait for the spoken-line check to finish",
    !sheet && "Contact-sheet review",
    !full && "Full-film review",
  ].filter(Boolean) as string[];
  const canApprove = current && !r.approved_at && missing.length === 0;

  async function run(action: () => Promise<unknown>, after?: () => void) {
    setBusy(true);
    setError("");
    try {
      await action();
      after?.();
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "The action failed.");
    } finally {
      setBusy(false);
    }
  }

  async function completeStage() {
    setBusy(true);
    setError("");
    setStageResult("");
    try {
      const stages = await api.getProjectStages(projectId);
      const stage = stages.stages.find((s) => s.key === "final_export");
      if (!stage) throw new Error("This workflow has no Render & export stage.");
      if (stage.status === "not_started" || stage.status === "needs_revision") await api.updateStage(projectId, "final_export", "in_progress");
      if (stage.status !== "completed" && stage.status !== "approved") await api.updateStage(projectId, "final_export", "completed");
      const after = await api.getProjectStages(projectId);
      setStageResult(`Stage ${stage.sequence} — ${stage.label} is complete. Project progress: ${after.progress}%.`);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "The stage could not be completed.");
    } finally {
      setBusy(false);
    }
  }

  const disabled = working || busy;

  return (
    <div className={`cf-final-job ${current ? "" : "older"}`} data-testid={`final-render-${r.id}`}>
      <div className="cf-ed-job">
        <strong>Render v{r.render_version ?? "?"} · {String(r.settings.profile)} · {String(r.settings.codec)} · subtitles {String(r.settings.subtitles)}</strong>
        <span>timeline v{String(r.settings.timeline_version)} · mix v{String(r.settings.audio_mix_version)} · id {r.id.slice(0, 8)}</span>
        <span className={`cf-film-state ${label.tone}`} data-testid="approval-state">{label.text}</span>
        {(r.status === "running" || r.status === "queued") && (
          <>
            <progress max={1} value={r.progress} />
            <button className="cf-stage-btn" onClick={() => run(() => api.cancelRender(projectId, r.id))}><X size={12} /> Cancel</button>
          </>
        )}
        {(r.status === "failed" || r.status === "cancelled") && (
          <button className="cf-stage-btn" disabled={disabled} onClick={() => run(() => api.retryRender(projectId, r.id))}><RefreshCw size={12} /> Retry</button>
        )}
        {(r.status === "failed" || r.status === "cancelled" || (r.status === "succeeded" && !current && state !== "approved")) && (
          <DeleteButton items={[{ kind: "render", id: r.id }]} title="Move this film render to Trash" disabled={disabled}
            onDeleted={() => void refresh()} />
        )}
      </div>
      {r.error && <small className="cf-stage-error">{r.error.slice(0, 400)}</small>}

      {qa && (
        <>
          <p className={qa.passed ? "cf-ok" : "cf-stage-error"}>
            Production QA: {qa.passed ? "no critical problems" : "critical problems"} · {qa.critical.length} critical · {qa.warnings.length} warnings
          </p>
          <details className="cf-film-qa">
            <summary>QA checks ({qa.checks.length})</summary>
            <ul className="cf-au-qa">
              {qa.checks.map((c) => (
                <li key={c.check} className={c.passed ? "cf-ok" : qa.critical.includes(c.detail) ? "cf-stage-error" : "cf-ed-warning"}>
                  {c.passed ? "✓" : "✗"} {c.check}: {c.detail}
                </li>
              ))}
            </ul>
            {qa.recommendations.length > 0 && <ul className="cf-ed-issues">{qa.recommendations.map((t) => <li key={t}>{t}</li>)}</ul>}
            {qa.animation?.animated && (
              <p className={qa.animation.unexplained_frozen_seconds ? "cf-stage-error" : "cf-ok"}>
                Animation: {qa.animation.animated_seconds.toFixed(1)} s of {qa.animation.film_seconds.toFixed(1)} s is moving clip
                ({Math.round(qa.animation.animated_share * 100)}%), {qa.animation.unexplained_frozen_seconds.toFixed(1)} s frozen without reason.
              </p>
            )}
          </details>
        </>
      )}

      {review && (
        <div className="cf-film-review" data-testid="spoken-line-review">
          {reviewRunning && <p className="cf-muted"><LoaderCircle className="cf-spinner" size={12} /> Checking the film at every spoken line…</p>}
          {reviewIncomplete && (
            <div className="cf-film-banner warn">
              <TriangleAlert size={14} />
              <span>Spoken-line check did not finish: {review.error}</span>
              {current && !r.approved_at && (
                <button className="cf-stage-btn" disabled={disabled} onClick={() => run(() => api.rerunFilmReview(projectId, r.id))}>
                  <RefreshCw size={12} /> Run the check again
                </button>
              )}
            </div>
          )}
          {review.status === "done" && (
            <>
              <p className={findings.length ? "cf-stage-error" : "cf-ok"}>
                Spoken-line check: {findings.length ? `${findings.length} moment(s) to watch before approving`
                  : "the right person is seen speaking at every lip-synced line, with a voice that fits"}
              </p>
              {(review.lines ?? []).length > 0 && (
                <ul className="cf-au-qa">
                  {(review.lines ?? []).map((l) => (
                    <li key={l.line_key} className={l.flags.length ? "cf-stage-error" : "cf-ok"}>
                      {l.flags.length ? "✗" : "✓"} {l.at.toFixed(1)} s · {l.speaker} · {l.voice ?? "?"} sounds {l.voice_heard}
                      {l.flags.length ? ` — ${l.flags.join("; ")}` : ""}
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
        </div>
      )}

      {r.status === "succeeded" && (
        <>
          <FilmPlayer src={`${API_URL}/api/renders/${r.id}/file`}
            onProgress={(played, d) => setWatched((w) => (w.played === played && w.duration === (d || w.duration) ? w : { played, duration: d || w.duration }))}
            onUnavailable={() => setTrackingUnavailable(true)} />
          <div className="cf-dir-controls">
            <a className="text-button" href={`${API_URL}/api/renders/${r.id}/file`} download><Download size={12} /> Download MP4</a>
            <a className="text-button" href={`${API_URL}/api/renders/${r.id}/qa.md`}><Download size={12} /> QA report</a>
          </div>

          <div className="cf-film-steps">
            <Step testId="step-contact-sheet" done={!!sheet} label="1. Contact-sheet review — sampled frames and marked seconds">
              {sheet ? <p className="cf-muted">Reviewed {when(sheet.reviewed_at)}{sheet.reviewer?.account ? ` by ${sheet.reviewer.account}` : ""}.</p>
                : <p className="cf-muted">Look through one frame per second, including every marked moment. This does not count as watching the film.</p>}
              <button className="cf-stage-btn" onClick={() => setSheetOpen(!sheetOpen)}>
                <Grid3x3 size={12} /> {sheetOpen ? "Hide contact sheet" : "Open contact sheet"}
              </button>
              {sheetOpen && (
                <ContactSheet projectId={projectId} renderId={r.id} seen={!!sheet}
                  onSeen={(v) => { if (current && !r.approved_at) void run(() => api.contactSheetReview(projectId, r.id, v)); }} />
              )}
            </Step>

            <Step testId="step-full-review" done={!!full} label="2. Full-film review — the complete film, watched in the player">
              {full ? (
                <p className="cf-muted">Confirmed {when(full.confirmed_at)}{full.reviewer?.account ? ` by ${full.reviewer.account}` : ""}
                  {full.tracking === "player" ? ` · player reported ${Math.round(full.coverage * 100)}% played` : " · playback tracking unavailable"}.</p>
              ) : current && !r.approved_at ? (
                <>
                  {!trackingUnavailable ? (
                    <div className="cf-film-watch" data-testid="watch-progress">
                      <PlayCircle size={14} />
                      <span>Watched {clock(watched.played)} of {clock(duration)} ({Math.round(share * 100)}%).
                        {watchedEnough ? " You can confirm the review." : " Play the film above to the end; skipping ahead does not count."}</span>
                      <progress max={1} value={share} />
                    </div>
                  ) : (
                    <p className="cf-ed-warning">The player cannot report playback here. Watch the complete film, then confirm.</p>
                  )}
                  <label className="cf-ack">
                    <input type="checkbox" checked={statement} disabled={!watchedEnough && !trackingUnavailable}
                      onChange={(e) => setStatement(e.target.checked)} /> {FULL_REVIEW_STATEMENT}
                  </label>
                  <button className="cf-stage-btn" disabled={disabled || !statement || (!watchedEnough && !trackingUnavailable)}
                    onClick={() => run(() => api.fullReview(projectId, r.id, watched.played, trackingUnavailable ? "unavailable" : "player"))}>
                    <Check size={12} /> Confirm full-film review
                  </button>
                </>
              ) : <p className="cf-muted">Not reviewed.</p>}
            </Step>

            <Step testId="step-approval" done={!!r.approved_at && current} label="3. Final-film approval — formal acceptance of this exact render">
              {r.approved_at && approval ? (
                <div className="cf-film-banner ok" data-testid="film-approved">
                  <ShieldCheck size={16} />
                  <span><strong>{current ? "Final Film Approved" : "Approval invalidated because a newer render exists"}</strong> · render v{approval.render_version}
                    {" "}({approval.render_id.slice(0, 8)}) · {when(approval.approved_at)}{approval.reviewer?.account ? ` · by ${approval.reviewer.account}` : ""}</span>
                </div>
              ) : r.approved_at ? (
                <div className="cf-film-banner ok" data-testid="film-approved"><ShieldCheck size={16} />
                  <span><strong>Final Film Approved</strong> · {when(r.approved_at)}</span></div>
              ) : approval ? (
                <div className="cf-film-banner warn"><TriangleAlert size={14} />
                  <span>Approved {when(approval.approved_at)} as render v{approval.render_version}; a newer render now needs its own review and approval.</span></div>
              ) : current ? (
                <>
                  {missing.length > 0 && <ul className="cf-film-missing">{missing.map((m) => <li key={m}>Still needed: {m}</li>)}</ul>}
                  {needsAck && canApprove && (
                    <div className="cf-film-ack">
                      <p>Before approving, confirm these {warnings.length + findings.length + (reviewIncomplete ? 1 : 0)} finding(s):</p>
                      <ul className="cf-ed-issues">
                        {warnings.map((w) => <li key={w} className="cf-ed-warning">QA: {w}</li>)}
                        {findings.map((f) => <li key={f} className="cf-ed-warning">Spoken-line check: {f}</li>)}
                        {reviewIncomplete && <li className="cf-ed-warning">The spoken-line check did not finish; I watched every spoken line myself.</li>}
                      </ul>
                      <label className="cf-ack"><input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} /> I watched these moments and accept them</label>
                    </div>
                  )}
                  <button className="primary-button cf-film-approve" data-testid="approve-final-film"
                    disabled={disabled || !canApprove || (needsAck && !ack)}
                    onClick={() => run(() => api.approveFilm(projectId, r.id, needsAck))}>
                    <ShieldCheck size={16} /> Approve Final Film — render v{r.render_version ?? "?"}
                  </button>
                </>
              ) : <p className="cf-muted">A newer render exists; this one can no longer be approved.</p>}
              {r.approved_at && current && (
                <div className="cf-film-next">
                  <button className="cf-stage-btn primary" disabled={disabled} onClick={completeStage} data-testid="complete-stage-11">
                    <CheckCircle2 size={12} /> Complete Render &amp; export stage
                  </button>
                  {stageResult && <span className="cf-ok">{stageResult}</span>}
                </div>
              )}
            </Step>
          </div>
        </>
      )}
      {error && <div className="cf-alert" role="alert"><span>{error}</span></div>}
    </div>
  );
}

export default function FinalRenderPanel({ projectId, state, working, act }: Props) {
  const approved = state.history.find((h) => h.id === state.approved_id) ?? null;
  const format = state.latest?.id === state.approved_id ? state.latest?.content.format : undefined;
  const defaults = state.render_defaults;
  const [form, setForm] = useState({ profile: "", codec: defaults?.default_codec ?? "h264", subtitles: defaults?.default_subtitles ?? "soft",
    intro_text: "", outro_text: "", intro_seconds: 4, outro_seconds: 4 });
  const finals = state.renders.filter((r) => r.kind === "final");
  const rendering = state.renders.some((r) => r.status === "queued" || r.status === "running");
  const profiles = Object.keys(PROFILE_FORMAT).filter((p) => !format || PROFILE_FORMAT[p] === format);
  const refresh = () => act(() => Promise.resolve(), true);

  return (
    <div className="cf-ed-render" data-tutorial="final-film">
      <h2><Film size={15} /> Final film</h2>
      {!approved ? (
        <p className="cf-muted">Approve a timeline above, and an audio mix built on it in Audio Studio, to render the final film.</p>
      ) : (
        <>
          <p className="cf-muted">Renders approved timeline v{approved.version} with the approved audio mix. CPU encoding (never uses the GPU). 4K is slow on this hardware.</p>
          <div className="cf-ed-settings">
            <label>Profile
              <select value={form.profile} onChange={(e) => setForm({ ...form, profile: e.target.value })}>
                <option value="">Match the timeline format</option>
                {profiles.map((p) => <option key={p} value={p}>{p.replace("_", " ")}</option>)}
              </select>
            </label>
            <label>Codec
              <select value={form.codec} onChange={(e) => setForm({ ...form, codec: e.target.value })}>
                <option value="h264">H.264 (most compatible)</option>
                <option value="h265">H.265 (smaller files)</option>
              </select>
            </label>
            <label>Subtitles
              <select value={form.subtitles} onChange={(e) => setForm({ ...form, subtitles: e.target.value })}>
                <option value="soft">Soft (switchable track)</option>
                <option value="burned">Burned into the picture</option>
                <option value="none">None</option>
              </select>
            </label>
            <label>Intro card text <input value={form.intro_text} maxLength={200} onChange={(e) => setForm({ ...form, intro_text: e.target.value })} /></label>
            <label>Seconds <input type="number" min={1} max={15} value={form.intro_seconds} onChange={(e) => setForm({ ...form, intro_seconds: Number(e.target.value) })} /></label>
            <label>Outro card text <input value={form.outro_text} maxLength={200} onChange={(e) => setForm({ ...form, outro_text: e.target.value })} /></label>
            <label>Seconds <input type="number" min={1} max={15} value={form.outro_seconds} onChange={(e) => setForm({ ...form, outro_seconds: Number(e.target.value) })} /></label>
            <button className="primary-button" disabled={working || rendering || !state.renderer.available}
              onClick={() => act(() => api.renderFinal(projectId, approved.id, { ...form, profile: form.profile || null }), true)}><Film size={14} /> Render final film</button>
          </div>
          {finals.length === 0 && <p className="cf-muted" data-testid="awaiting-render">Awaiting render: no final film has been rendered yet.</p>}
          {finals.length > 0 && (
            <p className="cf-muted">A new render always needs its own full-film review and approval; an earlier approval never carries over.</p>
          )}
        </>
      )}

      {finals.map((r) => <FinalRenderCard key={r.id} projectId={projectId} render={r} working={working} refresh={refresh} />)}
    </div>
  );
}
