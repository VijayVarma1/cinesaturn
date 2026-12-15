import { useCallback, useEffect, useState } from "react";
import { Download, LoaderCircle, Play, RefreshCw, ShieldCheck, Trash2, Wrench, AudioLines, Info } from "lucide-react";

import { bytes, piperApi, type PiperCatalogue, type PiperLicence, type PiperStatus, type PiperTest } from "../api/piper";

const STATE_LABEL: Record<string, string> = {
  not_installed: "Not installed", ready: "Ready", damaged: "Damaged - use Repair", not_validated: "Installed, not validated",
  failed: "Validation failed",
};
const VOICE_STATE: Record<string, string> = {
  ready: "Ready", not_validated: "Not validated", failed: "Validation failed", missing_files: "Files missing",
};

function yesNo(v: boolean | null | undefined, yes: string, no: string) {
  return v === true ? yes : v === false ? no : "unknown";
}

export function LicenceDetails({ licence }: { licence?: PiperLicence }) {
  if (!licence) return <span>unknown</span>;
  return (
    <dl className="cf-img-model-details">
      <dt>Licence</dt><dd>{licence.id ?? (licence.status === "not_found" ? "Not stated in the model card" : "Not recognised")}</dd>
      <dt>Commercial use</dt><dd>{yesNo(licence.commercial_use, "allowed", "not allowed")}</dd>
      <dt>Attribution</dt><dd>{yesNo(licence.attribution_required, "required", "not required")}</dd>
      <dt>Share-alike</dt><dd>{yesNo(licence.share_alike, "yes", "no")}</dd>
      <dt>Redistribution</dt><dd>{licence.redistribution ?? "unknown"}</dd>
      <dt>Licence URL</dt><dd>{licence.url ? <code>{licence.url}</code> : "none given"}</dd>
      <dt>Verification</dt><dd>{licence.status === "recognised" ? "Recognised from the voice's MODEL_CARD" : "Not verified - read the model card"} · {licence.note}</dd>
      {licence.text && <><dt>Model card says</dt><dd><small>{licence.text}</small></dd></>}
    </dl>
  );
}

