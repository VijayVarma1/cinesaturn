// Voice Studio API (/api/voice). Kept separate from client.ts; uses the same base address and error handling.
import { API_URL, ApiError } from "./client";

export type LangStatus = "supported" | "experimental" | "unsupported" | "untested";
export type LanguageRow = { name: string; status: LangStatus; engines: Record<string, LangStatus>; default_engine: string | null; notes?: string };

export type EngineStatus = {
  id: string; label: string; licence?: string; environment: boolean; models_missing: string[]; installed: boolean;
  revisions: Record<string, string>; cpu: boolean; test_only: boolean; languages: Record<string, LangStatus>;
  measured: Record<string, unknown>;
};

export type VoiceRuntimeStatus = {
  runtime_dir: string | null; installed: boolean; engines: EngineStatus[];
  worker: { running: boolean; engine?: string; device?: string; loaded?: boolean | null; vram_reserved_bytes?: number };
  data_dir: string; data_on_system_drive: boolean; runtime_on_system_drive: boolean; free_gb?: number;
  languages: Record<string, LanguageRow>; validated_languages?: Record<string, LanguageRow>; limits: Record<string, number>; transcription: boolean; ffmpeg: boolean;
  settings: Record<string, string>;
};

export type ConsentView = {
  id: number; speaker_name: string; relationship: "self" | "authorised"; recorded_by: string; statement: string;
  method: string; scope: { clone: boolean; generate: boolean; languages: string[]; uses: string[] };
  granted_at: string; expires_at: string | null; revoked_at: string | null; revoked_reason: string;
  state: "active" | "revoked" | "expired";
};

export type RecordingView = {
  id: number; name: string; language: string; style: string; transcript: string; transcript_source: string;
  source: string; prompt_id: string | null; seconds: number; sample_rate: number; channels: number;
  status: "ok" | "warning" | "rejected"; sha256: string; created_at: string;
  checks: { measures?: Record<string, number>; reasons?: string[]; reference_ready?: boolean; reference_reasons?: string[] };
};

export type Coverage = Record<string, { recordings: number; usable: number; seconds: number; reference: { id: number; seconds: number; version: number } | null }>;

export type VoiceProfileSummary = {
  id: number; name: string; speaker_name: string; description: string; default_language: string;
  status: "draft" | "ready" | "archived"; version: number; folder: string; created_at: string; updated_at: string;
  last_backup_at: string | null; consent: ConsentView | null; coverage: Coverage;
  engines: Record<string, { label: string; has_reference: boolean; languages: string[] }>;
};

export type VoiceProfileDetail = VoiceProfileSummary & {
  recordings: RecordingView[]; consents: ConsentView[]; generated: number;
  references: { id: number; language: string; recording_id: number | null; seconds: number; version: number; transcript: string }[];
  trainer: { languages: Record<string, { prompts: number; recorded: number; seconds: number; level: string; missing_categories: string[] }>; recorded_prompt_ids: string[] };
};

export type SegmentView = {
  i: number; text: string; spoken?: string; start: number; end: number; paragraph_end: boolean;
  status: "pending" | "done" | "failed" | "cancelled"; seconds: number; offset_s?: number; flags?: string[];
  error?: string; current_take?: number; edited?: boolean;
  takes: { take: number; file: string; seconds: number; flags: string[]; at: string }[];
};

export type GenerationView = {
  id: number; title: string; text: string; language: string; language_name: string; engine_id: string;
  model_revision: string; settings: Record<string, unknown> & { cross_language_reference?: boolean; language_status?: string };
  segments: SegmentView[]; status: "queued" | "generating" | "ready" | "failed" | "cancelled"; error: string;
  progress: { done: number; total: number }; duration_s: number;
  checks: { flags?: string[]; measures?: Record<string, number>; take?: number };
  profile: { id: number; name: string; speaker_name: string } | null; profile_deleted: boolean;
  profile_version: number; outdated: boolean; project_id: number | null; project_asset_id: number | null;
  has_audio: boolean; created_at: string; updated_at: string;
};

export type TrainerScripts = {
  categories: { id: string; label: string; style: string }[];
  prompts: { id: string; category: string; language: string; text: string; style: string }[];
  targets: Record<string, number>;
};

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const isForm = init?.body instanceof FormData;
  let r: Response;
  try {
    r = await fetch(`${API_URL}/api/voice${path}`, { ...init, headers: isForm ? init?.headers : { "Content-Type": "application/json", ...(init?.headers ?? {}) } });
  } catch {
    throw new ApiError("Could not connect to the Cinesaturn backend.", 0);
  }
  const body = await r.json().catch(() => null);
  if (!r.ok) {
    const d = body?.detail;
    const msg = typeof d === "string" ? d : d?.message ?? (Array.isArray(d) ? d.map((x: { msg?: string }) => x.msg).join("; ") : `Server returned ${r.status}`);
    throw new ApiError(msg, r.status);
  }
  return body as T;
}
const post = <T,>(path: string, data: unknown = {}) => call<T>(path, { method: "POST", body: JSON.stringify(data) });

