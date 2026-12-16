import type {
  ComfyUIStatus,
  AIModel,
  AIProvider,
  AIRuntime,
  AITask,
  Brief,
  BriefValue,
  BriefVersion,
  ConceptContent,
  DirectorState,
  SceneContent,
  ScreenplayState,
  StoryboardState,
  GpuOwnership,
  ImageAsset,
  RegenerationReason,
  ImageProfile,
  ImageModel,
  ImageModelList,
  ImageState,
  VideoState,
  DialogueCoverage,
  AssetDetail,
  AssetLibraryPage,
  EditingState,
  AudioState,
  BackupInfo,
  CleanupReport,
  NetworkPolicy,
  RendererHealth,
  OperatingMode,
  StoragePaths,
  StorageDecision,
  StoragePlan,
  StorageSetupState,
  CleanupResult,
  Diagnostics,
  LfiEvidence,
  LfiNarrativeContent,
  LfiState,
  ProductionOverview,
  StudioStorage,
  AudioTake,
  MixContent,
  MixView,
  VoiceProfileView,
  RenderJobView,
  TimelineContent,
  TimelineView,
  GenerationJob,
  Project,
  ProjectDocument,
  ProjectStage,
  ProjectStages,
  StageStatus,
  WorkflowDetail,
  WorkflowSummary, ContactSheetView, DocumentSearchView
} from "../types";

// The desktop app injects the address of its local service (127.0.0.1, port chosen at start-up) before the page loads;
// development uses VITE_API_URL or the usual uvicorn port.
declare global {
  interface Window { __CINEFORGE_API__?: string }
}
export const API_URL: string =
  (typeof window !== "undefined" && window.__CINEFORGE_API__) || import.meta.env.VITE_API_URL || "http://localhost:8000";

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export type FieldErrors = Record<string, string>;

export class ApiValidationError extends ApiError {
  fieldErrors: FieldErrors;

  constructor(message: string, status: number, fieldErrors: FieldErrors) {
    super(message, status);
    this.fieldErrors = fieldErrors;
  }
}

function detailMessage(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object" && "message" in detail) return String(detail.message);
  if (Array.isArray(detail)) {
    return detail
      .map((item) => (item && typeof item === "object" && "msg" in item ? String(item.msg) : String(item)))
      .join("; ");
  }
  return fallback;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  const isForm = init?.body instanceof FormData;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...init,
      // FormData sets its own multipart boundary header.
      headers: isForm ? init?.headers : { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch {
    throw new ApiError(
      "Could not connect to Cinesaturn backend. Make sure the FastAPI server is running on port 8000.",
      0,
    );
  }

  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const errors = body?.detail?.errors;
    if (errors && typeof errors === "object") {
      throw new ApiValidationError(detailMessage(body.detail, "Invalid input"), response.status, errors);
    }
    throw new ApiError(
      detailMessage(body?.detail, `Server returned ${response.status}`),
      response.status,
    );
  }
  return body as T;
}

