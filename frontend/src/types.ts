export type Project = {
  id: number;
  title: string;
  genre: string;
  description: string;
  status: string;
  created_at: string;
  workflow_id: string;
  workflow_name: string;
  updated_at: string | null;
  archived_at: string | null;
  progress: number;
  current_stage: string | null;
};

export type WorkflowSummary = {
  id: string;
  name: string;
  category: string;
  domain: string;
  status: "active" | "planned";
  version: string;
  description: string;
  icon: string;
  default_genre: string;
  stage_count: number;
  required_inputs: string[];
};

export type WorkflowStageInfo = {
  key: string;
  label: string;
  description: string;
  engine: string;
  domain: string;
  requires_approval: boolean;
  sequence: number;
};

export type WorkflowDetail = Omit<WorkflowSummary, "stage_count"> & {
  stages: WorkflowStageInfo[];
};

export type StageStatus =
  | "not_started"
  | "in_progress"
  | "in_review"
  | "approved"
  | "completed"
  | "needs_revision"
  | "skipped";

export type ProjectStage = WorkflowStageInfo & {
  status: StageStatus;
  exit_conditions: ExitCondition[];
  manual: boolean;
  optional?: boolean;
  notes: string;
  started_at: string | null;
  completed_at: string | null;
  approved_at: string | null;
};

export type ProjectStages = {
  project_id: number;
  workflow_id: string;
  workflow_name: string;
  progress: number;
  current_stage: string | null;
  stages: ProjectStage[];
};

export type ExitCondition = {
  name: string;
  description: string;
  satisfied: boolean;
  reason: string | null;
};

export type BriefField = {
  key: string;
  label: string;
  type: "text" | "textarea" | "select" | "number" | "file" | "list";
  required: boolean;
  options: string[];
  help: string;
};

export type BriefValue = string | number | string[];

export type Brief = {
  version: number;
  data: Record<string, BriefValue>;
  notes: string;
  source: "user" | "ai" | null;
  created_at: string | null;
  approved_at: string | null;
  missing_required: string[];
  complete: boolean;
  fields: BriefField[];
};

export type BriefVersion = {
  version: number;
  source: "user" | "ai";
  notes: string;
  created_at: string;
  approved_at: string | null;
  data: Record<string, BriefValue>;
};

export type ProjectDocument = {
  id: number;
  document_id: string;
  role: string;
  original_filename: string;
  format: string;
  status: "extracted" | "ocr_required" | string;
  page_count: number | null;
  size_bytes: number;
  message: string;
  uploaded_at: string;
};

export type ProviderHealth = {
  status: "online" | "offline";
  version?: string | null;
  detail?: string;
  devices?: { name: string; vram_total_bytes: number; vram_free_bytes: number }[];
};

export type AIProvider = {
  id: string;
  kind: string;
  base_url: string;
  enabled: boolean;
  locality: "local" | "remote";
  description: string;
  health: ProviderHealth | null;
};

export type AIModel = {
  id: string;
  provider: string;
  model_name: string;
  capabilities: string[];
  vram_gb: number | null;
  context_length: number | null;
  default_options: Record<string, unknown>;
  think: boolean | null;
  keep_alive: string | null;
  notes: string;
  installed: boolean | null;
};

export type AITask = {
  model: string;
  capability: string;
  fallbacks: string[];
  description: string;
};

export type AIRuntime = {
  gpu_exclusive: boolean;
  gpus: {
    name: string;
    memory_used_mib: number | null;
    memory_total_mib: number | null;
    utilization_percent: number | null;
    temperature_c: number | null;
  }[] | null;
  loaded_models: { name: string; provider: string; vram_bytes: number | null; context_length: number | null }[];
};

export type GenerationJob = {
  id: string;
  project_id: number | null;
  task: string;
  provider_id: string;
  model_id: string;
  status: "queued" | "running" | "succeeded" | "failed";
  result_text: string | null;
  result_json: unknown;
  error_code: string | null;
  error_message: string | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  duration_ms: number | null;
  load_ms: number | null;
  generation_ms: number | null;
  tokens_per_second: number | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
};

export type DirectorConcept = {
  id: string;
  title: string;
  logline: string;
  synopsis: string;
  tone: string;
  visual_style: string;
  structure: string[];
  key_scenes: string[];
  brief_alignment: { brief_field: string; how_addressed: string }[];
  risks: string[];
  characters?: ConceptCharacter[];
  /** Present on the approved concept: which exact version was approved. */
  version?: number;
  version_id?: number | null;
};

