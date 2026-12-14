import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api", () => ({
  projectsApi: { list: vi.fn() },
  financeApi: {
    summary: vi.fn(), budget: vi.fn(), saveBudget: vi.fn(), options: vi.fn(), create: vi.fn(), list: vi.fn(),
    update: vi.fn(), approve: vi.fn(), reject: vi.fn(), approvals: vi.fn(), myPayments: vi.fn(), receipt: vi.fn(),
    uploadReceipt: vi.fn(), vendors: vi.fn(), createVendor: vi.fn(), updateVendor: vi.fn(),
  },
}));

/* eslint-disable import/first */
import { financeApi, projectsApi } from "../api";
import { AuthContext } from "../context/AuthContext";
import FinancePage, { AddExpenseTab, ApprovalsTab, BudgetTab, SummaryTab } from "../pages/finance/FinancePage";
import MyPaymentsPage from "../pages/finance/MyPaymentsPage";
import { formatMoney } from "../utils/format";
/* eslint-enable import/first */

const renderAs = (role, ui, path = "/finance") => render(
  <AuthContext.Provider value={{ user: { id: 1, role, name: "Test" }, logout: vi.fn() }}>
    <MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter>
  </AuthContext.Provider>,
);

const totals = { pending: { amount: "18500.00", count: 1 }, approved: { amount: "0.00", count: 0 },
                 rejected: { amount: "0.00", count: 0 } };
const txn = {
  id: 5, project: { id: 1, name: "Demo House" }, area: null, stage: null, stage_label: null, category: "material",
  category_label: "Material", description: "Cement 50 bags", vendor: { id: 2, name: "Shree Cement" },
  amount: "18500.00", payment_mode: "upi", payment_mode_label: "UPI", reference_no: "UPI-1", txn_date: "2026-12-10",
  receipt: null, entered_by: { id: 3, name: "Esha Engineer" }, status: "pending", approved_by: null,
  review_note: null, labour: null, can_edit: false, can_review: true,
};
const row = (over) => ({ key: "material", label: "Material", budget: "0.00", spent: "0.00", pending: "0.00",
                         remaining: "0.00", percent_used: null, status: "none", ...over });
const summaryData = {
  totals: row({ key: "total", label: "Whole project", budget: "1000000.00", spent: "620000.00", pending: "18500.00",
                remaining: "380000.00", percent_used: 62, status: "ok" }),
  allocation: { project_budget: "1000000.00", allocated: "500000.00", unallocated: "500000.00", over_allocated: false },
  categories: [row({ budget: "400000.00", spent: "450000.00", remaining: "-50000.00", percent_used: 112.5, status: "over" })],
  stages: [row({ key: "foundation", label: "Foundation" })],
  alerts: [{ scope: "category", key: "material", label: "Material", status: "over",
             message: "Material is over budget: ₹4,50,000.00 spent of ₹4,00,000.00 (112.5%)." }],
  spend_vs_progress: { status: "flagged", flagged: true, spent_percent: 62, verified_percent: 15, gap_points: 47,
    explanation: "62% of the budget is spent but only 15% of the work is verified (gap 47 points, limit 20).",
    rule: "Flag when % of budget spent is at least 20 points ahead of % verified progress." },
};

beforeEach(() => {
  vi.clearAllMocks();
  projectsApi.list.mockResolvedValue({ items: [{ id: 1, name: "Demo House" }] });
  financeApi.options.mockResolvedValue({ areas: [{ id: 9, name: "Ground floor" }],
    workers: [{ id: 4, name: "Raju Worker" }], permissions: {} });
  financeApi.vendors.mockResolvedValue({ items: [{ id: 2, name: "Shree Cement", is_active: true }] });
  financeApi.list.mockResolvedValue({ items: [txn], page: 1, pages: 1, total: 1, totals });
});

describe("formatMoney", () => {
  it("uses rupees with Indian digit grouping and paise", () => {
    expect(formatMoney("1234567.5")).toBe("₹12,34,567.50");
    expect(formatMoney(null)).toBe("-");
  });
});

