// Poster & Banner Studio API (/api/design).
import { API_URL, ApiError } from "./client";

export type DesignFormat = {
  id: string; group: "print" | "digital" | "banner" | "social"; name: string; width: number; height: number;
  dpi: number | null; bleed_px: number; safe_px: number; mm?: [number, number]; px?: [number, number]; check?: boolean;
};
export type Named = { id: string; name: string };
export type QualityLevel = Named & { scale: number; method: string; note: string };
export type FontFamily = { family: string; style: string; weights: number[]; licence: string; author: string };
export type DesignOptions = {
  categories: Named[]; styles: (Named & { prompt: string })[]; quality_levels: QualityLevel[]; formats: DesignFormat[];
  fonts: FontFamily[]; languages: { code: string; name: string }[]; roles: string[];
  models: { key: string; name: string; status: string; selectable: boolean; default: boolean }[];
  profiles: { key: string; label: string; description: string; default: boolean }[];
  upscaler: { name: string; licence: string; file: string; source: string };
  brief_fields: string[]; storage: { folder: string; files: number; bytes: number };
};

export type TextProps = {
  content: string; role: string; family: string; weight: number; size: number; color: string;
  align: "left" | "center" | "right"; valign: "top" | "middle" | "bottom"; line_height: number; letter_spacing: number;
  shadow: { color: string; blur: number; dx: number; dy: number; opacity: number } | null;
  outline: { color: string; width: number } | null; required: boolean;
};
export type ShapeProps = {
  kind: "rect" | "ellipse" | "line" | "gradient"; fill: string | null; stroke: string | null; stroke_width: number;
  radius: number; color: string; from_opacity: number; to_opacity: number; direction: "down" | "up" | "left" | "right";
};
export type ImageProps = { file: string; source: "artwork" | "upload" | "logo"; fit: "cover" | "contain" | "fill";
  iw: number; ih: number; artwork_id: number | null };
export type Layer = {
  id: string; type: "image" | "text" | "shape"; name: string; x: number; y: number; w: number; h: number;
  rotation: number; opacity: number; hidden: boolean; locked: boolean;
  text?: TextProps; shape?: ShapeProps; image?: ImageProps;
};
export type DesignDoc = {
  version: number;
  canvas: { width: number; height: number; dpi: number | null; bleed: number; safe: number; background: string };
  layers: Layer[];
};
export type Finding = { level: "error" | "warning" | "info"; code: string; message: string; fix: string | null; layer: string | null };
export type QaReport = { findings: Finding[]; counts: { error: number; warning: number; info: number }; passed: boolean };
export type Artwork = {
  id: number; status: "queued" | "running" | "succeeded" | "failed"; source: "generated" | "upload"; prompt: string;
  negative_prompt: string; model_key: string | null; model_name: string | null; quality_profile: string | null;
  quality_level: string; seed: number | null; native: [number, number]; size: [number | null, number | null];
  file: string | null; native_file: string | null; url: string | null; error: string;
  timings: { generate_ms?: number; upscale_ms?: number }; label: string | null;
  upscale: { model: string; licence: string; applied_scale: number; resample: string | null } | null;
  validation: Record<string, unknown> | null; created_at: string | null; kind?: string;
};
export type Version = {
  id: number; number: number; label: string; status: "candidate" | "approved" | "rejected"; digest: string;
  review_note: string; qa: { counts?: QaReport["counts"]; passed?: boolean; findings?: Finding[] }; document: DesignDoc;
  preview: string | null; created_at: string | null; reviewed_at: string | null;
};
export type ExportRecord = {
  id: number; version_id: number | null; format: string; width: number; height: number; dpi: number | null; bytes: number;
  sha256: string; asset_id: number | null; url: string; file: string; created_at: string | null;
  details: { render_ms: number; total_ms: number; scale: number; quality: number | null; verified: { ok: boolean };
    colour: string; approved_version: boolean };
};
export type Brief = Record<string, string> & { request?: string };
export type DesignSummary = {
  id: number; title: string; category: string; project_id: number | null; format_id: string | null; quality: string;
  style: string | null; status: string; width: number; height: number; dpi: number | null; updated_at: string | null;
  latest_version?: number | null; latest_status?: string | null; preview?: string | null;
};
export type Design = DesignSummary & {
  brief: Brief & { removed?: { field: string; value: string; reason: string }[] }; document: DesignDoc;
  project: { id: number; title: string } | null; artworks: Artwork[]; versions: Version[]; exports: ExportRecord[];
  plan: { level: string; level_name: string; native: [number, number]; scale: number; final: [number, number]; label: string };
};
export type LayoutInfo = { width: number; height: number; overflow: boolean; overflow_reason: string; missing: string;
  fallback: string; fonts_used: string[]; ink: [number, number, number, number] | null; lines: { text: string }[] };
