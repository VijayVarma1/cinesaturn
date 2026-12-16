import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { JobEntry } from "../api/client";

const calls = vi.hoisted(() => ({
  trash: [] as unknown[], restore: [] as unknown[], purge: [] as unknown[], empty: [] as string[], cancel: [] as string[],
  clean: [] as unknown[], jobs: null as unknown, trashItems: null as unknown, report: [] as unknown[],
}));

const job = (over: Partial<JobEntry>): JobEntry => ({
  id: "ai:1", source: "ai", project_id: 7, project: "Harbour Film", operation: "Image generation", module: "Image Studio",
  status: "processing", stage: "Image generation: item 3 of 5", percent: 40, done: 2, total: 5, unit: "items",
  started_at: "2026-12-16T00:00:00Z", updated_at: "2026-12-16T00:01:00Z", finished_at: null, elapsed_s: 75,
  eta_s: 90, error: null, result: null, can_cancel: false, retry: null, partial: null, items: [], stalled: false,
  active: true, target: { page: "images", project_id: 7 }, ...over,
});

vi.mock("../api/client", () => {
  const known: Record<string, (...a: never[]) => Promise<unknown>> = {
    deletePreview: (() => Promise.resolve({
      count: 2, bytes: 3 * 1024 * 1024, refused: 1, items: [
        { kind: "asset", id: "1", label: "a.png", type: "Image", project_id: 7, project: "Harbour Film", location: "Image Studio",
          bytes: 1024 * 1024, files: 1, ok: true, reason: "", warnings: [], details: {} },
        { kind: "asset", id: "2", label: "b.png", type: "Image", project_id: 7, project: "Harbour Film", location: "Image Studio",
          bytes: 2 * 1024 * 1024, files: 1, ok: true, reason: "", warnings: ["The file is shared"], details: {} },
        { kind: "asset", id: "3", label: "c.png", type: "Image", project_id: 7, project: "Harbour Film", location: "Image Studio",
          bytes: 0, files: 0, ok: false, reason: "Approved by the reviewer.", warnings: [], details: {} },
      ] })) as never,
    moveToTrash: ((items: unknown) => { calls.trash.push(items); return Promise.resolve({ trashed: [{ id: "1" }, { id: "2" }],
      refused: [{ id: "3", label: "c.png", reason: "Approved by the reviewer." }], bytes: 3 * 1024 * 1024 }); }) as never,
    listTrash: () => Promise.resolve(calls.trashItems),
    restoreTrash: ((ids: number[]) => { calls.restore.push(ids); return Promise.resolve({ restored: ids.length, results: ids.map((id) => ({ id, ok: true })) }); }) as never,
    purgeTrash: ((ids: number[]) => { calls.purge.push(ids); return Promise.resolve({ purged: ids.length, freed_bytes: 5000, results: [] }); }) as never,
    emptyTrash: ((c: string) => { calls.empty.push(c); return Promise.resolve({ purged: 2, freed_bytes: 9000, results: [] }); }) as never,
    storageReport: ((models?: boolean) => { calls.report.push(models); return Promise.resolve({
      drive: { total: 1000 * 1024 ** 3, used: 400 * 1024 ** 3, free: 600 * 1024 ** 3, path: "D:\\CinesaturnData\\data" },
      managed_bytes: 5 * 1024 ** 3, data_dir: "D:\\CinesaturnData\\data", backup_dir: "D:\\CinesaturnData\\backups",
      categories: [{ key: "image", label: "Images", count: 12, bytes: 300 * 1024 ** 2, note: "", path: "D:\\x" },
        { key: "trash", label: "Trash", count: 2, bytes: 9000, note: "", path: "D:\\t" }],
      models: models === false ? []
        : [{ key: "ollama", label: "Ollama text and vision models", bytes: 9 * 1024 ** 3, count: 20, paths: ["C:\\m"] }] }); }) as never,
    unusedAssets: () => Promise.resolve({ safe_count: 1, safe_bytes: 2048, uncertain_count: 1, items: [
      { kind: "asset", id: 11, name: "rej.png", type: "image", path: "D:\\r", bytes: 2048, modified: "2026-12-01T00:00:00",
        project: "Harbour Film", status: "rejected", reason: "Rejected by the reviewer and not used anywhere", safe: true },
      { kind: "asset", id: 12, name: "new.png", type: "image", path: "D:\\n", bytes: 4096, modified: "2026-12-01T00:00:00",
        project: "Harbour Film", status: "candidate", reason: "Not reviewed yet", safe: false }] }),
    temporaryFiles: () => Promise.resolve({ bytes: 300, items: [{ id: "render_work:x", kind: "render_work", name: "work_x",
      path: "D:\\w", bytes: 300, modified: "2026-12-01T00:00:00", reason: "Working folder of a finished or failed render" }] }),
    cleanTemporary: ((ids: string[]) => { calls.clean.push(ids); return Promise.resolve({ removed: 1, freed_bytes: 300, skipped: [] }); }) as never,
    jobs: () => Promise.resolve(calls.jobs),
    cancelJob: ((id: string) => { calls.cancel.push(id); return Promise.resolve({ job: null }); }) as never,
  };
  const api = new Proxy({}, { get: (_t, key: string) => known[key] ?? (() => new Promise(() => {})) });
  return { api, API_URL: "" };
});

