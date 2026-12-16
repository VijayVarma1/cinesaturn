import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("mermaid", () => ({ default: { initialize: vi.fn(), render: vi.fn(async () => ({ svg: "<svg></svg>" })) } }));

const project = (id: number, title: string) => ({
  id, title, genre: "Drama", description: "", status: "Draft", created_at: "2026-12-01T00:00:00Z",
  workflow_id: "creative_storytelling", workflow_name: "Creative Storytelling", updated_at: null, archived_at: null,
  progress: 0, current_stage: null,
});
const PROJECTS = [project(5, "Alpha Film"), project(7, "Harbour Film")];
const SEARCH = {
  query: "harb", total: 3, groups: [
    { key: "projects", label: "Projects", results: [
      { id: "project-7", title: "Harbour Film", description: "Creative Storytelling · Draft", target: { page: "project", project_id: 7 } }] },
    { key: "scenes", label: "Screenplays and scenes", results: [
      { id: "scene-3", title: "Scene 2: EXT. HARBOUR - NIGHT", description: "Harbour Film",
        target: { page: "screenplay", project_id: 7 } }] },
    { key: "documents", label: "Documents", results: [
      { id: "document-d1", title: "tides.pdf", description: "p. 2 · harbour mouth", target: { page: "project-documents", project_id: 7 } }] },
  ],
};
const NOTES = {
  unread: 2, items: [
    { id: "approval:7:image-candidates:3", category: "approval", severity: "action", title: "Harbour Film: approval needed",
      detail: "3 image candidate(s) awaiting review — Image Studio.", at: new Date(Date.now() - 5 * 60_000).toISOString(),
      target: { page: "images", project_id: 7 }, read: false },
    { id: "render:r1:failed", category: "render", severity: "error", title: "Preview render failed",
      detail: "Harbour Film — ffmpeg", at: new Date(Date.now() - 2 * 3600_000).toISOString(),
      target: { page: "editing", project_id: 7 }, read: false },
    { id: "job-succeeded:7:screenplay:2026-12-15", category: "job", severity: "success", title: "Screenplay scenes: 4 jobs completed",
      detail: "Harbour Film", at: "2026-12-14T10:00:00Z", target: { page: "screenplay", project_id: 7 }, read: true },
  ],
};

const calls = vi.hoisted(() => ({ search: [] as string[], read: [] as string[][], readAll: 0, fail: false, empty: false }));
vi.mock("../api/client", () => {
  const known: Record<string, (...a: never[]) => Promise<unknown>> = {
    listProjects: () => Promise.resolve(PROJECTS),
    listWorkflows: () => Promise.resolve([]),
    globalSearch: ((q: string) => {
      calls.search.push(q);
      if (calls.fail) return Promise.reject(new Error("backend offline"));
      if (calls.empty) return Promise.resolve({ query: q, groups: [], total: 0 });
      return Promise.resolve({ ...SEARCH, query: q });
    }) as never,
    notifications: () => Promise.resolve(calls.empty ? { items: [], unread: 0 } : NOTES),
    markNotificationsRead: ((ids: string[]) => { calls.read.push(ids); return Promise.resolve({ marked: ids.length }); }) as never,
    markAllNotificationsRead: () => { calls.readAll += 1; return Promise.resolve({ marked: 3 }); },
  };
  const api = new Proxy({}, { get: (_t, key: string) => known[key] ?? (() => new Promise(() => {})) });
  return { api, API_URL: "" };
});

import App from "../App";

beforeEach(() => {
  window.localStorage.clear();
  Object.assign(calls, { search: [], read: [], readAll: 0, fail: false, empty: false });
});

async function openSearch(user: ReturnType<typeof userEvent.setup>, text = "harb") {
  await user.click(screen.getByRole("button", { name: "Search" }));
  const dialog = screen.getByTestId("global-search");
  const input = within(dialog).getByRole("combobox", { name: "Search" });
  expect(input).toHaveFocus();
  await user.type(input, text);
  return { dialog, input };
}

describe("avatar", () => {
  it("shows the Cinesaturn initials CS everywhere, never CF", async () => {
    render(<App />);
    const avatars = document.querySelectorAll(".avatar");
    expect(avatars.length).toBe(2);
    avatars.forEach((a) => expect(a).toHaveTextContent(/^CS$/));
    expect(screen.queryByText("CF")).not.toBeInTheDocument();
  });
});

