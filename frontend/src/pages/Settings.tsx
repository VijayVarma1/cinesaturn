import { StorageSetup } from "../components/StorageSetup";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  Cpu,
  HardDrive,
  LoaderCircle,
  Play,
  RefreshCw,
  Server,
  Settings as SettingsIcon,
  ShieldCheck,
  Zap,
} from "lucide-react";

import { api } from "../api/client";
import { ComfyUIPanel } from "../components/ComfyUIStatus";
import ImageModelsPanel from "../components/ImageModelsPanel";
import PiperPanel from "../components/PiperPanel";
import { BackupsPanel, CleanupPanel, DiagnosticsPanel, NetworkPolicyPanel, OperatingModePanel, RendererPanel, StorageLocationsPanel } from "../components/StudioPanels";
import type { AIModel, AIProvider, AIRuntime, AITask, GenerationJob, GpuOwnership } from "../types";

type Snapshot = {
  providers: AIProvider[];
  models: AIModel[];
  tasks: Record<string, AITask>;
  runtime: AIRuntime;
};

const DEFAULT_PROMPT = "Write a one-sentence logline for a science-fiction short film.";

function gb(bytes: number | null | undefined) {
  return bytes ? `${(bytes / 1024 ** 3).toFixed(1)} GB` : "—";
}

async function fetchSnapshot(): Promise<Snapshot> {
  const [providers, models, tasks, runtime] = await Promise.all([
    api.aiProviders(),
    api.aiModels(),
    api.aiTasks(),
    api.aiRuntime(),
  ]);
  return { providers, models, tasks, runtime };
}

function GpuOwner({ onChange }: { onChange: () => void }) {
  const [state, setState] = useState<GpuOwnership | null>(null);
  const [message, setMessage] = useState("");
  const [working, setWorking] = useState(false);

  useEffect(() => {
    api.gpuState().then(setState).catch(() => setState(null));
  }, []);

  async function recover() {
    setWorking(true);
    setMessage("");
    try {
      const next = await api.gpuRecover();
      setState(next);
      setMessage("Recovered: no engine holds GPU memory.");
      onChange();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Recovery failed.");
      api.gpuState().then(setState).catch(() => undefined);
    } finally {
      setWorking(false);
    }
  }

  if (!state) return null;
  return (
    <div className="cf-gpu-state">
      <strong>Owner:</strong>
      <span className={`cf-brief-pill ${state.state === "recovery_required" ? "pending" : state.state === "idle" ? "complete" : ""}`}>
        {state.state.replace("_", " ")}
      </span>
      <small>{state.detail}</small>
      {state.state === "recovery_required" && (
        <button className="cf-stage-btn primary" onClick={recover} disabled={working}>
          {working ? <LoaderCircle className="cf-spinner" size={13} /> : <RefreshCw size={13} />} Recover GPU
        </button>
      )}
      {message && <small>{message}</small>}
    </div>
  );
}

