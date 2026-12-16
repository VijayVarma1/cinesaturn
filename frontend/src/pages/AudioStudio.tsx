import { useEffect, useMemo, useRef, useState } from "react";
import { AudioLines, Check, Download, LoaderCircle, Lock, LockOpen, Mic, Play, RefreshCw, Save, Scissors, ShieldAlert, Trash2, Upload, X } from "lucide-react";

import { api, API_URL } from "../api/client";
import type { AudioState, MixClip, MixContent, MixView, Project, VoiceProfileView } from "../types";
import { takeRequestedProject } from "../navigation";
import DeleteButton from "../components/DeleteDialog";

type Props = { projects: Project[]; projectsLoading: boolean; projectsError: string };

const sec = (s: number) => `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, "0")}`;
const num = (v: string) => (v === "" ? 0 : Number(v));

function VoiceRow({ profile, state, disabled, onSave }: {
  profile: VoiceProfileView; state: AudioState; disabled: boolean; onSave: (data: Partial<VoiceProfileView> & { unlock?: boolean }) => void;
}) {
  const [voices, setVoices] = useState<{ id: string; gender?: string; culture?: string }[]>([]);
  const [p, setP] = useState(profile);
  useEffect(() => {
    let cancelled = false;
    api.speechVoices(profile.model_id).then((v) => { if (!cancelled) setVoices(v); }).catch(() => { if (!cancelled) setVoices([]); });
    return () => { cancelled = true; };
  }, [profile.model_id]);
  const changed = JSON.stringify(p) !== JSON.stringify(profile);
  const model = state.models.find((m) => m.model_id === p.model_id);
  return (
    <div className={`cf-au-voice ${profile.locked ? "locked" : ""}`}>
      <strong>{profile.speaker}</strong>
      <small className="cf-au-voice-who">
        {profile.presentation && profile.presentation !== "narrator" ? `for a ${profile.presentation}` : profile.presentation === "narrator" ? "narrator" : "no character linked"}
        {profile.voice_gender ? ` · ${profile.voice_gender} voice` : ""}
        {profile.source === "user" ? " · chosen by you" : profile.voice ? " · matched to the character" : ""}
      </small>
      {profile.problem && <div className="cf-err-count">{profile.problem}</div>}
      <select value={p.model_id} disabled={disabled || profile.locked} onChange={(e) => setP({ ...p, model_id: e.target.value, voice: "" })}>
        {state.models.map((m) => <option key={m.model_id} value={m.model_id} disabled={m.health.status !== "online"}>{m.model_id} ({m.health.status})</option>)}
      </select>
      <select value={p.voice} disabled={disabled || profile.locked} onChange={(e) => setP({ ...p, voice: e.target.value })}>
        <option value="">Engine default</option>
        {voices.map((v) => <option key={v.id} value={v.id}>{v.id}{v.gender ? ` · ${v.gender}` : ""}</option>)}
      </select>
      <label>Speed <input type="number" min={0.5} max={2} step={0.05} value={p.speed} disabled={disabled || profile.locked}
        onChange={(e) => setP({ ...p, speed: num(e.target.value) })} /></label>
      <label>Volume <input type="number" min={0} max={1.5} step={0.05} value={p.volume} disabled={disabled || profile.locked}
        onChange={(e) => setP({ ...p, volume: num(e.target.value) })} /></label>
      <label title={model?.supports.pitch ? "" : "This engine does not support pitch; recorded only"}>Pitch
        <input type="number" min={-12} max={12} step={1} value={p.pitch} disabled={disabled || profile.locked || !model?.supports.pitch}
          onChange={(e) => setP({ ...p, pitch: num(e.target.value) })} /></label>
      <label>Language <input value={p.language ?? ""} maxLength={32} disabled={disabled || profile.locked}
        onChange={(e) => setP({ ...p, language: e.target.value })} /></label>
      <label>Accent <input value={p.accent ?? ""} maxLength={64} disabled={disabled || profile.locked}
        onChange={(e) => setP({ ...p, accent: e.target.value })} /></label>
      <label>Speaking style <input value={p.style ?? ""} maxLength={200} disabled={disabled || profile.locked} placeholder="e.g. slow, gravelly"
        onChange={(e) => setP({ ...p, style: e.target.value })} /></label>
      {changed && <button className="cf-stage-btn primary" disabled={disabled}
        onClick={() => onSave({ ...(p.voice !== profile.voice || p.model_id !== profile.model_id ? { model_id: p.model_id, voice: p.voice } : {}),
          speed: p.speed, volume: p.volume, pitch: p.pitch, language: p.language ?? "", accent: p.accent ?? "", style: p.style ?? "" })}><Save size={12} /> Save</button>}
      <button className="cf-stage-btn" disabled={disabled || changed}
        onClick={() => onSave(profile.locked ? { unlock: true } : { locked: true })}>
        {profile.locked ? <><LockOpen size={12} /> Unlock</> : <><Lock size={12} /> Lock voice</>}
      </button>
    </div>
  );
}

