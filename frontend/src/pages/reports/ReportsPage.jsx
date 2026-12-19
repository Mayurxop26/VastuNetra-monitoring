import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { projectsApi, reportsApi } from "../../api";
import { errorMessage } from "../../api/client";
import {
  AuthenticityChart, BudgetVsActualChart, ExpenseBreakdownChart, ProgressOverTimeChart, StageCompletionChart,
} from "../../components/charts";
import { Empty, ErrorState, Loading } from "../../components/states";
import { Alert } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import { blobErrorMessage, saveResponse } from "../../utils/download";
import { formatMoney } from "../../utils/format";
import { ROLES } from "../../utils/roles";

const REPORTS = [
  { kind: "progress", title: "Project progress report",
    text: "Verified, reported and AI-estimated progress, stage tables, delays, and per area the before/after photos, change heatmap, AI confidence and authenticity verdicts.",
    managerOnly: false },
  { kind: "verification", title: "Verification audit report",
    text: "Who verified stages, reviewed photos and decided on authenticity flags, and when – from the append-only audit log.",
    managerOnly: false },
  { kind: "finance", title: "Finance report",
    text: "Budget vs actual by category and stage, alerts, the spend-vs-progress check and every transaction.",
    managerOnly: true },
];

function DownloadButton({ label, run, className = "btn" }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const click = async () => {
    setBusy(true); setError("");
    try { await run(); } catch (e) { setError(await blobErrorMessage(e)); }
    setBusy(false);
  };
  return (
    <span className="download">
      <button type="button" className={className} onClick={click} disabled={busy}>{busy ? "Preparing…" : label}</button>
      {error && <span className="field-error" role="alert">{error}</span>}
    </span>
  );
}

/** Reports & analytics (Module 8): charts from GET /projects/:id/analytics, PDF downloads, transaction export. */
export default function ReportsPage() {
  const { user } = useAuth();
  const manager = user.role === ROLES.ADMIN || user.role === ROLES.PROJECT_MANAGER;
  const [params, setParams] = useSearchParams();
  const [projects, setProjects] = useState(null);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const projectId = params.get("project") || (projects?.[0] ? String(projects[0].id) : "");
  const project = projects?.find((p) => String(p.id) === projectId);

  useEffect(() => {
    projectsApi.list({ per_page: 100 }).then((d) => setProjects(d.items)).catch((e) => setError(errorMessage(e)));
  }, []);

  const load = useCallback(() => {
    if (!projectId) return;
    setData(null); setError("");
    reportsApi.analytics(projectId).then(setData).catch((e) => setError(errorMessage(e)));
  }, [projectId]);
  useEffect(() => { load(); }, [load]);

  if (!projects && !error) return <Loading what="Loading projects" />;
  if (!projects) return <ErrorState message={error} />;

  const f = data?.finance;
  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Reports &amp; analytics</h1>
          <p className="muted small">Every figure is read from the database when you open this page or download a report.</p>
        </div>
        {projects.length > 0 && (
          <label className="inline-field">Project{" "}
            <select aria-label="Project" value={projectId} onChange={(e) => setParams({ project: e.target.value })}>
              {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </label>
        )}
      </div>

      {projects.length === 0 ? <Empty title="No projects yet">Reports appear once you are a member of a project.</Empty> : (
        <>
          <section className="card report-list" aria-label="Downloads">
            <h2 className="card-title">Downloads</h2>
            <ul>
              {REPORTS.filter((r) => manager || !r.managerOnly).map((r) => (
                <li key={r.kind}>
                  <span className="report-kind">PDF</span>
                  <div><h3>{r.title}</h3><p className="small muted">{r.text}</p></div>
                  <DownloadButton label="Download PDF" className="btn btn-light btn-sm"
                                  run={async () => saveResponse(await reportsApi.pdf(projectId, r.kind), `${r.kind}.pdf`)} />
                </li>
              ))}
              <li>
                <span className="report-kind">XLSX</span>
                <div><h3>Transactions export</h3>
                  <p className="small muted">
                    {manager ? "All transactions of this project" : "The expenses you entered in this project"} as a spreadsheet.
                    Amounts are exact; the Excel file uses ₹ formatting.</p></div>
                <div className="row-actions">
                  <DownloadButton label="Excel (.xlsx)" className="btn btn-light btn-sm"
                                  run={async () => saveResponse(await reportsApi.exportTransactions({ project_id: projectId, format: "xlsx" }), "transactions.xlsx")} />
                  <DownloadButton label="CSV" className="btn btn-light btn-sm"
                                  run={async () => saveResponse(await reportsApi.exportTransactions({ project_id: projectId, format: "csv" }), "transactions.csv")} />
                </div>
              </li>
            </ul>
          </section>

          <h2 className="section-title">Analytics{project ? ` – ${project.name}` : ""}</h2>
          {error && <ErrorState message={error} onRetry={load} />}
          {!data && !error && <Loading what="Loading charts" />}
          {data && (
            <div className="chart-grid">
              <ProgressOverTimeChart history={data.progress_history} />
              <StageCompletionChart stages={data.stage_completion} />
              <AuthenticityChart data={data.authenticity} />
              {f ? (
                <>
                  <BudgetVsActualChart rows={f.budget_vs_actual.categories} title="Budget vs actual by category" />
                  <BudgetVsActualChart rows={f.budget_vs_actual.stages} title="Budget vs actual by stage" leaveOutUnlinked />
                  <ExpenseBreakdownChart byCategory={f.expense_by_category} byMonth={f.expense_by_month} />
                  <section className="card">
                    <h3 className="card-title">Spend vs verified progress</h3>
                    <p>{f.spend_vs_progress.explanation}</p>
                    <p className="small muted">Spent so far {formatMoney(f.totals.spent)} of {formatMoney(f.totals.budget)} · {f.note}</p>
                  </section>
                </>
              ) : (
                <Alert kind="info">{data.finance_reason}</Alert>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
