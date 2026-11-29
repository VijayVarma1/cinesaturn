import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import type { ContactSheetView, DocumentSearchView } from "../types";
import ContactSheet from "./ContactSheet";
import DocumentSearch from "./DocumentSearch";

vi.mock("../api/client", () => ({ api: { contactSheet: vi.fn(), searchDocuments: vi.fn() }, API_URL: "" }));
const mocked = vi.mocked(api);

const sheet: ContactSheetView = {
  render_id: "r1", animated: true, reviewed_at: null,
  summary: { total: 3, frozen: 1, still: 1, clip: 2, marked: 1 },
  seconds: [
    { t: 0, index: 1, shot_id: "S01-01", source: "clip", marks: [], image: "/api/renders/r1/contact/1.jpg" },
    { t: 1, index: 2, shot_id: "S01-01", source: "clip", marks: [], image: "/api/renders/r1/contact/2.jpg" },
    { t: 2, index: 3, shot_id: "S01-02", source: "still", marks: ["frozen picture", "Keeper speaks over a still"],
      image: "/api/renders/r1/contact/3.jpg" },
  ],
};

describe("Contact sheet (Phase 11.8)", () => {
  it("shows every second, marks the problem moments and asks the person to confirm", async () => {
    mocked.contactSheet.mockResolvedValue(sheet);
    const onSeen = vi.fn();
    render(<ContactSheet projectId={1} renderId="r1" seen={false} onSeen={onSeen} />);
    expect(await screen.findByText("Keeper speaks over a still")).toBeInTheDocument();
    expect(screen.getAllByRole("img")).toHaveLength(3);
    await userEvent.click(screen.getByLabelText("Only marked seconds"));
    expect(screen.getAllByRole("img")).toHaveLength(1);
    await userEvent.click(screen.getByLabelText(/I looked through the whole contact sheet/));
    expect(onSeen).toHaveBeenCalledWith(true);
  });
});

describe("Document search (Phase 11.8)", () => {
  it("shows the document and page of every passage and says when meaning search is off", async () => {
    const result: DocumentSearchView = {
      query: "flange", mode: "keyword", reranked: false, notes: ["Meaning-based search is off."],
      results: [{ chunk_id: 1, document_id: "d", filename: "report.pdf", page: 4, text: "The flange was opened.",
        score: 0.02, matched_by: ["keyword"] }],
    };
    mocked.searchDocuments.mockResolvedValue(result);
    render(<DocumentSearch projectId={7} />);
    await userEvent.type(screen.getByLabelText("Search documents"), "flange");
    await userEvent.click(screen.getByRole("button", { name: /Search/ }));
    expect(await screen.findByText("report.pdf, page 4")).toBeInTheDocument();
    expect(screen.getByText("Meaning-based search is off.")).toBeInTheDocument();
    expect(mocked.searchDocuments).toHaveBeenCalledWith(7, "flange", false);
  });
});