export const voiceApi = {
  status: () => call<VoiceRuntimeStatus>("/status"),
  saveSettings: (data: { data_dir?: string; runtime_dir?: string }) => call<VoiceRuntimeStatus>("/settings", { method: "PUT", body: JSON.stringify(data) }),
  stopRuntime: () => post<VoiceRuntimeStatus>("/runtime/stop"),
  detectLanguage: (text: string) => post<{ language: string | null; mixed: boolean; note?: string }>("/detect-language", { text }),
  previewSegments: (text: string, language: string) => post<{ segments: SegmentView[]; counts: { characters: number; words: number; sentences: number } }>("/segments/preview", { text, language }),
  profiles: () => call<VoiceProfileSummary[]>("/profiles"),
  profile: (id: number) => call<VoiceProfileDetail>(`/profiles/${id}`),
  createProfile: (data: { name: string; speaker_name: string; description?: string; default_language: string }) => post<VoiceProfileDetail>("/profiles", data),
  updateProfile: (id: number, data: Partial<{ name: string; description: string; default_language: string; status: string }>) =>
    call<VoiceProfileDetail>(`/profiles/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  deleteProfile: (id: number, confirm_name: string) => post<{ deleted: number }>(`/profiles/${id}/delete`, { confirm_name }),
  addConsent: (id: number, data: Record<string, unknown>) => post<ConsentView>(`/profiles/${id}/consents`, data),
  revokeConsent: (id: number, cid: number, reason: string) => post<ConsentView>(`/profiles/${id}/consents/${cid}/revoke`, { reason }),
  uploadRecording: (id: number, file: Blob, filename: string, fields: { language: string; transcript?: string; style?: string; source?: string; prompt_id?: string }) => {
    const form = new FormData();
    form.append("file", file, filename);
    Object.entries(fields).forEach(([k, v]) => { if (v !== undefined && v !== null) form.append(k, String(v)); });
    return call<RecordingView>(`/profiles/${id}/recordings`, { method: "POST", body: form });
  },
  setTranscript: (id: number, rid: number, transcript: string) =>
    call<RecordingView>(`/profiles/${id}/recordings/${rid}`, { method: "PATCH", body: JSON.stringify({ transcript }) }),
  removeRecording: (id: number, rid: number) => post(`/profiles/${id}/recordings/${rid}/remove`),
  transcribe: (id: number, rid: number) => post<{ text: string; language: string; language_probability: number }>(`/profiles/${id}/recordings/${rid}/transcribe`),
  prepareReference: (id: number, language: string, recording_id?: number) =>
    post<{ id: number; language: string; seconds: number; version: number }>(`/profiles/${id}/references`, { language, recording_id }),
  versions: (id: number) => call<{ version: number; reason: string; created_at: string }[]>(`/profiles/${id}/versions`),
  exportProfile: (id: number, folder: string) => post<{ path: string; bytes: number }>(`/profiles/${id}/export`, { folder }),
  restoreProfile: (path: string) => post<VoiceProfileDetail>("/profiles/restore", { path }),
  trainerScripts: (language?: string) => call<TrainerScripts>(`/trainer/scripts${language ? `?language=${language}` : ""}`),
  generate: (data: Record<string, unknown>) => post<GenerationView>("/generate", data),
  generation: (id: number) => call<GenerationView>(`/generations/${id}`),
  cancel: (id: number) => post<GenerationView>(`/generations/${id}/cancel`),
  retry: (id: number) => post<GenerationView>(`/generations/${id}/retry`),
  regenerateSegment: (id: number, i: number, text?: string) => post<GenerationView>(`/generations/${id}/segments/${i}/regenerate`, { text }),
  library: (q: Record<string, string | number | undefined>) => {
    const p = new URLSearchParams();
    Object.entries(q).forEach(([k, v]) => { if (v !== undefined && v !== "") p.set(k, String(v)); });
    return call<GenerationView[]>(`/library?${p.toString()}`);
  },
  rename: (id: number, title: string) => call<GenerationView>(`/library/${id}`, { method: "PATCH", body: JSON.stringify({ title }) }),
  exportAudio: (id: number, data: { folder: string; format: "wav" | "mp3"; sample_rate?: number; channels?: number; loudness?: number | null }) =>
    post<{ path: string; bytes: number }>(`/library/${id}/export`, data),
  saveToProject: (id: number, project_id: number) => post<{ project_asset_id: number }>(`/library/${id}/save-to-project`, { project_id }),
  deleteAudio: (id: number) => post(`/library/${id}/delete`, { confirm: true }),
  audioUrl: (id: number) => `${API_URL}/api/voice/generations/${id}/audio`,
  segmentUrl: (id: number, i: number, take?: number) => `${API_URL}/api/voice/generations/${id}/segments/${i}/audio${take ? `?take=${take}` : ""}`,
  recordingUrl: (pid: number, rid: number) => `${API_URL}/api/voice/profiles/${pid}/recordings/${rid}/audio`,
  referenceUrl: (pid: number, lang: string) => `${API_URL}/api/voice/profiles/${pid}/references/${lang}/audio`,
};