describe("global search", () => {
  it("returns grouped results from the backend and opens the studio on the right project", async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findAllByText("Alpha Film");
    const { dialog } = await openSearch(user);
    expect(await within(dialog).findByText("Scene 2: EXT. HARBOUR - NIGHT")).toBeInTheDocument();
    expect(within(dialog).getByRole("region", { name: "Projects" })).toBeInTheDocument();
    expect(within(dialog).getByRole("region", { name: "Documents" })).toHaveTextContent("p. 2 · harbour mouth");
    expect(calls.search.at(-1)).toBe("harb");
    await user.click(within(dialog).getByText("Scene 2: EXT. HARBOUR - NIGHT"));
    expect(screen.queryByTestId("global-search")).not.toBeInTheDocument();
    expect(document.querySelector(".breadcrumb")).toHaveTextContent("Screenplay Studio");
    // Harbour Film (id 7) is selected, not the studio's default first project (Alpha Film, id 5).
    await waitFor(() => expect(screen.getByDisplayValue(/Harbour Film/)).toBeInTheDocument());
  });

  it("keyboard: arrows move, Enter opens; a project result opens the project, a document its Documents tab", async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findAllByText("Alpha Film");
    const { dialog } = await openSearch(user);
    await within(dialog).findByText("tides.pdf");
    await user.keyboard("{ArrowDown}{ArrowDown}{Enter}");                 // third result: the document
    const tabs = await screen.findByRole("tab", { name: /Documents/ });
    expect(tabs).toHaveAttribute("aria-selected", "true");
    expect(screen.getAllByText("Harbour Film").length).toBeGreaterThan(0);
  });

  it("shows empty, error and Escape behaviour", async () => {
    const user = userEvent.setup();
    calls.empty = true;
    render(<App />);
    const { dialog, input } = await openSearch(user, "zz");
    expect(await within(dialog).findByTestId("search-empty")).toHaveTextContent("No results for “zz”");
    calls.empty = false;
    calls.fail = true;
    await user.type(input, "x");
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("backend offline");
    await user.keyboard("{Escape}");
    expect(screen.queryByTestId("global-search")).not.toBeInTheDocument();
  });

  it("asks for two characters before searching", async () => {
    const user = userEvent.setup();
    render(<App />);
    await openSearch(user, "h");
    expect(screen.getByText(/at least two characters/)).toBeInTheDocument();
    await new Promise((r) => setTimeout(r, 300));
    expect(calls.search).toEqual([]);
  });
});

describe("notification centre", () => {
  it("shows the unread count, timestamps and read state; opening one marks it read and navigates", async () => {
    const user = userEvent.setup();
    render(<App />);
    expect(await screen.findByTestId("notification-badge")).toHaveTextContent("2");
    await user.click(screen.getByRole("button", { name: "Notifications, 2 unread" }));
    const panel = screen.getByTestId("notification-panel");
    expect(await within(panel).findByText("Harbour Film: approval needed")).toBeInTheDocument();
    expect(within(panel).getByText("5 min ago")).toBeInTheDocument();
    expect(within(panel).getByText("2 h ago")).toBeInTheDocument();
    expect(within(panel).getAllByRole("button", { name: /^Mark as read/ })).toHaveLength(2);   // read item has none
    await user.click(within(panel).getByText("Preview render failed"));
    expect(calls.read).toEqual([["render:r1:failed"]]);
    expect(document.querySelector(".breadcrumb")).toHaveTextContent("Editing Studio");
    expect(screen.queryByTestId("notification-panel")).not.toBeInTheDocument();
    expect(screen.getByTestId("notification-badge")).toHaveTextContent("1");
  });

  it("marks one or all as read and closes with Escape", async () => {
    const user = userEvent.setup();
    render(<App />);
    await screen.findByTestId("notification-badge");
    await user.click(screen.getByRole("button", { name: /^Notifications/ }));
    const panel = screen.getByTestId("notification-panel");
    await user.click(await within(panel).findByRole("button", { name: "Mark as read: Harbour Film: approval needed" }));
    expect(calls.read).toEqual([["approval:7:image-candidates:3"]]);
    await user.click(within(panel).getByRole("button", { name: /Mark all as read/ }));
    expect(calls.readAll).toBe(1);
    await act(async () => { fireEvent.keyDown(window, { key: "Escape" }); });
    expect(screen.queryByTestId("notification-panel")).not.toBeInTheDocument();
  });

  it("explains itself when there is nothing to show", async () => {
    calls.empty = true;
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: "Notifications" }));
    expect(await screen.findByTestId("notification-empty")).toHaveTextContent(/all caught up/);
    expect(screen.queryByTestId("notification-badge")).not.toBeInTheDocument();
  });
});