export type ConceptCharacter = { name: string; description: string };

/** The editable fields of a concept (a version's content). */
export type ConceptContent = Omit<DirectorConcept, "id" | "version" | "version_id">;

export type ConceptVersionSource =
  | "ai_generated" | "user_edited" | "ai_refined" | "ai_regenerated" | "duplicated" | "restored";

export type ConceptVersion = {
  id: number;
  concept_id: string;
  version: number;
  source: ConceptVersionSource;
  status: "proposed" | "saved" | "rejected";
  summary: string;
  instruction: string;
  based_on_version_id: number | null;
  model_id: string | null;
  created_at: string;
  saved_at: string | null;
  decided_at: string | null;
  approved_at: string | null;
  /** This version is the one approved for production. */
  approved: boolean;
  /** This version is the concept's current (most recently saved) version. */
  current: boolean;
  content: ConceptContent;
};

export type ConceptItem = {
  concept_id: string;
  current: ConceptVersion | null;
  proposal: ConceptVersion | null;
  approved_version_id: number | null;
  versions: ConceptVersion[];
};

export type PlanContent = {
  title: string;
  summary: string;
  total_duration_seconds: number;
  scenes: {
    number: number;
    title: string;
    purpose: string;
    duration_seconds: number;
    setting: string;
    characters: string[];
    visual_notes: string;
    audio_notes: string;
  }[];
  characters: { name: string; role: string; description: string }[];
  locations: { name: string; description: string }[];
  stage_plan: { stage_key: string; objective: string; deliverables: string[] }[];
  audio: { narration_style: string; music_direction: string };
  risks: string[];
  concept: { id: string; title: string; logline: string; version?: number; version_id?: number | null };
  validation: { errors?: string[]; warnings: string[]; scene_total_seconds: number; target_seconds: number | null };
  approval?: { warnings_acknowledged: string[]; acknowledged_at: string | null };
};

export type DirectorOutput<T> = {
  id: number;
  kind: "concepts" | "production_plan";
  version: number;
  status: "draft" | "approved" | "superseded";
  brief_version: number;
  stale: boolean;
  based_on_output_id: number | null;
  selected_concept_id: string | null;
  job_id: string | null;
  model_id: string | null;
  direction: string;
  content: T;
  created_at: string;
  approved_at: string | null;
};

export type DirectorState = {
  project_id: number;
  workflow_id: string;
  workflow_name: string;
  enabled: boolean;
  disabled_reason: string | null;
  concept_stage: string | null;
  concept_stage_status: string | null;
  locked: boolean;
  brief: { approved: boolean; version: number | null; data: Record<string, BriefValue> | null };
  last_job: GenerationJob | null;
  concepts: DirectorOutput<{ concepts: DirectorConcept[] }> | null;
  selected: { output_id: number; concept: DirectorConcept } | null;
  /** Every concept of the latest set with its versions (current, pending AI proposal, approved, history). */
  concept_versions?: ConceptItem[];
  active_concept_job?: { job_id: string; kind: string | null; concept_id: string | null; status: string } | null;
  plan: DirectorOutput<PlanContent> | null;
  approved_plan_id: number | null;
  history: {
    id: number;
    kind: string;
    version: number;
    status: string;
    brief_version: number;
    created_at: string;
    model_id: string | null;
  }[];
};

export type ScreenplayElement = {
  type: "action" | "dialogue" | "narration" | "transition";
  character: string | null;
  parenthetical: string | null;
  text: string;
};

export type SceneContent = { heading: string; elements: ScreenplayElement[] };

export type ScreenplaySceneView = {
  number: number;
  title: string;
  purpose: string;
  planned_seconds: number;
  status: "pending" | "generating" | "ready" | "failed";
  content: SceneContent | null;
  error: string | null;
  revision: number;
  edited_by: "ai" | "user" | null;
  history_count: number;
  checks: { errors: string[]; warnings: string[]; estimated_seconds: number | null };
};

export type ScreenplayView = {
  id: number;
  version: number;
  status: "draft" | "approved" | "superseded";
  generation_status: "generating" | "complete" | "incomplete";
  title: string;
  plan_output_id: number;
  brief_version: number;
  current: boolean;
  created_at: string;
  approved_at: string | null;
  approval: { warnings_acknowledged: string[]; acknowledged_at: string | null } | null;
  estimated_seconds: number;
  planned_seconds: number;
  error_count: number;
  warning_count: number;
  scenes: ScreenplaySceneView[];
};

