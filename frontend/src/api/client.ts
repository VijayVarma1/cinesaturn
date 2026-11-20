import type {
  Project,
  ProjectStage,
  ProjectStages,
  StageStatus,
  WorkflowDetail,
  WorkflowSummary,
} from "../types";

export const API_URL: string =
  import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

function detailMessage(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => (item && typeof item === "object" && "msg" in item ? String(item.msg) : String(item)))
      .join("; ");
  }
  return fallback;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch {
    throw new ApiError(
      "Could not connect to CineForge backend. Make sure the FastAPI server is running on port 8000.",
      0,
    );
  }

  const body = await response.json().catch(() => null);
  if (!response.ok) {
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
};