export const api = {
  listProjects: (options: { includeArchived?: boolean; workflowId?: string } = {}) => {
    const params = new URLSearchParams();
    if (options.includeArchived) params.set("include_archived", "true");
    if (options.workflowId) params.set("workflow_id", options.workflowId);
    const query = params.toString();
    return request<Project[]>(`/api/projects${query ? `?${query}` : ""}`);
  },

  createProject: (data: { title: string; genre: string; description: string; workflow_id: string }) =>
    request<Project>("/api/projects", { method: "POST", body: JSON.stringify(data) }),

  updateProject: (id: number, data: Partial<Pick<Project, "title" | "genre" | "description" | "status">>) =>
    request<Project>(`/api/projects/${id}`, { method: "PATCH", body: JSON.stringify(data) }),

  archiveProject: (id: number) =>
    request<Project>(`/api/projects/${id}/archive`, { method: "POST" }),

  unarchiveProject: (id: number) =>
    request<Project>(`/api/projects/${id}/unarchive`, { method: "POST" }),

  listWorkflows: () => request<WorkflowSummary[]>("/api/workflows"),

  getWorkflow: (id: string) => request<WorkflowDetail>(`/api/workflows/${id}`),

  getProjectStages: (projectId: number) =>
    request<ProjectStages>(`/api/projects/${projectId}/stages`),

  updateStage: (projectId: number, stageKey: string, status: StageStatus, notes?: string) =>
    request<ProjectStage>(`/api/projects/${projectId}/stages/${stageKey}`, {
      method: "PATCH",
      body: JSON.stringify(notes === undefined ? { status } : { status, notes }),
    }),

  getBrief: (projectId: number) => request<Brief>(`/api/projects/${projectId}/brief`),

  saveBrief: (projectId: number, data: Record<string, BriefValue>, notes = "") =>
    request<Brief>(`/api/projects/${projectId}/brief`, {
      method: "PUT",
      body: JSON.stringify({ data, notes }),
    }),

  getBriefVersions: (projectId: number) =>
    request<BriefVersion[]>(`/api/projects/${projectId}/brief/versions`),

  listDocuments: (projectId: number) =>
    request<ProjectDocument[]>(`/api/projects/${projectId}/documents`),

  uploadDocument: (projectId: number, file: File, role: string) => {
    const form = new FormData();
    form.append("file", file);
    form.append("role", role);
    return request<ProjectDocument>(`/api/projects/${projectId}/documents`, { method: "POST", body: form });
  },

  aiProviders: () => request<AIProvider[]>("/api/ai/providers"),
  aiModels: () => request<AIModel[]>("/api/ai/models"),
  aiTasks: () => request<Record<string, AITask>>("/api/ai/tasks"),
  aiRuntime: () => request<AIRuntime>("/api/ai/runtime"),
  aiUnload: (providerId: string) =>
    request<{ provider: string; unloaded: string[] }>(`/api/ai/providers/${providerId}/unload`, { method: "POST" }),
  submitJob: (body: { task: string; prompt: string; system?: string; project_id?: number }) =>
    request<GenerationJob>("/api/ai/jobs", { method: "POST", body: JSON.stringify(body) }),
  getJob: (id: string) => request<GenerationJob>(`/api/ai/jobs/${id}`),

  directorState: (projectId: number) => request<DirectorState>(`/api/projects/${projectId}/director`),
  generateConcepts: (projectId: number, count: number, direction: string) =>
    request<GenerationJob>(`/api/projects/${projectId}/director/concepts`, {
      method: "POST",
      body: JSON.stringify({ count, direction }),
    }),
  selectConcept: (projectId: number, outputId: number, conceptId: string, versionId?: number) =>
    request<DirectorState>(`/api/projects/${projectId}/director/concepts/${outputId}/select`, {
      method: "POST",
      body: JSON.stringify({ concept_id: conceptId, version_id: versionId ?? null }),
    }),
  editConcept: (projectId: number, outputId: number, conceptId: string, content: ConceptContent, summary: string,
                baseVersionId: number | null) =>
    request<DirectorState>(`/api/projects/${projectId}/director/concepts/${outputId}/${conceptId}`, {
      method: "PUT",
      body: JSON.stringify({ content, summary, base_version_id: baseVersionId }),
    }),
  refineConcept: (projectId: number, outputId: number, conceptId: string, instruction: string) =>
    request<GenerationJob>(`/api/projects/${projectId}/director/concepts/${outputId}/${conceptId}/refine`, {
      method: "POST",
      body: JSON.stringify({ instruction }),
    }),
  regenerateConcept: (projectId: number, outputId: number, conceptId: string, direction: string) =>
    request<GenerationJob>(`/api/projects/${projectId}/director/concepts/${outputId}/${conceptId}/regenerate`, {
      method: "POST",
      body: JSON.stringify({ direction }),
    }),
  decideConceptRevision: (projectId: number, outputId: number, versionId: number, accept: boolean) =>
    request<DirectorState>(
      `/api/projects/${projectId}/director/concepts/${outputId}/revisions/${versionId}/${accept ? "accept" : "reject"}`,
      { method: "POST" },
    ),
  restoreConceptVersion: (projectId: number, outputId: number, versionId: number) =>
    request<DirectorState>(`/api/projects/${projectId}/director/concepts/${outputId}/restore`, {
      method: "POST",
      body: JSON.stringify({ version_id: versionId }),
    }),
  duplicateConcept: (projectId: number, outputId: number, versionId: number) =>
    request<DirectorState>(`/api/projects/${projectId}/director/concepts/${outputId}/duplicate`, {
      method: "POST",
      body: JSON.stringify({ version_id: versionId }),
    }),
  generatePlan: (projectId: number, direction: string) =>
    request<GenerationJob>(`/api/projects/${projectId}/director/plan`, {
      method: "POST",
      body: JSON.stringify({ direction }),
    }),
  approvePlan: (projectId: number, outputId: number, acknowledgeWarnings = false) =>
    request<DirectorState>(`/api/projects/${projectId}/director/plan/${outputId}/approve`, {
      method: "POST",
      body: JSON.stringify({ acknowledge_warnings: acknowledgeWarnings }),
    }),

  screenplayState: (projectId: number) => request<ScreenplayState>(`/api/projects/${projectId}/screenplay`),
  generateScreenplay: (projectId: number) =>
    request<ScreenplayState>(`/api/projects/${projectId}/screenplay/generate`, { method: "POST" }),
  reviseScene: (projectId: number, screenplayId: number, number: number, notes: string) =>
    request<ScreenplayState>(`/api/projects/${projectId}/screenplay/${screenplayId}/scenes/${number}/revise`, {
      method: "POST",
      body: JSON.stringify({ notes }),
    }),
  editScene: (projectId: number, screenplayId: number, number: number, content: SceneContent) =>
    request<ScreenplayState>(`/api/projects/${projectId}/screenplay/${screenplayId}/scenes/${number}`, {
      method: "PUT",
      body: JSON.stringify(content),
    }),
  regenerateFailed: (projectId: number, screenplayId: number) =>
    request<ScreenplayState>(`/api/projects/${projectId}/screenplay/${screenplayId}/regenerate-failed`, {
      method: "POST",
    }),
  approveScreenplay: (projectId: number, screenplayId: number, acknowledgeWarnings: boolean) =>
    request<ScreenplayState>(`/api/projects/${projectId}/screenplay/${screenplayId}/approve`, {
      method: "POST",
      body: JSON.stringify({ acknowledge_warnings: acknowledgeWarnings }),
    }),
  screenplayExportUrl: (projectId: number, screenplayId: number) =>
    `${API_URL}/api/projects/${projectId}/screenplay/${screenplayId}/export.fountain`,

  storyboardState: (projectId: number) => request<StoryboardState>(`/api/projects/${projectId}/storyboard`),
  proposeIdentities: (projectId: number) =>
    request<StoryboardState>(`/api/projects/${projectId}/storyboard/identities/propose`, { method: "POST" }),
  editIdentity: (projectId: number, identityId: number, promptFragment: string, presentation?: string, age?: string) =>
    request<StoryboardState>(`/api/projects/${projectId}/storyboard/identities/${identityId}`, {
      method: "PUT",
      body: JSON.stringify({ prompt_fragment: promptFragment, ...(presentation !== undefined ? { presentation } : {}),
        ...(age !== undefined ? { age } : {}) }),
    }),
  setReference: (projectId: number, identityId: number, assetId: number, crop?: number[]) =>
    request<StoryboardState>(`/api/projects/${projectId}/storyboard/identities/${identityId}/reference`, {
      method: "POST", body: JSON.stringify({ asset_id: assetId, crop: crop ?? null }),
    }),
  uploadReference: (projectId: number, identityId: number, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<StoryboardState>(`/api/projects/${projectId}/storyboard/identities/${identityId}/reference/upload`, {
      method: "POST", body: form,
    });
  },
  generateReferences: (projectId: number, identityId: number, count = 2) =>
    request<{ queued: number; job_ids: string[] }>(
      `/api/projects/${projectId}/storyboard/identities/${identityId}/reference/generate`,
      { method: "POST", body: JSON.stringify({ count }) },
    ),
  clearReference: (projectId: number, identityId: number) =>
    request<StoryboardState>(`/api/projects/${projectId}/storyboard/identities/${identityId}/reference`, { method: "DELETE" }),
  checkConsistency: (projectId: number, assetIds?: number[]) =>
    request<{ queued: number; job_ids: string[] }>(`/api/projects/${projectId}/images/consistency`, {
      method: "POST", body: JSON.stringify({ asset_ids: assetIds ?? null }),
    }),
  lockIdentity: (projectId: number, identityId: number, locked: boolean) =>
    request<StoryboardState>(
      `/api/projects/${projectId}/storyboard/identities/${identityId}/${locked ? "lock" : "unlock"}`,
      { method: "POST" },
    ),
  generateStoryboard: (projectId: number) =>
    request<StoryboardState>(`/api/projects/${projectId}/storyboard/generate`, { method: "POST" }),
  reviseStoryboardScene: (projectId: number, storyboardId: number, number: number, notes: string) =>
    request<StoryboardState>(`/api/projects/${projectId}/storyboard/${storyboardId}/scenes/${number}/revise`, {
      method: "POST",
      body: JSON.stringify({ notes }),
    }),
  regenerateStoryboardFailed: (projectId: number, storyboardId: number) =>
    request<StoryboardState>(`/api/projects/${projectId}/storyboard/${storyboardId}/regenerate-failed`, {
      method: "POST",
    }),
  approveStoryboard: (projectId: number, storyboardId: number, acknowledgeWarnings: boolean) =>
    request<StoryboardState>(`/api/projects/${projectId}/storyboard/${storyboardId}/approve`, {
      method: "POST",
      body: JSON.stringify({ acknowledge_warnings: acknowledgeWarnings }),
    }),
  storyboardSpecsUrl: (projectId: number, storyboardId: number) =>
    `${API_URL}/api/projects/${projectId}/storyboard/${storyboardId}/image-specs.json`,
  imageState: (projectId: number) => request<ImageState>(`/api/projects/${projectId}/images`),
  generateImages: (projectId: number, mode: "missing" | "selected", shotIds?: string[], profile?: string) =>
    request<{ queued: number; job_ids: string[] }>(`/api/projects/${projectId}/images/generate`, {
      method: "POST",
      body: JSON.stringify({ mode, shot_ids: shotIds ?? null, ...(profile ? { profile } : {}) }),
    }),
  imageProfiles: () => request<ImageProfile[]>("/api/images/profiles"),
  renderTextCards: (projectId: number, shotIds?: string[]) =>
    request<{ created: ImageAsset[] }>(`/api/projects/${projectId}/images/text-cards`, {
      method: "POST",
      body: JSON.stringify({ shot_ids: shotIds ?? null }),
    }),
  videoState: (projectId: number) => request<VideoState>(`/api/projects/${projectId}/video`),
  generateClips: (projectId: number, mode: "missing" | "selected", shotIds?: string[], prompts?: Record<string, string>) =>
    request<{ queued: number; job_ids: string[] }>(`/api/projects/${projectId}/video/generate`, {
      method: "POST",
      body: JSON.stringify({ mode, shot_ids: shotIds ?? null, prompts: prompts ?? null }),
    }),
  lipSync: (projectId: number, shotId: string, speechAssetId: number | null = null, prompt = "") =>
    request<{ queued: number; job_ids: string[] }>(`/api/projects/${projectId}/video/lipsync`, {
      method: "POST",
      body: JSON.stringify({ shot_id: shotId, speech_asset_id: speechAssetId, prompt }),
    }),
  reviewAsset: (assetId: number, decision: "approve" | "reject" | "reset", note = "", acknowledgeFlags = false) =>
    request<ImageAsset>(`/api/assets/${assetId}/${decision}`, {
      method: "POST", body: JSON.stringify({ note, ...(acknowledgeFlags ? { acknowledge_flags: true } : {}) }),
    }),
  regenerateAsset: (assetId: number, reason: RegenerationReason, identity: string | null = null,
    model: string | null = null, profile: string | null = null) =>
    request<{ queued: number; job_ids: string[] }>(`/api/assets/${assetId}/regenerate`, {
      method: "POST", body: JSON.stringify({ reason, identity, ...(model ? { model } : {}), ...(profile ? { profile } : {}) }),
    }),
  imageModels: (refresh = false, autoValidate = false) =>
    request<ImageModelList>(`/api/images/models?refresh=${refresh}&auto_validate=${autoValidate}`),
  rescanImageModels: () => request<ImageModelList>("/api/images/models/rescan", { method: "POST" }),
  validateImageModel: (key: string) =>
    request<{ started: string }>("/api/images/models/validate", { method: "POST", body: JSON.stringify({ key }) }),
  setDefaultImageModel: (key: string) =>
    request<ImageModel>("/api/images/models/default", { method: "PUT", body: JSON.stringify({ key }) }),
  setShotImageSettings: (projectId: number, shotId: string, body: { model?: string | null; profile?: string | null; use_default_model?: boolean }) =>
    request<{ shot_id: string; model_key: string | null; quality_profile: string | null }>(
      `/api/projects/${projectId}/images/shots/${encodeURIComponent(shotId)}/settings`, { method: "PUT", body: JSON.stringify(body) }),
  dialogueCoverage: (projectId: number) => request<DialogueCoverage>(`/api/projects/${projectId}/video/dialogue`),
  chooseDialogueShot: (projectId: number, lineKey: string, mode: "lipsync" | "voice_over" | "auto", shotId: string | null = null) =>
    request<DialogueCoverage>(`/api/projects/${projectId}/video/dialogue/${encodeURIComponent(lineKey)}`, {
      method: "PUT", body: JSON.stringify({ mode, shot_id: shotId }),
    }),
  lipSyncAll: (projectId: number) =>
    request<{ queued: number; job_ids: string[]; skipped: string[] }>(`/api/projects/${projectId}/video/lipsync-all`, { method: "POST" }),
  assets: (f: { projectId?: number; status?: string; search?: string; limit?: number; offset?: number }) => {
    const q = new URLSearchParams();
    if (f.projectId !== undefined) q.set("project_id", String(f.projectId));
    if (f.status) q.set("status", f.status);
    if (f.search) q.set("search", f.search);
    q.set("limit", String(f.limit ?? 60));
    q.set("offset", String(f.offset ?? 0));
    return request<AssetLibraryPage>(`/api/assets?${q.toString()}`);
  },
  asset: (assetId: number, verify = false) => request<AssetDetail>(`/api/assets/${assetId}${verify ? "?verify=true" : ""}`),
  editingState: (projectId: number) => request<EditingState>(`/api/projects/${projectId}/timeline`),
  generateTimeline: (projectId: number, format: string, fps = 24) =>
    request<TimelineView>(`/api/projects/${projectId}/timeline/generate`, { method: "POST", body: JSON.stringify({ format: format || null, fps }) }),
  saveTimeline: (projectId: number, timelineId: number, content: TimelineContent, note: string) =>
    request<TimelineView>(`/api/projects/${projectId}/timeline/${timelineId}`, { method: "PUT", body: JSON.stringify({ content, note }) }),
  refreshTimelineMedia: (projectId: number, timelineId: number) =>
    request<TimelineView>(`/api/projects/${projectId}/timeline/${timelineId}/refresh-media`, { method: "POST" }),
  approveTimeline: (projectId: number, timelineId: number, acknowledge: boolean) =>
    request<TimelineView>(`/api/projects/${projectId}/timeline/${timelineId}/approve`, {
      method: "POST", body: JSON.stringify({ acknowledge_warnings: acknowledge }),
    }),
  renderTimeline: (projectId: number, timelineId: number, scene: number | null) =>
    request<RenderJobView>(`/api/projects/${projectId}/timeline/${timelineId}/render`, {
      method: "POST", body: JSON.stringify({ kind: "preview", scene }),
    }),
  renderFinal: (projectId: number, timelineId: number, settings: Record<string, unknown>) =>
    request<RenderJobView>(`/api/projects/${projectId}/timeline/${timelineId}/final`, { method: "POST", body: JSON.stringify(settings) }),
  retryRender: (projectId: number, jobId: string) =>
    request<RenderJobView>(`/api/projects/${projectId}/renders/${jobId}/retry`, { method: "POST" }),
  fullReview: (projectId: number, jobId: string, watchedSeconds: number, tracking: "player" | "unavailable", note = "") =>
    request<RenderJobView>(`/api/projects/${projectId}/renders/${jobId}/full-review`, {
      method: "POST", body: JSON.stringify({ confirmed: true, watched_seconds: watchedSeconds, tracking, note }),
    }),
  contactSheetReview: (projectId: number, jobId: string, reviewed: boolean, note = "") =>
    request<RenderJobView>(`/api/projects/${projectId}/renders/${jobId}/contact-sheet-review`, {
      method: "POST", body: JSON.stringify({ reviewed, note }),
    }),
  rerunFilmReview: (projectId: number, jobId: string) =>
    request<RenderJobView>(`/api/projects/${projectId}/renders/${jobId}/film-review`, { method: "POST" }),
  approveFilm: (projectId: number, jobId: string, acknowledge: boolean, contactSheetReviewed = false) =>
    request<RenderJobView>(`/api/projects/${projectId}/renders/${jobId}/approve`, {
      method: "POST", body: JSON.stringify({ acknowledge_warnings: acknowledge, contact_sheet_reviewed: contactSheetReviewed }),
    }),
  searchDocuments: (projectId: number, q: string, rerank = false) =>
    request<DocumentSearchView>(`/api/projects/${projectId}/search?${new URLSearchParams({ q, rerank: String(rerank) })}`),
  contactSheet: (projectId: number, jobId: string) =>
    request<ContactSheetView>(`/api/projects/${projectId}/renders/${jobId}/contact-sheet`),
  cancelRender: (projectId: number, jobId: string) =>
    request<RenderJobView>(`/api/projects/${projectId}/renders/${jobId}/cancel`, { method: "POST" }),
  audioState: (projectId: number) => request<AudioState>(`/api/projects/${projectId}/audio`),
  speechVoices: (modelId: string) => request<{ id: string; gender?: string; culture?: string }[]>(`/api/audio/models/${modelId}/voices`),
  initVoices: (projectId: number) => request<VoiceProfileView[]>(`/api/projects/${projectId}/audio/voices/init`, { method: "POST" }),
  updateVoice: (projectId: number, profileId: number, data: Partial<VoiceProfileView> & { unlock?: boolean }) =>
    request<VoiceProfileView>(`/api/projects/${projectId}/audio/voices/${profileId}`, { method: "PUT", body: JSON.stringify(data) }),
  generateSpeech: (projectId: number, mode: "missing" | "selected", lineKeys?: string[]) =>
    request<{ queued: number }>(`/api/projects/${projectId}/audio/speech`, { method: "POST", body: JSON.stringify({ mode, line_keys: lineKeys ?? null }) }),
  importAudio: async (projectId: number, file: File, category: string, licence: string, sourceNote: string) => {
    const form = new FormData();
    form.append("file", file);
    form.append("category", category);
    form.append("licence", licence);
    form.append("source_note", sourceNote);
    const response = await fetch(`${API_URL}/api/projects/${projectId}/audio/import`, { method: "POST", body: form });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(typeof body.detail === "string" ? body.detail : "Import failed.");
    }
    return (await response.json()) as AudioTake;
  },
  generateMix: (projectId: number) => request<MixView>(`/api/projects/${projectId}/audio/mix/generate`, { method: "POST" }),
  saveMix: (projectId: number, mixId: number, content: MixContent, note: string) =>
    request<MixView>(`/api/projects/${projectId}/audio/mix/${mixId}`, { method: "PUT", body: JSON.stringify({ content, note }) }),
  refreshMixSpeech: (projectId: number, mixId: number) => request<MixView>(`/api/projects/${projectId}/audio/mix/${mixId}/refresh-speech`, { method: "POST" }),
  renderMix: (projectId: number, mixId: number) => request<MixView>(`/api/projects/${projectId}/audio/mix/${mixId}/render`, { method: "POST" }),
  approveMix: (projectId: number, mixId: number, acknowledge: boolean) =>
    request<MixView>(`/api/projects/${projectId}/audio/mix/${mixId}/approve`, { method: "POST", body: JSON.stringify({ acknowledge_warnings: acknowledge }) }),
  importSubtitles: (projectId: number, mixId: number, text: string) =>
    request<MixView>(`/api/projects/${projectId}/audio/mix/${mixId}/subtitles`, { method: "POST", body: JSON.stringify({ text }) }),
  previewWithAudio: (projectId: number, mixId: number) =>
    request<RenderJobView>(`/api/projects/${projectId}/audio/mix/${mixId}/preview`, { method: "POST" }),
  overview: (projectId: number) => request<ProductionOverview>(`/api/projects/${projectId}/overview`),
  syncStages: (projectId: number) =>
    request<{ changes: { stage: string; result: string }[] }>(`/api/projects/${projectId}/stages/sync`, { method: "POST" }),
  duplicateProject: (projectId: number, title: string) =>
    request<Project>(`/api/projects/${projectId}/duplicate`, { method: "POST", body: JSON.stringify({ title }) }),
  storage: () => request<StudioStorage>("/api/system/storage"),
  backups: () => request<BackupInfo[]>("/api/system/backups"),
  diagnostics: () => request<Diagnostics>("/api/system/diagnostics"),
  operatingMode: () => request<OperatingMode>("/api/system/mode"),
  storagePaths: () => request<StoragePaths>("/api/system/paths"),
  storageSetup: () => request<StorageSetupState>("/api/system/storage-setup"),
  storageSetupPlan: (target: string) =>
    request<StoragePlan>("/api/system/storage-setup/plan", { method: "POST", body: JSON.stringify({ target }) }),
  storageSetupDecide: (decision: StorageDecision, target?: string) =>
    request<{ decision: NonNullable<StorageSetupState["decision"]>; plan: StoragePlan | null; state: StorageSetupState }>(
      "/api/system/storage-setup/decision", { method: "POST", body: JSON.stringify({ decision, target: target ?? null }) }),
  networkPolicy: () => request<NetworkPolicy>("/api/system/network"),
  rendererHealth: () => request<RendererHealth>("/api/render/health?refresh=true"),
  setFfmpegPath: (path: string | null) =>
    request<RendererHealth>("/api/render/ffmpeg-path", { method: "PUT", body: JSON.stringify({ path }) }),
  cleanupReport: () => request<CleanupReport>("/api/system/cleanup"),
  cleanupMove: (ids: string[], confirm: string) =>
    request<CleanupResult>("/api/system/cleanup", { method: "POST", body: JSON.stringify({ ids, confirm }) }),
  createBackup: (note: string) => request<{ started: boolean }>("/api/system/backups", { method: "POST", body: JSON.stringify({ note }) }),
  verifyBackup: (name: string) =>
    request<{ ok: boolean; files_checked: number; hash_mismatches: string[]; database_integrity: string; projects: number }>(
      `/api/system/backups/${encodeURIComponent(name)}/verify`, { method: "POST" }),
  lfiState: (projectId: number) => request<LfiState>(`/api/projects/${projectId}/lfi`),
  lfiPage: (projectId: number, documentId: string, page: number) =>
    request<{ text: string; filename: string; page_count: number; ocr_required: boolean; page_basis: string }>(
      `/api/projects/${projectId}/lfi/documents/${documentId}/pages/${page}`),
  lfiExtract: (projectId: number) => request<unknown>(`/api/projects/${projectId}/lfi/extract`, { method: "POST" }),
  lfiAnalyse: (projectId: number) => request<unknown>(`/api/projects/${projectId}/lfi/discrepancies/analyse`, { method: "POST" }),
  lfiResolve: (projectId: number, id: number, status: string, note: string) =>
    request<unknown>(`/api/projects/${projectId}/lfi/discrepancies/${id}`, { method: "POST", body: JSON.stringify({ status, note }) }),
  lfiReview: (projectId: number, evidenceId: string, body: { action: string; comment?: string; statement?: string; evidence_type?: string }) =>
    request<LfiEvidence>(`/api/projects/${projectId}/lfi/evidence/${evidenceId}`, { method: "POST", body: JSON.stringify(body) }),
  lfiBulk: (projectId: number, ids: string[], action: string, comment = "") =>
    request<unknown>(`/api/projects/${projectId}/lfi/evidence/bulk`, { method: "POST", body: JSON.stringify({ evidence_ids: ids, action, comment }) }),
  lfiAddEvidence: (projectId: number, body: Record<string, unknown>) =>
    request<LfiEvidence>(`/api/projects/${projectId}/lfi/evidence`, { method: "POST", body: JSON.stringify(body) }),
  lfiBuildRecord: (projectId: number) => request<unknown>(`/api/projects/${projectId}/lfi/record/build`, { method: "POST" }),
  lfiEditRecord: (projectId: number, id: number, body: { reviewer_summary: string; reviewer_notes: string }) =>
    request<unknown>(`/api/projects/${projectId}/lfi/record/${id}`, { method: "PUT", body: JSON.stringify(body) }),
  lfiApproveRecord: (projectId: number, id: number, acknowledge: boolean, note: string) =>
    request<unknown>(`/api/projects/${projectId}/lfi/record/${id}/approve`, { method: "POST", body: JSON.stringify({ acknowledge_warnings: acknowledge, note }) }),
  lfiDraftNarrative: (projectId: number) => request<unknown>(`/api/projects/${projectId}/lfi/narrative/draft`, { method: "POST" }),
  lfiAiNarrative: (projectId: number) => request<unknown>(`/api/projects/${projectId}/lfi/narrative/ai`, { method: "POST" }),
  lfiEditNarrative: (projectId: number, id: number, content: LfiNarrativeContent) =>
    request<unknown>(`/api/projects/${projectId}/lfi/narrative/${id}`, { method: "PUT", body: JSON.stringify({ content }) }),
  lfiApproveNarrative: (projectId: number, id: number, acknowledge: boolean, note: string) =>
    request<unknown>(`/api/projects/${projectId}/lfi/narrative/${id}/approve`, { method: "POST", body: JSON.stringify({ acknowledge_warnings: acknowledge, note }) }),
  lfiRebuildPlan: (projectId: number) => request<unknown>(`/api/projects/${projectId}/lfi/plan/rebuild`, { method: "POST" }),
  lfiAudit: (projectId: number) => request<{ at: string; what: string; detail: string; by: string }[]>(`/api/projects/${projectId}/lfi/audit`),
  gpuState: () => request<GpuOwnership & { live: Record<string, unknown> }>("/api/ai/gpu"),
  comfyuiStatus: () => request<ComfyUIStatus>("/api/ai/comfyui"),
  comfyuiStart: () => request<ComfyUIStatus>("/api/ai/comfyui/start", { method: "POST" }),
  comfyuiStop: () => request<{ stopped: boolean; reason?: string; status: ComfyUIStatus }>("/api/ai/comfyui/stop", { method: "POST" }),
  comfyuiSettings: (body: { auto_start?: boolean; comfyui_dir?: string | null; python?: string | null; startup_timeout_seconds?: number }) =>
    request<ComfyUIStatus>("/api/ai/comfyui/settings", { method: "PUT", body: JSON.stringify(body) }),
  gpuRelease: () => request<GpuOwnership>("/api/ai/gpu/release", { method: "POST" }),
  gpuRecover: () => request<GpuOwnership>("/api/ai/gpu/recover", { method: "POST" }),
  storyboardCsvUrl: (projectId: number, storyboardId: number) =>
    `${API_URL}/api/projects/${projectId}/storyboard/${storyboardId}/shot-list.csv`,

  // Top bar: global search and the notification centre (local database only).
  globalSearch: (q: string, signal?: AbortSignal) =>
    request<SearchResponse>(`/api/search?q=${encodeURIComponent(q)}`, { signal }),
  notifications: () => request<NotificationList>("/api/notifications"),
  markNotificationsRead: (ids: string[]) =>
    request<{ marked: number }>("/api/notifications/read", { method: "POST", body: JSON.stringify({ ids }) }),
  markAllNotificationsRead: () => request<{ marked: number }>("/api/notifications/read-all", { method: "POST" }),

  // Storage Manager and Trash (local files only).
  storageReport: (models = true) => request<StorageReport>(`/api/storage/report?models=${models}`),
  deletePreview: (items: DeleteRef[]) =>
    request<DeletePreview>("/api/storage/preview", { method: "POST", body: JSON.stringify({ items }) }),
  moveToTrash: (items: DeleteRef[]) =>
    request<TrashResult>("/api/storage/trash", { method: "POST", body: JSON.stringify({ items, confirm: true }) }),
  listTrash: () => request<TrashList>("/api/storage/trash"),
  restoreTrash: (ids: number[]) =>
    request<{ restored: number; results: { id: number; ok: boolean; reason?: string; label?: string }[] }>(
      "/api/storage/trash/restore", { method: "POST", body: JSON.stringify({ ids }) }),
  purgeTrash: (ids: number[], confirmBackups = false) =>
    request<PurgeResult>("/api/storage/trash/purge",
      { method: "POST", body: JSON.stringify({ ids, confirm: true, confirm_backups: confirmBackups }) }),
  emptyTrash: (confirm: string, confirmBackups = false) =>
    request<PurgeResult>("/api/storage/trash/empty",
      { method: "POST", body: JSON.stringify({ confirm, confirm_backups: confirmBackups }) }),
  storageInventory: (category: string) => request<StorageInventory>(`/api/storage/inventory/${encodeURIComponent(category)}`),
  storageFileUrl: (id: string, download = false) =>
    `${API_URL}/api/storage/file?id=${encodeURIComponent(id)}${download ? "&download=true" : ""}`,
  unusedAssets: () => request<UnusedList>("/api/storage/unused"),
  temporaryFiles: () => request<TempList>("/api/storage/temporary"),
  cleanTemporary: (ids: string[]) =>
    request<{ removed: number; freed_bytes: number; skipped: { id: string; reason: string }[] }>(
      "/api/storage/temporary/clean", { method: "POST", body: JSON.stringify({ ids, confirm: true }) }),

  // Shared processing progress (read from the backend's job records).
  jobs: () => request<JobList>("/api/jobs"),
  cancelJob: (id: string) => request<{ job: JobEntry | null }>(`/api/jobs/${encodeURIComponent(id)}/cancel`, { method: "POST" }),
};