export type ScreenplayState = {
  project_id: number;
  workflow_name: string;
  has_screenplay_stage: boolean;
  plan: { id: number; title: string; scene_count: number } | null;
  stage_status: string | null;
  locked: boolean;
  screenplay: ScreenplayView | null;
  approved_id: number | null;
  history: { id: number; version: number; status: string; created_at: string; approved_at: string | null }[];
};

export type VisualIdentityView = {
  id: number;
  kind: "character" | "location" | "prop";
  name: string;
  attributes: { appearance?: string; details?: string; palette?: string; distinguishing_features?: string;
    presentation?: string; age?: string };   // Phase 11: characters (man, woman, boy, girl, non_human, other)
  prompt_fragment: string;
  locked: boolean;
  version: number;
  source: "ai" | "user";
  warnings?: string[];
  reference?: IdentityReference | null;
  reference_candidates?: { asset_id: number; variant: number; width: number | null; height: number | null; status: string }[];
};

export type IdentityReference = {
  asset_id: number;
  sha256: string;
  width: number | null;
  height: number | null;
  origin: "upload" | "shot_image" | "generated_candidate";
  source_asset_id?: number | null;
  crop?: number[] | null;
  created_at: string;
};

export type ConsistencyResult = {
  identity: string;
  identity_kind: string;
  reference_asset_id: number;
  generated_with_reference: boolean;
  job_status: string;
  error: string | null;
  present?: boolean;
  consistency?: number | null;
  differences?: string;
  verdict?: "consistent" | "drift" | "absent" | "contested";
  failed_checks?: string[];
  // Phase 11.8: second reviewer (local image encoder)
  embedding_similarity?: number | null;
  embedding_verdict?: "consistent" | "drift" | "unsure";
  vision_verdict?: "consistent" | "drift";
  contested?: boolean;
  reviewers?: string[];
};

export type ImageSpec = {
  spec_version: string;
  shot_id: string;
  prompt: string;
  negative_prompt: string;
  width: number;
  height: number;
  aspect_ratio: string;
  seed: number;
  identity_refs: { id: number; kind: string; name: string; version: number }[];
  reference_asset_ids: number[];
  provenance: string;
  disclosure_label: string | null;
  on_screen_text: string | null;
};

export type StoryboardShot = {
  shot_id: string;
  shot_type: string;
  camera_angle: string;
  framing: string;
  movement: string;
  lens: string;
  lighting: string;
  composition: string;
  description: string;
  duration_seconds: number;
  transition: string;
  characters: string[];
  location: string;
  props: string[];
  provenance: string;
  on_screen_text: string;
  image_spec: ImageSpec;
};

export type StoryboardSceneView = {
  number: number;
  title: string;
  heading: string | null;
  status: "pending" | "generating" | "ready" | "failed";
  error: string | null;
  revision: number;
  history_count: number;
  target_seconds: number;
  checks: { errors: string[]; warnings: string[]; total_seconds: number };
  shots: StoryboardShot[];
};

export type StoryboardState = {
  project_id: number;
  reference_jobs_running?: number;
  plan_approved: boolean;
  screenplay: { id: number; version: number } | null;
  required_identities: string[];
  missing_or_unlocked: string[];
  identities: VisualIdentityView[];
  identity_job: { id: string; status: string; error: string | null } | null;
  stage_status: string | null;
  locked: boolean;
  approved_id: number | null;
  storyboard: {
    id: number;
    version: number;
    status: "draft" | "approved" | "superseded";
    generation_status: string;
    current: boolean;
    approval: { warnings_acknowledged: string[]; acknowledged_at: string | null } | null;
    shot_count: number;
    total_seconds: number;
    error_count: number;
    warning_count: number;
    scenes: StoryboardSceneView[];
  } | null;
};

export type GpuOwnership = {
  state: "idle" | "text" | "image" | "releasing" | "recovery_required";
  detail: string;
  evidence: Record<string, unknown>;
  updated_at: string;
};

export type ImageAsset = {
  id: number;
  shot_id: string;
  variant: number;
  status: "candidate" | "approved" | "rejected";
  width: number | null;
  height: number | null;
  seed: number;
  spec_version: string;
  prompt: string;
  disclosure_label: string | null;
  generation: Record<string, unknown>;
  review_note: string;
  created_at: string;
  reviewed_at: string | null;
  consistency?: ConsistencyResult[];
  references?: { identity: string; asset_id: number }[];
  reference_settings?: { name: string; kind?: string; adapter?: string; weight?: number }[];
  model_key?: string | null;
  model_name?: string | null;
  regeneration?: { from_asset_id: number; from_variant: number; from_model?: string | null; to_model?: string | null; reason: string; identity: string | null; adjustments: string[] } | null;
  review?: ImageReview;
};