import ActiveJobs from "./ActiveJobs";
import DeleteButton from "./DeleteDialog";
import ProgressBar from "./ProgressBar";
import StorageManager from "../pages/StorageManager";

beforeEach(() => {
  window.localStorage.clear();
  Object.assign(calls, { trash: [], restore: [], purge: [], empty: [], cancel: [], clean: [], report: [] });
  calls.trashItems = { count: 2, bytes: 9000, on_disk_bytes: 9000, location: "D:\\CinesaturnData\\data\\trash", items: [
    { id: 1, kind: "asset", ref_id: "5", label: "old.png", type: "Image", project_id: 7, project: "Harbour Film",
      location: "Image Studio", bytes: 5000, files: 1, status: "trashed", note: "", deleted_at: "2026-12-15T10:00:00Z" },
    { id: 2, kind: "project", ref_id: "9", label: "Test reel", type: "Project", project_id: 9, project: "Test reel",
      location: "My Projects", bytes: 4000, files: 3, status: "trashed", note: "", deleted_at: "2026-12-15T11:00:00Z" }] };
  calls.jobs = { active: 1, server_time: "", items: [job({}), job({ id: "render:r1", source: "render", operation: "Final film render",
    module: "Editing Studio", status: "failed", stage: "Failed while encoding video", percent: null, done: null, total: null,
    eta_s: null, error: "disk full", retry: "Retry from Editing Studio", partial: "No partial output is kept", active: false,
    finished_at: "2026-12-16T00:05:00Z", target: { page: "editing", project_id: 7 } })] };
});

describe("progress bar", () => {
  it("shows measured percentages, units, elapsed and remaining time", () => {
    render(<ProgressBar job={job({})} />);
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "40");
    expect(screen.getByText("40%")).toBeInTheDocument();
    expect(screen.getByText("2 of 5")).toBeInTheDocument();
    expect(screen.getByText("Elapsed 1 min 15 s")).toBeInTheDocument();
    expect(screen.getByText("About 1 min 30 s left")).toBeInTheDocument();
  });

  it("is indeterminate without a measurement and never invents a percentage or estimate", () => {
    render(<ProgressBar job={job({ percent: null, done: null, total: null, eta_s: null, stage: "Generating artwork" })} />);
    const bar = screen.getByRole("progressbar");
    expect(bar).not.toHaveAttribute("aria-valuenow");
    expect(bar).toHaveAttribute("aria-valuetext", "No measurable progress");
    expect(screen.queryByText(/%$/)).not.toBeInTheDocument();
    expect(screen.getByText("No measurable progress reported")).toBeInTheDocument();
  });

  it("says when a measured job has no estimate yet, and flags stalls", () => {
    render(<ProgressBar job={job({ eta_s: null, stalled: true })} />);
    expect(screen.getByText("Estimating remaining time")).toBeInTheDocument();
    expect(screen.getByText(/may be stuck/)).toBeInTheDocument();
  });
});

describe("processing tray", () => {
  it("lists running and finished jobs from the backend, opens the studio and dismisses finished ones", async () => {
    const user = userEvent.setup();
    const onOpen = vi.fn();
    const { unmount } = render(<ActiveJobs onOpen={onOpen} />);
    expect(await screen.findByTestId("jobs-badge")).toHaveTextContent("1");
    await user.click(screen.getByRole("button", { name: "Processing, 1 running" }));
    const panel = screen.getByTestId("jobs-panel");
    expect(within(panel).getByText("Image generation")).toBeInTheDocument();
    expect(within(panel).getByText("Failed while encoding video")).toBeInTheDocument();
    expect(within(panel).getByText("disk full")).toBeInTheDocument();
    expect(within(panel).getByText(/No partial output is kept · Retry from Editing Studio/)).toBeInTheDocument();
    await user.click(within(panel).getByRole("button", { name: "Dismiss Final film render" }));
    expect(within(panel).queryByText("Final film render")).not.toBeInTheDocument();
    await user.click(within(panel).getByText("Image generation"));
    expect(onOpen).toHaveBeenCalledWith({ page: "images", project_id: 7 });
    unmount();                                              // "refresh": state comes back from the backend
    render(<ActiveJobs onOpen={onOpen} />);
    await user.click(await screen.findByRole("button", { name: "Processing, 1 running" }));
    expect(within(screen.getByTestId("jobs-panel")).getByText("Image generation")).toBeInTheDocument();
    expect(within(screen.getByTestId("jobs-panel")).queryByText("Final film render")).not.toBeInTheDocument();   // dismissal kept
  });

  it("offers Cancel only where the backend can cancel, and confirms first", async () => {
    calls.jobs = { active: 1, server_time: "", items: [job({ id: "render:r2", operation: "Preview render", can_cancel: true })] };
    const user = userEvent.setup();
    render(<ActiveJobs onOpen={vi.fn()} />);
    await user.click(await screen.findByRole("button", { name: /^Processing/ }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(calls.cancel).toEqual([]);
    await user.click(screen.getByRole("button", { name: "Cancel it" }));
    await waitFor(() => expect(calls.cancel).toEqual(["render:r2"]));
  });

  it("shows no Cancel button for jobs that cannot be cancelled", async () => {
    const user = userEvent.setup();
    render(<ActiveJobs onOpen={vi.fn()} />);
    await user.click(await screen.findByRole("button", { name: /^Processing/ }));
    expect(screen.queryByRole("button", { name: "Cancel" })).not.toBeInTheDocument();
  });
});

describe("delete dialog", () => {
  it("shows what will be deleted, the space involved and what is kept; reloads only after closing", async () => {
    const user = userEvent.setup();
    const onDeleted = vi.fn();
    render(<DeleteButton items={[{ kind: "asset", id: 1 }, { kind: "asset", id: 2 }, { kind: "asset", id: 3 }]}
      label="Delete selected" onDeleted={onDeleted} />);
    await user.click(screen.getByRole("button", { name: "Delete selected" }));
    const dialog = screen.getByTestId("delete-dialog");
    expect(await within(dialog).findByTestId("delete-summary")).toHaveTextContent("Move 2 item(s) to Trash, 3.0 MB");
    expect(within(dialog).getByText(/Approved by the reviewer/)).toBeInTheDocument();
    expect(within(dialog).getByText("The file is shared")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: /Move to Trash/ }));
    expect(await within(dialog).findByText(/2 item\(s\) moved to Trash/)).toBeInTheDocument();
    expect(calls.trash).toHaveLength(1);
    expect(onDeleted).not.toHaveBeenCalled();
    await user.click(within(dialog).getByRole("button", { name: "Done" }));
    expect(onDeleted).toHaveBeenCalledTimes(1);
    expect(screen.queryByTestId("delete-dialog")).not.toBeInTheDocument();
  });
});

