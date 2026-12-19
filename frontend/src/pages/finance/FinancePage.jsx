import { STAGE_ORDER, StageChip } from "../../components/strata";
import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { financeApi, projectsApi, reportsApi } from "../../api";
import { errorDetails, errorMessage } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { Loading } from "../../components/states";
import { Alert, FieldError, Pagination } from "../../components/ui";
import {
  BUDGET_STATUS_LABELS, FINANCE_CATEGORIES, PAYMENT_MODES, STAGE_NAMES, TXN_STATUS_LABELS, formatDate, formatMoney,
} from "../../utils/format";
import { ROLES } from "../../utils/roles";
import { blobErrorMessage, saveResponse } from "../../utils/download";

const MANAGER_TABS = [
  ["summary", "Budget summary"], ["transactions", "Transactions"], ["add", "Add expense"],
  ["approvals", "Approvals"], ["budget", "Set budget"], ["vendors", "Vendors"],
];
const ENGINEER_TABS = [["transactions", "My expenses"], ["add", "Add expense"]];

const today = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

export function StatusBadge({ value }) {
  return <span className={`badge badge-fin-${value}`}>{TXN_STATUS_LABELS[value] ?? value}</span>;
}

function BudgetBadge({ value }) {
  if (value === "none") return <span className="muted">-</span>;
  return <span className={`badge badge-budget-${value}`}>{BUDGET_STATUS_LABELS[value] ?? value}</span>;
}

/** Receipts are protected: fetch as a blob with the token, then open it in a new tab. */
async function openReceipt(id, setError) {
  try {
    const blob = await financeApi.receipt(id);
    const url = URL.createObjectURL(blob);
    window.open(url, "_blank", "noopener");
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  } catch (e) {
    setError(errorMessage(e));
  }
}