export type ImageTechnicalCheck = {
  status: "passed" | "warning" | "failed";
  reasons: string[];
  notes?: string[];
  metrics: Record<string, number>;
  checked_at?: string;
};

export type ImageReview = {
  state: "generated" | "technically_validated" | "reference_checked" | "awaiting_review" | "approved" | "rejected" | "technical_failed";
  technical: ImageTechnicalCheck | null;
  reference: { status: "not_checked" | "pending" | "consistent" | "problems"; advisory: boolean; problems: string[] };
  can_approve: boolean;
  approval_blockers: string[];
  needs_acknowledgement: string[];
  approved_before_validation: boolean;
  approval: { sha256: string; at: string; by: string; acknowledged: string[] } | null;
};

export type ImageModelStatus = "ready" | "available" | "validating" | "missing_dependencies" | "unsupported_architecture"
  | "incompatible_configuration" | "failed_to_load" | "temporarily_unavailable" | "missing";

export type ImageModel = {
  key: string;
  file_name: string;
  path: string;
  display_name: string;
  family: string;
  architecture: string;
  version: string;
  file_bytes: number | null;
  sha256: string | null;
  expected_sha256?: string | null;
  checksum_matches?: boolean | null;
  licence: string;
  source: string;
  status: ImageModelStatus;
  status_label: string;
  detail: string;
  selectable: boolean;
  default: boolean;
  dependencies: { kind: string; name: string; found: boolean }[];
  reference_conditioning: string;
  settings: { steps?: number; cfg?: number; sampler?: string; scheduler?: string; vae?: string | null };
  settings_source: string;
  recommended_resolution: string;
  vram: string;
  notes?: string;
  validation: { ok: boolean; at: string; error?: string; plain_seconds?: number; reference_seconds?: number; checks?: Record<string, string> } | null;
};

export type ImageModelList = { models: ImageModel[]; default: string | null; validation_started?: string[]; folders?: string[] };

export type ImageProfile = { key: string; label: string; description: string; default: boolean };

export type RegenerationReason = "corrupted" | "anatomy" | "identity" | "composition" | "lighting" | "other";

export type ImageShot = {
  shot_id: string;
  scene: number;
  shot: { shot_type: string; camera_angle: string; movement: string; lens: string; duration_seconds: number; transition: string; description: string };
  prompt: string;
  disclosure_label: string | null;
  width: number;
  height: number;
  assets: ImageAsset[];
  approved_asset_id: number | null;
  approved_usable?: boolean;
  job: { id: string; status: string; error: string | null } | null;
  generation_settings?: { model_key: string | null; quality_profile: string | null; effective_model: string | null; effective_profile: string };
  identity_refs?: { name: string; kind: string }[];
  aspect_ratio?: string;
};

export type ImageState = {
  project_id: number;
  comfyui: { status: string; version?: string | null; detail?: string | null; managed?: boolean; log_tail?: string | null };
  gpu: GpuOwnership;
  stage_status: string | null;
  locked: boolean;
  storyboard: { id: number; version: number } | null;
  shots: ImageShot[];
  active_jobs?: number;
  consistency_running?: number;
  approved_count?: number;
  approved_usable_count?: number;
  image_count?: number;
};

export type LibraryAsset = ImageAsset & {
  kind: string;
  project_id: number;
  project_title: string;
  storyboard_id: number | null;
  job_id: string | null;
};

export type AssetLibraryPage = {
  total: number;
  counts: { candidate: number; approved: number; rejected: number };
  items: LibraryAsset[];
};

export type AssetDetail = LibraryAsset & {
  spec: Record<string, unknown>;
  sha256: string;
  relative_path: string;
  file_exists: boolean;
  file_bytes: number | null;
  integrity: { ok: boolean; sha256?: string; detail: string } | null;
};

export type TimelineClip = {
  shot_id: string;
  scene: number;
  asset_id: number | null;
  asset_sha256: string | null;
  duration: number;
  transition: string;
  transition_duration: number;
  motion: string;
  motion_strength: number;
  focus_x: number;
  focus_y: number;
  description: string;
  disclosure_label: string | null;
  video_asset_id?: number | null;   // Phase 11: approved animated clip for this shot
  video_sha256?: string | null;
  use_video?: boolean;
};

