import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { InventoryItem } from "../api/client";

const calls = vi.hoisted(() => ({
  inventory: [] as string[], preview: [] as unknown[], purge: [] as unknown[], empty: [] as unknown[], clean: [] as unknown[],
}));

const item = (over: Partial<InventoryItem>): InventoryItem => ({
  id: "data:assets/project_7/a.png", name: "a.png", ext: "png", media: "image", bytes: 1000,
  created: "2026-12-01T10:00:00+00:00", modified: "2026-12-02T10:00:00+00:00", path: "D:\\data\\assets\\project_7\\a.png",
  project_id: 7, project: "Harbour Film", workflow: "Creative storytelling", category: "image", section: "images",
  missing: false, ref: { kind: "asset", id: 1 }, ok: true, reason: "", status: "rejected", status_label: "Rejected",
  in_use: false, note: "", record: "Asset 1 (rejected)", preview: true, ...over,
});

const images = [
  item({}),
  item({ id: "data:assets/project_7/big.png", name: "big.png", bytes: 9000, ref: { kind: "asset", id: 2 } }),
  item({ id: "data:assets/project_7/hero.png", name: "hero.png", ok: false, status: "approved", status_label: "Approved",
    reason: "Approved by the reviewer.", ref: { kind: "asset", id: 3 } }),
  item({ id: "data:assets/project_7/busy.png", name: "busy.png", ok: false, in_use: true, status: "in_use",
    status_label: "In use", reason: "Its generation job is still running.", ref: { kind: "asset", id: 4 } }),
  item({ id: "data:renders/project_7/final/contact/f/1.jpg", name: "1.jpg", ref: { kind: "render", id: "r1" },
    section: "final", category: "renders" }),
  item({ id: "data:renders/project_7/final/contact/f/2.jpg", name: "2.jpg", ref: { kind: "render", id: "r1" },
    section: "final", category: "renders" }),
];

vi.mock("../api/client", () => {
  const totals = (items: InventoryItem[]) => ({ files: items.length, bytes: items.reduce((n, i) => n + i.bytes, 0),
    eligible: items.filter((i) => i.ok).length, protected: items.filter((i) => !i.ok && !i.in_use).length,
    in_use: items.filter((i) => i.in_use).length, missing: 0 });
  const known: Record<string, (...a: never[]) => Promise<unknown> | string> = {
    storageReport: () => Promise.resolve({
      drive: { total: 100, used: 40, free: 60, path: "D:\\data" }, managed_bytes: 10, data_dir: "D:\\data",
      backup_dir: "D:\\backups", models: [],
      categories: [
        { key: "projects", label: "Projects (all project folders)", count: 6, bytes: 21000, note: "", path: "D:\\data", unit: "files" },
        { key: "image", label: "Images", count: 6, bytes: 21000, note: "", path: "D:\\data\\assets", unit: "files" },
        { key: "voice", label: "Voice data", count: 1, bytes: 10, note: "", path: "D:\\voice", unit: "files" },
        { key: "trash", label: "Trash", count: 1, bytes: 800, note: "", path: "D:\\trash", unit: "items" },
        { key: "temporary", label: "Temporary files", count: 2, bytes: 20, note: "", path: "D:\\temp", unit: "items" }],
    }),
    storageInventory: ((category: string) => {
      calls.inventory.push(category);
      if (category === "voice") {
        const v = [item({ id: "voice:GeneratedAudio/l.wav", name: "l.wav", media: "audio", category: "voice", ok: false,
          ref: null, status: "voice", status_label: "Voice Studio", project_id: null, project: "", workflow: "",
          reason: "Voice data is deleted in Voice Studio, where its consent and audit rules apply." })];
        return Promise.resolve({ category, label: "Voice data", items: v, totals: totals(v), root: "D:\\voice" });
      }
      return Promise.resolve({ category, label: category, items: images, totals: totals(images), root: "D:\\data",
        projects: category === "projects" ? [{ id: 7, title: "Harbour Film", workflow: "Creative storytelling",
          archived: false, files: 6, bytes: 21000, approved: 1,
          sections: [{ key: "images", label: "Images", files: 4, bytes: 11000 },
            { key: "final", label: "Final films", files: 2, bytes: 2000 }] }] : undefined });
    }) as never,
    storageFileUrl: ((id: string, download?: boolean) => `http://api/file?id=${id}${download ? "&download=true" : ""}`) as never,
    deletePreview: ((items: unknown) => { calls.preview.push(items); return Promise.resolve({ count: 1, bytes: 1000, refused: 0,
      items: [{ kind: "asset", id: "1", label: "a.png", type: "Image", project_id: 7, project: "Harbour Film",
        location: "Image Studio", bytes: 1000, files: 1, ok: true, reason: "", warnings: [], details: {} }] }); }) as never,
    moveToTrash: () => Promise.resolve({ trashed: [{ id: "1", trash_id: 5 }], refused: [], bytes: 1000 }),
    listTrash: () => Promise.resolve({ count: 1, bytes: 800, on_disk_bytes: 800, location: "D:\\trash", items: [
      { id: 9, kind: "backup", ref_id: "backups:exports/p.zip", label: "p.zip", type: "Project export", project_id: null,
        project: "", location: "Backups", bytes: 800, files: 1, status: "trashed", note: "", deleted_at: null }] }),
    purgeTrash: ((ids: number[], ok: boolean) => { calls.purge.push([ids, ok]); return Promise.resolve({ purged: 1, freed_bytes: 800, results: [] }); }) as never,
    emptyTrash: ((c: string, ok: boolean) => { calls.empty.push([c, ok]); return Promise.resolve({ purged: 1, freed_bytes: 800, results: [] }); }) as never,
    temporaryFiles: () => Promise.resolve({ bytes: 20, in_use: 1, items: [
      { id: "render_work:a", kind: "render_work", name: "work_a", path: "D:\\w", bytes: 10, modified: "2026-12-01T00:00:00",
        reason: "A render is running; working folders are kept until it ends.", in_use: true },
      { id: "app_temp:b", kind: "app_temp", name: "tmp_b", path: "D:\\t", bytes: 10, modified: "2026-12-01T00:00:00",
        reason: "Cinesaturn temporary file", in_use: false }] }),
    cleanTemporary: ((ids: string[]) => { calls.clean.push(ids); return Promise.resolve({ removed: 1, freed_bytes: 10, skipped: [] }); }) as never,
  };
  const api = new Proxy({}, { get: (_t, key: string) => known[key] ?? (() => new Promise(() => {})) });
  return { api, API_URL: "" };
});

