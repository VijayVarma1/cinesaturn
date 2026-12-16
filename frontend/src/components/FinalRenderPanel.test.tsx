import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import type { RenderJobView } from "../types";
import { FinalRenderCard } from "./FinalRenderPanel";

vi.mock("../api/client", () => ({
  api: {
    fullReview: vi.fn(), contactSheetReview: vi.fn(), rerunFilmReview: vi.fn(), approveFilm: vi.fn(),
    getProjectStages: vi.fn(), updateStage: vi.fn(), cancelRender: vi.fn(), retryRender: vi.fn(), contactSheet: vi.fn(),
  },
  API_URL: "",
}));
const mocked = vi.mocked(api);

const qa = { passed: true, critical: [], warnings: [], recommendations: [], checks: [{ check: "readable", passed: true, detail: "ok", at: null }] };

function film(over: Partial<RenderJobView> = {}, output: Partial<RenderJobView["output"]> = {}): RenderJobView {
  return {
    id: "5cf9c178-d048-4ca8-af84-632b9e826206", timeline_id: 1, kind: "final", scene: null, status: "succeeded", progress: 1,
    settings: { profile: "1080p", codec: "h264", subtitles: "soft", timeline_version: 1, audio_mix_version: 2 },
    output: { duration: 60, sha256: "abc", qa, ...output }, approved_at: null, error: null, has_file: true,
    created_at: "2026-12-10T18:37:35Z", render_version: 2, is_latest_final: true, approval_state: "awaiting_full_review", ...over,
  };
}

const reviewer = { account: "example-user", workspace: "Personal workspace" };
const sheetDone = { reviewed_at: "2026-12-11T01:00:00Z", reviewer, note: "" };
const fullDone = { confirmed_at: "2026-12-11T01:05:00Z", reviewer, statement: "s", tracking: "player" as const, watched_seconds: 60,
  film_seconds: 60, coverage: 1, note: "" };

function show(r: RenderJobView) {
  const refresh = vi.fn().mockResolvedValue(undefined);
  render(<FinalRenderCard projectId={1} render={r} working={false} refresh={refresh} />);
  return refresh;
}

/** Make the <video> report that `seconds` of a `duration`-second film were played, as the real player does. */
function play(seconds: number, duration = 60) {
  const video = screen.getByTestId("final-film-player") as HTMLVideoElement;
  Object.defineProperty(video, "duration", { configurable: true, value: duration });
  Object.defineProperty(video, "played", {
    configurable: true, value: { length: 1, start: () => 0, end: () => seconds },
  });
  act(() => { fireEvent(video, new Event("timeupdate")); });
}

beforeEach(() => {
  mocked.fullReview.mockResolvedValue({} as never);
  mocked.approveFilm.mockResolvedValue({} as never);
  mocked.contactSheetReview.mockResolvedValue({} as never);
  mocked.rerunFilmReview.mockResolvedValue({} as never);
});