export type TimelineContent = {
  format: string;
  framing: "fit" | "fill";
  fps: number;
  fade_in: boolean;
  fade_out: boolean;
  fade_duration: number;
  clips: TimelineClip[];
};

export type TimelineView = {
  id: number;
  version: number;
  status: "draft" | "approved" | "superseded";
  storyboard_id: number;
  parent_id: number | null;
  source: string;
  note: string;
  content: TimelineContent;
  duration: number;
  created_at: string;
  approved_at: string | null;
  validation: { errors: string[]; warnings: string[]; duration: number };
};

export type RenderJobView = {
  id: string;
  timeline_id: number;
  kind: string;
  scene: number | null;
  status: "queued" | "running" | "succeeded" | "failed" | "cancelled";
  progress: number;
  settings: Record<string, unknown>;
  output: {
    duration?: number; size?: number; expected_duration?: number; sha256?: string; video?: { codec_name?: string };
    qa?: { passed: boolean; critical: string[]; warnings: string[]; recommendations: string[]; checks: { check: string; passed: boolean; detail: string; at: number[] | null }[];
      // Phase 11 rework: how much of the film actually moves
      animation?: { animated: boolean; film_seconds: number; animated_seconds: number; camera_motion_seconds: number;
        intentional_hold_seconds: number; unexplained_frozen_seconds: number; animated_share: number;
        frozen: { from: number; to: number }[] } };
    // Phase 11 rework: frames of the rendered film at every spoken line, checked against speaker and voice
    full_review?: { confirmed_at: string; reviewer: ReviewerIdentity | null; statement: string; tracking: "player" | "unavailable";
      watched_seconds: number; film_seconds: number; coverage: number; note: string };
    contact_sheet_review?: { reviewed_at: string; reviewer: ReviewerIdentity | null; note: string };
    approval?: FilmApproval;
    approval_history?: FilmApproval[];
    review?: { status: "running" | "done" | "interrupted" | "failed"; error?: string; findings?: string[];
      lines?: { line_key: string; speaker: string; at: number; expected_presentation: string | null; voice: string | null;
        pitch_hz: number | null; voice_heard: string; flags: string[]; frames?: { relative_path: string }[] }[] };
  };
  approved_at: string | null;
  error: string | null;
  has_file: boolean;
  created_at: string;
  /** Final renders: 1, 2, 3 ... in the order they were started. */
  render_version?: number;
  is_latest_final?: boolean;
  /** rendering | render_failed | qa_failed | superseded | approval_invalidated | film_review_running |
   *  awaiting_full_review | ready_for_approval | approved */
  approval_state?: string;
};

export type ReviewerIdentity = { account: string; workspace: string };

export type FilmApproval = {
  project_id: number; render_id: string; render_version: number; file: string; sha256: string | null;
  approved_at: string; reviewer: ReviewerIdentity | null; superseded_at?: string; superseded_by?: string; legacy?: boolean;
  qa: { passed: boolean; critical: number; warnings: string[] };
  provenance: { timeline_id: number; timeline_version: number | null; audio_mix_version: number | null; profile: string | null;
    codec: string | null; subtitles: string | null; rendered_at: string | null };
};

export type EditingState = {
  project_id: number;
  storyboard: { id: number; version: number } | null;
  stage_status: string | null;
  locked: boolean;
  formats: string[];
  default_format?: string;
  render_defaults?: { default_profile: string; default_codec: string; default_subtitles: string; formats: string[] };
  transitions: string[];
  motions: string[];
  fps_options: number[];
  latest: TimelineView | null;
  history: { id: number; version: number; status: string; source: string; note: string; created_at: string; clips: number; duration: number }[];
  approved_id: number | null;
  renders: RenderJobView[];
  renderer: { available: boolean; detail: string; version?: string; path?: string | null };
};

export type AudioTake = {
  id: number;
  line_key: string | null;
  variant: number;
  status: "candidate" | "approved" | "rejected";
  spec: Record<string, unknown>;
  generation: Record<string, unknown>;
  review_note: string;
  created_at: string;
  duration: number | null;
  // Voice Studio takes: the voice version that made the take; flagged when the voice changed since
  voice_studio?: { profile_id: number; profile_version: number | null; current_version: number | null; profile_deleted: boolean; outdated: boolean } | null;
};