export default function AudioStudio({ projects, projectsLoading, projectsError }: Props) {
  const active = useMemo(() => projects.filter((p) => !p.archived_at), [projects]);
  const [projectId, setProjectId] = useState<number | null>(() => takeRequestedProject("audio"));
  const effectiveId = projectId ?? active[0]?.id ?? null;
  const [state, setState] = useState<AudioState | null>(null);
  const [draft, setDraft] = useState<MixContent | null>(null);
  const [error, setError] = useState("");
  const [working, setWorking] = useState(false);
  const [note, setNote] = useState("");
  const [ack, setAck] = useState<MixView | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [importForm, setImportForm] = useState({ category: "music", licence: "original", source: "" });
  const fileRef = useRef<HTMLInputElement>(null);
  const srtRef = useRef<HTMLInputElement>(null);
  const timer = useRef<number | undefined>(undefined);

  function load(next: AudioState, keepDraft = false) {
    setState(next);
    if (!keepDraft) setDraft(next.mix.latest ? structuredClone(next.mix.latest.content) : null);
    window.clearTimeout(timer.current);
    if (next.active_jobs > 0 && effectiveId !== null) {
      const id = effectiveId;
      timer.current = window.setTimeout(() => { api.audioState(id).then((s) => load(s, true)).catch(() => undefined); }, 2500);
    }
  }

  useEffect(() => {
    if (effectiveId === null) return;
    let cancelled = false;
    const pending = timer;
    api.audioState(effectiveId).then((s) => { if (!cancelled) { load(s); setError(""); } })
      .catch((err) => { if (!cancelled) setError(err instanceof Error ? err.message : "Unable to load audio."); });
    return () => { cancelled = true; window.clearTimeout(pending.current); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [effectiveId]);

  async function act(action: () => Promise<unknown>, keepDraft = false) {
    if (effectiveId === null) return;
    setWorking(true);
    setError("");
    try {
      await action();
      load(await api.audioState(effectiveId), keepDraft);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.");
    } finally {
      setWorking(false);
    }
  }

  const locked = !!state?.locked;
  const mix = state?.mix.latest ?? null;
  const dirty = !!mix && !!draft && JSON.stringify(draft) !== JSON.stringify(mix.content);
  const editable = !!mix && !locked && !working;
  const scenes = useMemo(() => [...new Set(state?.lines.map((l) => l.scene) ?? [])], [state]);
  const approvedImports = state?.imported.filter((a) => a.status === "approved") ?? [];

  function setClip(id: string, patch: Partial<MixClip>) {
    setDraft((d) => d && { ...d, clips: d.clips.map((c) => (c.id === id ? { ...c, ...patch } : c)) });
  }

  function split(c: MixClip) {
    const at = window.prompt(`Split ${c.line_key ?? c.id} at how many seconds into the clip? (0–${c.duration.toFixed(2)})`, (c.duration / 2).toFixed(2));
    const t = at === null ? NaN : Number(at);
    if (!draft || !(t > 0 && t < c.duration)) return;
    const second: MixClip = { ...c, id: `${c.id}-b`.slice(0, 40), start: +(c.start + t).toFixed(3), trim_in: +(c.trim_in + t).toFixed(3), duration: +(c.duration - t).toFixed(3), fade_in: 0 };
    setDraft({ ...draft, clips: draft.clips.flatMap((x) => (x.id === c.id ? [{ ...x, duration: +t.toFixed(3), fade_out: 0 }, second] : [x])) });
  }

  function addClip(assetId: number) {
    if (!draft) return;
    const asset = state?.imported.find((a) => a.id === assetId);
    const category = asset?.spec.category as string;
    const track = category === "sfx" ? "sfx" : category === "ambience" ? "ambience" : "music";
    setDraft({ ...draft, clips: [...draft.clips, { id: `a${Date.now().toString(36)}`, track, asset_id: assetId, asset_sha256: null, start: 0,
      trim_in: 0, duration: Math.max(0.5, Number(asset?.duration ?? 5)), gain_db: track === "sfx" ? 0 : -12, fade_in: 1, fade_out: 1,
      loop: false, line_key: null, scene: null, text: null }] });
  }

  async function doImport() {
    const f = fileRef.current?.files?.[0];
    if (!f || effectiveId === null) return;
    await act(() => api.importAudio(effectiveId, f, importForm.category, importForm.licence, importForm.source), true);
    if (fileRef.current) fileRef.current.value = "";
  }

  async function doSrt() {
    const f = srtRef.current?.files?.[0];
    if (!f || !mix || effectiveId === null) return;
    const text = await f.text();
    await act(() => api.importSubtitles(effectiveId, mix.id, text));
    if (srtRef.current) srtRef.current.value = "";
  }

  return (
    <section className="content">
      <div className="welcome-row">
        <div>
          <div className="eyebrow"><AudioLines size={15} /> AUDIO STUDIO</div>
          <h1>Audio <span>Studio</span></h1>
          <p>Narration and dialogue from the approved screenplay (exact text), music and effects with a recorded licence, a versioned mix, and subtitles.</p>
        </div>
      </div>

      {projectsError ? <div className="cf-alert" role="alert"><span>{projectsError}</span></div>
        : projectsLoading && active.length === 0 ? <div className="cf-empty-state"><LoaderCircle className="cf-spinner" size={25} /></div>
        : active.length === 0 ? <div className="cf-empty-state"><h3>No projects yet</h3></div> : (
        <>
          <div className="cf-toolbar">
            <select value={effectiveId ?? ""} onChange={(e) => { setState(null); setDraft(null); setPreview(null); setProjectId(Number(e.target.value)); }}>
              {active.map((p) => <option key={p.id} value={p.id}>{p.title} · {p.workflow_name}</option>)}
            </select>
            {state?.models.map((m) => (
              <span key={m.model_id} className={`cf-brief-pill ${m.health.status === "online" ? "complete" : "pending"}`} title={m.health.detail}>
                {m.model_id}: {m.health.status}
              </span>
            ))}
          </div>
          {error && <div className="cf-alert" role="alert"><span>{error}</span></div>}
          {locked && <div className="cf-dir-notice small"><ShieldAlert size={16} /><span>The Audio stage is in review or approved; reopen it to change audio.</span></div>}

          {!state ? <div className="cf-empty-state"><LoaderCircle className="cf-spinner" size={25} /></div>
            : state.unavailable_reason ? <p className="cf-muted-note">{state.unavailable_reason}</p> : (
            <div className="cf-dir-steps">
              <div className="cf-au-panel" data-tutorial="audio-voices">
                <h2><Mic size={16} /> Voices</h2>
                {state.profiles.length === 0 ? (
                  <button className="cf-stage-btn primary" disabled={locked || working}
                    onClick={() => act(() => api.initVoices(effectiveId!))}>Set up a voice for each speaker</button>
                ) : state.profiles.map((p) => (
                  <VoiceRow key={`${p.id}-${p.model_id}-${p.voice}-${p.locked}`} profile={p} state={state} disabled={locked || working}
                    onSave={(data) => act(() => api.updateVoice(effectiveId!, p.id, data), true)} />
                ))}
              </div>

              <div className="cf-au-panel">
                <h2>Speech lines <small>{state.approved_lines}/{state.lines.length} approved</small></h2>
                <div className="cf-dir-controls">
                  <button className="primary-button" disabled={locked || working || state.active_jobs > 0}
                    onClick={() => act(() => api.generateSpeech(effectiveId!, "missing"), true)}>
                    <Mic size={15} /> Generate missing lines
                  </button>
                  {state.active_jobs > 0 && <span className="cf-muted"><LoaderCircle className="cf-spinner" size={14} /> Generating {state.active_jobs} line(s)…</span>}
                </div>
                {scenes.map((scene) => (
                  <div key={scene} className="cf-au-scene">
                    <h3>Scene {scene}</h3>
                    {state.lines.filter((l) => l.scene === scene).map((l) => (
                      <div key={l.key} className={`cf-au-line ${l.approved_asset_id ? "approved" : ""}`}>
                        <div className="cf-au-text">
                          <strong>{l.speaker}{l.parenthetical ? ` (${l.parenthetical})` : ""}</strong>
                          <p>{l.text}</p>
                          {l.job?.status === "failed" && <small className="cf-stage-error">{l.job.error}</small>}
                        </div>
                        <div className="cf-au-takes">
                          {l.takes.map((t) => (
                            <div key={t.id} className={`cf-au-take ${t.status}`}>
                              <audio controls preload="none" src={`${API_URL}/api/assets/${t.id}/file`} />
                              <small>take {t.variant + 1} · {t.duration?.toFixed(1)} s · {String(t.generation.voice ?? "")}
                                {t.spec.pitch_hz ? ` · sounds ${String(t.spec.voice_heard)} (${Number(t.spec.pitch_hz).toFixed(0)} Hz)` : ""}</small>
                              <span className={`cf-brief-pill ${t.status === "approved" ? "approved" : t.status === "rejected" ? "pending" : ""}`}>{t.status}</span>
                              {t.voice_studio?.outdated && <span className="cf-brief-pill pending" title="The Voice Studio profile changed after this take was made. It is not regenerated automatically.">
                                {t.voice_studio.profile_deleted ? "voice deleted" : "possibly outdated voice"}</span>}
                              {!locked && t.status !== "approved" && <button className="cf-stage-btn primary" disabled={working}
                                onClick={() => act(() => api.reviewAsset(t.id, "approve"), true)}><Check size={11} /> Approve</button>}
                              {!locked && t.status !== "rejected" && <button className="cf-stage-btn" disabled={working}
                                onClick={() => act(() => api.reviewAsset(t.id, "reject"), true)}><X size={11} /> Reject</button>}
                              {!locked && t.status !== "approved" && <DeleteButton items={[{ kind: "asset", id: t.id }]}
                                title="Move this take to Trash" onDeleted={() => act(async () => undefined, true)} />}
                            </div>
                          ))}
                          {l.takes.length > 0 && !locked && (
                            <button className="cf-stage-btn" disabled={working || state.active_jobs > 0}
                              onClick={() => act(() => api.generateSpeech(effectiveId!, "selected", [l.key]), true)}><RefreshCw size={11} /> New take</button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                ))}
              </div>

              <div className="cf-au-panel">
                <h2><Upload size={16} /> Music, ambience &amp; effects</h2>
                <p className="cf-muted">Import only audio you have the right to use. The licence basis is recorded with the file and cannot be skipped.</p>
                <div className="cf-dir-controls">
                  <input ref={fileRef} type="file" accept=".wav,.mp3,.flac,.ogg,.m4a,.aac" disabled={locked} />
                  <select value={importForm.category} onChange={(e) => setImportForm({ ...importForm, category: e.target.value })}>
                    {state.categories.map((c) => <option key={c} value={c}>{c}</option>)}
                  </select>
                  <select value={importForm.licence} onChange={(e) => setImportForm({ ...importForm, licence: e.target.value })}>
                    {Object.entries(state.licences).map(([k, v]) => <option key={k} value={k} title={v}>{k.replace("_", " ")}</option>)}
                  </select>
                  <input className="cf-ed-note" placeholder="Source and licence (required for licensed / public domain)" value={importForm.source}
                    onChange={(e) => setImportForm({ ...importForm, source: e.target.value })} />
                  <button className="cf-stage-btn primary" disabled={locked || working} onClick={doImport}><Upload size={12} /> Import</button>
                </div>
                {state.imported.map((a) => (
                  <div key={a.id} className={`cf-au-take ${a.status}`}>
                    <audio controls preload="none" src={`${API_URL}/api/assets/${a.id}/file`} />
                    <small>{String(a.spec.original_filename)} · {String(a.spec.category)} · {String(a.spec.licence)} · {a.duration?.toFixed(1)} s</small>
                    <span className={`cf-brief-pill ${a.status === "approved" ? "approved" : a.status === "rejected" ? "pending" : ""}`}>{a.status}</span>
                    {!locked && a.status !== "approved" && <button className="cf-stage-btn primary" disabled={working} onClick={() => act(() => api.reviewAsset(a.id, "approve"), true)}><Check size={11} /> Approve</button>}
                    {!locked && a.status !== "rejected" && <button className="cf-stage-btn" disabled={working} onClick={() => act(() => api.reviewAsset(a.id, "reject"), true)}><X size={11} /> Reject</button>}
                    {!locked && a.status !== "approved" && <DeleteButton items={[{ kind: "asset", id: a.id }]}
                      title="Move this imported audio to Trash" onDeleted={() => act(async () => undefined, true)} />}
                  </div>
                ))}
              </div>

              <div className="cf-au-panel">
                <h2><AudioLines size={16} /> Mix</h2>
                <div className="cf-dir-controls">
                  <button className={mix ? "cf-stage-btn" : "primary-button"} disabled={locked || working}
                    onClick={() => act(() => api.generateMix(effectiveId!))}>{mix ? "Generate new mix" : "Generate mix from approved lines"}</button>
                  {mix && <button className="cf-stage-btn" disabled={!editable || dirty} onClick={() => act(() => api.refreshMixSpeech(effectiveId!, mix.id))}><RefreshCw size={12} /> Use latest approved takes</button>}
                </div>
                {mix && draft && (
                  <>
                    <div className="cf-ed-summary">
                      <strong>v{mix.version}</strong>
                      <span className={`cf-brief-pill ${mix.status === "approved" ? "approved" : ""}`}>{mix.status}</span>
                      <span>timeline v{mix.timeline_version} · {sec(mix.validation.duration)}</span>
                      {mix.validation.errors.length > 0 && <span className="cf-err-count">{mix.validation.errors.length} blocking</span>}
                      {mix.validation.warnings.length > 0 && <span className="cf-warn-count">{mix.validation.warnings.length} warnings</span>}
                      {dirty && <span className="cf-warn-count">Unsaved changes</span>}
                    </div>
                    {(mix.validation.errors.length > 0 || mix.validation.warnings.length > 0) && (
                      <ul className="cf-ed-issues">
                        {mix.validation.errors.slice(0, 12).map((e) => <li key={e} className="cf-stage-error">{e}</li>)}
                        {mix.validation.errors.length > 12 && <li className="cf-stage-error">…and {mix.validation.errors.length - 12} more</li>}
                        {mix.validation.warnings.map((w) => <li key={w} className="cf-ed-warning">{w}</li>)}
                      </ul>
                    )}

                    <div className="cf-au-tracks">
                      {state.mix.tracks.map((t) => (
                        <div key={t} className="cf-au-track">
                          <strong>{t}</strong>
                          <label>dB <input type="number" min={-40} max={12} step={1} value={draft.tracks[t].volume_db} disabled={!editable}
                            onChange={(e) => setDraft({ ...draft, tracks: { ...draft.tracks, [t]: { ...draft.tracks[t], volume_db: num(e.target.value) } } })} /></label>
                          <label><input type="checkbox" checked={draft.tracks[t].mute} disabled={!editable}
                            onChange={(e) => setDraft({ ...draft, tracks: { ...draft.tracks, [t]: { ...draft.tracks[t], mute: e.target.checked } } })} /> Mute</label>
                          <label><input type="checkbox" checked={draft.tracks[t].solo} disabled={!editable}
                            onChange={(e) => setDraft({ ...draft, tracks: { ...draft.tracks, [t]: { ...draft.tracks[t], solo: e.target.checked } } })} /> Solo</label>
                          <small>{draft.clips.filter((c) => c.track === t).length} clips</small>
                        </div>
                      ))}
                      <div className="cf-au-track">
                        <label><input type="checkbox" checked={draft.ducking_enabled} disabled={!editable}
                          onChange={(e) => setDraft({ ...draft, ducking_enabled: e.target.checked })} /> Duck music &amp; ambience under speech</label>
                        <label>by dB <input type="number" min={0} max={30} step={1} value={draft.ducking_db} disabled={!editable}
                          onChange={(e) => setDraft({ ...draft, ducking_db: num(e.target.value) })} /></label>
                      </div>
                    </div>

                    {approvedImports.length > 0 && (
                      <div className="cf-dir-controls">
                        <select id="cf-add-clip" defaultValue="" disabled={!editable}>
                          <option value="" disabled>Add approved music / effect…</option>
                          {approvedImports.map((a) => <option key={a.id} value={a.id}>{String(a.spec.original_filename)} ({String(a.spec.category)})</option>)}
                        </select>
                        <button className="cf-stage-btn" disabled={!editable} onClick={() => {
                          const v = (document.getElementById("cf-add-clip") as HTMLSelectElement | null)?.value;
                          if (v) addClip(Number(v));
                        }}>Add to mix</button>
                      </div>
                    )}

                    <table className="cf-au-table">
                      <thead><tr><th>Track</th><th>Clip</th><th>Start</th><th>Trim in</th><th>Length</th><th>Gain dB</th><th>Fade in/out</th><th>Loop</th><th /></tr></thead>
                      <tbody>
                        {[...draft.clips].sort((a, b) => a.start - b.start).map((c) => (
                          <tr key={c.id}>
                            <td>{c.track}</td>
                            <td title={c.text ?? ""}>{c.line_key ?? c.id}{!c.asset_id && <span className="cf-stage-error"> · no audio</span>}</td>
                            <td><input type="number" step={0.05} min={0} value={c.start} disabled={!editable} onChange={(e) => setClip(c.id, { start: num(e.target.value) })} /></td>
                            <td><input type="number" step={0.05} min={0} value={c.trim_in} disabled={!editable} onChange={(e) => setClip(c.id, { trim_in: num(e.target.value) })} /></td>
                            <td><input type="number" step={0.05} min={0.05} value={c.duration} disabled={!editable} onChange={(e) => setClip(c.id, { duration: num(e.target.value) })} /></td>
                            <td><input type="number" step={1} min={-40} max={12} value={c.gain_db} disabled={!editable} onChange={(e) => setClip(c.id, { gain_db: num(e.target.value) })} /></td>
                            <td><input type="number" step={0.1} min={0} value={c.fade_in} disabled={!editable} onChange={(e) => setClip(c.id, { fade_in: num(e.target.value) })} />
                              <input type="number" step={0.1} min={0} value={c.fade_out} disabled={!editable} onChange={(e) => setClip(c.id, { fade_out: num(e.target.value) })} /></td>
                            <td><input type="checkbox" checked={c.loop} disabled={!editable} onChange={(e) => setClip(c.id, { loop: e.target.checked })} /></td>
                            <td>
                              <button className="icon-button" aria-label="Split clip" disabled={!editable} onClick={() => split(c)}><Scissors size={13} /></button>
                              <button className="icon-button" aria-label="Remove clip" disabled={!editable} onClick={() => setDraft({ ...draft, clips: draft.clips.filter((x) => x.id !== c.id) })}><Trash2 size={13} /></button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>

                    <details className="cf-ed-history" open={false}>
                      <summary>Subtitles ({draft.subtitles.length})</summary>
                      <div className="cf-dir-controls">
                        <a className="text-button" href={`${API_URL}/api/projects/${effectiveId}/audio/mix/${mix.id}/subtitles.srt`}><Download size={12} /> SRT</a>
                        <a className="text-button" href={`${API_URL}/api/projects/${effectiveId}/audio/mix/${mix.id}/subtitles.vtt`}><Download size={12} /> WebVTT</a>
                        <input ref={srtRef} type="file" accept=".srt" disabled={!editable || dirty} />
                        <button className="cf-stage-btn" disabled={!editable || dirty} onClick={doSrt}>Import SRT (e.g. translation)</button>
                      </div>
                      <table className="cf-au-table">
                        <thead><tr><th>Start</th><th>End</th><th>Text</th></tr></thead>
                        <tbody>
                          {draft.subtitles.map((s, i) => (
                            <tr key={s.id}>
                              <td><input type="number" step={0.05} value={s.start} disabled={!editable}
                                onChange={(e) => setDraft({ ...draft, subtitles: draft.subtitles.map((x, k) => (k === i ? { ...x, start: num(e.target.value) } : x)) })} /></td>
                              <td><input type="number" step={0.05} value={s.end} disabled={!editable}
                                onChange={(e) => setDraft({ ...draft, subtitles: draft.subtitles.map((x, k) => (k === i ? { ...x, end: num(e.target.value) } : x)) })} /></td>
                              <td><textarea rows={2} value={s.text} disabled={!editable}
                                onChange={(e) => setDraft({ ...draft, subtitles: draft.subtitles.map((x, k) => (k === i ? { ...x, text: e.target.value } : x)) })} /></td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </details>

                    <div className="cf-ed-actions">
                      <input className="cf-ed-note" placeholder="What changed? (saved with the version)" value={note} disabled={!editable} onChange={(e) => setNote(e.target.value)} />
                      <button className="cf-cancel-button" disabled={!dirty || working} onClick={() => setDraft(structuredClone(mix.content))}>Discard</button>
                      <button className="primary-button" disabled={!dirty || !editable}
                        onClick={() => act(async () => { await api.saveMix(effectiveId!, mix.id, draft, note); setNote(""); })}><Save size={15} /> Save as v{mix.version + 1}</button>
                      <button className="cf-stage-btn" disabled={dirty || working || mix.validation.errors.length > 0}
                        onClick={() => act(() => api.renderMix(effectiveId!, mix.id))}><Play size={13} /> Render mix</button>
                      <button className="cf-stage-btn primary" disabled={dirty || !editable || mix.status !== "draft" || !mix.render_current || mix.validation.errors.length > 0 || (mix.render.qa?.errors.length ?? 0) > 0}
                        title={!mix.render_current ? "Render and listen to this version first" : undefined}
                        onClick={() => ((mix.validation.warnings.length + (mix.render.qa?.warnings.length ?? 0)) ? setAck(mix) : act(() => api.approveMix(effectiveId!, mix.id, false)))}>
                        <Check size={13} /> Approve mix
                      </button>
                    </div>

                    {mix.render.relative_path && (
                      <div className="cf-ed-render">
                        <h2>Rendered mix {mix.render_current ? "" : "(older version — render again)"}</h2>
                        <audio controls src={`${API_URL}/api/audio/mix/${mix.id}/file?h=${mix.render.sha256?.slice(0, 8)}`} />
                        <ul className="cf-au-qa">
                          {mix.render.qa?.checks.map((c) => <li key={c.check} className={c.passed ? "cf-ok" : "cf-stage-error"}>{c.passed ? "✓" : "✗"} {c.check}: {c.detail}</li>)}
                        </ul>
                        <div className="cf-dir-controls">
                          <button className="cf-stage-btn" disabled={working} onClick={() => act(async () => {
                            const job = await api.previewWithAudio(effectiveId!, mix.id);
                            setPreview(`${API_URL}/api/renders/${job.id}/file`);
                          }, true)}><Play size={13} /> Preview with picture &amp; subtitles</button>
                          <small className="cf-muted">Uses the latest whole-film preview from Editing Studio.</small>
                        </div>
                        {preview && <video className="cf-ed-player" controls src={preview} />}
                      </div>
                    )}
                  </>
                )}
              </div>
            </div>
          )}
        </>
      )}

      {ack && (
        <div className="cf-modal-backdrop" onMouseDown={() => setAck(null)}>
          <div className="cf-modal" onMouseDown={(e) => e.stopPropagation()} role="dialog" aria-label="Approve mix with warnings">
            <h2>Approve mix v{ack.version} with warnings?</h2>
            <ul className="cf-ed-issues">{[...ack.validation.warnings, ...(ack.render.qa?.warnings ?? [])].map((w) => <li key={w} className="cf-ed-warning">{w}</li>)}</ul>
            <div className="cf-ed-actions">
              <button className="cf-cancel-button" onClick={() => setAck(null)}>Cancel</button>
              <button className="primary-button" disabled={working} onClick={() => { act(() => api.approveMix(effectiveId!, ack.id, true)); setAck(null); }}>I have listened and reviewed — approve</button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
