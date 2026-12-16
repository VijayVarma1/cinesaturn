// Piper text-to-speech management API (/api/piper): runtime, voice library, test synthesis.
import { API_URL, ApiError } from "./client";

export type PiperLicence = {
  id: string | null; text: string; url: string | null; source: string; status: "recognised" | "not_recognised" | "not_found";
  commercial_use: boolean | null; attribution_required: boolean | null; share_alike: boolean | null;
  redistribution: string | null; note: string;
};
export type PiperRuntime = {
  state: "not_installed" | "ready" | "damaged" | "not_validated" | "failed"; installed: boolean; runtime_id: string | null;
  piper_version: string | null; onnxruntime: string | null; python: string | null; providers: string[] | null;
  validated_at: string | null; validation_error: string | null; update_available: boolean; path: string; root: string;
  size_bytes: number; problems: string[]; execution: string; download_bytes: number; legacy_exe: string | null;
  licence: { engine: string; licence: string; source: string; licence_url: string; note: string };
};
export type PiperTask = { kind?: string; target?: string; state?: "running" | "done" | "failed"; step?: string; done?: number; total?: number; error?: string };
export type PiperVoice = {
  key: string; name: string; quality: string; language_code: string; language_family: string; region: string;
  language_name: string; language_native: string; country: string; speakers: number; speaker_names?: string[];
  speaker_id_map?: Record<string, number>; size_bytes: number; sample_rate?: number; licence?: PiperLicence;
  sha256?: Record<string, string>; installed_at?: string; source?: string; source_files?: string[];
  validation?: { ok: boolean; at: string; seconds?: number; wall_s?: number; load_s?: number; error?: string };
  state?: "ready" | "not_validated" | "failed" | "missing_files"; selectable?: boolean; missing_files?: string[];
  installed?: boolean; defaults?: { length_scale: number; noise_scale: number; noise_w_scale: number };
};
export type PiperStatus = {
  runtime: PiperRuntime; task: PiperTask; voices: PiperVoice[]; voices_ready: number; voices_bytes: number;
  catalogue: { fetched_at: string | null; count: number; source: string }; network_note: string;
};
export type PiperCatalogue = {
  fetched_at: string | null; source: string; total: number; voices: PiperVoice[];
  languages: { code: string; name: string; country: string }[]; qualities: string[];
};
export type PiperTest = { file: string; seconds: number; wall_s: number; load_s: number | null; process_s: number | null;
  sample_rate: number | null; real_time_factor: number | null; cpu_s?: number | null; peak_ram_mb?: number | null };

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let r: Response;
  try {
    r = await fetch(`${API_URL}/api/piper${path}`, { ...init, headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) } });
  } catch {
    throw new ApiError("Could not connect to the Cinesaturn backend.", 0);
  }
  const body = await r.json().catch(() => null);
  if (!r.ok) {
    const d = body?.detail;
    throw new ApiError(typeof d === "string" ? d : d?.message ?? `Server returned ${r.status}`, r.status);
  }
  return body as T;
}
const post = <T,>(path: string, data: unknown = {}) => call<T>(path, { method: "POST", body: JSON.stringify(data) });

export const piperApi = {
  status: () => call<PiperStatus>(""),
  install: () => post<PiperTask>("/runtime/install"),
  repair: () => post<PiperTask>("/runtime/repair"),
  update: () => post<PiperTask>("/runtime/update"),
  validate: () => post<Record<string, unknown>>("/runtime/validate"),
  uninstall: () => call<{ removed: boolean; freed_bytes?: number }>("/runtime", { method: "DELETE" }),
  catalogue: (q = "", language = "", quality = "") =>
    call<PiperCatalogue>(`/catalogue?${new URLSearchParams({ q, language, quality }).toString()}`),
  refreshCatalogue: () => post<PiperTask>("/catalogue/refresh"),
  installVoice: (key: string) => post<PiperTask>(`/voices/${encodeURIComponent(key)}/install`),
  validateVoice: (key: string) => post<PiperVoice>(`/voices/${encodeURIComponent(key)}/validate`),
  removeVoice: (key: string) => call<{ removed: string }>(`/voices/${encodeURIComponent(key)}`, { method: "DELETE" }),
  testVoice: (key: string, text: string, settings: Record<string, unknown>) =>
    post<PiperTest>(`/voices/${encodeURIComponent(key)}/test`, { text, settings }),
  previewUrl: (file: string) => `${API_URL}/api/piper/previews/${encodeURIComponent(file)}`,
};

export const bytes = (n: number) => (n >= 1024 ** 3 ? `${(n / 1024 ** 3).toFixed(2)} GB` : `${Math.max(0.1, n / 1024 ** 2).toFixed(1)} MB`);