/** Settings → Piper text-to-speech: runtime manager and voice library. Downloads only happen on these buttons. */
export default function PiperPanel() {
  const [s, setS] = useState<PiperStatus | null>(null);
  const [cat, setCat] = useState<PiperCatalogue | null>(null);
  const [q, setQ] = useState({ q: "", language: "", quality: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmUninstall, setConfirmUninstall] = useState(false);
  const [openVoice, setOpenVoice] = useState<string | null>(null);
  const [testText, setTestText] = useState("");
  const [test, setTest] = useState<Record<string, PiperTest>>({});
  const [shown, setShown] = useState(40);

  const load = useCallback(async () => {
    try {
      setS(await piperApi.status());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Piper status unavailable.");
    }
  }, []);
  const loadCat = useCallback(async () => {
    try {
      setCat(await piperApi.catalogue(q.q, q.language, q.quality));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Catalogue unavailable.");
    }
  }, [q]);

  useEffect(() => {
    let cancelled = false;
    piperApi.status().then((r) => { if (!cancelled) setS(r); })
      .catch((e) => { if (!cancelled) setError(e instanceof Error ? e.message : "Piper status unavailable."); });
    return () => { cancelled = true; };
  }, []);
  useEffect(() => {
    let cancelled = false;
    piperApi.catalogue(q.q, q.language, q.quality).then((r) => { if (!cancelled) setCat(r); }).catch(() => undefined);
    return () => { cancelled = true; };
  }, [q]);
  const running = s?.task.state === "running";
  useEffect(() => {   // follow a running task, then refresh everything once it ends
    if (!running) return;
    const t = window.setInterval(async () => {
      const next = await piperApi.status().catch(() => null);
      if (next) {
        setS(next);
        if (next.task.state !== "running") void loadCat();
      }
    }, 1000);
    return () => window.clearInterval(t);
  }, [running, loadCat]);

  async function act(fn: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action failed.");
    } finally {
      setBusy(false);
      await load();
      await loadCat();
    }
  }

  const rt = s?.runtime;
  const t = s?.task;
  const pct = t?.total ? Math.round(((t.done ?? 0) / t.total) * 100) : null;
  return (
    <div className="cf-au-panel" data-testid="piper-panel" data-tutorial="settings-piper">
      <h2><AudioLines size={16} /> Piper text-to-speech</h2>
      <p className="cf-muted">
        Optional, offline text-to-speech with pre-trained voices, running on the CPU. Piper is not voice cloning:
        to speak in a person's voice, use Voice Studio's consent-based profiles (Maya 2 Native). Windows SAPI keeps
        working without Piper.
      </p>
      {error && <div className="cf-alert" role="alert"><span>{error}</span></div>}
      {!s || !rt ? <LoaderCircle className="cf-spinner" size={18} /> : (
        <>
          <div className="cf-img-model" data-testid="piper-runtime">
            <div className="cf-img-model-head">
              <strong>Runtime</strong>
              <span className={`cf-img-model-status ${rt.state === "ready" ? "ok" : rt.state === "not_installed" || rt.state === "not_validated" ? "pending" : "bad"}`}>
                {STATE_LABEL[rt.state] ?? rt.state}
              </span>
            </div>
            <small className="cf-muted">
              {rt.installed ? <>piper-tts {rt.piper_version ?? "?"} · onnxruntime {rt.onnxruntime ?? "?"} · Python {rt.python ?? "?"} · {bytes(rt.size_bytes)} · </> :
                <>Download about {bytes(rt.download_bytes)} from python.org and PyPI (SHA-256 checked) · </>}
              {rt.execution}
            </small>
            <small className="cf-muted">Folder: <code>{rt.path}</code></small>
            {rt.problems.length > 0 && <small className="cf-err-count">{rt.problems.join("; ")}</small>}
            {rt.validation_error && <small className="cf-err-count">{rt.validation_error}</small>}
            {rt.legacy_exe && <small className="cf-muted">A manually configured piper.exe is also set: <code>{rt.legacy_exe}</code></small>}
            <div className="cf-variant-actions wrap">
              {!rt.installed && <button className="cf-stage-btn primary" disabled={busy || running} onClick={() => act(piperApi.install)}><Download size={12} /> Install Piper</button>}
              {rt.installed && <button className="cf-stage-btn" disabled={busy || running} onClick={() => act(piperApi.validate)}><ShieldCheck size={12} /> Validate</button>}
              {rt.installed && <button className="cf-stage-btn" disabled={busy || running} onClick={() => act(piperApi.repair)}><Wrench size={12} /> Repair</button>}
              {rt.update_available && <button className="cf-stage-btn" disabled={busy || running} onClick={() => act(piperApi.update)}><RefreshCw size={12} /> Update</button>}
              {rt.installed && !confirmUninstall && <button className="cf-stage-btn" disabled={busy || running} onClick={() => setConfirmUninstall(true)}><Trash2 size={12} /> Uninstall runtime</button>}
              {confirmUninstall && <>
                <span className="cf-muted">Remove the runtime ({bytes(rt.size_bytes)})? Installed voices are kept.</span>
                <button className="cf-stage-btn" onClick={() => { setConfirmUninstall(false); void act(piperApi.uninstall); }}>Uninstall</button>
                <button className="cf-stage-btn" onClick={() => setConfirmUninstall(false)}>Cancel</button>
              </>}
            </div>
            <details><summary><Info size={11} /> Licence and source</summary>
              <p className="cf-muted">{rt.licence.engine}: {rt.licence.licence} · <code>{rt.licence.source}</code> · {rt.licence.note}</p>
            </details>
          </div>

          {t?.kind && (
            <div className={`cf-vs-info ${t.state === "failed" ? "cf-vs-error" : ""}`} role="status" data-testid="piper-task">
              {t.state === "running" && <LoaderCircle className="cf-spinner" size={12} />}{" "}
              {t.kind} {t.target}: {t.state === "running" ? `${t.step}${pct !== null ? ` (${pct}%)` : ""}` : t.state === "done" ? "finished" : `failed - ${t.error}`}
              {t.state === "running" && pct !== null && <progress max={100} value={pct} aria-label="Piper task progress" />}
            </div>
          )}

          <h3>Installed voices ({s.voices.length}, {bytes(s.voices_bytes)})</h3>
          {s.voices.length === 0 && <p className="cf-muted-note">No voice installed. Choose one from the voice library below.</p>}
          <div className="cf-piper-test"><input value={testText} onChange={(e) => setTestText(e.target.value)} maxLength={500}
            placeholder="Test text (optional; any language the voice speaks)" aria-label="Piper test text" /></div>
          <div className="cf-img-models">
            {s.voices.map((v) => (
              <div key={v.key} className="cf-img-model" data-testid={`piper-voice-${v.key}`}>
                <div className="cf-img-model-head">
                  <strong>{v.name}</strong>
                  <span className={`cf-img-model-status ${v.state === "ready" ? "ok" : v.state === "not_validated" ? "pending" : "bad"}`}>{VOICE_STATE[v.state ?? ""] ?? v.state}</span>
                </div>
                <small className="cf-muted">{v.language_name} ({v.country}, {v.language_code}) · quality {v.quality} · {v.sample_rate} Hz · {v.speakers} speaker{v.speakers === 1 ? "" : "s"} · {bytes(v.size_bytes)} · licence {v.licence?.id ?? "not recognised"}</small>
                {v.validation && !v.validation.ok && <small className="cf-err-count">{v.validation.error}</small>}
                <div className="cf-variant-actions wrap">
                  <button className="cf-stage-btn" disabled={busy || !v.selectable} onClick={() => act(async () => setTest({ ...test, [v.key]: await piperApi.testVoice(v.key, testText, {}) }))}><Play size={12} /> Test</button>
                  <button className="cf-stage-btn" disabled={busy || running || rt.state !== "ready"} onClick={() => act(() => piperApi.validateVoice(v.key))}><ShieldCheck size={12} /> Validate</button>
                  <button className="cf-stage-btn" disabled={busy || running} onClick={() => act(() => piperApi.removeVoice(v.key))}><Trash2 size={12} /> Remove</button>
                  <button className="cf-stage-btn" onClick={() => setOpenVoice(openVoice === v.key ? null : v.key)} aria-expanded={openVoice === v.key}>Details</button>
                </div>
                {test[v.key] && (
                  <div className="cf-vs-row">
                    <audio controls src={piperApi.previewUrl(test[v.key].file)} />
                    <small className="cf-muted">{test[v.key].seconds} s of speech in {test[v.key].wall_s} s
                      (load {test[v.key].load_s ?? "?"} s, real-time factor {test[v.key].real_time_factor ?? "?"}
                      {test[v.key].peak_ram_mb ? `, peak RAM ${test[v.key].peak_ram_mb} MB` : ""}) · CPU</small>
                  </div>
                )}
                {openVoice === v.key && (
                  <>
                    <LicenceDetails licence={v.licence} />
                    <dl className="cf-img-model-details">
                      <dt>Source</dt><dd><code>{v.source}</code></dd>
                      <dt>SHA-256</dt><dd>{Object.entries(v.sha256 ?? {}).map(([f, h]) => <div key={f}><small>{f}: {h}</small></div>)}</dd>
                      <dt>Validation</dt><dd>{v.validation ? (v.validation.ok ? `Passed ${v.validation.at} (${v.validation.seconds} s test phrase)` : `Failed ${v.validation.at}`) : "Not run (install the runtime first)"}</dd>
                      {v.speakers > 1 && <><dt>Speakers</dt><dd>{Object.keys(v.speaker_id_map ?? {}).slice(0, 40).join(", ")}{Object.keys(v.speaker_id_map ?? {}).length > 40 ? " …" : ""}</dd></>}
                    </dl>
                  </>
                )}
              </div>
            ))}
          </div>

          <h3>Voice library</h3>
          <p className="cf-muted">
            {s.catalogue.fetched_at ? <>Catalogue of {s.catalogue.count} voices from <code>{s.catalogue.source}</code>, fetched {s.catalogue.fetched_at}. </> :
              <>No catalogue yet. Refresh downloads the official voice list (about 200 KB). </>}
            A voice is downloaded only when you press Install. Licences differ per voice: check them before commercial use.
          </p>
          <div className="cf-dir-controls">
            <button className="cf-stage-btn" disabled={busy || running} onClick={() => act(piperApi.refreshCatalogue)}><RefreshCw size={12} /> Refresh catalogue</button>
            <input type="search" aria-label="Search Piper voices" placeholder="Search name, language, country" value={q.q} onChange={(e) => setQ({ ...q, q: e.target.value })} />
            <select aria-label="Piper language" value={q.language} onChange={(e) => setQ({ ...q, language: e.target.value })}>
              <option value="">All languages</option>
              {cat?.languages.map((l) => <option key={l.code} value={l.code}>{l.name} ({l.country})</option>)}
            </select>
            <select aria-label="Piper quality" value={q.quality} onChange={(e) => setQ({ ...q, quality: e.target.value })}>
              <option value="">All qualities</option>
              {cat?.qualities.map((x) => <option key={x} value={x}>{x}</option>)}
            </select>
          </div>
          {cat && cat.total > 0 && (
            <>
              <small className="cf-muted">{cat.voices.length} of {cat.total} voices</small>
              <table className="cf-piper-table">
                <thead><tr><th>Voice</th><th>Language</th><th>Quality</th><th>Speakers</th><th>Size</th><th></th></tr></thead>
                <tbody>
                  {cat.voices.slice(0, shown).map((v) => (
                    <tr key={v.key} data-testid={`piper-cat-${v.key}`}>
                      <td>{v.name}<br /><small className="cf-muted">{v.key}</small></td>
                      <td>{v.language_name} ({v.country})<br /><small className="cf-muted">{v.language_native} · {v.language_code}</small></td>
                      <td>{v.quality}</td><td>{v.speakers}</td><td>{bytes(v.size_bytes)}</td>
                      <td>{v.installed ? <span className="cf-muted">Installed</span> :
                        <button className="cf-stage-btn" disabled={busy || running} onClick={() => act(() => piperApi.installVoice(v.key))}><Download size={12} /> Install</button>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {cat.voices.length > shown && <button className="cf-stage-btn" onClick={() => setShown(shown + 40)}>Show more</button>}
            </>
          )}
          <p className="cf-muted-note">{s.network_note}</p>
        </>
      )}
    </div>
  );
}