describe("Finance page tabs per role", () => {
  it("gives Admin/PM every tab", async () => {
    financeApi.summary.mockResolvedValue(summaryData);
    renderAs("project_manager", <FinancePage />);
    const tabs = await screen.findAllByRole("tab");
    expect(tabs.map((t) => t.textContent)).toEqual(["Budget summary", "Transactions", "Add expense", "Approvals",
      "Set budget", "Vendors"]);
  });

  it("gives an Engineer only their own expenses and the add form", async () => {
    renderAs("site_engineer", <FinancePage />, "/finance?tab=approvals");
    const tabs = await screen.findAllByRole("tab");
    expect(tabs.map((t) => t.textContent)).toEqual(["My expenses", "Add expense"]);
    await waitFor(() => expect(financeApi.list).toHaveBeenCalled());
    expect(financeApi.list.mock.calls[0][0]).toMatchObject({ project_id: "1", mine: "true" });
    expect(financeApi.approvals).not.toHaveBeenCalled();
    expect(financeApi.summary).not.toHaveBeenCalled();
  });

  it("filters the transaction list", async () => {
    renderAs("admin", <FinancePage />, "/finance?tab=transactions");
    expect(await screen.findByText("Cement 50 bags")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Status"), { target: { value: "approved" } });
    fireEvent.change(screen.getByLabelText("Category"), { target: { value: "labour" } });
    await waitFor(() => expect(financeApi.list).toHaveBeenLastCalledWith(
      expect.objectContaining({ status: "approved", category: "labour", project_id: "1" })));
    expect(financeApi.list.mock.lastCall[0].mine).toBeUndefined();
    expect(screen.getByTestId("txn-totals")).toHaveTextContent("Pending ₹18,500.00 (1)");
  });
});

describe("budget summary", () => {
  it("shows over-budget alerts and the explained spend-vs-progress check", async () => {
    financeApi.summary.mockResolvedValue(summaryData);
    renderAs("project_manager", <SummaryTab projectId="1" />);
    const check = await screen.findByTestId("spend-check");
    expect(check).toHaveTextContent("Check spending");
    expect(check).toHaveTextContent("62% of the budget is spent but only 15% of the work is verified");
    expect(screen.getByText(/Material is over budget/)).toBeInTheDocument();
    expect(screen.getAllByText("Over budget").length).toBeGreaterThan(0);
    expect(screen.getByText("₹6,20,000.00")).toBeInTheDocument();
  });

  it("says when the check cannot be made instead of showing a number", async () => {
    financeApi.summary.mockResolvedValue({ ...summaryData, alerts: [], spend_vs_progress: {
      status: "cannot_check", flagged: false, spent_percent: null, verified_percent: null, gap_points: null,
      explanation: "Cannot check: the project budget is ₹0.", rule: "r" } });
    renderAs("admin", <SummaryTab projectId="1" />);
    const check = await screen.findByTestId("spend-check");
    expect(check).toHaveTextContent("Cannot check: the project budget is ₹0.");
    expect(check).not.toHaveTextContent("Gap");
  });
});

describe("add expense", () => {
  it("sends a normal expense with its receipt", async () => {
    financeApi.create.mockResolvedValue({ ...txn, amount: "2500.00", description: "Sand" });
    renderAs("site_engineer", <AddExpenseTab projectId="1" onSaved={vi.fn()} />);
    fireEvent.change(await screen.findByLabelText("Description"), { target: { value: "Sand" } });
    fireEvent.change(screen.getByLabelText("Amount (₹)"), { target: { value: "2500" } });
    fireEvent.change(screen.getByLabelText(/Vendor/), { target: { value: "2" } });
    const file = new File(["%PDF-1.4"], "bill.pdf", { type: "application/pdf" });
    fireEvent.change(screen.getByLabelText(/Receipt/), { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: "Save expense" }));
    await waitFor(() => expect(financeApi.create).toHaveBeenCalled());
    const [pid, form] = financeApi.create.mock.calls[0];
    expect(pid).toBe("1");
    expect(form.get("description")).toBe("Sand");
    expect(form.get("amount")).toBe("2500");
    expect(form.get("vendor_id")).toBe("2");
    expect(form.get("receipt").name).toBe("bill.pdf");
    expect(form.get("labour_days")).toBeNull();
    expect(await screen.findByText(/is waiting for approval/)).toBeInTheDocument();
  });

  it("computes a labour payment as days × rate and sends no amount", async () => {
    financeApi.create.mockResolvedValue({ ...txn, amount: "4500.00" });
    renderAs("site_engineer", <AddExpenseTab projectId="1" onSaved={vi.fn()} />);
    fireEvent.change(await screen.findByLabelText("Category"), { target: { value: "labour" } });
    fireEvent.change(screen.getByLabelText("Description"), { target: { value: "Masonry helper" } });
    fireEvent.change(screen.getByLabelText("Worker"), { target: { value: "4" } });
    fireEvent.change(screen.getByLabelText("Days worked"), { target: { value: "6" } });
    fireEvent.change(screen.getByLabelText("Rate per day (₹)"), { target: { value: "750" } });
    expect(screen.getByTestId("labour-total")).toHaveTextContent("₹4,500.00");
    fireEvent.click(screen.getByRole("button", { name: "Save expense" }));
    await waitFor(() => expect(financeApi.create).toHaveBeenCalled());
    const form = financeApi.create.mock.calls[0][1];
    expect(form.get("labour_worker_id")).toBe("4");
    expect(form.get("labour_days")).toBe("6");
    expect(form.get("amount")).toBeNull();
    expect(form.get("labour_worker_name")).toBeNull();
  });

  it("shows field errors from the server", async () => {
    financeApi.create.mockRejectedValue({ response: { data: { error: { code: "VALIDATION_ERROR",
      message: "Invalid input data.", details: { amount: ["Amount must be more than zero."] } } } } });
    renderAs("site_engineer", <AddExpenseTab projectId="1" onSaved={vi.fn()} />);
    fireEvent.click(await screen.findByRole("button", { name: "Save expense" }));
    expect(await screen.findByText("Amount must be more than zero.")).toBeInTheDocument();
  });
});

