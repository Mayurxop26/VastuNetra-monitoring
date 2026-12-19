import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api", () => ({
  projectsApi: { list: vi.fn(), get: vi.fn(() => Promise.resolve({ areas: [] })) },
  reportsApi: { analytics: vi.fn(), pdf: vi.fn(), exportTransactions: vi.fn() },
  dashboardApi: { get: vi.fn() },
  imagesApi: { blob: vi.fn(() => Promise.resolve(new Blob(["x"]))) },
}));
// Recharts needs a real layout size; jsdom has none, so give the container a fixed size.
vi.mock("recharts", async (importOriginal) => {
  const mod = await importOriginal();
  return { ...mod, ResponsiveContainer: ({ children }) => <div style={{ width: 600, height: 300 }}>{children}</div> };
});

/* eslint-disable import/first */
import { dashboardApi, projectsApi, reportsApi } from "../api";
import { ChartCard, ProgressOverTimeChart } from "../components/charts";
import { ErrorBoundary } from "../components/states";
import { AuthContext } from "../context/AuthContext";
import DashboardPage from "../pages/DashboardPage";
import ReportsPage from "../pages/reports/ReportsPage";
/* eslint-enable import/first */

const renderAs = (role, ui) => render(
  <AuthContext.Provider value={{ user: { id: 1, role, name: "Test" }, logout: vi.fn() }}>
    <MemoryRouter>{ui}</MemoryRouter>
  </AuthContext.Provider>,
);

const analytics = (withFinance) => ({
  project: { id: 1, name: "Sai Residency" },
  progress_history: { series: [{ date: "2026-12-14", reported_percent: 25.6, verified_percent: 11.2, ai_percent: null, ai_areas: 0, area_count: 4 }],
    history_complete: true, note: null, empty_reason: null },
  stage_completion: [{ stage: "excavation", label: "Excavation", not_started: 0, in_progress: 0, completed: 1, verified: 3, areas: 4 }],
  authenticity: { photos: 4, checked: 0, not_checked: 4, verdicts: [], review: { pending: 0 }, rejected_photos: 0 },
  finance: withFinance ? {
    budget_vs_actual: { categories: [{ key: "material", label: "Material", budget: "100", spent: "50", pending: "0", status: "ok" }],
      stages: [] },
    expense_by_category: [{ key: "material", label: "Material", spent: "50.00" }],
    expense_by_month: [{ month: "2026-12", spent: "50.00" }],
    totals: { spent: "50.00", budget: "100.00" },
    spend_vs_progress: { explanation: "Only 50% of the budget is spent." }, note: "Spent = approved expenses only.",
  } : null,
  finance_reason: withFinance ? null : "Finance charts are for the Admin and the project's PM.",
});

beforeAll(() => {
  URL.createObjectURL = vi.fn(() => "blob:x");
  URL.revokeObjectURL = vi.fn();
});
beforeEach(() => {
  vi.clearAllMocks();
  projectsApi.list.mockResolvedValue({ items: [{ id: 1, name: "Sai Residency" }] });
});