export type BriefResult = { state: "queued" | "running" | "succeeded" | "failed"; brief?: Brief; error?: string;
  removed?: { field: string; value: string; reason: string }[]; model?: string };

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let r: Response;
  const isForm = init?.body instanceof FormData;
  try {
    r = await fetch(`${API_URL}/api/design${path}`, {
      ...init, headers: isForm ? init?.headers : { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch {
    throw new ApiError("Could not connect to the Cinesaturn backend.", 0);
  }
  const body = await r.json().catch(() => null);
  if (!r.ok) {
    const d = body?.detail;
    throw new ApiError(typeof d === "string" ? d : Array.isArray(d) ? d.map((x) => x?.msg ?? x).join("; ")
      : d?.message ?? `Server returned ${r.status}`, r.status);
  }
  return body as T;
}
const post = <T,>(path: string, data: unknown = {}) => call<T>(path, { method: "POST", body: JSON.stringify(data) });

export const designApi = {
  options: () => call<DesignOptions>("/options"),
  list: (projectId?: number) => call<DesignSummary[]>(projectId ? `?project_id=${projectId}` : ""),
  create: (data: Record<string, unknown>) => post<Design>("", data),
  get: (id: number) => call<Design>(`/${id}`),
  patch: (id: number, data: Record<string, unknown>) => call<Design>(`/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  startBrief: (request: string, category?: string, language?: string) => post<{ job_id: string }>("/brief", { request, category, language }),
  briefResult: (jobId: string, request: string) => post<BriefResult>(`/brief/${jobId}`, { request }),
  quickBrief: (request: string) => post<BriefResult>("/brief-quick", { request }),
  layout: (id: number, artworkId?: number | null) => post<Design>(`/${id}/layout`, { artwork_id: artworkId ?? null }),
  artwork: (id: number, data: Record<string, unknown>) => post<Artwork>(`/${id}/artwork`, data),
  upload: (id: number, file: File, kind: "upload" | "logo") => {
    const f = new FormData();
    f.append("file", file);
    f.append("kind", kind);
    return call<Artwork>(`/${id}/upload`, { method: "POST", body: f });
  },
  preview: (id: number, document: DesignDoc, guides: boolean) =>
    post<{ svg: string; layouts: Record<string, LayoutInfo> }>(`/${id}/preview`, { document, guides }),
  qa: (id: number, document?: DesignDoc) => post<QaReport>(`/${id}/qa`, document ? { document } : {}),
  saveVersion: (id: number, label: string) => post<Version>(`/${id}/versions`, { label }),
  restore: (id: number, versionId: number) => post<Design>(`/${id}/versions/${versionId}/restore`),
  review: (id: number, versionId: number, decision: string, note = "", acknowledge_qa = false) =>
    post<Version>(`/${id}/versions/${versionId}/review`, { decision, note, acknowledge_qa }),
  compare: (id: number, a: number, b: number) =>
    call<{ changes: { layer: string; change: string; fields?: string[] }[] }>(`/${id}/compare?a=${a}&b=${b}`),
  export: (id: number, data: Record<string, unknown>) => post<ExportRecord>(`/${id}/export`, data),
  toAsset: (id: number, exportId: number) => post<{ asset_id: number; already: boolean }>(`/${id}/exports/${exportId}/asset`),
  textCheck: (text: string, family: string, weight: number) =>
    post<{ fallback_characters: string; missing_characters: string; suggestion: string | null }>("/text/check", { text, family, weight }),
  fileUrl: (url: string | null) => (url ? `${API_URL}${url}` : ""),
};

export const fmtBytes = (n: number) => (n >= 1024 ** 2 ? `${(n / 1024 ** 2).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);
