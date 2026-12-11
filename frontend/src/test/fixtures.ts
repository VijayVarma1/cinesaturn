import type { ImageAsset, ImageShot, ImageState, Project, ProjectStage, ProjectStages } from "../types";

export function stage(key: string, sequence: number, status: ProjectStage["status"], extra: Partial<ProjectStage> = {}): ProjectStage {
  return {
    key, sequence, status, label: key[0].toUpperCase() + key.slice(1), description: `${key} stage`, domain: "core",
    requires_approval: true, exit_conditions: [], manual: false, notes: "", started_at: null, completed_at: null,
    approved_at: null, ...extra,
  } as ProjectStage;
}

export function stages(list: ProjectStage[]): ProjectStages {
  return { project_id: 1, workflow_id: "wf", workflow_name: "Test workflow", progress: 40, current_stage: list[0]?.key ?? null, stages: list };
}

export const project: Project = {
  id: 7, title: "Test film", genre: "", description: "", status: "active", created_at: "2026-11-21T00:00:00Z",
  workflow_id: "wf", workflow_name: "Test workflow", updated_at: null, archived_at: null, progress: 50, current_stage: "images",
};

export function asset(id: number, status: ImageAsset["status"], variant = 1): ImageAsset {
  return {
    id, shot_id: "S1-01", variant, status, width: 1024, height: 576, seed: 42, spec_version: "1.3", prompt: "p",
    disclosure_label: null, generation: {}, review_note: "", created_at: "2026-11-21T00:00:00Z", reviewed_at: null,
  };
}

export function imageState(assets: ImageAsset[], extra: Partial<ImageState> = {}): ImageState {
  const shot: ImageShot = {
    shot_id: "S1-01", scene: 1, prompt: "p", disclosure_label: null, width: 1024, height: 576, assets,
    approved_asset_id: assets.find((a) => a.status === "approved")?.id ?? null, job: null,
    generation_settings: { model_key: null, quality_profile: null, effective_model: "juggernautXL_ragnarok.safetensors", effective_profile: "gpu_production" },
    identity_refs: [{ name: "Mara", kind: "character" }], aspect_ratio: "16:9",
    shot: { shot_type: "wide", camera_angle: "eye", movement: "static", lens: "35mm", duration_seconds: 4, transition: "cut", description: "A quiet street" },
  };
  return {
    project_id: 7, comfyui: { status: "online", version: "0.3" },
    gpu: { state: "idle", detail: "", evidence: {}, updated_at: "2026-11-21T00:00:00Z" },
    stage_status: "in_progress", locked: false, storyboard: { id: 1, version: 1 }, shots: [shot],
    active_jobs: 0, consistency_running: 0, approved_count: 0, image_count: assets.length, ...extra,
  };
}
