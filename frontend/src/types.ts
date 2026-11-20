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