describe("storage manager", () => {
  it("shows measured categories and keeps models apart from media", async () => {
    render(<StorageManager />);
    const cats = await screen.findByTestId("storage-categories");
    expect(within(cats).getByText("Images")).toBeInTheDocument();
    expect(within(cats).getByText("300.0 MB")).toBeInTheDocument();
    expect(await within(screen.getByTestId("storage-models")).findByText("Ollama text and vision models")).toBeInTheDocument();
    expect(screen.getByText(/400.0 GB used of 1000.0 GB/)).toBeInTheDocument();
    // Studio data first (fast), then the slow model and runtime folders.
    expect(calls.report).toEqual([false, true]);
  });

  it("Trash: restore, permanent delete and Empty Trash with typed confirmation", async () => {
    const user = userEvent.setup();
    render(<StorageManager />);
    await user.click(await screen.findByRole("tab", { name: /Trash/ }));
    const table = await screen.findByTestId("trash-table");
    expect(within(table).getByText("old.png")).toBeInTheDocument();
    await user.click(within(table).getByRole("button", { name: "Restore old.png" }));
    await waitFor(() => expect(calls.restore).toEqual([[1]]));
    await user.click(screen.getByRole("checkbox", { name: "Select Test reel" }));
    await user.click(screen.getByRole("button", { name: /Delete permanently/ }));
    expect(screen.getByText(/This cannot be undone/)).toBeInTheDocument();
    const confirmBox = screen.getByRole("alertdialog", { name: "Confirm permanent deletion" });
    await user.click(within(confirmBox).getByRole("button", { name: "Delete permanently" }));
    await waitFor(() => expect(calls.purge).toEqual([[2]]));
    await user.click(screen.getByRole("button", { name: "Empty Trash" }));
    const box = screen.getByRole("alertdialog", { name: "Confirm permanent deletion" });
    const go = within(box).getByRole("button", { name: "Delete permanently" });
    expect(go).toBeDisabled();
    await user.type(within(box).getByRole("textbox", { name: "Type EMPTY to confirm" }), "EMPTY");
    await user.click(go);
    await waitFor(() => expect(calls.empty).toEqual(["EMPTY"]));
  });

  it("unused assets: only safe ones are pre-selected; temporary files need confirmation", async () => {
    const user = userEvent.setup();
    render(<StorageManager />);
    await user.click(await screen.findByRole("tab", { name: "Unused assets" }));
    await screen.findByTestId("unused-table");
    await user.click(screen.getByRole("button", { name: "Select all safe" }));
    expect(screen.getByRole("checkbox", { name: "Select rej.png" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "Select new.png" })).not.toBeChecked();
    expect(screen.getByText("Uncertain")).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "Temporary files" }));
    await user.click(await screen.findByRole("checkbox", { name: "Select work_x" }));
    await user.click(screen.getByRole("button", { name: "Remove selected" }));
    await act(async () => { await user.click(screen.getByRole("button", { name: "Remove" })); });
    await waitFor(() => expect(calls.clean).toEqual([["render_work:x"]]));
    expect(await screen.findByText(/Removed 1 item\(s\); 300 KB freed|Removed 1 item\(s\); 0 KB freed/)).toBeInTheDocument();
  });
});
