import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import { project } from "../test/fixtures";
import type { DialogueCoverage, VideoClip, VideoShot, VideoState } from "../types";
import VideoStudio from "./VideoStudio";

vi.mock("../api/client", () => ({
  api: { comfyuiStatus: vi.fn(async () => ({ state: "online", managed: true, detail: "ComfyUI is online", error: null, url: "http://127.0.0.1:8188", port: 8188, auto_start: true, startup_timeout_seconds: 240, comfyui_dir: "X", python: "P", python_source: "configured", log: "L" })), videoState: vi.fn(), reviewAsset: vi.fn(), generateClips: vi.fn(), lipSync: vi.fn(), lipSyncAll: vi.fn(),
         dialogueCoverage: vi.fn(), chooseDialogueShot: vi.fn() },
  API_URL: "",
}));
const mocked = vi.mocked(api);

const clip = (id: number, status: VideoClip["status"], mode: VideoClip["mode"] = "movement",
              qa: VideoClip["qa"] = { status: "checked", flags: [], notes: [] }): VideoClip => ({
  id, shot_id: "P1-S01-01", variant: 0, status, mode, width: 832, height: 480, seconds: 3, fps: 24, frames: 73,
  shortened: false, prompt: "waves", source_image_id: 5,
  speech: mode === "lipsync" ? { asset_id: 9, speaker: "Keeper", text: "Every night.", duration: 2 } : null,
  speech_lines: mode === "lipsync" ? [{ asset_id: 9, line_key: "L1-01-01", offset: 0, duration: 2, text: "Every night." }] : null,
  minutes: 6.4, review_note: "", created_at: "", reviewed_at: null, qa,
});

const shot = (over: Partial<VideoShot> = {}): VideoShot => ({
  shot_id: "P1-S01-01", scene: 1, shot_type: "wide", description: "Storm at sea", characters: [],
  duration: 3, motion_prompt: "Waves crash. slow camera push-in.", image_asset_id: 5, clips: [],
  approved_clip_id: null, job: null, speaks: [], ...over,
});

function state(shots: VideoShot[], over: Partial<VideoState> = {}): VideoState {
  return {
    project_id: 1, comfyui: { status: "online", version: "0.46.0" },
    gpu: { state: "idle", detail: "", evidence: {}, updated_at: "" }, standard_mode: false,
    unavailable: { movement: null, lipsync: null }, stage_status: null, locked: false,
    storyboard: { id: 3, version: 1 }, shots, lines: [],
    active_jobs: 0, approved_count: 0, clip_count: shots.reduce((n, s) => n + s.clips.length, 0), ...over,
  } as VideoState;
}

const coverage = (over: Partial<DialogueCoverage> = {}): DialogueCoverage => ({
  storyboard: { id: 3, version: 1 },
  lines: [{
    line_key: "L1-01-01", scene: 1, kind: "dialogue", speaker: "Keeper", text: "Every night.", mode: "lipsync",
    shot_id: "P1-S01-02", reason: "proposed", shot_type: "close_up", shot_characters: ["Keeper"],
    voice: { voice: "Zira", voice_gender: "female", presentation: "woman", language: "en-US", accent: null, style: null, source: "auto" },
    take: { asset_id: 9, duration: 2, pitch_hz: 190, voice_heard: "female" },
    lipsync: { status: "missing" }, problems: ["P1-S01-02: no lip-sync clip yet"],
  }],
  summary: { lines: 1, lipsync: 1, voice_over: 0, lipsync_approved: 0, uncovered: 0, lipsync_shots: ["P1-S01-02"] },
  required: true, complete: false, blocking: ["L1-01-01 (Keeper): P1-S01-02: no lip-sync clip yet"], ...over,
});

const speaker = shot({ shot_id: "P1-S01-02", shot_type: "close_up", characters: ["Keeper"],
                       speaks: [{ line_key: "L1-01-01", speaker: "Keeper", text: "Every night.", take: { asset_id: 9, duration: 2 } }] });