describe("Reports page", () => {
  it("offers all three PDFs and the export to a PM, with finance charts", async () => {
    reportsApi.analytics.mockResolvedValue(analytics(true));
    renderAs("project_manager", <ReportsPage />);
    expect(await screen.findByText("Finance report")).toBeInTheDocument();
    expect(screen.getByText("Project progress report")).toBeInTheDocument();
    expect(screen.getByText("Verification audit report")).toBeInTheDocument();
    expect(await screen.findByRole("region", { name: "Budget vs actual by category" })).toBeInTheDocument();
    expect(screen.getByText("Only 50% of the budget is spent.")).toBeInTheDocument();
  });

  it("hides the finance report and finance charts from an Engineer", async () => {
    reportsApi.analytics.mockResolvedValue(analytics(false));
    renderAs("site_engineer", <ReportsPage />);
    expect(await screen.findByText("Project progress report")).toBeInTheDocument();
    expect(screen.queryByText("Finance report")).not.toBeInTheDocument();
    expect(await screen.findByText(/Finance charts are for the Admin/)).toBeInTheDocument();
    expect(screen.getByText(/The expenses you entered/)).toBeInTheDocument();
  });

  it("downloads a PDF with the server's file name", async () => {
    reportsApi.analytics.mockResolvedValue(analytics(true));
    reportsApi.pdf.mockResolvedValue({ data: new Blob(["%PDF"]),
      headers: { "content-disposition": 'attachment; filename="vastunetra-progress-x.pdf"' } });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    renderAs("project_manager", <ReportsPage />);
    const card = (await screen.findByText("Project progress report")).closest("li");
    fireEvent.click(within(card).getByRole("button", { name: "Download PDF" }));
    await waitFor(() => expect(reportsApi.pdf).toHaveBeenCalledWith("1", "progress"));
    await waitFor(() => expect(click).toHaveBeenCalled());
    click.mockRestore();
  });

  it("shows the server's message when a download is refused", async () => {
    reportsApi.analytics.mockResolvedValue(analytics(true));
    const body = new Blob([JSON.stringify({ error: { code: "FORBIDDEN", message: "Not allowed here." } })]);
    reportsApi.pdf.mockRejectedValue({ response: { data: body } });
    renderAs("project_manager", <ReportsPage />);
    const card = (await screen.findByText("Finance report")).closest("li");
    fireEvent.click(within(card).getByRole("button", { name: "Download PDF" }));
    expect(await within(card).findByRole("alert")).toHaveTextContent("Not allowed here.");
  });

  it("exports transactions as Excel for the selected project", async () => {
    reportsApi.analytics.mockResolvedValue(analytics(true));
    reportsApi.exportTransactions.mockResolvedValue({ data: new Blob(["x"]), headers: {} });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    renderAs("admin", <ReportsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Excel (.xlsx)" }));
    await waitFor(() => expect(reportsApi.exportTransactions).toHaveBeenCalledWith({ project_id: "1", format: "xlsx" }));
    click.mockRestore();
  });

  it("says so when there are no projects", async () => {
    projectsApi.list.mockResolvedValue({ items: [] });
    renderAs("project_manager", <ReportsPage />);
    expect(await screen.findByText("No projects yet")).toBeInTheDocument();
    expect(reportsApi.analytics).not.toHaveBeenCalled();
  });
});

describe("charts", () => {
  it("shows an empty state instead of a made-up chart", () => {
    render(<ProgressOverTimeChart history={{ series: [], empty_reason: "The project has no site areas yet." }} />);
    expect(screen.getByText("The project has no site areas yet.")).toBeInTheDocument();
  });

  it("explains an incomplete history", () => {
    render(<ProgressOverTimeChart history={{ series: [{ date: "2026-12-01", verified_percent: 5, reported_percent: 5, ai_percent: null }],
      note: "Some stage changes were made before the audit log existed." }} />);
    expect(screen.getByText(/before the audit log existed/)).toBeInTheDocument();
  });

  it("renders a titled region", () => {
    render(<ChartCard title="My chart" empty="Nothing">{null}</ChartCard>);
    expect(screen.getByRole("region", { name: "My chart" })).toHaveTextContent("Nothing");
  });
});

describe("role dashboards", () => {
  const base = {
    projects: { total: 1, active: 1, delayed_stages: 0, items: [{ id: 1, name: "Sai Residency", status: "active",
      verified_percent: 11.2, reported_percent: 25.6, delayed_stage_count: 0,
      ai_estimate: { percent: null, areas_with_estimate: 0, area_count: 4, needs_manual_review: true,
        message: "Requires manual verification", reasons: ["No area has an AI estimate yet."] },
      finance: { budget: "4500000.00", spent: "465500.00", pending: "68500.00", percent_used: 10.3, status: "ok", alerts: 1,
        spend_vs_progress: { status: "ok", explanation: "In line" } } }] },
    review_queue: { total: 0, counts_by_step: {}, oldest: [] },
    flagged_images: { total: 0, recent: [] },
    authenticity_queue: { total: 0, by_verdict: {}, oldest: [] },
    recent_activity: [],
    expense_approvals: { total: 2, amount: "68500.00", currency: "INR" },
    users: null, my_areas: [], recent_uploads: [],
  };

  it("shows a PM the finance of their projects and pending expense approvals", async () => {
    dashboardApi.get.mockResolvedValue({ role: "project_manager", ...base });
    renderAs("project_manager", <DashboardPage />);
    expect(await screen.findByText("Expenses to approve (₹68,500.00)")).toBeInTheDocument();
    expect(screen.getByText("₹4,65,500.00")).toBeInTheDocument();
    expect(screen.getByText("1 budget alert(s)")).toBeInTheDocument();
  });

  it("shows an Admin users by role and the spend chart", async () => {
    dashboardApi.get.mockResolvedValue({ role: "admin", ...base,
      users: { total: 5, by_role: { admin: { active: 1, inactive: 0 }, worker: { active: 3, inactive: 1 } } } });
    renderAs("admin", <DashboardPage />);
    expect(await screen.findByText(/Admins 1 · Workers 3 \(\+1 deactivated\)/)).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Spend vs budget by project" })).toBeInTheDocument();
  });

  it("shows an Engineer their areas and recent uploads, without finance", async () => {
    dashboardApi.get.mockResolvedValue({ role: "site_engineer", ...base, expense_approvals: null, authenticity_queue: null,
      recent_activity: null,
      projects: { ...base.projects, items: [{ ...base.projects.items[0], finance: null }] },
      my_areas: [{ id: 3, name: "Kitchen walls", project: { id: 1, name: "Sai Residency" },
        current_stage: { stage: "brickwork", label: "Brickwork", status: "in_progress" }, verified_percent: 15, reported_percent: 40 }] });
    renderAs("site_engineer", <DashboardPage />);
    expect(await screen.findByRole("link", { name: "Kitchen walls" })).toHaveAttribute("href", "/areas/3/timeline");
    expect(screen.getByText("Brickwork")).toBeInTheDocument();
    expect(screen.getByText("No photos uploaded yet.")).toBeInTheDocument();
    expect(screen.queryByText(/Expenses to approve/)).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Add expense" })).toHaveAttribute("href", "/finance?tab=add");
  });

  it("shows a Worker their payments next to their photos", async () => {
    dashboardApi.get.mockResolvedValue({ role: "worker",
      my_photos: { total: 1, waiting: 1, approved: 0, rejected: 0, recent: [] },
      my_payments: { count: 2, approved_total: "18000.00", pending_total: "4500.00", currency: "INR" } });
    renderAs("worker", <DashboardPage />);
    expect(await screen.findByText("₹18,000.00")).toBeInTheDocument();
    expect(screen.getByText("₹4,500.00")).toBeInTheDocument();
  });

  it("offers a retry when the dashboard cannot load", async () => {
    dashboardApi.get.mockRejectedValueOnce({ request: {} }).mockResolvedValue({ role: "project_manager", ...base });
    renderAs("project_manager", <DashboardPage />);
    expect(await screen.findByText("Cannot reach the server. Is the backend running?")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Sai Residency")).toBeInTheDocument();
  });
});

describe("error boundary", () => {
  it("catches a crashing page", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    function Broken() { throw new Error("boom"); }
    render(<ErrorBoundary><Broken /></ErrorBoundary>);
    expect(screen.getByText("Something went wrong on this page.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Back to the dashboard" })).toBeInTheDocument();
    spy.mockRestore();
  });
});