export type VoiceProfileView = {
  id: number; speaker: string; model_id: string; voice: string; speed: number; pitch: number; volume: number; locked: boolean;
  // Phase 11 rework: the character this voice speaks for, and what the voice is
  identity_id?: number | null; presentation?: string | null; language?: string | null; accent?: string | null;
  style?: string | null; voice_gender?: string | null; source?: "auto" | "user"; problem?: string | null;
};

export type MixClip = {
  id: string; track: string; asset_id: number | null; asset_sha256: string | null; start: number; trim_in: number;
  duration: number; gain_db: number; fade_in: number; fade_out: number; loop: boolean;
  line_key: string | null; scene: number | null; text: string | null;
};

export type MixContent = {
  tracks: Record<string, { volume_db: number; mute: boolean; solo: boolean }>;
  ducking_enabled: boolean;
  ducking_db: number;
  clips: MixClip[];
  subtitles: { id: string; start: number; end: number; text: string; speaker: string | null; line_key: string | null }[];
};

export type MixView = {
  id: number; version: number; status: string; timeline_id: number; timeline_version: number | null; source: string; note: string;
  content: MixContent; created_at: string; render_current: boolean;
  render: { relative_path?: string; sha256?: string; qa?: { checks: { check: string; passed: boolean; detail: string }[]; errors: string[]; warnings: string[]; peak_db: number; lufs: number | null } };
  validation: { errors: string[]; warnings: string[]; duration: number };
};

export type AudioState = {
  project_id: number;
  screenplay_id: number | null;
  unavailable_reason: string | null;
  stage_status: string | null;
  locked: boolean;
  lines: { key: string; scene: number; kind: string; speaker: string; parenthetical: string | null; text: string; takes: AudioTake[]; approved_asset_id: number | null; job: { status: string; error: string | null } | null }[];
  approved_lines: number;
  speakers: string[];
  profiles: VoiceProfileView[];
  imported: AudioTake[];
  active_jobs: number;
  categories: string[];
  licences: Record<string, string>;
  models: { model_id: string; provider: string; notes: string; supports: { rate?: boolean; pitch?: boolean; volume?: boolean }; health: { status: string; detail?: string } }[];
  mix: { latest: MixView | null; history: { id: number; version: number; status: string; source: string; note: string; created_at: string }[]; approved_id: number | null; tracks: string[] };
};

export type ProductionOverview = {
  project: Project;
  stages: { key: string; status: string; requires_approval: boolean; ready: boolean; conditions: { name: string; description: string; satisfied: boolean; reason: string | null }[] }[];
  asset_counts: Record<string, Record<string, number>>;
  pending_approvals: { item: string; where: string }[];
  jobs: Record<string, number>;
  renders: { id: string; kind: string; status: string; created_at: string; profile: string | null; approved_at: string | null; qa_passed: boolean | null }[];
  storage: { images: number; audio: number; renders: number; total: number };
  warnings: string[];
  activity: { at: string; event: string; detail: string }[];
};

export type StudioStorage = {
  data_dir: string; data_bytes: number; data_files: number; backup_dir: string; backup_bytes: number;
  drive_total: number; drive_free: number; drive_used_percent: number; low_space: boolean;
  projects: { id: number; title: string; images: number; audio: number; renders: number; total: number }[];
};

export type CleanupKind = "superseded_render" | "comfyui_duplicate" | "render_work";
export type CleanupCandidate = { id: string; kind: CleanupKind; path: string; bytes: number; project_id: number | null; reason: string };
export type CleanupReport = {
  candidates: CleanupCandidate[]; by_kind: Partial<Record<CleanupKind, { count: number; bytes: number }>>; total_bytes: number;
  comfyui_output: string; recycle_dir: string; recycle_batches: { name: string; items: number | null; bytes: number | null }[];
};
export type CleanupResult = { batch: string; moved: number; bytes: number; skipped: string[]; manifest: string };
export type Diagnostics = {
  version: string; checked_at: string; status: "ok" | "attention"; problems: string[];
  engines: { name: string; kind: string; status: string; version: string | null; required?: boolean }[];
  gpu: { state: string; detail: string; name: string | null; used_mib: number | null; total_mib: number | null };
  disk: { free_gb: number; total_gb: number; studio_gb: number; low: boolean };
  recent: { failed_jobs_24h: number; failed_ai_jobs_24h: number; failed_renders_24h: number; log_errors: number; log_file: string };
};