function open() {
  return render(<VideoStudio projects={[project]} projectsLoading={false} projectsError="" onOpenProject={() => undefined} />);
}

describe("Video Studio", () => {
  beforeEach(() => { vi.clearAllMocks(); mocked.dialogueCoverage.mockResolvedValue(coverage()); });

  it("animates the shots without dialogue with the (edited) motion description", async () => {
    mocked.videoState.mockResolvedValue(state([shot(), speaker]));
    mocked.generateClips.mockResolvedValue({ queued: 1, job_ids: ["j"] });
    open();
    const motion = await screen.findByRole("textbox");            // only the silent shot has a motion box
    await userEvent.clear(motion);
    await userEvent.type(motion, "Spray bursts over the rocks");
    await userEvent.click(screen.getByRole("button", { name: /Animate 1 shot/ }));
    await waitFor(() => expect(mocked.generateClips).toHaveBeenCalledWith(7, "missing", undefined,
      { "P1-S01-01": "Spray bursts over the rocks" }));
  });

  it("lip-syncs every line from the dialogue plan and shows the coverage", async () => {
    mocked.videoState.mockResolvedValue(state([shot(), speaker]));
    mocked.lipSyncAll.mockResolvedValue({ queued: 1, job_ids: ["j"], skipped: [] });
    open();
    expect(await screen.findByText(/1 problem\(s\) — the film cannot be finished/)).toBeInTheDocument();
    expect(screen.getByText(/Zira \(female\) for a woman · sounds female/)).toBeInTheDocument();
    expect(screen.getByText(/Keeper: “Every night\.”/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Lip-sync every line/ }));
    await waitFor(() => expect(mocked.lipSyncAll).toHaveBeenCalledWith(7));
  });

  it("lets a person move a line to another shot or make it voice-over", async () => {
    mocked.videoState.mockResolvedValue(state([shot(), speaker]));
    mocked.chooseDialogueShot.mockResolvedValue(coverage());
    open();
    await userEvent.selectOptions(await screen.findByRole("combobox", { name: /Shot for L1-01-01/ }), "voice_over");
    await waitFor(() => expect(mocked.chooseDialogueShot).toHaveBeenCalledWith(7, "L1-01-01", "voice_over"));
  });

  it("approves a checked clip with one click", async () => {
    mocked.videoState.mockResolvedValue(state([shot({ clips: [clip(21, "candidate")] })]));
    mocked.reviewAsset.mockResolvedValue({} as never);
    open();
    expect(await screen.findByText(/Checked: same people throughout/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /^Approve$/ }));
    await waitFor(() => expect(mocked.reviewAsset).toHaveBeenCalledWith(21, "approve"));
    expect(mocked.reviewAsset).toHaveBeenCalledTimes(1);
  });

  it("a clip the check rejected needs a person who watched it", async () => {
    const flagged = { ...clip(22, "rejected", "movement", { status: "checked", flags: ["an unplanned person appears"] }),
                      review_note: "Automatic check: an unplanned person appears." };
    mocked.videoState.mockResolvedValue(state([shot({ clips: [flagged] })]));
    mocked.reviewAsset.mockResolvedValue({} as never);
    open();
    expect(await screen.findByText(/Check found: an unplanned person appears/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Approve$/ })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: /I watched it/ }));
    await waitFor(() => expect(mocked.reviewAsset).toHaveBeenCalledWith(22, "approve", "Watched despite the automatic check", true));
    expect(mocked.reviewAsset).toHaveBeenCalledWith(22, "reset");
  });

  it("explains why animation is unavailable and disables it", async () => {
    mocked.videoState.mockResolvedValue(state([shot()], { unavailable: { movement: "Standard Mode is selected.", lipsync: "Standard Mode is selected." } }));
    open();
    expect(await screen.findByText(/Animated video is not available: Standard Mode is selected\./)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Animate 1 shot/ })).toBeDisabled();
    expect(screen.getByRole("button", { name: /Lip-sync every line/ })).toBeDisabled();
  });
});