/** Finance (Module 7). Admin/PM: everything for their projects. Site Engineer: own expenses + add expense. */
export default function FinancePage() {
  const { user } = useAuth();
  const manager = user.role === ROLES.ADMIN || user.role === ROLES.PROJECT_MANAGER;
  const tabs = manager ? MANAGER_TABS : ENGINEER_TABS;
  const [params, setParams] = useSearchParams();
  const tab = tabs.some(([k]) => k === params.get("tab")) ? params.get("tab") : tabs[0][0];
  const [projects, setProjects] = useState(null);
  const [error, setError] = useState("");
  const projectId = params.get("project") || (projects?.[0] ? String(projects[0].id) : "");

  useEffect(() => {
    projectsApi.list({ per_page: 100 }).then((d) => setProjects(d.items)).catch((e) => setError(errorMessage(e)));
  }, []);

  const go = (changes) => {
    const next = new URLSearchParams(params);
    Object.entries(changes).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)));
    setParams(next);
  };

  if (error) return <Alert>{error}</Alert>;
  if (!projects) return <Loading what="Loading projects" />;

  return (
    <div>
      <div className="page-header">
        <h1>Finance</h1>
        <label className="inline-field">Project{" "}
          <select aria-label="Project" value={projectId} onChange={(e) => go({ project: e.target.value })}>
            {projects.length === 0 && <option value="">No projects</option>}
            {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </label>
      </div>
      <p className="muted small">All amounts in Indian Rupees (₹). "Spent" counts approved expenses only.</p>
      <div className="tabs" role="tablist">
        {tabs.map(([key, label]) => (
          <button key={key} role="tab" aria-selected={tab === key} className={`tab ${tab === key ? "active" : ""}`}
                  onClick={() => go({ tab: key })}>{label}</button>
        ))}
      </div>
      {!projectId && tab !== "vendors" ? <p className="muted">You are not a member of any project yet.</p> : (
        <>
          {tab === "summary" && <SummaryTab projectId={projectId} />}
          {tab === "transactions" && <TransactionsTab projectId={projectId} manager={manager} />}
          {tab === "add" && <AddExpenseTab projectId={projectId} onSaved={() => go({ tab: "transactions" })} />}
          {tab === "approvals" && <ApprovalsTab projectId={projectId} />}
          {tab === "budget" && <BudgetTab projectId={projectId} />}
          {tab === "vendors" && <VendorsTab />}
        </>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ summary ----

/** The whole budget as one line: approved spend solid, pending hatched after it, the rest empty. */
function BudgetLine({ budget, spent, pending }) {
  const b = Number(budget);
  if (!b) return null;
  const w = (v) => `${Math.max(0, Math.min(100, (Number(v) / b) * 100))}%`;
  const over = Number(spent) > b;
  return (
    <div className="budget-line" role="img"
         aria-label={`Spent ${formatMoney(spent)} and ${formatMoney(pending)} pending of ${formatMoney(budget)}`}>
      <div className="level-track">
        <span className="level-reported" style={{ left: w(spent), width: w(pending) }} />
        <span className={`level-verified ${over ? "budget-over" : ""}`} style={{ width: w(spent) }} />
      </div>
    </div>
  );
}

function BudgetTable({ title, rows }) {
  return (
    <div className="card table-wrap">
      <h3 className="card-title">{title}</h3>
      <table className="table">
        <thead><tr><th>{title.includes("stage") ? "Stage" : "Category"}</th><th className="num">Budget</th>
          <th className="num">Spent</th><th className="num">Pending</th><th className="num">Remaining</th>
          <th className="num">Used</th><th>Status</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key ?? "none"} className={r.status === "over" || r.status === "no_budget" ? "row-danger" : ""}>
              <td>{STAGE_ORDER.includes(r.key) ? <StageChip stage={r.key} label={r.label} /> : r.label}</td><td className="num">{formatMoney(r.budget)}</td><td className="num">{formatMoney(r.spent)}</td>
              <td className="num">{formatMoney(r.pending)}</td><td className="num">{formatMoney(r.remaining)}</td>
              <td className="num">{r.percent_used === null ? "-" : `${r.percent_used}%`}</td>
              <td>{r.status === "ok" ? <span className="muted small">Within budget</span> : <BudgetBadge value={r.status} />}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function SummaryTab({ projectId }) {
  const [s, setS] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    setS(null);
    financeApi.summary(projectId).then(setS).catch((e) => setError(errorMessage(e)));
  }, [projectId]);
  if (error) return <Alert>{error}</Alert>;
  if (!s) return <p className="muted">Loading summary…</p>;
  const t = s.totals;
  const sp = s.spend_vs_progress;
  return (
    <div>
      <div className="stats stats-money">
        <div className="stat card"><div className="stat-value">{formatMoney(t.budget)}</div><div className="stat-label">Project budget</div></div>
        <div className="stat card"><div className={`stat-value ${t.status === "over" ? "danger-text" : ""}`}>{formatMoney(t.spent)}</div>
          <div className="stat-label">Spent (approved){t.percent_used !== null && ` · ${t.percent_used}%`}</div></div>
        <div className="stat card"><div className="stat-value">{formatMoney(t.pending)}</div><div className="stat-label">Waiting for approval</div></div>
        <div className="stat card"><div className={`stat-value ${Number(t.remaining) < 0 ? "danger-text" : ""}`}>{formatMoney(t.remaining)}</div>
          <div className="stat-label">Remaining</div></div>
      </div>
      <BudgetLine budget={t.budget} spent={t.spent} pending={t.pending} />

      <div className={`card spend-check spend-${sp.status}`} data-testid="spend-check">
        <h3 className="card-title">Spend vs verified progress{" "}
          <span className={`badge badge-spend-${sp.status}`}>
            {sp.status === "flagged" ? "Check spending" : sp.status === "ok" ? "In line" : "Cannot check"}</span></h3>
        <p>{sp.explanation}</p>
        {sp.spent_percent !== null && sp.verified_percent !== null && (
          <p className="small">Spent {sp.spent_percent}% · Verified {sp.verified_percent}% · Gap {sp.gap_points} points</p>
        )}
        <p className="muted small">Rule: {sp.rule}</p>
      </div>

      {s.alerts.length > 0 && (
        <div className="card">
          <h3 className="card-title">Alerts</h3>
          <ul className="alert-list">
            {s.alerts.map((a) => (
              <li key={`${a.scope}-${a.key}`} className={a.status === "near" || a.status === "warning" ? "warn-text" : "danger-text"}>
                {a.message}</li>
            ))}
          </ul>
        </div>
      )}
      <p className="small muted">Budget split: {formatMoney(s.allocation.allocated)} of {formatMoney(s.allocation.project_budget)}
        {" "}allocated ({formatMoney(s.allocation.unallocated)} not split yet).</p>
      <BudgetTable title="Budget vs actual by category" rows={s.categories} />
      <BudgetTable title="Budget vs actual by stage" rows={s.stages} />
    </div>
  );
}

// ------------------------------------------------------------- transactions ----

function TransactionDetail({ txn, onClose, onChanged }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [edit, setEdit] = useState(null);
  const [fieldErrors, setFieldErrors] = useState({});

  const act = async (fn) => {
    setBusy(true); setError(""); setFieldErrors({});
    try { onChanged(await fn()); } catch (e) { setError(errorMessage(e)); setFieldErrors(errorDetails(e)); }
    setBusy(false);
  };
  const reject = () => {
    if (note.trim().length < 3) { setError("Write a reason (at least 3 characters) to reject."); return; }
    act(() => financeApi.reject(txn.id, note.trim()));
  };
  const save = () => {
    const body = { description: edit.description, reference_no: edit.reference_no || null, payment_mode: edit.payment_mode };
    if (txn.labour) { body.labour_days = edit.days; body.labour_rate = edit.rate; } else { body.amount = edit.amount; }
    act(async () => { const t = await financeApi.update(txn.id, body); setEdit(null); return t; });
  };

  return (
    <div className="card txn-detail" role="dialog" aria-label="Transaction details">
      <div className="page-header">
        <h3>{txn.description}</h3>
        <button className="btn btn-light btn-sm" onClick={onClose}>Close</button>
      </div>
      <Alert>{error}</Alert>
      <dl className="detail-list">
        <dt>Amount</dt><dd><strong>{formatMoney(txn.amount)}</strong></dd>
        <dt>Status</dt><dd><StatusBadge value={txn.status} /></dd>
        <dt>Date</dt><dd>{formatDate(txn.txn_date)}</dd>
        <dt>Category</dt><dd>{txn.category_label}</dd>
        <dt>Area / stage</dt><dd>{txn.area?.name ?? "-"} / {txn.stage_label ?? "-"}</dd>
        <dt>Vendor</dt><dd>{txn.vendor?.name ?? "-"}</dd>
        <dt>Payment</dt><dd>{txn.payment_mode_label}{txn.reference_no && ` · Ref ${txn.reference_no}`}</dd>
        {txn.labour && (<><dt>Labour</dt><dd>{txn.labour.worker_name}: {txn.labour.days} days × {formatMoney(txn.labour.rate)}</dd></>)}
        <dt>Entered by</dt><dd>{txn.entered_by?.name}</dd>
        {txn.approved_by && (<><dt>{txn.status === "approved" ? "Approved by" : "Rejected by"}</dt>
          <dd>{txn.approved_by.name}{txn.review_note && ` – "${txn.review_note}"`}</dd></>)}
        <dt>Receipt</dt>
        <dd>{txn.receipt ? <button className="btn btn-light btn-sm" onClick={() => openReceipt(txn.id, setError)}>
          Open receipt ({txn.receipt.name || txn.receipt.mime_type})</button> : "No receipt"}</dd>
      </dl>

      {txn.can_edit && !edit && (
        <div className="row-actions">
          <button className="btn btn-light btn-sm" onClick={() => setEdit({ description: txn.description, amount: txn.amount,
            reference_no: txn.reference_no || "", payment_mode: txn.payment_mode, days: txn.labour?.days, rate: txn.labour?.rate })}>
            Edit (pending only)</button>
          <label className="btn btn-light btn-sm">{txn.receipt ? "Replace receipt" : "Attach receipt"}
            <input type="file" hidden accept=".jpg,.jpeg,.png,.webp,.pdf"
                   onChange={(e) => e.target.files[0] && act(() => financeApi.uploadReceipt(txn.id, e.target.files[0]))} />
          </label>
        </div>
      )}
      {edit && (
        <div className="form-grid">
          <label>Description<input value={edit.description} onChange={(e) => setEdit({ ...edit, description: e.target.value })} /></label>
          <FieldError errors={fieldErrors} name="description" />
          {txn.labour ? (<>
            <label>Days<input type="number" step="0.5" value={edit.days} onChange={(e) => setEdit({ ...edit, days: e.target.value })} /></label>
            <label>Rate per day (₹)<input type="number" step="0.01" value={edit.rate} onChange={(e) => setEdit({ ...edit, rate: e.target.value })} /></label>
          </>) : (
            <label>Amount (₹)<input type="number" step="0.01" value={edit.amount} onChange={(e) => setEdit({ ...edit, amount: e.target.value })} /></label>
          )}
          <FieldError errors={fieldErrors} name="amount" />
          <label>Payment mode<select value={edit.payment_mode} onChange={(e) => setEdit({ ...edit, payment_mode: e.target.value })}>
            {Object.entries(PAYMENT_MODES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <label>Reference no.<input value={edit.reference_no} onChange={(e) => setEdit({ ...edit, reference_no: e.target.value })} /></label>
          <div className="row-actions">
            <button className="btn btn-sm" disabled={busy} onClick={save}>Save changes</button>
            <button className="btn btn-light btn-sm" onClick={() => setEdit(null)}>Cancel</button>
          </div>
        </div>
      )}
      {txn.status === "pending" && !txn.can_review && txn.can_edit && (
        <p className="muted small">Waiting for an Admin or Project Manager to approve it. Nobody approves their own entry.</p>
      )}
      {txn.can_review && (
        <div className="review-box">
          <label>Note (required to reject)
            <textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} /></label>
          <div className="row-actions">
            <button className="btn btn-ok" disabled={busy} onClick={() => act(() => financeApi.approve(txn.id, note.trim()))}>Approve</button>
            <button className="btn btn-danger" disabled={busy} onClick={reject}>Reject</button>
          </div>
        </div>
      )}
    </div>
  );
}

function TxnTable({ items, onOpen, showProject }) {
  if (!items.length) return <p className="muted">No transactions match.</p>;
  return (
    <div className="table-wrap">
      <table className="table">
        <thead><tr><th>Date</th>{showProject && <th>Project</th>}<th>Description</th><th>Category</th><th>Vendor / worker</th>
          <th className="num">Amount</th><th>Status</th><th>Entered by</th><th /></tr></thead>
        <tbody>
          {items.map((t) => (
            <tr key={t.id}>
              <td>{formatDate(t.txn_date)}</td>{showProject && <td>{t.project.name}</td>}
              <td>{t.description}{t.receipt && <span title="Has receipt"> 📎</span>}</td>
              <td>{t.category_label}{t.stage_label && <div className="muted small">{t.stage_label}</div>}</td>
              <td>{t.vendor?.name ?? t.labour?.worker_name ?? "-"}</td>
              <td className="num">{formatMoney(t.amount)}</td>
              <td><StatusBadge value={t.status} /></td>
              <td>{t.entered_by?.name}</td>
              <td><button className="btn btn-light btn-sm" onClick={() => onOpen(t)}>{t.can_review ? "Review" : "Open"}</button></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const EMPTY_FILTERS = { status: "", category: "", stage: "", area_id: "", vendor_id: "", date_from: "", date_to: "", search: "" };

export function TransactionsTab({ projectId, manager }) {
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState(null);
  const [areas, setAreas] = useState([]);
  const [vendors, setVendors] = useState([]);

  useEffect(() => {
    financeApi.options(projectId).then((o) => setAreas(o.areas)).catch(() => setAreas([]));
    financeApi.vendors({ per_page: 100 }).then((v) => setVendors(v.items)).catch(() => setVendors([]));
  }, [projectId]);

  const load = useCallback(() => {
    const params = { project_id: projectId, page, per_page: 20 };
    Object.entries(filters).forEach(([k, v]) => { if (v) params[k] = v; });
    if (!manager) params.mine = "true";
    financeApi.list(params).then((d) => { setData(d); setError(""); }).catch((e) => setError(errorMessage(e)));
  }, [projectId, filters, page, manager]);
  useEffect(() => { load(); }, [load]);

  const set = (key) => (e) => { setPage(1); setFilters({ ...filters, [key]: e.target.value }); };
  const changed = (t) => { setSelected(t); load(); };
  const [exporting, setExporting] = useState("");
  const exportAs = async (format) => {
    setExporting(format); setError("");
    const params = { project_id: projectId, format };
    Object.entries(filters).forEach(([k, v]) => { if (v) params[k] = v; });
    if (!manager) params.mine = "true";
    try { saveResponse(await reportsApi.exportTransactions(params), `transactions.${format}`); }
    catch (e) { setError(await blobErrorMessage(e)); }
    setExporting("");
  };

  return (
    <div>
      <div className="filters">
        <input type="search" placeholder="Search description, reference, vendor" value={filters.search}
               onChange={set("search")} aria-label="Search" />
        <select value={filters.status} onChange={set("status")} aria-label="Status">
          <option value="">All statuses</option>
          {Object.entries(TXN_STATUS_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select value={filters.category} onChange={set("category")} aria-label="Category">
          <option value="">All categories</option>
          {Object.entries(FINANCE_CATEGORIES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select value={filters.stage} onChange={set("stage")} aria-label="Stage">
          <option value="">All stages</option>
          {Object.entries(STAGE_NAMES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select value={filters.area_id} onChange={set("area_id")} aria-label="Area">
          <option value="">All areas</option>
          {areas.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
        </select>
        <select value={filters.vendor_id} onChange={set("vendor_id")} aria-label="Vendor">
          <option value="">All vendors</option>
          {vendors.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
        </select>
        <label className="inline-field small">From <input type="date" value={filters.date_from} onChange={set("date_from")} aria-label="From date" /></label>
        <label className="inline-field small">To <input type="date" value={filters.date_to} onChange={set("date_to")} aria-label="To date" /></label>
        <button className="btn btn-light btn-sm" onClick={() => { setPage(1); setFilters(EMPTY_FILTERS); }}>Clear</button>
        <span className="filters-end">
          <button className="btn btn-light btn-sm" disabled={!!exporting} onClick={() => exportAs("xlsx")}>
            {exporting === "xlsx" ? "Exporting…" : "Export Excel"}</button>
          <button className="btn btn-light btn-sm" disabled={!!exporting} onClick={() => exportAs("csv")}>
            {exporting === "csv" ? "Exporting…" : "Export CSV"}</button>
        </span>
      </div>
      <Alert>{error}</Alert>
      {selected && <TransactionDetail txn={selected} onClose={() => setSelected(null)} onChanged={changed} />}
      {!data ? <p className="muted">Loading…</p> : (
        <>
          <p className="small" data-testid="txn-totals">
            Approved {formatMoney(data.totals.approved.amount)} ({data.totals.approved.count}) ·
            Pending {formatMoney(data.totals.pending.amount)} ({data.totals.pending.count}) ·
            Rejected {formatMoney(data.totals.rejected.amount)} ({data.totals.rejected.count})
          </p>
          <TxnTable items={data.items} onOpen={setSelected} />
          <Pagination page={data.page} pages={data.pages} onChange={setPage} />
        </>
      )}
    </div>
  );
}

// ------------------------------------------------------------- add expense ----

const EMPTY_EXPENSE = {
  txn_date: "", category: "material", description: "", amount: "", payment_mode: "upi", reference_no: "",
  vendor_id: "", area_id: "", stage: "", worker_kind: "account", labour_worker_id: "", labour_worker_name: "",
  labour_days: "", labour_rate: "",
};

export function AddExpenseTab({ projectId, onSaved }) {
  const [form, setForm] = useState({ ...EMPTY_EXPENSE, txn_date: today() });
  const [receipt, setReceipt] = useState(null);
  const [options, setOptions] = useState(null);
  const [vendors, setVendors] = useState([]);
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] = useState({});
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(null);

  useEffect(() => {
    financeApi.options(projectId).then(setOptions).catch((e) => setError(errorMessage(e)));
    financeApi.vendors({ per_page: 100, active: "true" }).then((v) => setVendors(v.items)).catch(() => setVendors([]));
  }, [projectId]);

  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });
  const labour = form.category === "labour";
  const labourTotal = labour && form.labour_days && form.labour_rate
    ? Math.round(Number(form.labour_days) * Number(form.labour_rate) * 100) / 100 : null;

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setError(""); setFieldErrors({}); setSaved(null);
    const data = new FormData();
    const skip = labour ? ["worker_kind", "amount"] : ["worker_kind", "labour_worker_id", "labour_worker_name", "labour_days", "labour_rate"];
    Object.entries(form).forEach(([k, v]) => {
      if (skip.includes(k) || v === "") return;
      if (labour && form.worker_kind === "account" && k === "labour_worker_name") return;
      if (labour && form.worker_kind === "name" && k === "labour_worker_id") return;
      data.append(k, v);
    });
    if (receipt) data.append("receipt", receipt);
    try {
      const txn = await financeApi.create(projectId, data);
      setSaved(txn);
      setForm({ ...EMPTY_EXPENSE, txn_date: today(), payment_mode: form.payment_mode });
      setReceipt(null);
      e.target.reset?.();
    } catch (err) {
      setError(errorMessage(err)); setFieldErrors(errorDetails(err));
    }
    setBusy(false);
  };

  if (!options && !error) return <p className="muted">Loading…</p>;
  return (
    <form className="card form-grid expense-form" onSubmit={submit} noValidate>
      <h3 className="card-title">Add expense</h3>
      <p className="muted small">It is saved as <strong>pending</strong> until an Admin or Project Manager approves it.</p>
      {saved && (
        <Alert kind="success">Saved {formatMoney(saved.amount)} – “{saved.description}” is waiting for approval.{" "}
          <button type="button" className="btn btn-light btn-sm" onClick={onSaved}>See my expenses</button></Alert>
      )}
      <Alert>{error}</Alert>
      <label>Date<input type="date" value={form.txn_date} max={today()} onChange={set("txn_date")} required /></label>
      <FieldError errors={fieldErrors} name="txn_date" />
      <label>Category<select value={form.category} onChange={set("category")}>
        {Object.entries(FINANCE_CATEGORIES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
      <FieldError errors={fieldErrors} name="category" />
      <label>Description<input value={form.description} onChange={set("description")} maxLength={500}
                               placeholder="e.g. Cement 50 bags" required /></label>
      <FieldError errors={fieldErrors} name="description" />

      {labour ? (
        <fieldset className="labour-box">
          <legend>Labour payment</legend>
          <div className="radio-row">
            <label><input type="radio" checked={form.worker_kind === "account"} onChange={() => setForm({ ...form, worker_kind: "account" })} /> Worker on this project</label>
            <label><input type="radio" checked={form.worker_kind === "name"} onChange={() => setForm({ ...form, worker_kind: "name" })} /> Type a name</label>
          </div>
          {form.worker_kind === "account" ? (
            <label>Worker<select value={form.labour_worker_id} onChange={set("labour_worker_id")}>
              <option value="">Choose…</option>
              {options?.workers.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}</select></label>
          ) : (
            <label>Labourer's name<input value={form.labour_worker_name} onChange={set("labour_worker_name")} maxLength={150} /></label>
          )}
          <FieldError errors={fieldErrors} name="labour_worker_id" />
          <FieldError errors={fieldErrors} name="labour_worker_name" />
          <label>Days worked<input type="number" min="0.5" step="0.5" value={form.labour_days} onChange={set("labour_days")} /></label>
          <FieldError errors={fieldErrors} name="labour_days" />
          <label>Rate per day (₹)<input type="number" min="1" step="0.01" value={form.labour_rate} onChange={set("labour_rate")} /></label>
          <FieldError errors={fieldErrors} name="labour_rate" />
          <p data-testid="labour-total">Amount = days × rate = <strong>{labourTotal === null ? "-" : formatMoney(labourTotal)}</strong></p>
          <FieldError errors={fieldErrors} name="amount" />
        </fieldset>
      ) : (
        <>
          <label>Amount (₹)<input type="number" min="0.01" step="0.01" value={form.amount} onChange={set("amount")} required /></label>
          <FieldError errors={fieldErrors} name="amount" />
          <label>Vendor (optional)<select value={form.vendor_id} onChange={set("vendor_id")}>
            <option value="">No vendor</option>
            {vendors.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}</select></label>
          <FieldError errors={fieldErrors} name="vendor_id" />
        </>
      )}

      <label>Payment mode<select value={form.payment_mode} onChange={set("payment_mode")}>
        {Object.entries(PAYMENT_MODES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
      <label>Reference no. (optional)<input value={form.reference_no} onChange={set("reference_no")} maxLength={100}
                                            placeholder="UPI / cheque / invoice number" /></label>
      <FieldError errors={fieldErrors} name="reference_no" />
      <label>Area (optional)<select value={form.area_id} onChange={set("area_id")}>
        <option value="">Whole project</option>
        {options?.areas.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select></label>
      <FieldError errors={fieldErrors} name="area_id" />
      <label>Stage (optional)<select value={form.stage} onChange={set("stage")}>
        <option value="">Not linked to a stage</option>
        {Object.entries(STAGE_NAMES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
      <FieldError errors={fieldErrors} name="stage" />
      <label>Receipt (optional: JPG, PNG, WEBP or PDF, up to 10 MB)
        <input type="file" accept=".jpg,.jpeg,.png,.webp,.pdf" onChange={(e) => setReceipt(e.target.files[0] || null)} /></label>
      <FieldError errors={fieldErrors} name="receipt" />
      <button className="btn" type="submit" disabled={busy}>{busy ? "Saving…" : "Save expense"}</button>
    </form>
  );
}

// --------------------------------------------------------------- approvals ----

export function ApprovalsTab({ projectId }) {
  const [data, setData] = useState(null);
  const [page, setPage] = useState(1);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState(null);
  const load = useCallback(() => {
    financeApi.approvals({ project_id: projectId, page, per_page: 20 }).then(setData).catch((e) => setError(errorMessage(e)));
  }, [projectId, page]);
  useEffect(() => { load(); }, [load]);
  const changed = (t) => { setSelected(t.status === "pending" ? t : null); load(); };
  if (error) return <Alert>{error}</Alert>;
  if (!data) return <p className="muted">Loading…</p>;
  return (
    <div>
      <p className="muted">{data.total} expense{data.total === 1 ? "" : "s"} waiting ({formatMoney(data.totals.pending.amount)}).
        Approved expenses count as spent and are then locked.</p>
      {selected && <TransactionDetail txn={selected} onClose={() => setSelected(null)} onChanged={changed} />}
      <TxnTable items={data.items} onOpen={setSelected} />
      <Pagination page={data.page} pages={data.pages} onChange={setPage} />
    </div>
  );
}

// ------------------------------------------------------------------ budget ----

export function BudgetTab({ projectId }) {
  const [data, setData] = useState(null);
  const [lines, setLines] = useState([]);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    financeApi.budget(projectId).then((d) => {
      setData(d);
      setLines(d.lines.filter((l) => Number(l.amount) > 0).map((l) => ({ category: l.category, stage: l.stage || "", amount: l.amount })));
    }).catch((e) => setError(errorMessage(e)));
  }, [projectId]);

  const total = lines.reduce((sum, l) => sum + (Number(l.amount) || 0), 0);
  const update = (i, key) => (e) => setLines(lines.map((l, j) => (j === i ? { ...l, [key]: e.target.value } : l)));

  const save = async () => {
    setBusy(true); setError(""); setMessage("");
    try {
      const res = await financeApi.saveBudget(projectId, lines.map((l) => ({ category: l.category, stage: l.stage || null, amount: l.amount || "0" })));
      setData(res);
      setMessage(res.summary.allocation.over_allocated
        ? "Saved. Warning: the split is more than the project budget." : "Budget saved. Every change is recorded in the audit log.");
    } catch (e) {
      const d = errorDetails(e);
      setError(`${errorMessage(e)} ${d.lines ? JSON.stringify(d.lines) : ""}`);
    }
    setBusy(false);
  };

  if (error && !data) return <Alert>{error}</Alert>;
  if (!data) return <p className="muted">Loading…</p>;
  return (
    <div className="card">
      <h3 className="card-title">Budget split – project budget {formatMoney(data.project.budget)}</h3>
      <p className="muted small">Split the budget by category, and optionally by stage. A removed line is kept at ₹0 (never deleted).</p>
      <Alert>{error}</Alert>
      <Alert kind="success">{message}</Alert>
      <table className="table compact">
        <thead><tr><th>Category</th><th>Stage (optional)</th><th className="num">Amount (₹)</th><th /></tr></thead>
        <tbody>
          {lines.map((l, i) => (
            <tr key={i}>
              <td><select aria-label={`Category ${i + 1}`} value={l.category} onChange={update(i, "category")}>
                {Object.entries(FINANCE_CATEGORIES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></td>
              <td><select aria-label={`Stage ${i + 1}`} value={l.stage} onChange={update(i, "stage")}>
                <option value="">Any stage</option>
                {Object.entries(STAGE_NAMES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></td>
              <td className="num"><input aria-label={`Amount ${i + 1}`} type="number" min="0" step="0.01" value={l.amount} onChange={update(i, "amount")} /></td>
              <td><button className="btn btn-light btn-sm" onClick={() => setLines(lines.filter((_, j) => j !== i))}>Remove</button></td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className={total > Number(data.project.budget) ? "warn-text" : "muted"}>
        Split total {formatMoney(total)} of {formatMoney(data.project.budget)}
        {total > Number(data.project.budget) && " – more than the project budget"}</p>
      <div className="row-actions">
        <button className="btn btn-light" onClick={() => setLines([...lines, { category: "material", stage: "", amount: "" }])}>Add line</button>
        <button className="btn" disabled={busy} onClick={save}>Save budget</button>
      </div>
    </div>
  );
}

// ----------------------------------------------------------------- vendors ----

export function VendorsTab() {
  const [data, setData] = useState(null);
  const [form, setForm] = useState({ name: "", phone: "", gstin: "", address: "" });
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] = useState({});
  const load = useCallback(() => {
    financeApi.vendors({ per_page: 100 }).then(setData).catch((e) => setError(errorMessage(e)));
  }, []);
  useEffect(() => { load(); }, [load]);

  const add = async (e) => {
    e.preventDefault(); setError(""); setFieldErrors({});
    const body = Object.fromEntries(Object.entries(form).filter(([, v]) => v.trim() !== ""));
    try { await financeApi.createVendor(body); setForm({ name: "", phone: "", gstin: "", address: "" }); load(); }
    catch (err) { setError(errorMessage(err)); setFieldErrors(errorDetails(err)); }
  };
  const toggle = async (v) => {
    try { await financeApi.updateVendor(v.id, { is_active: !v.is_active }); load(); } catch (err) { setError(errorMessage(err)); }
  };
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  return (
    <div>
      <form className="card form-inline" onSubmit={add}>
        <h3 className="card-title">Add vendor</h3>
        <input placeholder="Name" aria-label="Vendor name" value={form.name} onChange={set("name")} />
        <input placeholder="Phone" aria-label="Vendor phone" value={form.phone} onChange={set("phone")} />
        <input placeholder="GSTIN (optional)" aria-label="GSTIN" value={form.gstin} onChange={set("gstin")} />
        <input placeholder="Address" aria-label="Vendor address" value={form.address} onChange={set("address")} />
        <button className="btn" type="submit">Add vendor</button>
        <FieldError errors={fieldErrors} name="name" /><FieldError errors={fieldErrors} name="phone" />
        <FieldError errors={fieldErrors} name="gstin" />
      </form>
      <Alert>{error}</Alert>
      {data && (
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>Name</th><th>Phone</th><th>GSTIN</th><th>Address</th><th>Status</th><th /></tr></thead>
            <tbody>
              {data.items.map((v) => (
                <tr key={v.id} className={v.is_active ? "" : "muted"}>
                  <td>{v.name}</td><td>{v.phone || "-"}</td><td>{v.gstin || "-"}</td><td>{v.address || "-"}</td>
                  <td>{v.is_active ? "Active" : "Deactivated"}</td>
                  <td><button className="btn btn-light btn-sm" onClick={() => toggle(v)}>{v.is_active ? "Deactivate" : "Reactivate"}</button></td>
                </tr>
              ))}
            </tbody>
          </table>
          {data.items.length === 0 && <p className="muted">No vendors yet.</p>}
        </div>
      )}
    </div>
  );
}
