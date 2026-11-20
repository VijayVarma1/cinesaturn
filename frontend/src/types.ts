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
  | "needs_revision";

export type ProjectStage = WorkflowStageInfo & {
  status: StageStatus;
  exit_conditions: ExitCondition[];
  manual: boolean;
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
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
};
