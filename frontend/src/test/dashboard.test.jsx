import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api", () => ({
  dashboardApi: { get: vi.fn() },
  imagesApi: { blob: vi.fn(() => Promise.resolve(new Blob(["x"]))) },
}));

/* eslint-disable import/first */
import { dashboardApi } from "../api";
import Layout from "../components/Layout";
import { AuthContext } from "../context/AuthContext";
import ComingSoonPage from "../pages/ComingSoonPage";
import DashboardPage from "../pages/DashboardPage";
/* eslint-enable import/first */

vi.mock("../components/NotificationBell", () => ({ default: () => null }));

beforeAll(() => {
  URL.createObjectURL = vi.fn(() => "blob:x");
  URL.revokeObjectURL = vi.fn();
});
beforeEach(() => vi.clearAllMocks());

const renderAs = (role, ui) => render(
  <AuthContext.Provider value={{ user: { id: 1, role, name: "Test" }, logout: vi.fn() }}>
    <MemoryRouter>{ui}</MemoryRouter>
  </AuthContext.Provider>,
);

const image = { id: 7, stage_label: "Brickwork", area_name: "Kitchen walls", area_id: 2,
                thumbnail_url: "/api/images/7/thumbnail", uploaded_by: { name: "Raju" } };
const managerData = {
  role: "project_manager",
  projects: {
    total: 1, active: 1, delayed_stages: 2,
    items: [{ id: 1, name: "VastuNetra Demo House", status: "active", verified_percent: 15,
      reported_percent: 32.5, delayed_stage_count: 2,
      ai_estimate: { percent: 41.3, areas_with_estimate: 2, area_count: 2, lowest_confidence: 0.55,
                     needs_manual_review: true, message: "Requires manual verification", reasons: [] } }],
  },
  review_queue: { total: 1, counts_by_step: { authenticity_review: 1 },
                  oldest: [{ image, workflow: { label: "Waiting for authenticity review" }, project: { name: "VastuNetra Demo House" } }] },
  flagged_images: { total: 0, recent: [] },
  authenticity_queue: { total: 1, by_verdict: { suspicious: 1 },
    oldest: [{ report: { id: 3, verdict: "suspicious", verdict_label: "Suspicious", score: 0.64, review_status: "pending" },
               image, project: { name: "VastuNetra Demo House" } }] },
  recent_activity: [{ id: 9, action: "image.uploaded", actor: { name: "Raju" }, project_name: "VastuNetra Demo House",
                      created_at: "2026-12-13T05:00:00+00:00" }],
};

describe("DashboardPage", () => {
  it("shows a manager real counts, verified vs AI progress and the queues", async () => {
    dashboardApi.get.mockResolvedValue(managerData);
    renderAs("project_manager", <DashboardPage />);
    expect(await screen.findByText("Photos waiting for review")).toBeInTheDocument();
    expect(screen.getByText("Authenticity flags to check")).toBeInTheDocument();
    expect(screen.getAllByText("15%").length).toBeGreaterThan(0);
    expect(screen.getAllByText("41.3%").length).toBeGreaterThan(0);
    expect(screen.getByText("Requires manual verification")).toBeInTheDocument();
    expect(screen.getByText(/Authenticity review \(Admin\/PM\): 1/)).toBeInTheDocument();
    expect(screen.getByText(/Suspicious 1/)).toBeInTheDocument();
    expect(screen.getByText("uploaded a photo")).toBeInTheDocument();
  });

  it("shows a dash, not 0%, when there is no AI estimate", async () => {
    const d = structuredClone(managerData);
    d.projects.items[0].ai_estimate = { percent: null, areas_with_estimate: 0, area_count: 2, lowest_confidence: null,
      needs_manual_review: true, message: "Requires manual verification", reasons: ["No area has an AI estimate yet."] };
    dashboardApi.get.mockResolvedValue(d);
    renderAs("project_manager", <DashboardPage />);
    expect(await screen.findByText("No area has an AI estimate yet.")).toBeInTheDocument();
    expect(screen.getByText("–")).toBeInTheDocument();
    expect(screen.queryByText("0%")).not.toBeInTheDocument();
  });

  it("gives an engineer no authenticity queue or activity", async () => {
    dashboardApi.get.mockResolvedValue({ ...managerData, role: "site_engineer", authenticity_queue: null,
                                         recent_activity: null });
    renderAs("site_engineer", <DashboardPage />);
    expect(await screen.findByText("Photos waiting for review")).toBeInTheDocument();
    expect(screen.queryByText("Authenticity flags to check")).not.toBeInTheDocument();
    expect(screen.queryByText("Recent activity")).not.toBeInTheDocument();
  });

  it("keeps the worker home simple", async () => {
    dashboardApi.get.mockResolvedValue({ role: "worker",
      my_photos: { total: 3, waiting: 1, approved: 1, rejected: 1, recent: [] } });
    renderAs("worker", <DashboardPage />);
    expect(await screen.findByText("Waiting for review")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Upload photo" })).toHaveClass("btn-big");
    expect(screen.queryByText("Projects")).not.toBeInTheDocument();
  });
});

describe("Finance and Reports menu", () => {
  it("lists Finance and Reports in the menu without a badge or a bell", () => {
    renderAs("project_manager", <Layout />);
    const nav = screen.getByRole("navigation", { name: "Main" });
    expect(within(nav).getByRole("link", { name: "Finance" })).toHaveAttribute("href", "/finance");
    expect(within(nav).getByRole("link", { name: "Reports" })).toHaveAttribute("href", "/reports");
    expect(screen.queryByText("Coming in Phase 2")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Notifications/ })).not.toBeInTheDocument();
  });

  it("shows the Reports placeholder page without numbers", () => {
    renderAs("admin", <ComingSoonPage which="reports" />);
    expect(screen.getByRole("heading", { name: "Reports" })).toBeInTheDocument();
    expect(screen.queryByText("Coming in Phase 2")).not.toBeInTheDocument();
    expect(screen.getByText(/not built yet/)).toBeInTheDocument();
  });
});