describe("approval queue", () => {
  it("approves an expense", async () => {
    financeApi.approvals.mockResolvedValue({ items: [txn], page: 1, pages: 1, total: 1, totals });
    financeApi.approve.mockResolvedValue({ ...txn, status: "approved", can_review: false });
    renderAs("project_manager", <ApprovalsTab projectId="1" />);
    fireEvent.click(await screen.findByRole("button", { name: "Review" }));
    const dialog = screen.getByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Approve" }));
    await waitFor(() => expect(financeApi.approve).toHaveBeenCalledWith(5, ""));
    await waitFor(() => expect(financeApi.approvals).toHaveBeenCalledTimes(2));
  });

  it("needs a reason before rejecting", async () => {
    financeApi.approvals.mockResolvedValue({ items: [txn], page: 1, pages: 1, total: 1, totals });
    financeApi.reject.mockResolvedValue({ ...txn, status: "rejected" });
    renderAs("project_manager", <ApprovalsTab projectId="1" />);
    fireEvent.click(await screen.findByRole("button", { name: "Review" }));
    const dialog = screen.getByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Reject" }));
    expect(await within(dialog).findByText(/Write a reason/)).toBeInTheDocument();
    expect(financeApi.reject).not.toHaveBeenCalled();
    fireEvent.change(within(dialog).getByLabelText(/Note/), { target: { value: "Bill is for another site" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Reject" }));
    await waitFor(() => expect(financeApi.reject).toHaveBeenCalledWith(5, "Bill is for another site"));
  });

  it("does not offer approval on your own entry", async () => {
    financeApi.approvals.mockResolvedValue({ items: [{ ...txn, can_review: false, can_edit: true }], page: 1,
      pages: 1, total: 1, totals });
    renderAs("project_manager", <ApprovalsTab projectId="1" />);
    fireEvent.click(await screen.findByRole("button", { name: "Open" }));
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
    expect(screen.getByText(/Nobody approves their own entry/)).toBeInTheDocument();
  });
});

describe("budget editor", () => {
  it("saves the budget split and warns when it is bigger than the project budget", async () => {
    financeApi.budget.mockResolvedValue({ project: { id: 1, budget: "100000.00" },
      lines: [{ category: "material", stage: null, amount: "60000.00" }] });
    financeApi.saveBudget.mockResolvedValue({ project: { id: 1, budget: "100000.00" }, lines: [],
      summary: { allocation: { over_allocated: true } } });
    renderAs("project_manager", <BudgetTab projectId="1" />);
    fireEvent.click(await screen.findByRole("button", { name: "Add line" }));
    fireEvent.change(screen.getByLabelText("Category 2"), { target: { value: "labour" } });
    fireEvent.change(screen.getByLabelText("Stage 2"), { target: { value: "brickwork" } });
    fireEvent.change(screen.getByLabelText("Amount 2"), { target: { value: "50000" } });
    expect(screen.getByText(/more than the project budget/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save budget" }));
    await waitFor(() => expect(financeApi.saveBudget).toHaveBeenCalledWith("1", [
      { category: "material", stage: null, amount: "60000.00" },
      { category: "labour", stage: "brickwork", amount: "50000" }]));
    expect(await screen.findByText(/Saved. Warning/)).toBeInTheDocument();
  });
});

describe("worker payments", () => {
  it("lists only the worker's own payments with totals", async () => {
    financeApi.myPayments.mockResolvedValue({ approved_total: "4500.00", pending_total: "1500.00", items: [
      { id: 1, date: "2026-12-01", project: { id: 1, name: "Demo House" }, days: "6", rate: "750.00",
        amount: "4500.00", status: "approved", payment_mode_label: "Cash" }] });
    renderAs("worker", <MyPaymentsPage />);
    expect(await screen.findByRole("heading", { name: "My payments" })).toBeInTheDocument();
    expect(screen.getAllByText("₹4,500.00").length).toBe(2);
    expect(screen.getByText(/6 days × ₹750.00/)).toBeInTheDocument();
    expect(screen.getByText("Approved", { selector: ".badge" })).toBeInTheDocument();
  });
});
