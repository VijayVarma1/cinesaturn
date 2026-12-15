import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AlertTriangle, BookOpen, Check, Cpu, Download, FileAudio, Library, LoaderCircle, Mic, Pause, Play, Plus,
  RefreshCw, RotateCcw, Save, ShieldCheck, Square, Trash2, Upload, UserRound, Wand2, X } from "lucide-react";

import type { Project } from "../types";
import { voiceApi } from "../api/voice";
import { tokenValue } from "../theme/theme";
import { piperApi, type PiperVoice } from "../api/piper";
import type { GenerationView, LanguageRow, RecordingView, SegmentView, TrainerScripts, VoiceProfileDetail,
  VoiceProfileSummary, VoiceRuntimeStatus } from "../api/voice";

type Tab = "profiles" | "clone" | "trainer" | "tts" | "library" | "runtime";
const TABS: { id: Tab; label: string }[] = [
  { id: "profiles", label: "Voice Profiles" }, { id: "clone", label: "Quick Voice Clone" },
  { id: "trainer", label: "Guided Voice Trainer" }, { id: "tts", label: "Text-to-Voice" },
  { id: "library", label: "Audio Library" }, { id: "runtime", label: "Model & Runtime" },
];
const BASE_LANGS: Record<string, string> = { en: "English", hi: "Hindi", gu: "Gujarati" };
const msg = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong.");
const secs = (s: number) => `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, "0")}`;

function LangBadge({ row }: { row?: LanguageRow }) {
  if (!row) return <span className="cf-vs-badge muted">not validated</span>;
  return <span className={`cf-vs-badge ${row.status}`} title={row.notes || ""}>{row.status}</span>;
}

function Notice({ error, info }: { error?: string; info?: string }) {
  if (error) return <div className="cf-vs-error" role="alert"><AlertTriangle size={14} /> {error}</div>;
  if (info) return <div className="cf-vs-info" role="status">{info}</div>;
  return null;
}

// ------------------------------------------------------------------ consent

function ConsentForm({ profile, offered, onDone }: { profile: VoiceProfileSummary; offered: Record<string, LanguageRow>; onDone: () => void }) {
  const langs = useMemo(() => Array.from(new Set([...Object.keys(BASE_LANGS), ...Object.keys(offered)])), [offered]);
  const [f, setF] = useState({ relationship: "self", recorded_by: "", statement: "", method: "typed_attestation",
    clone: true, generate: true, languages: [profile.default_language], uses: ["internal_training"], confirm: false });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const toggle = (list: string[], v: string) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);
  async function submit() {
    setBusy(true); setError("");
    try {
      await voiceApi.addConsent(profile.id, { speaker_name: profile.speaker_name, relationship: f.relationship, recorded_by: f.recorded_by,
        statement: f.statement, method: f.method, confirm: f.confirm,
        scope: { clone: f.clone, generate: f.generate, languages: f.languages, uses: f.uses } });
      onDone();
    } catch (e) { setError(msg(e)); } finally { setBusy(false); }
  }
  return (
    <div className="cf-vs-card" aria-label="Consent record">
      <h3><ShieldCheck size={15} /> Consent of {profile.speaker_name}</h3>
      <p className="cf-vs-help">Uploading audio does not authorise anything. Record who agreed, to what, and in which languages.
        The voice cannot be cloned or used until this is recorded, and stops working the moment it is revoked.</p>
      <label>Speaker is
        <select value={f.relationship} onChange={(e) => setF({ ...f, relationship: e.target.value })}>
          <option value="self">me (my own voice)</option><option value="authorised">another person who authorised me</option>
        </select></label>
      <label>Recorded by (your name)<input value={f.recorded_by} onChange={(e) => setF({ ...f, recorded_by: e.target.value })} maxLength={120} /></label>
      <label>Consent statement (in the speaker's words, at least 40 characters)
        <textarea rows={3} value={f.statement} maxLength={4000} onChange={(e) => setF({ ...f, statement: e.target.value })}
          placeholder={`I, ${profile.speaker_name}, agree that my recorded voice may be used to ...`} /></label>
      <label>How it was given
        <select value={f.method} onChange={(e) => setF({ ...f, method: e.target.value })}>
          <option value="typed_attestation">typed statement</option><option value="signed_document">signed document (kept separately)</option>
          <option value="recorded_statement">recorded spoken statement</option>
        </select></label>
      <fieldset><legend>Allowed</legend>
        <label className="inline"><input type="checkbox" checked={f.clone} onChange={() => setF({ ...f, clone: !f.clone })} /> prepare voice references (cloning)</label>
        <label className="inline"><input type="checkbox" checked={f.generate} onChange={() => setF({ ...f, generate: !f.generate })} /> generate speech</label>
      </fieldset>
      <fieldset><legend>Languages</legend>
        {langs.map((l) => <label className="inline" key={l}><input type="checkbox" checked={f.languages.includes(l)}
          onChange={() => setF({ ...f, languages: toggle(f.languages, l) })} /> {offered[l]?.name ?? BASE_LANGS[l] ?? l}</label>)}
      </fieldset>
      <fieldset><legend>Uses</legend>
        {["personal", "internal_training", "corporate", "public_release", "commercial"].map((u) =>
          <label className="inline" key={u}><input type="checkbox" checked={f.uses.includes(u)} onChange={() => setF({ ...f, uses: toggle(f.uses, u) })} /> {u.replace("_", " ")}</label>)}
      </fieldset>
      <label className="inline"><input type="checkbox" checked={f.confirm} onChange={() => setF({ ...f, confirm: !f.confirm })} />
        {" "}I confirm {profile.speaker_name} gave this consent and the voice will not be used to deceive or impersonate.</label>
      <Notice error={error} />
      <button className="cf-stage-btn primary" disabled={busy} onClick={submit}><ShieldCheck size={12} /> Record consent</button>
    </div>
  );
}

// ------------------------------------------------------------------ recorder

function useMicrophones() {
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const refresh = useCallback(async () => {
    if (!navigator.mediaDevices?.enumerateDevices) return;
    const all = await navigator.mediaDevices.enumerateDevices();
    setDevices(all.filter((d) => d.kind === "audioinput"));
  }, []);
  useEffect(() => {
    const md = navigator.mediaDevices;
    if (!md?.enumerateDevices) return;
    const list = () => md.enumerateDevices().then((all) => setDevices(all.filter((d) => d.kind === "audioinput"))).catch(() => undefined);
    list();
    md.addEventListener?.("devicechange", list);          // a microphone plugged in or removed
    return () => md.removeEventListener?.("devicechange", list);
  }, []);
  return { devices, refresh };
}

function micError(e: unknown): string {
  const name = e instanceof DOMException ? e.name : "";
  if (name === "NotAllowedError" || name === "SecurityError")
    return "Microphone access was refused. Allow it when Cinesaturn asks, and check Windows Settings → Privacy & security → Microphone (\"Let desktop apps access your microphone\").";
  if (name === "NotFoundError" || name === "OverconstrainedError") return "No microphone was found (or the chosen one was disconnected). Connect one and choose it again.";
  if (name === "NotReadableError") return "The microphone is in use by another program or could not be opened. Close the other program and try again.";
  return `Microphone not available: ${msg(e)}`;
}