export type OperatingMode = {
  configured: "auto" | "standard" | "gpu"; effective: "standard" | "gpu"; reason: string; offline: boolean;
  gpu: { present: boolean; name?: string; total_mib?: number; used_mib?: number | null; suitable?: boolean; reason: string | null };
  capabilities: { feature: string; available: boolean; needs: string; reason: string | null }[];
};
export type StorageLocation = {
  label: string; path: string; holds: string; exists: boolean; writable: boolean; free_gb: number | null;
  total_gb: number | null; on_system_drive: boolean; warnings: string[]; file?: string;
};
export type StorageDecision = "accept" | "custom" | "keep" | "skip";
export type StorageCheck = { ok: boolean; text: string };
export type StoragePlan = {
  source: string; destination: string; files: number; bytes: number; gb: number; free_gb: number | null;
  estimate_seconds: number; estimate_note: string; excluded: string[]; checks: StorageCheck[]; ready: boolean;
  backup: string; validation: string; rollback: string; command: string; how: string;
};
export type StorageSetupState = {
  root: string; source: string;
  existing: { existing: boolean; reasons: string[]; projects: number };
  decision: { decision: StorageDecision; target: string | null; at: string; root_at_decision: string; moved: boolean } | null;
  show_prompt: boolean;
  recommendation: {
    root: string; same_as_current: boolean; reason: string;
    drives: { drive: string; path: string; free_gb: number; total_gb: number; system: boolean }[];
    categories: { key: string; label: string; media: string; movable: string; note: string }[];
  };
};
export type StoragePaths = { root: string | null; frozen: boolean; locations: StorageLocation[] };
export type NetworkPolicy = {
  offline_mode: boolean; allow_remote_providers: boolean; remote_enabled: number; telemetry: string; updates: string;
  frontend_external_resources: string; summary: string;
  connections: { name: string; kind: string; address: string | null; locality: string; enabled: boolean; purpose: string }[];
};

export type RendererHealth = {
  available: boolean; path: string | null; configured: string | null; version?: string; detail: string;
  encoders?: Record<string, boolean>;
};

export type BackupInfo = { name: string; bytes: number; created_at?: string; app_version?: string; schema_revision?: string; files?: number; note?: string; error?: string };

export type LfiEvidence = {
  evidence_id: string; document_id: string | null; filename: string; page: number | null; locator: string; excerpt: string;
  statement: string; evidence_type: string; category: string; origin: "report" | "ai" | "reviewer";
  status: "UNVERIFIED" | "VERIFIED" | "REJECTED"; confidence: number | null; reviewer_comment: string;
  attributes: Record<string, unknown>; superseded: boolean; history: { at: string; action: string; by?: string; note?: string }[];
};

export type LfiCard = { evidence_id: string; statement: string; excerpt: string; page: number | null; document_id: string; filename: string; evidence_type: string; origin: string; basis: string };

export type LfiNarrativeContent = {
  title: string;
  disclosure?: string;
  sections: { id?: string; heading: string; purpose?: string; statements: { text: string; kind: string; evidence_ids: string[] }[] }[];
  learning_points?: { text: string; evidence_ids: string[] }[];
};

export type LfiState = {
  project_id: number;
  documents: { document_id: string; filename: string; role: string; format: string; sha256: string | null; version: number; superseded_by: string | null;
    status: string; page_count: number | null; page_basis: string | null; ocr_pages: number[]; errors: string[] }[];
  evidence: LfiEvidence[];
  counts: { UNVERIFIED: number; VERIFIED: number; REJECTED: number };
  discrepancies: { open: number; blocking_open: number; items: { id: number; kind: string; severity: string; description: string; evidence_ids: string[];
    status: string; resolution: string; still_detected: boolean }[] };
  record: null | { id: number; version: number; status: string; current: boolean; approval: Record<string, unknown>;
    content: { sections: Record<string, LfiCard[]>; unknowns: string[]; reviewer_summary: string; reviewer_notes: string; counts: Record<string, number> };
    checks: { errors: string[]; warnings: string[] } };
  narrative: null | { id: number; version: number; status: string; source: string; based_on_version: number | null; content: LfiNarrativeContent;
    checks: { errors: string[]; warnings: string[] } };
  plan: null | { id: number; version: number; scenes: number; narrative_version: number };
  consistency: { checked: boolean; unsupported: { scene: number; value: string; text: string }[] };
  evidence_types: string[];
  categories: string[];
};