import StorageManager from "../pages/StorageManager";

beforeEach(() => {
  Object.assign(calls, { inventory: [], preview: [], purge: [], empty: [], clean: [] });
});

async function openCategory(name: RegExp) {
  render(<StorageManager onOpenTarget={vi.fn()} />);
  await userEvent.click(await screen.findByRole("button", { name }));
  return screen.findByTestId("inventory-table");
}

describe("file-level Storage Manager", () => {
  it("opens a category from the overview, shows breadcrumbs and returns to the overview", async () => {
    await openCategory(/Open Images/);
    expect(calls.inventory).toEqual(["image"]);
    const crumbs = screen.getByRole("navigation", { name: "Breadcrumb" });
    expect(within(crumbs).getByText("Images")).toHaveAttribute("aria-current", "page");
    expect(screen.getByLabelText("Category totals")).toHaveTextContent(/6 file\(s\)/);
    expect(screen.getByLabelText("Category totals")).toHaveTextContent(/4 can be deleted/);
    expect(screen.getByLabelText("Category totals")).toHaveTextContent(/1 protected/);
    expect(screen.getByLabelText("Category totals")).toHaveTextContent(/1 in use/);
    await userEvent.click(within(crumbs).getByRole("button", { name: "Overview" }));
    expect(await screen.findByTestId("storage-categories")).toBeInTheDocument();
  });

  it("searches and sorts file names; protected files have no checkbox", async () => {
    const table = await openCategory(/Open Images/);
    expect(within(table).queryByLabelText("Select hero.png")).toBeNull();
    expect(within(table).getByLabelText(/Protected: Approved/)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Search file names"), "big");
    expect(within(screen.getByTestId("inventory-table")).getAllByRole("row")).toHaveLength(2);
    await userEvent.clear(screen.getByLabelText("Search file names"));
    await userEvent.selectOptions(screen.getByLabelText("Sort by"), "size");
    await userEvent.click(screen.getByLabelText("Reverse sort order"));
    const first = within(screen.getByTestId("inventory-table")).getAllByRole("row")[1];
    expect(first).toHaveTextContent("big.png");
    await userEvent.selectOptions(screen.getByLabelText("Filter by status"), "approved");
    expect(within(screen.getByTestId("inventory-table")).getAllByRole("row")).toHaveLength(2);
  });

  it("selects every eligible file, shows the selected size and moves one record per selection to Trash", async () => {
    await openCategory(/Open Images/);
    await userEvent.click(screen.getByRole("button", { name: /Select all eligible \(4\)/ }));
    expect(screen.getByTestId("selection-summary")).toHaveTextContent("4 selected");
    await userEvent.click(screen.getByRole("button", { name: /Move selected to Trash/ }));
    await screen.findByTestId("delete-dialog");
    // the two contact-sheet frames belong to one render: it is offered once
    expect(calls.preview[0]).toEqual([{ kind: "asset", id: 1 }, { kind: "asset", id: 2 }, { kind: "render", id: "r1" }]);
    await userEvent.click(screen.getByRole("button", { name: /^Move to Trash$/ }));
    await userEvent.click(await screen.findByRole("button", { name: "Done" }));
    await waitFor(() => expect(calls.inventory).toEqual(["image", "image"]));    // reloaded after the change
  });

  it("shows details with a preview, and the protection reason", async () => {
    await openCategory(/Open Images/);
    await userEvent.click(screen.getByRole("button", { name: "Preview a.png" }));
    const panel = await screen.findByTestId("file-details");
    expect(within(panel).getByRole("img", { name: "a.png" })).toHaveAttribute("src", "http://api/file?id=data:assets/project_7/a.png");
    expect(within(panel).getByText("Creative storytelling")).toBeInTheDocument();
    expect(within(panel).getByRole("link", { name: /Download/ })).toHaveAttribute("href", expect.stringContaining("download=true"));
    await userEvent.click(within(panel).getByRole("button", { name: "Close details" }));
    await userEvent.click(screen.getByRole("button", { name: "hero.png" }));
    expect(await screen.findByText("Approved by the reviewer.", { selector: ".cf-sm-reason" })).toBeInTheDocument();
    expect(within(screen.getByTestId("file-details")).queryByRole("button", { name: /Move to Trash/ })).toBeNull();
  });

  it("voice data is shown but deletion is left to Voice Studio", async () => {
    const onOpen = vi.fn();
    render(<StorageManager onOpenTarget={onOpen} />);
    await userEvent.click(await screen.findByRole("button", { name: /Open Voice data/ }));
    const table = await screen.findByTestId("inventory-table");
    expect(within(table).queryByRole("checkbox")).toBeNull();
    expect(within(table).queryByRole("button", { name: /Delete l.wav/ })).toBeNull();
    await userEvent.click(screen.getAllByRole("button", { name: "Open Voice Studio" })[0]);
    expect(onOpen).toHaveBeenCalledWith({ page: "voice", project_id: null });
  });

  it("explores projects with sections and a separate project delete", async () => {
    render(<StorageManager />);
    await userEvent.click(await screen.findByRole("button", { name: /Open Projects/ }));
    const explorer = await screen.findByTestId("project-explorer");
    expect(explorer).toHaveTextContent("6 file(s)");
    expect(within(explorer).getByText("1 approved")).toBeInTheDocument();
    await userEvent.click(within(explorer).getByRole("button", { name: "Expand Harbour Film" }));
    expect(within(explorer).getByRole("heading", { name: /Final films/ })).toBeInTheDocument();
    await userEvent.click(within(explorer).getByRole("button", { name: "Delete project Harbour Film" }));
    await screen.findByTestId("delete-dialog");
    expect(calls.preview[0]).toEqual([{ kind: "project", id: 7 }]);
  });

  it("Trash and temporary rows open their lists; backups need a second confirmation; in-use temp files are locked", async () => {
    render(<StorageManager />);
    await userEvent.click(await screen.findByRole("button", { name: /Open Trash/ }));
    await userEvent.click(await screen.findByLabelText("Select p.zip"));
    await userEvent.click(screen.getByRole("button", { name: /Delete permanently/ }));
    const confirmBtn = screen.getAllByRole("button", { name: "Delete permanently" }).at(-1)!;
    expect(confirmBtn).toBeDisabled();
    await userEvent.click(screen.getByLabelText("Confirm deleting backups"));
    await userEvent.click(confirmBtn);
    await waitFor(() => expect(calls.purge).toEqual([[[9], true]]));
    await userEvent.click(screen.getByRole("button", { name: "Storage Manager" }));
    await userEvent.click(await screen.findByRole("button", { name: /Open Temporary files/ }));
    expect(await screen.findByLabelText(/In use: A render is running/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Select work_a")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Select all" }));
    await userEvent.click(screen.getByRole("button", { name: "Remove selected" }));
    await userEvent.click(screen.getByRole("button", { name: "Remove" }));
    await waitFor(() => expect(calls.clean).toEqual([["app_temp:b"]]));
  });
});