export function Recorder({ onTake, maxSeconds = 30, busy = false }: { onTake: (blob: Blob) => void | Promise<unknown>; maxSeconds?: number; busy?: boolean }) {
  const { devices, refresh } = useMicrophones();
  const [deviceId, setDeviceId] = useState("");
  const [state, setState] = useState<"idle" | "recording" | "paused" | "done">("idle");
  const [level, setLevel] = useState(0);
  const [elapsed, setElapsed] = useState(0);
  const [blob, setBlob] = useState<Blob | null>(null);
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  const rec = useRef<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);
  const stream = useRef<MediaStream | null>(null);
  const raf = useRef<number>(0);
  const tick = useRef<number | undefined>(undefined);
  const canvas = useRef<HTMLCanvasElement>(null);

  const cleanup = () => {
    cancelAnimationFrame(raf.current); window.clearInterval(tick.current);
    stream.current?.getTracks().forEach((t) => t.stop()); stream.current = null;
  };
  useEffect(() => () => { cleanup(); if (url) URL.revokeObjectURL(url); }, [url]);

  async function start() {
    setError("");
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError("This window cannot record audio. Upload a recording instead.");
      return;
    }
    if (url) URL.revokeObjectURL(url);
    setUrl(""); setBlob(null);
    try {
      const s = await navigator.mediaDevices.getUserMedia({ audio: { deviceId: deviceId ? { exact: deviceId } : undefined,
        echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
      stream.current = s;
      refresh().catch(() => undefined);
      const ctx = new AudioContext();
      const an = ctx.createAnalyser(); an.fftSize = 1024;
      ctx.createMediaStreamSource(s).connect(an);
      const buf = new Float32Array(an.fftSize);
      const loop = () => { an.getFloatTimeDomainData(buf); let peak = 0; for (const v of buf) peak = Math.max(peak, Math.abs(v)); setLevel(peak); raf.current = requestAnimationFrame(loop); };
      loop();
      chunks.current = [];
      const r = new MediaRecorder(s);
      r.ondataavailable = (e) => { if (e.data.size) chunks.current.push(e.data); };
      r.onstop = () => {
        const b = new Blob(chunks.current, { type: r.mimeType || "audio/webm" });
        setBlob(b); const u = URL.createObjectURL(b); setUrl(u); setState("done"); cleanup(); ctx.close().catch(() => undefined);
        drawWave(b).catch(() => undefined);
      };
      rec.current = r; r.start(250); setElapsed(0); setState("recording");
      tick.current = window.setInterval(() => setElapsed((x) => {
        if (x + 0.1 >= maxSeconds && r.state !== "inactive") r.stop();
        return r.state === "paused" ? x : x + 0.1;
      }), 100);
    } catch (e) { setError(micError(e)); cleanup(); setState(blob ? "done" : "idle"); }
  }
  async function drawWave(b: Blob) {
    const c = canvas.current; if (!c) return;
    const ctx = new AudioContext();
    const data = (await ctx.decodeAudioData(await b.arrayBuffer())).getChannelData(0);
    const g = c.getContext("2d"); if (!g) return;
    g.clearRect(0, 0, c.width, c.height); g.fillStyle = tokenValue("accent-border", "#8b7cf6");
    const step = Math.max(1, Math.floor(data.length / c.width));
    for (let x = 0; x < c.width; x++) { let m = 0; for (let i = 0; i < step; i++) m = Math.max(m, Math.abs(data[x * step + i] ?? 0)); g.fillRect(x, (1 - m) * c.height / 2, 1, Math.max(1, m * c.height)); }
    ctx.close().catch(() => undefined);
  }
  const clipping = level > 0.98;
  return (
    <div className="cf-vs-recorder" aria-label="Microphone recorder">
      <label>Microphone
        <select value={deviceId} onChange={(e) => setDeviceId(e.target.value)} disabled={state === "recording" || state === "paused"}>
          <option value="">System default</option>
          {devices.map((d, i) => <option key={d.deviceId || i} value={d.deviceId}>{d.label || `Microphone ${i + 1}`}</option>)}
        </select></label>
      <div className="cf-vs-meter" role="meter" aria-label="Input level" aria-valuemin={0} aria-valuemax={1} aria-valuenow={Number(level.toFixed(2))}>
        <div style={{ width: `${Math.min(100, level * 100)}%` }} className={clipping ? "clip" : level < 0.05 && state === "recording" ? "low" : ""} />
      </div>
      <span className="cf-vs-timer" aria-live="polite">{state === "recording" ? "Recording" : state === "paused" ? "Paused" : state === "done" ? "Recorded" : "Ready"} · {elapsed.toFixed(1)} s / {maxSeconds} s{clipping ? " · too loud" : ""}</span>
      <div className="cf-vs-row">
        {(state === "idle" || state === "done") && <button className="cf-stage-btn primary" onClick={start}><Mic size={12} /> {state === "done" ? "Re-record" : "Record"}</button>}
        {state === "recording" && <button className="cf-stage-btn" onClick={() => { rec.current?.pause(); setState("paused"); }}><Pause size={12} /> Pause</button>}
        {state === "paused" && <button className="cf-stage-btn" onClick={() => { rec.current?.resume(); setState("recording"); }}><Play size={12} /> Resume</button>}
        {(state === "recording" || state === "paused") && <button className="cf-stage-btn" onClick={() => rec.current?.stop()}><Square size={12} /> Stop</button>}
        {state === "done" && blob && <button className="cf-stage-btn primary" disabled={busy} onClick={() => {
          setError("");
          Promise.resolve(onTake(blob)).catch((e) => setError(`Could not save the take (it is kept here; try again): ${msg(e)}`));
        }}><Upload size={12} /> Use this take</button>}
      </div>
      <canvas ref={canvas} width={480} height={60} className="cf-vs-wave" aria-label="Recorded waveform" />
      {url && <audio controls src={url} />}
      <Notice error={error} />
    </div>
  );
}

// ------------------------------------------------------------------ recordings / references

function RecordingRow({ p, r, onChange, canTranscribe }: { p: VoiceProfileDetail; r: RecordingView; onChange: () => void; canTranscribe: boolean }) {
  const [text, setText] = useState(r.transcript);
  const [error, setError] = useState("");
  const m = r.checks.measures ?? {};
  async function run(fn: () => Promise<unknown>) { setError(""); try { await fn(); onChange(); } catch (e) { setError(msg(e)); } }
  return (
    <div className={`cf-vs-rec ${r.status}`}>
      <div className="cf-vs-row">
        <strong>{r.name}</strong><span className={`cf-vs-badge ${r.status}`}>{r.status}</span>
        <small>{BASE_LANGS[r.language] ?? r.language} · {r.seconds.toFixed(1)} s · {r.sample_rate} Hz · {r.source}{r.prompt_id ? ` · ${r.prompt_id}` : ""}</small>
      </div>
      <audio controls preload="none" src={voiceApi.recordingUrl(p.id, r.id)} />
      <small className="cf-vs-measures">level {m.rms_dbfs ?? "?"} dBFS · peak {m.peak_dbfs ?? "?"} dBFS · noise floor {m.noise_floor_dbfs ?? "?"} dBFS ·
        signal/noise ~{m.snr_estimate_db ?? "?"} dB · speech {Math.round((m.speech_ratio ?? 0) * 100)}% · clipping {((m.clipped_fraction ?? 0) * 100).toFixed(2)}%</small>
      {!!r.checks.reasons?.length && <ul className="cf-vs-reasons">{r.checks.reasons.map((x) => <li key={x}>{x}</li>)}</ul>}
      <label>Exact transcript ({r.transcript_source})
        <textarea rows={2} value={text} onChange={(e) => setText(e.target.value)} lang={r.language} /></label>
      <div className="cf-vs-row">
        <button className="cf-stage-btn" disabled={text === r.transcript} onClick={() => run(() => voiceApi.setTranscript(p.id, r.id, text))}><Save size={12} /> Save transcript</button>
        {canTranscribe && <button className="cf-stage-btn" onClick={() => run(async () => { const t = await voiceApi.transcribe(p.id, r.id); setText(t.text); })}>
          <Wand2 size={12} /> Draft transcript (local)</button>}
        <button className="cf-stage-btn" onClick={() => { if (window.confirm("Remove this recording? Its files are kept in the profile's Versions folder.")) run(() => voiceApi.removeRecording(p.id, r.id)); }}><Trash2 size={12} /> Remove</button>
      </div>
      <Notice error={error} />
    </div>
  );
}

function ProfileDetail({ id, status, onChanged }: { id: number; status: VoiceRuntimeStatus | null; onChanged: () => void }) {
  const [p, setP] = useState<VoiceProfileDetail | null>(null);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const [folder, setFolder] = useState("");
  const [confirmName, setConfirmName] = useState("");
  const [upload, setUpload] = useState({ language: "en", transcript: "", style: "neutral" });
  const fileRef = useRef<HTMLInputElement>(null);
  const load = useCallback(() => voiceApi.profile(id).then((x) => { setP(x); setError(""); }).catch((e) => setError(msg(e))), [id]);
  useEffect(() => { load(); }, [load]);
  async function run(fn: () => Promise<unknown>, ok?: string) {
    setError(""); setInfo("");
    try { await fn(); await load(); onChanged(); if (ok) setInfo(ok); } catch (e) { setError(msg(e)); }
  }
  if (!p) return <div className="cf-vs-card">{error ? <Notice error={error} /> : <LoaderCircle className="spin" size={16} />}</div>;
  const active = p.consent?.state === "active";
  const langs = Object.keys(p.coverage);
  return (
    <div className="cf-vs-card">
      <h3><UserRound size={15} /> {p.name} <small>{p.speaker_name} · v{p.version} · {p.status}</small></h3>
      {p.description && <p className="cf-vs-help">{p.description}</p>}
      <Notice error={error} info={info} />
      {!active ? <ConsentForm profile={p} offered={status?.languages ?? {}} onDone={() => run(async () => undefined, "Consent recorded.")} /> : (
        <div className="cf-vs-consent">
          <ShieldCheck size={14} /> Consent active · {p.consent!.relationship === "self" ? "own voice" : "authorised by the speaker"} ·
          {" "}{p.consent!.scope.clone ? "cloning" : ""}{p.consent!.scope.generate ? " + generation" : ""} · languages {p.consent!.scope.languages.join(", ")}
          <button className="cf-stage-btn" onClick={() => { const r = window.prompt("Reason for revoking (optional)"); if (r !== null) run(() => voiceApi.revokeConsent(p.id, p.consent!.id, r), "Consent revoked: the voice is blocked."); }}>
            <X size={12} /> Revoke</button>
        </div>)}
      <h4>Language coverage</h4>
      <table className="cf-vs-table"><thead><tr><th>Language</th><th>Recordings</th><th>Usable</th><th>Seconds</th><th>Reference</th><th /></tr></thead>
        <tbody>{langs.length === 0 ? <tr><td colSpan={6}>No recordings yet.</td></tr> : langs.map((l) => {
          const c = p.coverage[l];
          return <tr key={l}><td>{BASE_LANGS[l] ?? l} <LangBadge row={status?.languages[l]} /></td><td>{c.recordings}</td><td>{c.usable}</td><td>{c.seconds}</td>
            <td>{c.reference ? <><audio controls preload="none" src={voiceApi.referenceUrl(p.id, l)} /> {c.reference.seconds.toFixed(1)} s (v{c.reference.version})</> : "—"}</td>
            <td><button className="cf-stage-btn" disabled={!active || !c.usable} title={!active ? "Record consent first" : ""}
              onClick={() => run(() => voiceApi.prepareReference(p.id, l), `Reference prepared for ${BASE_LANGS[l] ?? l}. (Reference conditioning — no model is trained.)`)}>
              <RefreshCw size={12} /> Prepare reference</button></td></tr>;
        })}</tbody></table>
      <h4>Add a recording</h4>
      <div className="cf-vs-row">
        <label>Language<select value={upload.language} onChange={(e) => setUpload({ ...upload, language: e.target.value })}>
          {Object.entries(BASE_LANGS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label>Style<select value={upload.style} onChange={(e) => setUpload({ ...upload, style: e.target.value })}>
          {["neutral", "conversational", "narration", "formal", "energetic", "calm", "questions", "emotional"].map((s) => <option key={s}>{s}</option>)}</select></label>
        <label className="grow">Exact transcript<input value={upload.transcript} lang={upload.language} onChange={(e) => setUpload({ ...upload, transcript: e.target.value })} /></label>
        <input ref={fileRef} type="file" accept=".wav,.mp3,.flac,.ogg,.m4a,.webm" hidden onChange={(e) => {
          const f = e.target.files?.[0]; if (f) run(() => voiceApi.uploadRecording(p.id, f, f.name, { ...upload, source: "upload" }), "Recording added. Check the results below.");
          e.target.value = ""; }} />
        <button className="cf-stage-btn primary" onClick={() => fileRef.current?.click()}><Upload size={12} /> Upload audio</button>
      </div>
      <h4>Recordings ({p.recordings.length})</h4>
      {p.recordings.map((r) => <RecordingRow key={r.id} p={p} r={r} onChange={() => { load(); onChanged(); }} canTranscribe={!!status?.transcription} />)}
      <h4>Export, restore, delete</h4>
      <div className="cf-vs-row">
        <label className="grow">Folder on this computer<input value={folder} onChange={(e) => setFolder(e.target.value)} placeholder="e.g. G:\Backups\Voices" /></label>
        <button className="cf-stage-btn" disabled={!folder} onClick={() => run(async () => { const r = await voiceApi.exportProfile(p.id, folder); setInfo(`Exported to ${r.path}`); })}><Download size={12} /> Export profile</button>
      </div>
      <div className="cf-vs-row">
        <label className="grow">Type the profile name to delete it<input value={confirmName} onChange={(e) => setConfirmName(e.target.value)} /></label>
        <button className="cf-stage-btn danger" disabled={confirmName !== p.name}
          onClick={() => run(() => voiceApi.deleteProfile(p.id, confirmName), "Profile deleted.")}><Trash2 size={12} /> Delete profile</button>
      </div>
      <small className="cf-vs-help">Deleting removes this profile's recordings and references. Projects, other profiles and audio already saved to projects are not touched.</small>
    </div>
  );
}

function ProfilesPanel({ profiles, status, selected, onSelect, reload }: { profiles: VoiceProfileSummary[]; status: VoiceRuntimeStatus | null;
  selected: number | null; onSelect: (id: number) => void; reload: () => void }) {
  const [f, setF] = useState({ name: "", speaker_name: "", description: "", default_language: "en" });
  const [restorePath, setRestorePath] = useState("");
  const [error, setError] = useState("");
  async function create() {
    setError("");
    try { const p = await voiceApi.createProfile(f); setF({ name: "", speaker_name: "", description: "", default_language: "en" }); reload(); onSelect(p.id); }
    catch (e) { setError(msg(e)); }
  }
  return (
    <div className="cf-vs-split">
      <div className="cf-vs-list">
        <h3>Profiles ({profiles.length})</h3>
        {profiles.length === 0 && <p className="cf-vs-help">No voice profiles yet. Create one for each authorised speaker.</p>}
        {profiles.map((p) => (
          <button key={p.id} className={`cf-vs-item ${selected === p.id ? "active" : ""}`} onClick={() => onSelect(p.id)}>
            <strong>{p.name}</strong><small>{p.speaker_name} · {p.status}{p.consent?.state === "active" ? " · consent ✓" : " · no consent"}</small>
          </button>))}
        <div className="cf-vs-card">
          <h4><Plus size={13} /> New profile</h4>
          <label>Profile name<input value={f.name} maxLength={120} onChange={(e) => setF({ ...f, name: e.target.value })} /></label>
          <label>Speaker's name<input value={f.speaker_name} maxLength={120} onChange={(e) => setF({ ...f, speaker_name: e.target.value })} /></label>
          <label>Description<input value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></label>
          <label>Main language<select value={f.default_language} onChange={(e) => setF({ ...f, default_language: e.target.value })}>
            {Object.entries(BASE_LANGS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <Notice error={error} />
          <button className="cf-stage-btn primary" disabled={!f.name || !f.speaker_name} onClick={create}><Plus size={12} /> Create</button>
        </div>
        <div className="cf-vs-card">
          <h4>Restore a profile package</h4>
          <input value={restorePath} onChange={(e) => setRestorePath(e.target.value)} placeholder="Full path of a .cfvoice.zip" />
          <button className="cf-stage-btn" disabled={!restorePath} onClick={() => voiceApi.restoreProfile(restorePath).then((p) => { reload(); onSelect(p.id); }).catch((e) => setError(msg(e)))}>Restore</button>
        </div>
      </div>
      <div className="cf-vs-detail">{selected ? <ProfileDetail id={selected} status={status} onChanged={reload} /> : <p className="cf-vs-help">Select a profile.</p>}</div>
    </div>
  );
}

// ------------------------------------------------------------------ quick clone

function QuickClone({ profiles, status, reload, goTts }: { profiles: VoiceProfileSummary[]; status: VoiceRuntimeStatus | null; reload: () => void; goTts: (id: number) => void }) {
  const [pid, setPid] = useState<number | null>(null);
  const [p, setP] = useState<VoiceProfileDetail | null>(null);
  const [lang, setLang] = useState("en");
  const [transcript, setTranscript] = useState("");
  const [rec, setRec] = useState<RecordingView | null>(null);
  const [preview, setPreview] = useState<GenerationView | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const load = useCallback(() => { if (pid) voiceApi.profile(pid).then(setP).catch((e) => setError(msg(e))); }, [pid]);
  useEffect(() => { load(); }, [load]);
  async function run(fn: () => Promise<void>) { setBusy(true); setError(""); try { await fn(); } catch (e) { setError(msg(e)); } finally { setBusy(false); load(); reload(); } }
  const consentOk = p?.consent?.state === "active";
  const hasRef = !!p?.coverage[lang]?.reference;
  useEffect(() => {
    if (!preview || preview.status === "ready" || preview.status === "failed" || preview.status === "cancelled") return;
    const t = window.setTimeout(() => voiceApi.generation(preview.id).then(setPreview).catch(() => undefined), 1500);
    return () => window.clearTimeout(t);
  }, [preview]);
  const sample: Record<string, string> = { en: "This is a short preview of the prepared voice.", hi: "यह तैयार की गई आवाज़ का एक छोटा सा नमूना है।", gu: "આ તૈયાર કરેલા અવાજનો એક નાનો નમૂનો છે." };
  return (
    <div className="cf-vs-steps">
      <p className="cf-vs-help">Quick Voice Clone prepares a reference clip (3–15 s of clear speech with its exact transcript). The engine
        is conditioned on it when generating; no model is trained.</p>
      <ol>
        <li><strong>Profile</strong> <select value={pid ?? ""} onChange={(e) => { setPid(Number(e.target.value) || null); setRec(null); setPreview(null); }}>
          <option value="">Choose…</option>{profiles.map((x) => <option key={x.id} value={x.id}>{x.name} ({x.speaker_name})</option>)}</select>
          {profiles.length === 0 && <small> Create a profile under Voice Profiles first.</small>}</li>
        {p && <li><strong>Consent</strong> {consentOk ? <span className="cf-vs-badge supported">active</span> : <ConsentForm profile={p} offered={status?.languages ?? {}} onDone={load} />}</li>}
        {p && consentOk && <li><strong>Recording</strong>
          <div className="cf-vs-row">
            <select value={lang} onChange={(e) => setLang(e.target.value)}>{Object.entries(BASE_LANGS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
            <input className="grow" value={transcript} lang={lang} onChange={(e) => setTranscript(e.target.value)} placeholder="Exact words spoken in the clip" />
            <input ref={fileRef} type="file" hidden accept=".wav,.mp3,.flac,.ogg,.m4a,.webm" onChange={(e) => {
              const f = e.target.files?.[0]; e.target.value = "";
              if (f) run(async () => setRec(await voiceApi.uploadRecording(p.id, f, f.name, { language: lang, transcript, source: "upload" }))); }} />
            <button className="cf-stage-btn primary" disabled={busy} onClick={() => fileRef.current?.click()}><Upload size={12} /> Upload</button>
          </div>
          <Recorder maxSeconds={15} busy={busy} onTake={(b) => run(async () => setRec(await voiceApi.uploadRecording(p.id, b, "microphone.webm", { language: lang, transcript, source: "microphone" })))} />
        </li>}
        {rec && p && <li><strong>Checks</strong> <RecordingRow p={p} r={rec} onChange={load} canTranscribe={!!status?.transcription} /></li>}
        {rec && p && <li><strong>Reference</strong> <button className="cf-stage-btn primary" disabled={busy || rec.status === "rejected"}
          onClick={() => run(async () => { await voiceApi.prepareReference(p.id, lang, rec.id); })}>Prepare reference</button> {hasRef && <span className="cf-vs-badge supported">ready</span>}</li>}
        {hasRef && p && <li><strong>Preview</strong> <button className="cf-stage-btn" disabled={busy || !status?.languages[lang]}
          title={!status?.languages[lang] ? "No validated engine for this language" : ""}
          onClick={() => run(async () => setPreview(await voiceApi.generate({ profile_id: p.id, text: sample[lang], language: lang, title: "Preview" })))}>
          <Play size={12} /> Generate preview</button>
          {preview && <span> {preview.status}{preview.status === "ready" && <audio controls src={voiceApi.audioUrl(preview.id)} />}{preview.error && <small> {preview.error}</small>}</span>}</li>}
        {hasRef && p && <li><strong>Saved</strong> The profile is stored. <button className="cf-stage-btn" onClick={() => goTts(p.id)}>Open Text-to-Voice</button></li>}
      </ol>
      <Notice error={error} />
    </div>
  );
}

// ------------------------------------------------------------------ trainer

function Trainer({ profiles, reload }: { profiles: VoiceProfileSummary[]; reload: () => void }) {
  const [pid, setPid] = useState<number | null>(null);
  const [p, setP] = useState<VoiceProfileDetail | null>(null);
  const [lang, setLang] = useState("en");
  const [scripts, setScripts] = useState<TrainerScripts | null>(null);
  const [current, setCurrent] = useState<string | null>(null);
  const [last, setLast] = useState<RecordingView | null>(null);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  useEffect(() => { voiceApi.trainerScripts().then(setScripts).catch((e) => setError(msg(e))); }, []);
  const load = useCallback(() => { if (pid) voiceApi.profile(pid).then(setP).catch((e) => setError(msg(e))); }, [pid]);
  useEffect(() => { load(); }, [load]);
  const prompts = scripts?.prompts.filter((x) => x.language === lang) ?? [];
  const done = new Set(p?.trainer.recorded_prompt_ids ?? []);
  const prompt = prompts.find((x) => x.id === current) ?? prompts.find((x) => !done.has(x.id)) ?? prompts[0];
  const prog = p?.trainer.languages[lang];
  return (
    <div className="cf-vs-trainer">
      <p className="cf-vs-help">The trainer collects clean, transcribed recordings across 14 speaking categories so a good reference can be
        prepared in every language. It does not train or fine-tune a model; the recordings are kept as a dataset a future fine-tuning engine could use.</p>
      <div className="cf-vs-row">
        <label>Profile<select value={pid ?? ""} onChange={(e) => setPid(Number(e.target.value) || null)}>
          <option value="">Choose…</option>{profiles.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
        <label>Language<select value={lang} onChange={(e) => { setLang(e.target.value); setCurrent(null); }}>
          {Object.entries(BASE_LANGS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        {prog && <span className="cf-vs-progress">{prog.recorded}/{prog.prompts} prompts · {prog.seconds} s · {prog.level}</span>}
      </div>
      {p && p.consent?.state !== "active" && <div className="cf-vs-info">Record the speaker's consent (Voice Profiles) before recording.</div>}
      {p && p.consent?.state === "active" && prompt && (
        <div className="cf-vs-card">
          <h4>{scripts?.categories.find((c) => c.id === prompt.category)?.label} <small>{prompt.id}{done.has(prompt.id) ? " · recorded" : ""}</small></h4>
          <p className="cf-vs-script" lang={lang}>{prompt.text}</p>
          <Recorder maxSeconds={20} onTake={(b) => voiceApi.uploadRecording(p.id, b, `${prompt.id}.webm`, { language: lang, source: "trainer",
            prompt_id: prompt.id, style: prompt.style }).then((r) => { setLast(r); load(); reload(); })} />
          {last && <RecordingRow p={p} r={last} onChange={load} canTranscribe={false} />}
          <Notice info={info} />
          <div className="cf-vs-row cf-vs-prompts">
            {prompts.map((x) => <button key={x.id} className={`cf-vs-chip ${done.has(x.id) ? "done" : ""} ${x.id === prompt.id ? "active" : ""}`}
              onClick={() => { setCurrent(x.id); setLast(null); }} title={x.text}>{done.has(x.id) && <Check size={10} />} {x.category}</button>)}
          </div>
          {!!prog?.missing_categories.length && <small>Missing categories: {prog.missing_categories.join(", ")}</small>}
          <div className="cf-vs-row">
            <button className="cf-stage-btn" disabled={!p.coverage[lang]?.usable} onClick={() => voiceApi.prepareReference(p.id, lang)
              .then(() => { setInfo(`Reference prepared for ${BASE_LANGS[lang]} from the best recording (reference conditioning — no model is trained).`); load(); reload(); })
              .catch((e) => setError(msg(e)))}><RefreshCw size={12} /> Prepare {BASE_LANGS[lang]} reference from these recordings</button>
            {p.coverage[lang]?.reference && <span className="cf-vs-badge supported">reference ready</span>}
          </div>
        </div>)}
      <Notice error={error} />
    </div>
  );
}

// ------------------------------------------------------------------ text to voice

function SegmentRow({ g, s, onChanged }: { g: GenerationView; s: SegmentView; onChanged: (x: GenerationView) => void }) {
  const [edit, setEdit] = useState<string | null>(null);
  const [error, setError] = useState("");
  const busy = g.status === "queued" || g.status === "generating";
  return (
    <div className={`cf-vs-seg ${s.status}`}>
      <span className="cf-vs-seg-n">{s.i + 1}</span>
      <div className="grow">
        {edit === null ? <p lang={g.language}>{s.text}</p> : <textarea rows={2} value={edit} onChange={(e) => setEdit(e.target.value)} lang={g.language} />}
        <small>{s.status}{s.seconds ? ` · ${s.seconds.toFixed(1)} s` : ""}{s.takes.length > 1 ? ` · take ${s.current_take}/${s.takes.length}` : ""}
          {s.flags?.length ? ` · ${s.flags.join("; ")}` : ""}{s.error ? ` · ${s.error}` : ""}</small>
      </div>
      {s.status === "done" && <audio controls preload="none" src={voiceApi.segmentUrl(g.id, s.i, s.current_take)} />}
      {edit === null ? <button className="cf-stage-btn" disabled={busy} onClick={() => setEdit(s.text)}>Edit</button> :
        <button className="cf-stage-btn" onClick={() => setEdit(null)}>Cancel</button>}
      <button className="cf-stage-btn" disabled={busy} onClick={() => voiceApi.regenerateSegment(g.id, s.i, edit ?? undefined)
        .then((x) => { setEdit(null); onChanged(x); }).catch((e) => setError(msg(e)))}><RotateCcw size={12} /> Regenerate</button>
      <Notice error={error} />
    </div>
  );
}

function ProfileTextToVoice({ profiles, status, projects, initialProfile }: { profiles: VoiceProfileSummary[]; status: VoiceRuntimeStatus | null; projects: Project[]; initialProfile: number | null }) {
  const ready = profiles.filter((p) => p.status === "ready");
  const [pid, setPid] = useState<number | null>(initialProfile);
  const profile = ready.find((p) => p.id === pid) ?? null;
  const offered = status?.languages ?? {};
  const allowed = profile?.consent?.scope.languages ?? [];
  const langs = Object.keys(offered).filter((l) => allowed.includes("*") || allowed.includes(l));
  const [lang, setLang] = useState("");
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [rules, setRules] = useState<{ from: string; to: string }[]>([]);
  const [seed, setSeed] = useState("");
  const [counts, setCounts] = useState<{ characters: number; words: number; sentences: number } | null>(null);
  const [preview, setPreview] = useState<SegmentView[]>([]);
  const [g, setG] = useState<GenerationView | null>(null);
  const [folder, setFolder] = useState("");
  const [fmt, setFmt] = useState<"wav" | "mp3">("wav");
  const [project, setProject] = useState<number | "">("");
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const [history, setHistory] = useState<GenerationView[]>([]);
  const effLang = langs.includes(lang) ? lang : langs[0] ?? "";
  useEffect(() => { if (pid) voiceApi.library({ profile_id: pid, sort: "newest" }).then((h) => setHistory(h.slice(0, 8))).catch(() => undefined); }, [pid, g?.status]);
  const hasText = !!text.trim() && !!effLang;
  useEffect(() => {
    if (!hasText) return;
    const t = window.setTimeout(() => voiceApi.previewSegments(text, effLang).then((r) => { setCounts(r.counts); setPreview(r.segments); }).catch(() => undefined), 400);
    return () => window.clearTimeout(t);
  }, [text, effLang, hasText]);
  useEffect(() => {
    if (!g || !["queued", "generating"].includes(g.status)) return;
    const t = window.setTimeout(() => voiceApi.generation(g.id).then(setG).catch(() => undefined), 1500);
    return () => window.clearTimeout(t);
  }, [g]);
  async function detect() { const d = await voiceApi.detectLanguage(text); if (d.language && langs.includes(d.language)) setLang(d.language); setInfo(d.note || (d.mixed ? "Mixed scripts detected (code-switching)." : "")); }
  async function go() {
    setError(""); setInfo("");
    try { setG(await voiceApi.generate({ profile_id: pid, text, language: effLang, title, pronunciations: rules.filter((r) => r.from && r.to),
      settings: seed ? { seed: Number(seed) } : {} })); } catch (e) { setError(msg(e)); }
  }
  const row = offered[effLang];
  return (
    <div className="cf-vs-tts">
      {ready.length === 0 && <div className="cf-vs-info">No ready voice yet: a profile needs an active consent and a prepared reference.</div>}
      <div className="cf-vs-row">
        <label>Voice<select value={pid ?? ""} onChange={(e) => setPid(Number(e.target.value) || null)}>
          <option value="">Choose…</option>{ready.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.speaker_name})</option>)}</select></label>
        <label>Language<select value={effLang} onChange={(e) => setLang(e.target.value)} disabled={!profile}>
          {langs.length === 0 && <option value="">none validated for this consent</option>}
          {langs.map((l) => <option key={l} value={l}>{offered[l].name} ({offered[l].status})</option>)}</select></label>
        {row && <LangBadge row={row} />}
        {profile && effLang && !profile.coverage[effLang]?.reference && <small className="cf-vs-warn">Cross-language: the voice has no {offered[effLang]?.name} reference; identity may drift.</small>}
        <label className="grow">Title<input value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} /></label>
      </div>
      <textarea className="cf-vs-script-input" rows={8} value={text} lang={effLang} maxLength={20000} onChange={(e) => setText(e.target.value)}
        placeholder="Type or paste the script. Long scripts are split into sentences and stitched in order." aria-label="Script" />
      <div className="cf-vs-row">
        {hasText && counts && <small>{counts.characters} characters · {counts.words} words · {counts.sentences} sentences · {preview.length} segments</small>}
        <button className="cf-stage-btn" disabled={!text} onClick={() => detect().catch(() => undefined)}>Detect language</button>
      </div>
      <details><summary>Pronunciation corrections ({rules.length})</summary>
        {rules.map((r, i) => <div className="cf-vs-row" key={i}>
          <input value={r.from} placeholder="written" onChange={(e) => setRules(rules.map((x, j) => (j === i ? { ...x, from: e.target.value } : x)))} />
          <input value={r.to} placeholder="say it as" onChange={(e) => setRules(rules.map((x, j) => (j === i ? { ...x, to: e.target.value } : x)))} />
          <button className="cf-stage-btn" onClick={() => setRules(rules.filter((_, j) => j !== i))}><X size={12} /></button></div>)}
        <button className="cf-stage-btn" onClick={() => setRules([...rules, { from: "", to: "" }])}><Plus size={12} /> Add</button>
      </details>
      <details><summary>Delivery controls</summary>
        <div className="cf-vs-row">
          <label>Seed (same seed, same take) <span className="cf-vs-badge supported">supported</span><input value={seed} inputMode="numeric" onChange={(e) => setSeed(e.target.value.replace(/\D/g, ""))} /></label>
          <span>Speed <span className="cf-vs-badge unsupported">unavailable</span></span>
          <span>Emotion / style <span className="cf-vs-badge unsupported">unavailable</span></span>
        </div>
        <small className="cf-vs-help">Only controls the installed engine actually supports are offered. Style follows the reference recording.</small>
      </details>
      <div className="cf-vs-row">
        <button className="cf-stage-btn primary" disabled={!profile || !effLang || !text.trim() || (!!g && ["queued", "generating"].includes(g.status))} onClick={go}>
          <Play size={12} /> Generate</button>
        {g && ["queued", "generating"].includes(g.status) && <button className="cf-stage-btn" onClick={() => voiceApi.cancel(g.id).then(setG)}><Square size={12} /> Cancel</button>}
        {g && ["failed", "cancelled"].includes(g.status) && <button className="cf-stage-btn" onClick={() => voiceApi.retry(g.id).then(setG).catch((e) => setError(msg(e)))}><RefreshCw size={12} /> Retry</button>}
      </div>
      <Notice error={error} info={info} />
      {g && (
        <div className="cf-vs-card">
          <h4>{g.title} <small>{g.status} · {g.progress.done}/{g.progress.total} segments · {g.engine_id} · {g.language_name}{g.outdated ? " · voice changed since" : ""}</small></h4>
          {(g.status === "queued" || g.status === "generating") && <progress max={g.progress.total} value={g.progress.done} aria-label="Generation progress" />}
          {g.error && <div className="cf-vs-error">{g.error}</div>}
          {g.has_audio && <audio controls src={`${voiceApi.audioUrl(g.id)}?t=${g.checks.take ?? 0}`} />}
          {g.has_audio && <small>{secs(g.duration_s)}{g.checks.flags?.length ? ` · check: ${g.checks.flags.join("; ")}` : ""}</small>}
          {g.segments.map((s) => <SegmentRow key={s.i} g={g} s={s} onChanged={setG} />)}
          {g.status === "ready" && <div className="cf-vs-row">
            <input className="grow" value={folder} onChange={(e) => setFolder(e.target.value)} placeholder="Export folder, e.g. G:\Exports" />
            <select value={fmt} onChange={(e) => setFmt(e.target.value as "wav" | "mp3")}><option value="wav">WAV</option><option value="mp3">MP3</option></select>
            <button className="cf-stage-btn" disabled={!folder} onClick={() => voiceApi.exportAudio(g.id, { folder, format: fmt }).then((r) => setInfo(`Saved ${r.path}`)).catch((e) => setError(msg(e)))}><Download size={12} /> Export</button>
            <select value={project} onChange={(e) => setProject(Number(e.target.value) || "")}><option value="">Project…</option>
              {projects.filter((x) => !x.archived_at).map((x) => <option key={x.id} value={x.id}>{x.title}</option>)}</select>
            <button className="cf-stage-btn" disabled={!project} onClick={() => voiceApi.saveToProject(g.id, Number(project)).then(() => setInfo("Saved to the project's audio (Audio Studio, Editing Studio).")).catch((e) => setError(msg(e)))}><Save size={12} /> Save to project</button>
          </div>}
        </div>)}
      {history.length > 0 && <div className="cf-vs-card"><h4>History</h4>
        {history.map((h) => <button key={h.id} className="cf-vs-item" onClick={() => setG(h)}><strong>{h.title}</strong><small>{h.status} · {h.language_name} · {secs(h.duration_s)}</small></button>)}</div>}
    </div>
  );
}

// ------------------------------------------------------------------ text-to-voice: engine choice

function TextToVoice(props: { profiles: VoiceProfileSummary[]; status: VoiceRuntimeStatus | null; projects: Project[]; initialProfile: number | null }) {
  const [engine, setEngine] = useState<"profile" | "piper">("profile");
  return (
    <div>
      <div className="cf-vs-row" role="radiogroup" aria-label="Speech engine" data-testid="tts-engine">
        <label className="cf-vs-engine"><input type="radio" name="tts-engine" checked={engine === "profile"} onChange={() => setEngine("profile")} />
          <span><strong>Voice profile</strong> <small>Maya 2 Native · an authorised person's voice (voice cloning, consent required, NVIDIA GPU)</small></span></label>
        <label className="cf-vs-engine"><input type="radio" name="tts-engine" checked={engine === "piper"} onChange={() => setEngine("piper")} />
          <span><strong>Piper</strong> <small>standard pre-trained voices · not cloning · offline on the CPU</small></span></label>
      </div>
      {engine === "profile" ? <ProfileTextToVoice {...props} /> : <PiperTextToVoice projects={props.projects} />}
    </div>
  );
}

function PiperTextToVoice({ projects }: { projects: Project[] }) {
  const [voices, setVoices] = useState<PiperVoice[] | null>(null);
  const [key, setKey] = useState("");
  const [speaker, setSpeaker] = useState("");
  const [speed, setSpeed] = useState(1);
  const [variation, setVariation] = useState<number | null>(null);
  const [rhythm, setRhythm] = useState<number | null>(null);
  const [volume, setVolume] = useState(1);
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [g, setG] = useState<GenerationView | null>(null);
  const [folder, setFolder] = useState("");
  const [fmt, setFmt] = useState<"wav" | "mp3">("wav");
  const [project, setProject] = useState<number | "">("");
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  useEffect(() => { piperApi.status().then((s) => setVoices(s.voices.filter((v) => v.selectable))).catch((e) => setError(msg(e))); }, []);
  const v = voices?.find((x) => x.key === key) ?? voices?.[0] ?? null;
  useEffect(() => {
    if (!g || !["queued", "generating"].includes(g.status)) return;
    const t = window.setTimeout(() => voiceApi.generation(g.id).then(setG).catch(() => undefined), 1500);
    return () => window.clearTimeout(t);
  }, [g]);
  async function go() {
    if (!v) return;
    setError(""); setInfo("");
    const settings: Record<string, unknown> = { piper_voice: v.key, speed, volume };
    if (variation !== null) settings.noise_scale = variation;
    if (rhythm !== null) settings.noise_w_scale = rhythm;
    if (speaker) settings.speaker = speaker;
    try { setG(await voiceApi.generate({ engine_id: "piper", text, language: v.language_family, title, settings })); } catch (e) { setError(msg(e)); }
  }
  const perf = (g?.checks as { performance?: { real_time_factor?: number | null; wall_s?: number; peak_ram_mb?: number | null } } | undefined)?.performance;
  if (voices === null) return <LoaderCircle className="cf-spinner" size={16} />;
  return (
    <div className="cf-vs-tts" data-testid="piper-tts">
      {voices.length === 0 && <div className="cf-vs-info">No validated Piper voice yet. Install the Piper runtime and a voice in Settings → Piper text-to-speech.</div>}
      <div className="cf-vs-row">
        <label>Piper voice<select aria-label="Piper voice" value={v?.key ?? ""} onChange={(e) => { setKey(e.target.value); setSpeaker(""); }}>
          {voices.map((x) => <option key={x.key} value={x.key}>{x.name} · {x.language_name} ({x.country}) · {x.quality}</option>)}</select></label>
        {v && <span className="cf-vs-badge supported">{v.language_name} · {v.language_code}</span>}
        {v && v.speakers > 1 && <label>Speaker<select aria-label="Piper speaker" value={speaker} onChange={(e) => setSpeaker(e.target.value)}>
          <option value="">Default</option>{Object.keys(v.speaker_id_map ?? {}).map((s) => <option key={s} value={s}>{s}</option>)}</select></label>}
        <label className="grow">Title<input value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} /></label>
      </div>
      {v && <small className="cf-vs-help">Licence: {v.licence?.id ?? "not recognised - read the model card"}{v.licence?.commercial_use === false ? " · not for commercial use" : ""}. Write the text in the voice's language ({v.language_name}).</small>}
      <textarea className="cf-vs-script-input" rows={8} value={text} maxLength={20000} onChange={(e) => setText(e.target.value)}
        placeholder="Type or paste the text. Long text is split at sentence ends and stitched in order." aria-label="Piper script" />
      <details><summary>Speech controls (Piper)</summary>
        <div className="cf-vs-row">
          <label>Speed {speed.toFixed(2)}×<input type="range" min={0.5} max={2} step={0.05} value={speed} onChange={(e) => setSpeed(Number(e.target.value))} aria-label="Speed" /></label>
          <label>Variation {(variation ?? v?.defaults?.noise_scale ?? 0.667).toFixed(2)}<input type="range" min={0} max={1.5} step={0.01} value={variation ?? v?.defaults?.noise_scale ?? 0.667} onChange={(e) => setVariation(Number(e.target.value))} aria-label="Variation (noise scale)" /></label>
          <label>Rhythm variation {(rhythm ?? v?.defaults?.noise_w_scale ?? 0.8).toFixed(2)}<input type="range" min={0} max={1.5} step={0.01} value={rhythm ?? v?.defaults?.noise_w_scale ?? 0.8} onChange={(e) => setRhythm(Number(e.target.value))} aria-label="Rhythm variation (noise width)" /></label>
          <label>Volume {volume.toFixed(2)}×<input type="range" min={0.1} max={2} step={0.05} value={volume} onChange={(e) => setVolume(Number(e.target.value))} aria-label="Volume" /></label>
        </div>
        <small className="cf-vs-help">These are the voice model's own controls. Defaults come from the voice's configuration. Pitch and emotion are not available in Piper.</small>
      </details>
      <div className="cf-vs-row">
        <button className="cf-stage-btn primary" disabled={!v || !text.trim() || (!!g && ["queued", "generating"].includes(g.status))} onClick={go}><Play size={12} /> Generate with Piper</button>
        {g && ["queued", "generating"].includes(g.status) && <button className="cf-stage-btn" onClick={() => voiceApi.cancel(g.id).then(setG)}><Square size={12} /> Cancel</button>}
        {g && ["failed", "cancelled"].includes(g.status) && <button className="cf-stage-btn" onClick={() => voiceApi.retry(g.id).then(setG).catch((e) => setError(msg(e)))}><RefreshCw size={12} /> Retry</button>}
      </div>
      <Notice error={error} info={info} />
      {g && (
        <div className="cf-vs-card" data-testid="piper-result">
          <h4>{g.title} <small>{g.status} · {g.progress.done}/{g.progress.total} segments · Piper {g.settings && String((g.settings as Record<string, unknown>).piper_voice ?? "")}</small></h4>
          {(g.status === "queued" || g.status === "generating") && <progress max={g.progress.total} value={g.progress.done} aria-label="Generation progress" />}
          {g.error && <div className="cf-vs-error">{g.error}</div>}
          {g.has_audio && <audio controls src={`${voiceApi.audioUrl(g.id)}?t=${g.checks.take ?? 0}`} />}
          {g.has_audio && <small>{secs(g.duration_s)}{perf ? ` · generated in ${perf.wall_s ?? "?"} s on the CPU (real-time factor ${perf.real_time_factor ?? "?"}${perf.peak_ram_mb ? `, peak RAM ${perf.peak_ram_mb} MB` : ""})` : ""}{g.checks.flags?.length ? ` · check: ${g.checks.flags.join("; ")}` : ""}</small>}
          {g.segments.map((s) => <SegmentRow key={s.i} g={g} s={s} onChanged={setG} />)}
          {g.status === "ready" && <div className="cf-vs-row">
            <input className="grow" value={folder} onChange={(e) => setFolder(e.target.value)} placeholder="Export folder, e.g. G:\Exports" />
            <select value={fmt} onChange={(e) => setFmt(e.target.value as "wav" | "mp3")}><option value="wav">WAV</option><option value="mp3">MP3</option></select>
            <button className="cf-stage-btn" disabled={!folder} onClick={() => voiceApi.exportAudio(g.id, { folder, format: fmt }).then((r) => setInfo(`Saved ${r.path}`)).catch((e) => setError(msg(e)))}><Download size={12} /> Export</button>
            <select value={project} onChange={(e) => setProject(Number(e.target.value) || "")}><option value="">Project…</option>
              {projects.filter((x) => !x.archived_at).map((x) => <option key={x.id} value={x.id}>{x.title}</option>)}</select>
            <button className="cf-stage-btn" disabled={!project} onClick={() => voiceApi.saveToProject(g.id, Number(project)).then(() => setInfo("Saved to the project's audio (Audio Studio, Editing Studio).")).catch((e) => setError(msg(e)))}><Save size={12} /> Save to project</button>
          </div>}
        </div>)}
    </div>
  );
}

// ------------------------------------------------------------------ library

function LibraryPanel({ profiles }: { profiles: VoiceProfileSummary[] }) {
  const [q, setQ] = useState({ q: "", profile_id: "", language: "", sort: "newest" });
  const [items, setItems] = useState<GenerationView[] | null>(null);
  const [folder, setFolder] = useState("");
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const load = useCallback(() => voiceApi.library(q).then(setItems).catch((e) => setError(msg(e))), [q]);
  useEffect(() => { const t = window.setTimeout(load, 250); return () => window.clearTimeout(t); }, [load]);
  return (
    <div>
      <div className="cf-vs-row">
        <input className="grow" value={q.q} placeholder="Search title or text" onChange={(e) => setQ({ ...q, q: e.target.value })} aria-label="Search" />
        <select value={q.profile_id} onChange={(e) => setQ({ ...q, profile_id: e.target.value })}><option value="">All voices</option>
          {profiles.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
        <select value={q.language} onChange={(e) => setQ({ ...q, language: e.target.value })}><option value="">All languages</option>
          {Object.entries(BASE_LANGS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <select value={q.sort} onChange={(e) => setQ({ ...q, sort: e.target.value })}>
          <option value="newest">Newest</option><option value="oldest">Oldest</option><option value="title">Title</option><option value="longest">Longest</option></select>
      </div>
      <div className="cf-vs-row"><input className="grow" value={folder} onChange={(e) => setFolder(e.target.value)} placeholder="Export folder on this computer" /></div>
      <Notice error={error} info={info} />
      {items === null ? <LoaderCircle className="spin" size={16} /> : items.length === 0 ? <p className="cf-vs-help">No generated audio yet.</p> :
        items.map((a) => (
          <div key={a.id} className="cf-vs-libitem">
            <div className="grow"><strong>{a.title || `Audio ${a.id}`}</strong>
              <small>{a.profile?.name ?? "voice deleted"} · {a.language_name} · {a.status} · {secs(a.duration_s)}{a.outdated ? " · possibly outdated (voice changed)" : ""}{a.project_id ? ` · project ${a.project_id}` : ""}</small></div>
            {a.has_audio && <audio controls preload="none" src={voiceApi.audioUrl(a.id)} />}
            <button className="cf-stage-btn" onClick={() => { const t = window.prompt("New title", a.title); if (t) voiceApi.rename(a.id, t).then(load).catch((e) => setError(msg(e))); }}>Rename</button>
            <button className="cf-stage-btn" disabled={!folder || !a.has_audio} onClick={() => voiceApi.exportAudio(a.id, { folder, format: "wav" }).then((r) => setInfo(`Saved ${r.path}`)).catch((e) => setError(msg(e)))}>WAV</button>
            <button className="cf-stage-btn" disabled={!folder || !a.has_audio} onClick={() => voiceApi.exportAudio(a.id, { folder, format: "mp3" }).then((r) => setInfo(`Saved ${r.path}`)).catch((e) => setError(msg(e)))}>MP3</button>
            <button className="cf-stage-btn danger" onClick={() => { if (window.confirm(`Delete "${a.title}" from the library? Copies saved to projects stay.`)) voiceApi.deleteAudio(a.id).then(load).catch((e) => setError(msg(e))); }}><Trash2 size={12} /></button>
          </div>))}
    </div>
  );
}

// ------------------------------------------------------------------ runtime

function RuntimePanel({ status, reload }: { status: VoiceRuntimeStatus | null; reload: () => void }) {
  const [dataDir, setDataDir] = useState("");
  const [runtimeDir, setRuntimeDir] = useState("");
  const [error, setError] = useState("");
  if (!status) return <LoaderCircle className="spin" size={16} />;
  const langs = Object.entries(status.validated_languages ?? status.languages);
  return (
    <div className="cf-vs-runtime">
      <div className="cf-vs-card">
        <h3><Cpu size={15} /> Voice runtime {status.installed ? <span className="cf-vs-badge supported">installed</span> : <span className="cf-vs-badge unsupported">not installed</span>}</h3>
        <p className="cf-vs-help">Optional. Cinesaturn works without it. Everything runs on this computer; nothing is sent to the internet.
          Install with <code>scripts\windows\voice\install-voice-runtime.ps1</code> (about 35 GB on the drive you choose; see docs/voice-studio/INSTALLATION.md).</p>
        <table className="cf-vs-table"><thead><tr><th>Engine</th><th>Environment</th><th>Models</th><th>CPU mode</th><th>Licence</th></tr></thead>
          <tbody>{status.engines.map((e) => <tr key={e.id}><td>{e.label}</td><td>{e.environment ? "yes" : "no"}</td>
            <td>{e.models_missing.length ? `missing: ${e.models_missing.join(", ")}` : Object.entries(e.revisions).map(([k, v]) => `${k.split("/")[1]}@${v.slice(0, 8)}`).join(", ")}</td>
            <td>{e.cpu ? "yes" : "no"}</td><td>{e.licence}</td></tr>)}</tbody></table>
        <p>Engine process: {status.worker.running ? `${status.worker.engine} on ${status.worker.device}${status.worker.loaded ? " (model loaded)" : ""}` : "not running"}
          {status.worker.running && <button className="cf-stage-btn" onClick={() => voiceApi.stopRuntime().then(reload).catch((e) => setError(msg(e)))}><Square size={12} /> Stop and free the GPU</button>}</p>
      </div>
      <div className="cf-vs-card">
        <h3>Languages (measured by Cinesaturn)</h3>
        {langs.length === 0 ? <p className="cf-vs-help">No language has passed Cinesaturn's tests on this installation yet.</p> :
          <table className="cf-vs-table"><thead><tr><th>Language</th><th>Status</th><th>Engine</th><th>Notes</th></tr></thead>
            <tbody>{langs.map(([k, r]) => <tr key={k}><td>{r.name}</td><td><LangBadge row={r} />{!status.languages[k] && <span className="cf-vs-help"> · engine not installed</span>}</td><td>{r.default_engine}</td><td>{r.notes}</td></tr>)}</tbody></table>}
      </div>
      <div className="cf-vs-card">
        <h3>Storage</h3>
        <p>Voice data: <code>{status.data_dir}</code>{status.data_on_system_drive && <span className="cf-vs-warn"> on the system drive — choose a data drive</span>}</p>
        <p>Runtime: <code>{status.runtime_dir ?? "not set"}</code>{status.free_gb !== undefined && ` · ${status.free_gb} GB free`}</p>
        <div className="cf-vs-row"><input className="grow" value={dataDir} onChange={(e) => setDataDir(e.target.value)} placeholder="New voice data folder (only while no profile exists)" />
          <button className="cf-stage-btn" disabled={!dataDir} onClick={() => voiceApi.saveSettings({ data_dir: dataDir }).then(reload).catch((e) => setError(msg(e)))}>Set</button></div>
        <div className="cf-vs-row"><input className="grow" value={runtimeDir} onChange={(e) => setRuntimeDir(e.target.value)} placeholder="Voice runtime folder" />
          <button className="cf-stage-btn" disabled={!runtimeDir} onClick={() => voiceApi.saveSettings({ runtime_dir: runtimeDir }).then(reload).catch((e) => setError(msg(e)))}>Set</button></div>
        <p>FFmpeg: {status.ffmpeg ? "found" : "missing (Settings → Renderer)"} · Local transcription: {status.transcription ? "installed" : "not installed"}</p>
        <Notice error={error} />
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ page

export default function VoiceStudio({ projects }: { projects: Project[] }) {
  const [tab, setTab] = useState<Tab>("profiles");
  const [status, setStatus] = useState<VoiceRuntimeStatus | null>(null);
  const [profiles, setProfiles] = useState<VoiceProfileSummary[] | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [ttsProfile, setTtsProfile] = useState<number | null>(null);
  const [error, setError] = useState("");
  const reload = useCallback(() => {
    voiceApi.status().then(setStatus).catch((e) => setError(msg(e)));
    voiceApi.profiles().then((p) => { setProfiles(p); setError(""); }).catch((e) => setError(msg(e)));
  }, []);
  useEffect(() => { reload(); }, [reload]);
  return (
    <section className="content cf-vs">
      <div className="cf-vs-head">
        <h1><FileAudio size={20} /> Voice Studio</h1>
        <p className="cf-vs-help">Authorised voices for every workflow — English, Hindi, Gujarati and other validated languages. Consent is required; everything stays on this computer.</p>
      </div>
      <div className="cf-vs-tabs" role="tablist" data-tutorial="voice-tabs">
        {TABS.map((t) => <button key={t.id} role="tab" aria-selected={tab === t.id} className={tab === t.id ? "active" : ""} onClick={() => setTab(t.id)}>
          {t.id === "library" ? <Library size={13} /> : t.id === "trainer" ? <BookOpen size={13} /> : null} {t.label}</button>)}
      </div>
      {status && !status.installed && tab !== "runtime" && <div className="cf-vs-info">The voice runtime is not installed: profiles and recordings work, generation needs the runtime (Model & Runtime tab).</div>}
      <Notice error={error} />
      {profiles === null ? <LoaderCircle className="spin" size={18} aria-label="Loading" /> : (
        <div role="tabpanel">
          {tab === "profiles" && <ProfilesPanel profiles={profiles} status={status} selected={selected} onSelect={setSelected} reload={reload} />}
          {tab === "clone" && <QuickClone profiles={profiles} status={status} reload={reload} goTts={(id) => { setTtsProfile(id); setTab("tts"); }} />}
          {tab === "trainer" && <Trainer profiles={profiles} reload={reload} />}
          {tab === "tts" && <TextToVoice profiles={profiles} status={status} projects={projects} initialProfile={ttsProfile} />}
          {tab === "library" && <LibraryPanel profiles={profiles} />}
          {tab === "runtime" && <RuntimePanel status={status} reload={reload} />}
        </div>)}
    </section>
  );
}