// ---- Phase 11: animated video
export type VideoClip = {
  id: number;
  shot_id: string;
  variant: number;
  status: "candidate" | "approved" | "rejected";
  mode: "movement" | "lipsync";
  width: number | null;
  height: number | null;
  seconds: number | null;
  fps: number | null;
  frames: number | null;
  shortened: boolean | null;
  prompt: string | null;
  source_image_id: number | null;
  speech: { asset_id: number; speaker: string | null; text: string | null; duration: number | null } | null;
  minutes: number;
  review_note: string;
  created_at: string;
  reviewed_at: string | null;
  // Phase 11 rework: every line the clip speaks, and the automatic continuity check of the clip
  speech_lines?: { asset_id: number; line_key: string; offset: number; duration: number; text: string | null }[] | null;
  qa?: { status: "checked" | "unavailable"; flags?: string[]; notes?: string[]; detail?: string;
    contested?: string[]; reviewers?: string[]; samples?: { t: number; relative_path: string }[];
    answers?: Record<string, unknown> } | null;
};

export type VideoShot = {
  shot_id: string;
  scene: number;
  shot_type: string;
  description: string | null;
  characters: string[];
  duration: number | null;
  motion_prompt: string;
  image_asset_id: number | null;
  clips: VideoClip[];
  approved_clip_id: number | null;
  job: { id: string; status: string; mode: string | null; error: string | null } | null;
  speaks?: { line_key: string; speaker: string; text: string; take: { asset_id: number; duration: number | null } | null }[];
};

export type DialogueLine = {
  line_key: string; scene: number; kind: string; speaker: string; text: string;
  mode: "lipsync" | "voice_over"; shot_id: string | null; reason: string; shot_type: string | null;
  shot_characters: string[];
  voice: { voice: string; voice_gender: string | null; presentation: string | null; language: string | null;
    accent: string | null; style: string | null; source: string } | null;
  take: { asset_id: number; duration: number | null; pitch_hz?: number | null; voice_heard?: string | null } | null;
  lipsync: { status: string; clip_id?: number | null; error?: string; flags?: string[] };
  problems: string[];
};

export type DialogueCoverage = {
  storyboard: { id: number; version: number };
  lines: DialogueLine[];
  summary: { lines: number; lipsync: number; voice_over: number; lipsync_approved: number; uncovered: number;
    lipsync_shots: string[] };
  required: boolean;
  complete: boolean;
  blocking: string[];
};

export type SpeechLine = {
  asset_id: number;
  speaker: string | null;
  text: string | null;
  scene: number | null;
  duration: number | null;
  category: string | null;
};

export type VideoState = {
  project_id: number;
  comfyui: { status: string; version?: string | null; detail?: string | null; managed?: boolean; log_tail?: string | null };
  gpu: GpuOwnership;
  standard_mode: boolean;
  unavailable: { movement: string | null; lipsync: string | null };
  stage_status: string | null;
  locked: boolean;
  storyboard: { id: number; version: number } | null;
  shots: VideoShot[];
  lines: SpeechLine[];
  message?: string;
  active_jobs?: number;
  approved_count?: number;
  clip_count?: number;
  dialogue?: { summary: DialogueCoverage["summary"] | Record<string, never>; complete: boolean; required: boolean;
    blocking: string[] };
};

// Phase 11.8: contact sheet of a final render (one frame per second, moments worth a look marked)
export type ContactSheetView = {
  render_id: string;
  seconds: { t: number; index: number; shot_id: string | null; source: "clip" | "still" | "card"; marks: string[]; image: string }[];
  summary: { total: number; frozen: number; still: number; clip: number; marked: number };
  animated: boolean;
  reviewed_at: string | null;
  reviewed_by_note?: string | null;
};

// Phase 11.8: document search (keyword + meaning, optional re-ranking)
export type DocumentSearchView = {
  query: string;
  mode: "hybrid" | "keyword";
  reranked: boolean;
  notes: string[];
  results: { chunk_id: number; document_id: string; filename: string; page: number | null; text: string; score: number;
    matched_by: string[]; relevance?: number }[];
};

/** ComfyUI lifecycle (GET /api/ai/comfyui): Cinesaturn starts ComfyUI itself and stops only what it started. */
export type ComfyUIState = "starting" | "online" | "offline" | "failed";
export interface ComfyUIStatus {
  state: ComfyUIState; managed: boolean; detail: string | null; error: string | null; log_tail?: string | null;
  version?: string | null; pid?: number | null; url: string; port: number; auto_start: boolean;
  startup_timeout_seconds: number; comfyui_dir: string | null; python: string | null; python_source: string;
  startup_seconds?: number; log: string;
}