describe("final-film review and approval", () => {
  it("shows the three review activities separately and keeps approval disabled until both reviews are done", () => {
    show(film());
    expect(screen.getByTestId("approval-state")).toHaveTextContent("Render completed — awaiting full-film review");
    expect(screen.getByTestId("step-contact-sheet")).toHaveTextContent("Contact-sheet review");
    expect(screen.getByTestId("step-full-review")).toHaveTextContent("Full-film review");
    expect(screen.getByTestId("step-approval")).toHaveTextContent("Final-film approval");
    const approve = screen.getByTestId("approve-final-film");
    expect(approve).toHaveTextContent("Approve Final Film — render v2");
    expect(approve).toBeDisabled();
    expect(screen.getByText("Still needed: Contact-sheet review")).toBeInTheDocument();
    expect(screen.getByText("Still needed: Full-film review")).toBeInTheDocument();
  });

  it("a reviewed contact sheet does not count as watching the film", () => {
    show(film({}, { contact_sheet_review: sheetDone }));
    expect(screen.getByTestId("step-contact-sheet")).toHaveClass("done");
    expect(screen.getByTestId("step-full-review")).not.toHaveClass("done");
    expect(screen.getByTestId("approve-final-film")).toBeDisabled();
  });

  it("tracks real playback before the full-film review can be confirmed", async () => {
    const user = userEvent.setup();
    const refresh = show(film({}, { contact_sheet_review: sheetDone }));
    const statement = screen.getByRole("checkbox", { name: /watched the complete final film/ });
    expect(statement).toBeDisabled();
    play(20);
    expect(screen.getByTestId("watch-progress")).toHaveTextContent("Watched 0:20 of 1:00 (33%)");
    expect(statement).toBeDisabled();
    play(59);
    expect(screen.getByTestId("watch-progress")).toHaveTextContent("(98%)");
    await user.click(statement);
    await user.click(screen.getByRole("button", { name: /Confirm full-film review/ }));
    await waitFor(() => expect(mocked.fullReview).toHaveBeenCalledWith(1, film().id, 59, "player"));
    expect(refresh).toHaveBeenCalled();
    expect(mocked.approveFilm).not.toHaveBeenCalled();     // reviewing never approves
  });

  it("allows an explicit confirmation when the player cannot report playback", async () => {
    const user = userEvent.setup();
    show(film());
    act(() => { fireEvent(screen.getByTestId("final-film-player"), new Event("error")); });
    expect(screen.getByText(/cannot report playback/)).toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: /watched the complete final film/ }));
    await user.click(screen.getByRole("button", { name: /Confirm full-film review/ }));
    await waitFor(() => expect(mocked.fullReview).toHaveBeenCalledWith(1, film().id, 0, "unavailable"));
  });

  it("approves exactly this render once both reviews are done", async () => {
    const user = userEvent.setup();
    const refresh = show(film({ approval_state: "ready_for_approval" }, { contact_sheet_review: sheetDone, full_review: fullDone }));
    expect(screen.getByTestId("approval-state")).toHaveTextContent("Ready for approval");
    const approve = screen.getByTestId("approve-final-film");
    expect(approve).toBeEnabled();
    await user.click(approve);
    await waitFor(() => expect(mocked.approveFilm).toHaveBeenCalledWith(1, film().id, false));
    expect(refresh).toHaveBeenCalled();
  });

  it("reports a refused approval instead of success", async () => {
    const user = userEvent.setup();
    mocked.approveFilm.mockRejectedValueOnce(new Error("The rendered file is missing or changed since QA."));
    show(film({ approval_state: "ready_for_approval" }, { contact_sheet_review: sheetDone, full_review: fullDone }));
    await user.click(screen.getByTestId("approve-final-film"));
    expect(await screen.findByRole("alert")).toHaveTextContent("missing or changed since QA");
    expect(screen.queryByTestId("film-approved")).not.toBeInTheDocument();
  });

  it("asks for warnings and an unfinished spoken-line check to be acknowledged, and can re-run the check", async () => {
    const user = userEvent.setup();
    show(film({ approval_state: "ready_for_approval" }, {
      contact_sheet_review: sheetDone, full_review: fullDone, qa: { ...qa, warnings: ["Loudness -27 LUFS"] },
      review: { status: "interrupted", error: "the app was closed" },
    }));
    expect(screen.getByText(/Spoken-line check did not finish: the app was closed/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Run the check again/ }));
    await waitFor(() => expect(mocked.rerunFilmReview).toHaveBeenCalledWith(1, film().id));
    const approve = screen.getByTestId("approve-final-film");
    expect(approve).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: /I watched these moments and accept them/ }));
    await user.click(approve);
    await waitFor(() => expect(mocked.approveFilm).toHaveBeenCalledWith(1, film().id, true));
  });

  it("blocks approval while QA has critical problems", () => {
    show(film({ approval_state: "qa_failed" }, { qa: { ...qa, passed: false, critical: ["Audio is silent."] }, contact_sheet_review: sheetDone, full_review: fullDone }));
    expect(screen.getByTestId("approval-state")).toHaveTextContent("QA failed — approval blocked");
    expect(screen.getByTestId("approve-final-film")).toBeDisabled();
    expect(screen.getByText(/Still needed: Production QA must pass/)).toBeInTheDocument();
  });

  it("shows the approved render and completes stage 11 with the project progress", async () => {
    const user = userEvent.setup();
    mocked.getProjectStages
      .mockResolvedValueOnce({ project_id: 1, progress: 91, current_stage: "final_export", workflow_id: "w", workflow_name: "W",
        stages: [{ key: "final_export", label: "Render & export", sequence: 11, status: "in_progress" }] } as never)
      .mockResolvedValueOnce({ project_id: 1, progress: 100, current_stage: null, workflow_id: "w", workflow_name: "W", stages: [] } as never);
    mocked.updateStage.mockResolvedValue({} as never);
    const approval = { project_id: 1, render_id: film().id, render_version: 2, file: "f.mp4", sha256: "abc", approved_at: "2026-12-11T01:10:00Z",
      reviewer, qa: { passed: true, critical: 0, warnings: [] },
      provenance: { timeline_id: 1, timeline_version: 1, audio_mix_version: 2, profile: "1080p", codec: "h264", subtitles: "soft", rendered_at: null } };
    show(film({ approval_state: "approved", approved_at: approval.approved_at }, { contact_sheet_review: sheetDone, full_review: fullDone, approval }));
    const banner = screen.getByTestId("film-approved");
    expect(banner).toHaveTextContent("Final Film Approved");
    expect(banner).toHaveTextContent("render v2 (5cf9c178)");
    expect(banner).toHaveTextContent("by example-user");
    expect(screen.queryByTestId("approve-final-film")).not.toBeInTheDocument();
    await user.click(screen.getByTestId("complete-stage-11"));
    await waitFor(() => expect(mocked.updateStage).toHaveBeenCalledWith(1, "final_export", "completed"));
    expect(await screen.findByText(/Stage 11 — Render & export is complete\. Project progress: 100%\./)).toBeInTheDocument();
  });

  it("shows an approval invalidated by a newer render and offers no approval", () => {
    const approval = { project_id: 1, render_id: "030e1a02", render_version: 1, file: "f.mp4", sha256: "abc", approved_at: "2026-12-11T01:10:00Z",
      reviewer, superseded_at: "2026-12-11T02:00:00Z", superseded_by: "x",
      qa: { passed: true, critical: 0, warnings: [] }, provenance: { timeline_id: 1, timeline_version: 1, audio_mix_version: 2, profile: null, codec: null, subtitles: null, rendered_at: null } };
    show(film({ id: "030e1a02-old", render_version: 1, is_latest_final: false, approval_state: "approval_invalidated" }, { approval }));
    expect(screen.getByTestId("approval-state")).toHaveTextContent("Approval invalidated because a newer render exists");
    expect(within(screen.getByTestId("step-approval")).getByText(/a newer render now needs its own review and approval/)).toBeInTheDocument();
    expect(screen.queryByTestId("approve-final-film")).not.toBeInTheDocument();
  });
});
