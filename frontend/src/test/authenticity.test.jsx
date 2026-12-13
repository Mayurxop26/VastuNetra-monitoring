import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api", () => ({
  authenticityApi: { forImage: vi.fn(), rerun: vi.fn(), review: vi.fn(), queue: vi.fn() },
  imagesApi: {
    get: vi.fn(() => new Promise(() => {})),
    blob: vi.fn(() => Promise.resolve(new Blob(["x"], { type: "image/png" }))),
  },
}));

// eslint-disable-next-line import/first
import { authenticityApi } from "../api";
// eslint-disable-next-line import/first
import AuthenticityPanel from "../components/AuthenticityPanel";
// eslint-disable-next-line import/first
import ReviewQueuePage from "../pages/review/ReviewQueuePage";

beforeAll(() => {
  URL.createObjectURL = vi.fn(() => "blob:x");
  URL.revokeObjectURL = vi.fn();
});
beforeEach(() => vi.clearAllMocks());

const signal = (key, label, status, explanation) => ({
  key, label, status, explanation, family: "metadata", weight: 0.5, strength: status === "triggered" ? 1 : 0,
});
const report = (o = {}) => ({
  id: 3, image_id: 7, verdict: "suspicious", needs_review: true, review_status: "pending",
  message: "Requires manual verification", score: 0.5, coverage: 1,
  triggered: ["editing_software"],
  signals: [
    signal("editing_software", "Editing software tag", "triggered", "Saved by image-editing software: 'Adobe Photoshop'."),
    signal("copy_move", "Copy-move (cloned region)", "clear", "No duplicated regions found."),
  ],
  ela_url: "/api/authenticity/reports/3/ela", copymove_url: null, ...o,
});
const perms = (o = {}) => ({ can_rerun: true, can_review: true, can_see_details: true, ...o });

describe("AuthenticityPanel", () => {
  it("shows the verdict, findings and the ELA image", async () => {
    authenticityApi.forImage.mockResolvedValue({ job: { status: "completed" }, report: report(), permissions: perms() });
    render(<AuthenticityPanel imageId={7} />);
    expect(await screen.findByText("Suspicious")).toBeInTheDocument();
    expect(screen.getByText("Requires manual verification")).toBeInTheDocument();
    expect(screen.getByText(/Adobe Photoshop/)).toBeInTheDocument();
    expect(screen.queryByText("No duplicated regions found.")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /show all 2 checks/i }));
    expect(screen.getByText("No duplicated regions found.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "ELA image" }));
    expect(await screen.findByAltText("Error level analysis")).toBeInTheDocument();
  });

  it("requires a note to reject, then sends the decision", async () => {
    authenticityApi.forImage.mockResolvedValue({ job: null, report: report(), permissions: perms() });
    authenticityApi.review.mockResolvedValue(report({ review_status: "rejected" }));
    render(<AuthenticityPanel imageId={7} />);
    await userEvent.click(await screen.findByRole("button", { name: "Reject photo" }));
    expect(screen.getByText(/write why/i)).toBeInTheDocument();
    expect(authenticityApi.review).not.toHaveBeenCalled();
    await userEvent.type(screen.getByLabelText("Review note"), "Same as last month");
    await userEvent.click(screen.getByRole("button", { name: "Reject photo" }));
    expect(authenticityApi.review).toHaveBeenCalledWith(3, "rejected", "Same as last month");
  });

  it("shows workers the verdict only", async () => {
    authenticityApi.forImage.mockResolvedValue({
      job: null,
      report: { id: 3, verdict: "likely_manipulated", review_status: "pending", needs_review: true,
                message: "Requires manual verification", details_hidden: true },
      permissions: perms({ can_rerun: false, can_review: false, can_see_details: false }),
    });
    render(<AuthenticityPanel imageId={7} />);
    expect(await screen.findByText("Likely Manipulated")).toBeInTheDocument();
    expect(screen.queryByText(/authenticity score/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /approve/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /check/i })).not.toBeInTheDocument();
  });

  it("reports a failed check without inventing a verdict", async () => {
    authenticityApi.forImage.mockResolvedValue({ job: { status: "failed", error: "OSError: bad file" }, report: null,
                                                 permissions: perms() });
    render(<AuthenticityPanel imageId={7} />);
    expect(await screen.findByText(/OSError: bad file/)).toBeInTheDocument();
    expect(screen.queryByText(/Authentic –/)).not.toBeInTheDocument();
  });
});

describe("ReviewQueuePage", () => {
  it("lists flagged photos with their findings and approves one", async () => {
    authenticityApi.queue.mockResolvedValue({
      items: [{ report: report(), project: { id: 1, name: "Lake View" },
                image: { id: 7, area_name: "Bedroom 1", thumbnail_url: "/api/images/7/thumbnail",
                         uploaded_by: { name: "Ravi" }, uploaded_at: "2026-12-13T10:00:00" } }],
      page: 1, pages: 1, total: 1,
    });
    authenticityApi.review.mockResolvedValue(report({ review_status: "approved" }));
    render(<MemoryRouter><ReviewQueuePage /></MemoryRouter>);
    expect(await screen.findByText(/Lake View · Bedroom 1/)).toBeInTheDocument();
    expect(screen.getByText(/Adobe Photoshop/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Approve photo" }));
    expect(authenticityApi.review).toHaveBeenCalledWith(3, "approved", "");
    await waitFor(() => expect(authenticityApi.queue).toHaveBeenCalledTimes(2));
  });

  it("shows an empty queue", async () => {
    authenticityApi.queue.mockResolvedValue({ items: [], page: 1, pages: 1, total: 0 });
    render(<MemoryRouter><ReviewQueuePage /></MemoryRouter>);
    expect(await screen.findByText("Nothing to review.")).toBeInTheDocument();
  });
});
