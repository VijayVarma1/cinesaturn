import { useCallback, useEffect, useRef, useState } from "react";
import { ImageIcon, LoaderCircle, Play, ShieldAlert, Square } from "lucide-react";

import { api } from "../api/client";
import type { ComfyUIStatus } from "../types";

const LABEL: Record<string, string> = { starting: "Starting", online: "Online", offline: "Offline", failed: "Failed" };

/** Live ComfyUI state. Polls while ComfyUI is starting; calls onOnline once it comes online. */
function useComfyUI(onOnline?: () => void) {
  const [st, setSt] = useState<ComfyUIStatus | null>(null);
  const [error, setError] = useState("");
  const [tick, setTick] = useState(0);
  const was = useRef<string | null>(null);
  const cb = useRef(onOnline);
  useEffect(() => { cb.current = onOnline; }, [onOnline]);

  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;
    api.comfyuiStatus()
      .then((next) => {
        if (cancelled) return;
        setSt(next);
        setError("");
        if (next.state === "online" && was.current && was.current !== "online") cb.current?.();
        was.current = next.state;
        if (next.state === "starting") timer = window.setTimeout(() => setTick((t) => t + 1), 3000);
      })
      .catch((err) => { if (!cancelled) setError(err instanceof Error ? err.message : "ComfyUI status unavailable."); });
    return () => { cancelled = true; window.clearTimeout(timer); };
  }, [tick]);

  const act = useCallback(async (fn: () => Promise<unknown>) => {
    setError("");
    try { await fn(); } catch (err) { setError(err instanceof Error ? err.message : "Action failed."); }
    setTick((t) => t + 1);
  }, []);
  return { st, error, act };
}

/** One line for the studios: state, reason, and a Start / Try again button. */
export function ComfyUIStatusBar({ onOnline }: { onOnline?: () => void }) {
  const { st, error, act } = useComfyUI(onOnline);
  if (!st) return error ? <div className="cf-alert" role="alert"><span>{error}</span></div> : null;
  const state = st.state;
  return (
    <div className="cf-comfy-status" data-testid="comfyui-status" data-tutorial="comfyui-status" data-state={state}>
      <span className={`cf-brief-pill ${state === "online" ? "complete" : "pending"}`}>
        {state === "starting" ? <LoaderCircle className="cf-spinner" size={12} /> : <ImageIcon size={12} />}
        {" "}ComfyUI: {LABEL[state] ?? state}{state === "online" && st.version ? ` · ${st.version}` : ""}
        {state === "online" ? (st.managed ? " · started by Cinesaturn" : " · external") : ""}
      </span>
      {state === "starting" && <span className="cf-muted"> Starting the image engine… other studios stay available.</span>}
      {(state === "offline" || state === "failed") && (
        <div className={`cf-dir-notice small ${state === "failed" ? "warn" : ""}`}>
          <ShieldAlert size={16} />
          <div>
            <span>{st.error || st.detail || "ComfyUI is not running."}</span>
            {st.log_tail && (
              <details><summary>Last lines of the ComfyUI log</summary><pre className="cf-comfy-log">{st.log_tail}</pre>
                <small className="cf-muted">Full log: <code>{st.log}</code></small></details>
            )}
          </div>
          {st.comfyui_dir && (
            <button className="cf-stage-btn" onClick={() => act(api.comfyuiStart)}>
              <Play size={12} /> {state === "failed" ? "Try again" : "Start ComfyUI"}
            </button>
          )}
        </div>
      )}
      {error && <small className="cf-stage-error">{error}</small>}
    </div>
  );
}

/** Settings → Image engine (ComfyUI): status, automatic start, folder, Python, start-up time-out. */
export function ComfyUIPanel() {
  const { st, error, act } = useComfyUI();
  const [dir, setDir] = useState("");
  const [py, setPy] = useState("");
  const [timeout, setTimeoutS] = useState("");
  const [message, setMessage] = useState("");

  async function save(body: Parameters<typeof api.comfyuiSettings>[0], done: string) {
    setMessage("");
    await act(async () => { await api.comfyuiSettings(body); setMessage(done); setDir(""); setPy(""); setTimeoutS(""); });
  }
  return (
    <div className="cf-au-panel" data-testid="comfyui-panel" data-tutorial="settings-comfyui">
      <h2><ImageIcon size={16} /> Image engine (ComfyUI)</h2>
      <ComfyUIStatusBar />
      {st && (
        <>
          <p className="cf-muted">
            Folder: {st.comfyui_dir ? <code>{st.comfyui_dir}</code> : "not set"} · Python:{" "}
            {st.python ? <code>{st.python}</code> : "not found"} ({st.python_source}) · Address: <code>{st.url}</code>
            {" "}· Start-up time-out {st.startup_timeout_seconds} s
          </p>
          <label className="inline">
            <input type="checkbox" checked={st.auto_start} aria-label="Start ComfyUI automatically"
              onChange={(e) => save({ auto_start: e.target.checked }, e.target.checked ? "ComfyUI will start with Cinesaturn." : "Automatic start is off.")} />
            {" "}Start ComfyUI automatically when Cinesaturn starts
          </label>
          <div className="cf-dir-controls">
            <input className="cf-ed-note" placeholder="ComfyUI folder (the one with main.py)" value={dir} maxLength={400}
              aria-label="ComfyUI folder" onChange={(e) => setDir(e.target.value)} />
            <button className="cf-stage-btn primary" disabled={!dir.trim()} onClick={() => save({ comfyui_dir: dir.trim() }, "Folder saved.")}>Save</button>
          </div>
          <div className="cf-dir-controls">
            <input className="cf-ed-note" placeholder="Python for ComfyUI (optional: found from the cineforge-ai environment)" value={py}
              maxLength={400} aria-label="ComfyUI Python" onChange={(e) => setPy(e.target.value)} />
            <button className="cf-stage-btn" disabled={!py.trim()} onClick={() => save({ python: py.trim() }, "Python saved.")}>Save</button>
            <input className="cf-ed-note" style={{ maxWidth: 120 }} placeholder="Time-out (s)" value={timeout} inputMode="numeric"
              aria-label="Start-up time-out" onChange={(e) => setTimeoutS(e.target.value.replace(/\D/g, ""))} />
            <button className="cf-stage-btn" disabled={!timeout} onClick={() => save({ startup_timeout_seconds: Number(timeout) }, "Time-out saved.")}>Save</button>
          </div>
          {st.managed && st.state === "online" && (
            <button className="cf-stage-btn" onClick={() => act(api.comfyuiStop)}><Square size={12} /> Stop ComfyUI (started by Cinesaturn)</button>
          )}
        </>
      )}
      {message && <small>{message}</small>}
      {error && <small className="cf-stage-error">{error}</small>}
      <small className="cf-muted">Cinesaturn stops ComfyUI when it closes only if it started it; a ComfyUI you started yourself keeps running.</small>
    </div>
  );
}
