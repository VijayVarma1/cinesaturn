import { useState } from "react";
import { Check, Download, Film, Grid3x3, LoaderCircle, RefreshCw, X } from "lucide-react";

import { api, API_URL } from "../api/client";
import type { EditingState, RenderJobView } from "../types";
import ContactSheet from "./ContactSheet";

type Props = {
  projectId: number;
  state: EditingState;
  working: boolean;
  act: (action: () => Promise<unknown>, keepDraft?: boolean) => Promise<void>;
};

const PROFILE_FORMAT: Record<string, string> = { "1080p": "16:9", "2160p": "16:9", vertical_1080: "9:16", square_1080: "1:1" };

export default function FinalRenderPanel({ projectId, state, working, act }: Props) {
  const approved = state.history.find((h) => h.id === state.approved_id) ?? null;
  const format = state.latest?.id === state.approved_id ? state.latest?.content.format : undefined;
  const defaults = state.render_defaults;
  const [form, setForm] = useState({ profile: "", codec: defaults?.default_codec ?? "h264", subtitles: defaults?.default_subtitles ?? "soft",
    intro_text: "", outro_text: "", intro_seconds: 4, outro_seconds: 4 });
  const [ack, setAck] = useState<RenderJobView | null>(null);
  const [sheetOpen, setSheetOpen] = useState<Record<string, boolean>>({});
  const [sheetSeen, setSheetSeen] = useState<Record<string, boolean>>({});
  const finals = state.renders.filter((r) => r.kind === "final");
  const rendering = state.renders.some((r) => r.status === "queued" || r.status === "running");
  const profiles = Object.keys(PROFILE_FORMAT).filter((p) => !format || PROFILE_FORMAT[p] === format);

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
        </>
      )}

      {finals.map((r) => {
        const qa = r.output.qa;
        return (
          <div key={r.id} className="cf-final-job">
            <div className="cf-ed-job">
              <strong>{String(r.settings.profile)} · {String(r.settings.codec)} · subtitles {String(r.settings.subtitles)}</strong>
              <span>timeline v{String(r.settings.timeline_version)} · mix v{String(r.settings.audio_mix_version)}</span>
              <span className={`cf-brief-pill ${r.status === "succeeded" ? "approved" : r.status === "failed" ? "pending" : ""}`}>{r.status}</span>
              {r.approved_at && <span className="cf-brief-pill approved"><Check size={11} /> Approved {new Date(r.approved_at).toLocaleString()}</span>}
              {(r.status === "running" || r.status === "queued") && (
                <>
                  <progress max={1} value={r.progress} />
                  <button className="cf-stage-btn" onClick={() => act(() => api.cancelRender(projectId, r.id), true)}><X size={12} /> Cancel</button>
                </>
              )}
              {(r.status === "failed" || r.status === "cancelled") && (
                <button className="cf-stage-btn" disabled={working || rendering} onClick={() => act(() => api.retryRender(projectId, r.id), true)}><RefreshCw size={12} /> Retry</button>
              )}
            </div>
            {r.error && <small className="cf-stage-error">{r.error.slice(0, 400)}</small>}
            {qa && (
              <>
                <p className={qa.passed ? "cf-ok" : "cf-stage-error"}>
                  Production QA: {qa.passed ? "no critical problems" : "critical problems"} · {qa.critical.length} critical · {qa.warnings.length} warnings
                </p>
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
                    Animation: {qa.animation.animated_seconds.toFixed(1)} s of {qa.animation.film_seconds.toFixed(1)} s is
                    moving clip ({Math.round(qa.animation.animated_share * 100)}%), {qa.animation.camera_motion_seconds.toFixed(1)} s
                    still with camera movement, {qa.animation.intentional_hold_seconds.toFixed(1)} s intentional hold,
                    {" "}{qa.animation.unexplained_frozen_seconds.toFixed(1)} s frozen without reason
                    {qa.animation.frozen.length > 0 && ` (${qa.animation.frozen.map((f) => `${f.from.toFixed(1)}–${f.to.toFixed(1)} s`).join(", ")})`}.
                  </p>
                )}
              </>
            )}
            {r.output.review?.status === "running" && <p className="cf-muted"><LoaderCircle className="cf-spinner" size={12} /> Checking the film at every spoken line…</p>}
            {r.output.review?.status === "done" && (
              <div className="cf-film-review">
                <p className={(r.output.review.findings ?? []).length ? "cf-stage-error" : "cf-ok"}>
                  Film review: {(r.output.review.findings ?? []).length
                    ? `${r.output.review.findings!.length} moment(s) to watch before approving`
                    : `the right person is seen speaking at every lip-synced line, with a voice that fits`}
                </p>
                <ul className="cf-au-qa">
                  {(r.output.review.lines ?? []).map((l) => (
                    <li key={l.line_key} className={l.flags.length ? "cf-stage-error" : "cf-ok"}>
                      {l.flags.length ? "✗" : "✓"} {l.at.toFixed(1)} s · {l.speaker}
                      {l.expected_presentation ? ` (${l.expected_presentation})` : ""} · {l.voice ?? "?"} sounds {l.voice_heard}
                      {l.pitch_hz ? ` (${l.pitch_hz.toFixed(0)} Hz)` : ""}{l.flags.length ? ` — ${l.flags.join("; ")}` : ""}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {r.status === "succeeded" && (
              <>
                <video className="cf-ed-player" controls src={`${API_URL}/api/renders/${r.id}/file`} />
                <div className="cf-dir-controls">
                  <a className="text-button" href={`${API_URL}/api/renders/${r.id}/file`} download><Download size={12} /> Download MP4</a>
                  <a className="text-button" href={`${API_URL}/api/renders/${r.id}/qa.md`}><Download size={12} /> QA report</a>
                  <button className="cf-stage-btn" onClick={() => setSheetOpen({ ...sheetOpen, [r.id]: !sheetOpen[r.id] })}>
                    <Grid3x3 size={12} /> {sheetOpen[r.id] ? "Hide contact sheet" : "Contact sheet"}
                  </button>
                  {!r.approved_at && qa?.passed && r.output.review?.status !== "running" && (
                    <button className="cf-stage-btn primary" disabled={working || !sheetSeen[r.id]}
                      title={sheetSeen[r.id] ? "" : "Open the contact sheet and confirm you looked through it first"}
                      onClick={() => (qa.warnings.length || (r.output.review?.findings ?? []).length ? setAck(r)
                        : act(() => api.approveFilm(projectId, r.id, false, true), true))}>
                      <Check size={12} /> I watched it — approve final film
                    </button>
                  )}
                </div>
                {!r.approved_at && !sheetSeen[r.id] && !sheetOpen[r.id] && (
                  <small className="cf-muted">Before approving: open the contact sheet and look through every second.</small>
                )}
                {sheetOpen[r.id] && (
                  <ContactSheet projectId={projectId} renderId={r.id} seen={!!sheetSeen[r.id]}
                    onSeen={(v) => setSheetSeen({ ...sheetSeen, [r.id]: v })} />
                )}
              </>
            )}
          </div>
        );
      })}

      {ack && (
        <div className="cf-modal-backdrop" onMouseDown={() => setAck(null)}>
          <div className="cf-modal" onMouseDown={(e) => e.stopPropagation()} role="dialog" aria-label="Approve film with warnings">
            <h2>Approve the final film with {(ack.output.qa?.warnings.length ?? 0) + (ack.output.review?.findings?.length ?? 0)} finding(s)?</h2>
            <ul className="cf-ed-issues">{ack.output.qa?.warnings.map((w) => <li key={w} className="cf-ed-warning">{w}</li>)}
              {(ack.output.review?.findings ?? []).map((w) => <li key={w} className="cf-ed-warning">Film review: {w}</li>)}</ul>
            <div className="cf-ed-actions">
              <button className="cf-cancel-button" onClick={() => setAck(null)}>Cancel</button>
              <button className="primary-button" disabled={working} onClick={() => { act(() => api.approveFilm(projectId, ack.id, true, true), true); setAck(null); }}>I watched it and accept these — approve</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
