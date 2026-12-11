import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("mermaid", () => ({ default: { initialize: vi.fn(), render: vi.fn(async () => ({ svg: "<svg></svg>" })) } }));

import App from "../App";
import { LESSONS } from "./lessons";

const workflow = {
  id: "creative_storytelling", name: "Creative Storytelling", category: "Film & storytelling", domain: "film",
  status: "active", version: "1", description: "Short original stories", icon: "book", default_genre: "Short Film",
  stage_count: 11, required_inputs: [],
};

// Only what the shell needs; anything else stays pending so pages render their loading state.
vi.mock("../api/client", () => {
  const known: Record<string, () => Promise<unknown>> = {
    listProjects: () => Promise.resolve([]),
    listWorkflows: () => Promise.resolve([workflow]),
  };
  const api = new Proxy({}, { get: (_t, key: string) => known[key] ?? (() => new Promise(() => {})) });
  return { api, API_URL: "" };
});

beforeEach(() => window.localStorage.clear());

describe("Help & Tutorial in the app shell", () => {
  it("opens from the header beside Search without leaving the current page", async () => {
    const user = userEvent.setup();
    render(<App />);
    const header = document.querySelector(".top-actions") as HTMLElement;
    const buttons = within(header).getAllByRole("button");
    const tutorial = within(header).getByRole("button", { name: "Help & Tutorial" });
    expect(buttons.indexOf(tutorial) + 1).toBe(buttons.indexOf(within(header).getByRole("button", { name: "Search" })));

    await user.click(document.querySelector('[data-tutorial="nav-workflows"]') as HTMLElement);
    expect(await screen.findByText(/Each workflow reuses the same production engine/)).toBeInTheDocument();

    await user.click(tutorial);
    expect(screen.getByRole("dialog", { name: "Help & Tutorial" })).toBeInTheDocument();
    expect(tutorial).toHaveAttribute("aria-expanded", "true");
    // The page underneath is still mounted and unchanged.
    expect(screen.getByText(/Each workflow reuses the same production engine/)).toBeInTheDocument();
    expect(document.querySelector(".breadcrumb")).toHaveTextContent("Workflow Library");

    await user.click(screen.getByRole("button", { name: "Close tutorial" }));
    expect(screen.queryByRole("dialog", { name: "Help & Tutorial" })).not.toBeInTheDocument();
    expect(screen.getByText(/Each workflow reuses the same production engine/)).toBeInTheDocument();
  });

  it("marks every sidebar module the lessons point to, and Open module navigates", async () => {
    const user = userEvent.setup();
    render(<App />);
    // "LFI workspace" is only in the sidebar while an Industrial Safety LFI project exists (none in this test).
    for (const lesson of LESSONS.filter((l) => l.nav && l.nav !== "lfi")) {
      expect(document.querySelector(`[data-tutorial="nav-${lesson.nav}"]`), lesson.nav!).not.toBeNull();
    }
    await user.click(screen.getByRole("button", { name: "Help & Tutorial" }));
    await user.click(screen.getByRole("button", { name: /Browse modules/ }));
    await user.click(screen.getByTestId("tutorial-lesson-workflows"));
    await user.click(screen.getByRole("button", { name: "Open Workflow Library" }));
    expect(document.querySelector(".breadcrumb")).toHaveTextContent("Workflow Library");
    // The tutorial stays open on the same lesson.
    expect(screen.getByText("You are on this module")).toBeInTheDocument();
    expect(document.querySelector('[data-tutorial="workflow-start-creative_storytelling"]')).not.toBeNull();
  });
});