export type DeleteRef = {
  kind: "asset" | "render" | "timeline" | "design" | "design_export" | "document" | "file" | "backup" | "project";
  id: number | string;
};
export type DeletePlan = {
  kind: string; id: string; label: string; type: string; project_id: number | null; project: string; location: string;
  bytes: number; files: number; ok: boolean; reason: string; warnings: string[]; details: Record<string, number | boolean | string | null>;
};
export type DeletePreview = { items: DeletePlan[]; count: number; bytes: number; refused: number };
export type TrashResult = { trashed: (DeletePlan & { trash_id: number })[]; refused: DeletePlan[]; bytes: number };
export type TrashEntry = {
  id: number; kind: string; ref_id: string; label: string; type: string; project_id: number | null; project: string;
  location: string; bytes: number; files: number; status: string; note: string; deleted_at: string | null;
};
export type TrashList = {
  items: TrashEntry[]; count: number; bytes: number; on_disk_bytes: number; location: string; backup_location?: string;
};
export type PurgeResult = { purged: number; freed_bytes: number; results: { id: number; ok: boolean; reason?: string }[] };
export type StorageCategory = {
  key: string; label: string; count: number; bytes: number; note: string; path: string; unit?: "files" | "items";
};
export type StorageReport = {
  drive: { total: number; used: number; free: number; path: string }; managed_bytes: number; data_dir: string;
  backup_dir: string; categories: StorageCategory[];
  models: { key: string; label: string; bytes: number; count: number; paths: string[] }[];
};
export type UnusedItem = {
  kind: "asset" | "file"; id: number | null; name: string; type: string; path: string; bytes: number;
  modified: string | null; project: string; status: string; reason: string; safe: boolean; missing?: boolean;
};
export type UnusedList = { items: UnusedItem[]; safe_count: number; safe_bytes: number; uncertain_count: number };
export type TempItem = {
  id: string; kind: string; name: string; path: string; bytes: number; modified: string; reason: string; in_use?: boolean;
};
export type TempList = { items: TempItem[]; bytes: number; in_use?: number };
export type InventoryItem = {
  id: string; name: string; ext: string; media: string; bytes: number; created: string | null; modified: string | null;
  path: string; project_id: number | null; project: string; workflow: string; category: string; section: string;
  missing: boolean; ref: DeleteRef | null; ok: boolean; reason: string; status: string; status_label: string;
  in_use: boolean; note: string; record: string; preview: boolean; warnings?: string[];
};
export type InventoryTotals = { files: number; bytes: number; eligible: number; protected: number; in_use: number; missing: number };
export type InventoryProject = {
  id: number; title: string; workflow: string; archived: boolean; files: number; bytes: number; approved: number;
  sections: { key: string; label: string; files: number; bytes: number }[];
};
export type StorageInventory = {
  category: string; label: string; items: InventoryItem[]; totals: InventoryTotals; root: string;
  projects?: InventoryProject[];
};
export type JobStatus = "queued" | "starting" | "preparing" | "processing" | "validating" | "finalising" | "completed" | "failed" | "cancelled";
export type JobEntry = {
  id: string; source: string; project_id: number | null; project: string; operation: string; module: string;
  status: JobStatus; stage: string; percent: number | null; done: number | null; total: number | null; unit: string;
  started_at: string | null; updated_at: string | null; finished_at: string | null; elapsed_s: number | null;
  eta_s: number | null; error: string | null; result: string | null; can_cancel: boolean; retry: string | null;
  partial: string | null; items: { label: string; status: string }[]; stalled: boolean; active: boolean;
  target: WorkspaceTarget;
};
export type JobList = { items: JobEntry[]; active: number; server_time: string };

/** Where a search result or notification leads: a studio page and, when it belongs to one, a project. */
export type WorkspaceTarget = { page: string; project_id: number | null };
export type SearchResult = { id: string; title: string; description: string; target: WorkspaceTarget };
export type SearchGroup = { key: string; label: string; results: SearchResult[] };
export type SearchResponse = { query: string; groups: SearchGroup[]; total: number };
export type AppNotification = {
  id: string; category: "approval" | "job" | "render" | "system"; severity: "action" | "success" | "error" | "warning";
  title: string; detail: string; at: string | null; target: WorkspaceTarget; read: boolean;
};
export type NotificationList = { items: AppNotification[]; unread: number };
