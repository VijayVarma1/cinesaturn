import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import { project } from "../test/fixtures";
import type { VideoClip, VideoState } from "../types";
import VideoStudio from "./VideoStudio";

vi.mock("../api/client", () => ({
  api: { videoState: vi.fn(), reviewAsset: vi.fn(), generateClips: vi.fn(), lipSync: vi.fn() },
  API_URL: "",
}));
const mocked = vi.mocked(api);

const clip = (id: number, status: VideoClip["status"], mode: VideoClip["mode"] = "movement"): VideoClip => ({
  id, shot_id: "P1-S01-01", variant: 0, status, mode, width: 832, height: 480, seconds: 3, fps: 24, frames: 73,
  shortened: false, prompt: "waves", source_image_id: 5,
  speech: mode === "lipsync" ? { asset_id: 9, speaker: "Keeper", text: "Every night.", duration: 2 } : null,
  minutes: 6.4, review_note: "", created_at: "", reviewed_at: null,
});

function state(clips: VideoClip[], over: Partial<VideoState> = {}): VideoState {
  return {
    project_id: 1, comfyui: { status: "online", version: "0.46.0" },
    gpu: { state: "idle", detail: "", evidence: {}, updated_at: "" }, standard_mode: false,
    unavailable: { movement: null, lipsync: null }, stage_status: null, locked: false,
    storyboard: { id: 3, version: 1 },
    shots: [{ shot_id: "P1-S01-01", scene: 1, shot_type: "wide", description: "Storm at sea", characters: [],
              duration: 3, motion_prompt: "Waves crash. slow camera push-in.", image_asset_id: 5, clips,
              approved_clip_id: clips.find((c) => c.status === "approved")?.id ?? null, job: null }],
    lines: [{ asset_id: 9, speaker: "Keeper", text: "Every night.", scene: 1, duration: 2, category: "dialogue" }],
    active_jobs: 0, approved_count: 0, clip_count: clips.length, ...over,
  } as VideoState;
}

function open() {
  return render(<VideoStudio projects={[project]} projectsLoading={false} projectsError="" onOpenProject={() => undefined} />);
}

describe("Video Studio", () => {
  it("animates missing shots with the (edited) motion description", async () => {
    mocked.videoState.mockResolvedValue(state([]));
    mocked.generateClips.mockResolvedValue({ queued: 1, job_ids: ["j"] });
    open();
    const motion = await screen.findByRole("textbox");
    await userEvent.clear(motion);
    await userEvent.type(motion, "Spray bursts over the rocks");
    await userEvent.click(screen.getByRole("button", { name: /Animate 1 shot/ }));
    await waitFor(() => expect(mocked.generateClips).toHaveBeenCalledWith(7, "missing", undefined,
      { "P1-S01-01": "Spray bursts over the rocks" }));
  });

  it("makes a lip-sync clip only after a line is chosen", async () => {
    mocked.videoState.mockResolvedValue(state([]));
    mocked.lipSync.mockResolvedValue({ queued: 1, job_ids: ["j"] });
    open();
    const button = await screen.findByRole("button", { name: /Lip sync/ });
    expect(button).toBeDisabled();
    await userEvent.selectOptions(screen.getByRole("combobox", { name: /Line for/ }), "9");
    await userEvent.click(button);
    await waitFor(() => expect(mocked.lipSync).toHaveBeenCalledWith(7, "P1-S01-01", 9));
  });

  it("reviews a clip with one explicit click and shows what it says", async () => {
    mocked.videoState.mockResolvedValue(state([clip(21, "candidate", "lipsync")]));
    mocked.reviewAsset.mockResolvedValue({} as never);
    open();
    expect(await screen.findByText(/Every night\./, { selector: "small" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Approve/ }));
    await waitFor(() => expect(mocked.reviewAsset).toHaveBeenCalledWith(21, "approve"));
    expect(mocked.reviewAsset).toHaveBeenCalledTimes(1);
  });

  it("explains why animation is unavailable and disables it", async () => {
    mocked.videoState.mockResolvedValue(state([], { unavailable: { movement: "Standard Mode is selected.", lipsync: "Standard Mode is selected." } }));
    open();
    expect(await screen.findByText(/Animated video is not available: Standard Mode is selected\./)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Animate 1 shot/ })).toBeDisabled();
  });
});