export default function Settings() {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [error, setError] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const [unloading, setUnloading] = useState(false);
  const [notice, setNotice] = useState("");

  const [prompt, setPrompt] = useState(DEFAULT_PROMPT);
  const [job, setJob] = useState<GenerationJob | null>(null);
  const [testing, setTesting] = useState(false);
  const pollTimer = useRef<number | undefined>(undefined);

  useEffect(() => {
    let cancelled = false;
    fetchSnapshot()
      .then((data) => {
        if (!cancelled) setSnapshot(data);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Unable to load AI runtime.");
      });
    return () => {
      cancelled = true;
      window.clearTimeout(pollTimer.current);
    };
  }, []);

  const refresh = useCallback(async () => {
    setRefreshing(true);
    setError("");
    try {
      setSnapshot(await fetchSnapshot());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load AI runtime.");
    } finally {
      setRefreshing(false);
    }
  }, []);

  async function unload(providerId: string) {
    setUnloading(true);
    setNotice("");
    try {
      void providerId;
      const result = await api.gpuRelease();
      setNotice(`GPU released and confirmed: ${result.detail}`);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unload failed.");
    } finally {
      setUnloading(false);
    }
  }

  function poll(id: string) {
    pollTimer.current = window.setTimeout(async () => {
      try {
        const current = await api.getJob(id);
        setJob(current);
        if (current.status === "queued" || current.status === "running") poll(id);
        else {
          setTesting(false);
          refresh();
        }
      } catch (err) {
        setTesting(false);
        setError(err instanceof Error ? err.message : "Lost track of the job.");
      }
    }, 1500);
  }

  async function runTest() {
    setTesting(true);
    setError("");
    setJob(null);
    try {
      const submitted = await api.submitJob({ task: "diagnostic", prompt });
      setJob(submitted);
      poll(submitted.id);
    } catch (err) {
      setTesting(false);
      setError(err instanceof Error ? err.message : "Could not submit the test.");
    }
  }

  // Generation speed excludes model load time (a cold start can dominate short replies).
  const tokensPerSecond = job?.tokens_per_second ?? null;

  return (
    <section className="content">
      <div className="welcome-row">
        <div>
          <div className="eyebrow">
            <SettingsIcon size={15} /> SETTINGS
          </div>
          <h1>
            AI <span>Runtime</span>
          </h1>
          <p>Local model providers, task routing and GPU usage. Nothing is sent outside this computer.</p>
        </div>
        <button className="text-button" onClick={refresh} disabled={refreshing}>
          Refresh <RefreshCw size={15} className={refreshing ? "cf-spinner" : ""} />
        </button>
      </div>

      {error && <div className="cf-alert" role="alert"><span>{error}</span></div>}
      {notice && <div className="cf-success">{notice}</div>}

      {!snapshot ? (
        !error && (
          <div className="cf-empty-state">
            <LoaderCircle className="cf-spinner" size={25} />
            <p>Checking providers…</p>
          </div>
        )
      ) : (
        <>
          <h2 className="cf-settings-heading" data-tutorial="settings-providers"><Server size={17} /> Providers</h2>
          <div className="cf-settings-grid">
            {snapshot.providers.map((provider) => (
              <div key={provider.id} className={`cf-settings-card ${provider.enabled ? "" : "disabled"}`}>
                <div className="cf-settings-card-top">
                  <strong>{provider.id}</strong>
                  {!provider.enabled ? (
                    <span className="cf-brief-pill">Disabled</span>
                  ) : provider.health?.status === "online" ? (
                    <span className="cf-brief-pill complete">Online{provider.health.version ? ` · ${provider.health.version}` : ""}</span>
                  ) : (
                    <span className="cf-brief-pill pending">Offline</span>
                  )}
                </div>
                <small>{provider.description}</small>
                <code>{provider.base_url}</code>
                <span className="cf-locality"><ShieldCheck size={12} /> {provider.locality}</span>
                {provider.enabled && provider.health?.status === "offline" && (
                  <small className="cf-field-error">{provider.health.detail}</small>
                )}
              </div>
            ))}
          </div>

          <h2 className="cf-settings-heading" data-tutorial="settings-gpu"><Cpu size={17} /> GPU</h2>
          <div className="cf-settings-card">
            {snapshot.runtime.gpus?.length ? (
              snapshot.runtime.gpus.map((gpu) => {
                const pct = gpu.memory_used_mib && gpu.memory_total_mib
                  ? Math.round((100 * gpu.memory_used_mib) / gpu.memory_total_mib)
                  : 0;
                return (
                  <div key={gpu.name} className="cf-gpu">
                    <div className="cf-settings-card-top">
                      <strong>{gpu.name}</strong>
                      <span>
                        {gpu.memory_used_mib?.toLocaleString()} / {gpu.memory_total_mib?.toLocaleString()} MiB ·{" "}
                        {gpu.utilization_percent}% · {gpu.temperature_c}°C
                      </span>
                    </div>
                    <div className="progress-track"><div style={{ width: `${pct}%` }} /></div>
                  </div>
                );
              })
            ) : (
              <small>nvidia-smi is not available to the backend.</small>
            )}

            <div className="cf-loaded">
              <strong data-tutorial="settings-loaded-models">Loaded models</strong>
              {snapshot.runtime.loaded_models.length === 0 ? (
                <small>None — GPU memory is free for other work.</small>
              ) : (
                snapshot.runtime.loaded_models.map((m) => (
                  <small key={m.name}>
                    {m.name} · {gb(m.vram_bytes)} VRAM · context {m.context_length ?? "—"}
                  </small>
                ))
              )}
              <button
                className="cf-stage-btn"
                onClick={() => unload("ollama")}
                disabled={unloading}
              >
                {unloading ? <LoaderCircle className="cf-spinner" size={13} /> : <HardDrive size={13} />}
                Free GPU memory
              </button>
            </div>
            <GpuOwner onChange={refresh} />
            <DiagnosticsPanel />
            <OperatingModePanel />
            <StorageLocationsPanel />
            <StorageSetup mode="settings" />
            <ComfyUIPanel />
            <ImageModelsPanel />
            <PiperPanel />
            <RendererPanel />
            <NetworkPolicyPanel />
            <BackupsPanel />
            <CleanupPanel />
            {snapshot.runtime.gpu_exclusive && (
              <small className="cf-muted-note">
                Exclusive GPU mode: one AI job runs at a time, because text models and image models cannot share 12 GB.
              </small>
            )}
          </div>

          <h2 className="cf-settings-heading" data-tutorial="settings-models"><Zap size={17} /> Models & task routing</h2>
          <div className="cf-project-table">
            <div className="cf-model-row cf-project-row-head">
              <span>Model</span><span>Provider</span><span>Capabilities</span><span>VRAM</span><span>Installed</span>
            </div>
            {snapshot.models.map((model) => (
              <div key={model.id} className="cf-model-row">
                <div>
                  <strong>{model.model_name}</strong>
                  <small>
                    Used for:{" "}
                    {Object.entries(snapshot.tasks)
                      .filter(([, t]) => t.model === model.id)
                      .map(([name]) => name.replaceAll("_", " "))
                      .join(", ") || "—"}
                  </small>
                </div>
                <span>{model.provider}</span>
                <span className="cf-muted">{model.capabilities.join(", ").replaceAll("_", " ")}</span>
                <span>{model.vram_gb ? `${model.vram_gb} GB` : "—"}</span>
                <span>
                  {model.installed === null ? "—" : model.installed ? (
                    <span className="cf-brief-pill complete">Yes</span>
                  ) : (
                    <span className="cf-brief-pill pending" title={`ollama pull ${model.model_name}`}>No</span>
                  )}
                </span>
              </div>
            ))}
          </div>

          <h2 className="cf-settings-heading" data-tutorial="settings-test"><Play size={17} /> Test text generation</h2>
          <div className="cf-settings-card">
            <textarea
              className="cf-test-prompt"
              rows={3}
              value={prompt}
              maxLength={2000}
              onChange={(e) => setPrompt(e.target.value)}
            />
            <div className="cf-form-actions">
              <button className="primary-button" onClick={runTest} disabled={testing || !prompt.trim()}>
                {testing ? <LoaderCircle className="cf-spinner" size={16} /> : <Play size={16} />}
                {testing ? (job?.status === "running" ? "Generating…" : "Queued…") : "Run test"}
              </button>
            </div>
            {job && (
              <div className="cf-job">
                <div className="cf-job-meta">
                  <span>{job.model_id} via {job.provider_id}</span>
                  <span className={`cf-brief-pill ${job.status === "succeeded" ? "complete" : job.status === "failed" ? "pending" : ""}`}>
                    {job.status}
                  </span>
                  {job.duration_ms && <span>{(job.duration_ms / 1000).toFixed(1)} s</span>}
                  {job.completion_tokens && <span>{job.completion_tokens} tokens</span>}
                  {tokensPerSecond && <span>{tokensPerSecond} tokens/s</span>}
                  {job.load_ms ? <span>model load {(job.load_ms / 1000).toFixed(1)} s</span> : null}
                </div>
                {job.result_text && <p className="cf-job-output">{job.result_text}</p>}
                {job.error_message && <p className="cf-field-error">{job.error_message}</p>}
              </div>
            )}
          </div>
        </>
      )}
    </section>
  );
}
