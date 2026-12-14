import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { dashboardApi } from "../api";
import { errorMessage } from "../api/client";
import AuthImage from "../components/AuthImage";
import { ProjectSpendChart } from "../components/charts";
import { ErrorState, Loading } from "../components/states";
import { ProgressBar } from "../components/ui";
import { formatMoney } from "../utils/format";
import { useAuth } from "../context/AuthContext";
import { ROLES } from "../utils/roles";

const num = (v) => (v === null || v === undefined ? "–" : `${v}%`);
const conf = (v) => (v === null || v === undefined ? "–" : `${Math.round(v * 100)}%`);
const STEP_LABELS = {
  ai_analysis: "AI analysis", authenticity_check: "Authenticity check",
  authenticity_review: "Authenticity review (Admin/PM)", site_review: "Site review",
};
const VERDICTS = { suspicious: "Suspicious", likely_manipulated: "Likely manipulated", inconclusive: "Inconclusive" };
const ACTIONS = {
  "image.uploaded": "uploaded a photo", "image.approved": "approved a photo", "image.flagged": "rejected a photo",
  "analysis.completed": "finished an AI analysis", "analysis.failed": "AI analysis failed",
  "authenticity.report_created": "checked a photo's authenticity",
  "authenticity.review_approved": "accepted an authenticity flag", "authenticity.review_rejected": "rejected a photo (authenticity)",
  "stage.status_changed": "changed a stage status", "stage.plan_changed": "changed planned dates",
  "user.updated": "edited a user's details", "finance.created": "entered an expense",
  "finance.edited": "edited an expense", "finance.approved": "approved an expense", "finance.rejected": "rejected an expense",
  "finance.receipt_added": "attached a receipt", "finance.receipt_replaced": "replaced a receipt",
  "budget.changed": "changed the budget", "vendor.created": "added a vendor", "vendor.updated": "edited a vendor",
};
const ROLE_NAMES = { admin: "Admins", project_manager: "Project Managers", site_engineer: "Site Engineers", worker: "Workers" };
const SPEND_BADGE = { flagged: ["badge-budget-over", "Check spending"], ok: ["badge-budget-ok", "Spend in line"],
  cannot_check: ["badge-spend-cannot_check", "Cannot check"] };

function Stat({ label, value, to, tone }) {
  const body = (<><div className={`stat-value ${tone || ""}`}>{value}</div><div className="muted small">{label}</div></>);
  return to ? <Link to={to} className="stat card">{body}</Link> : <div className="stat card">{body}</div>;
}

function ProjectProgress({ p }) {
  const ai = p.ai_estimate;
  return (
    <div className="card dash-project">
      <div className="dash-project-head">
        <Link to={`/projects/${p.id}?tab=progress`}><strong>{p.name}</strong></Link>
        <span className={`badge badge-${p.status}`}>{p.status}</span>
      </div>
      <div className="dash-bars">
        <div>
          <div className="small">Verified <strong>{num(p.verified_percent)}</strong></div>
          {p.verified_percent != null && <ProgressBar value={p.verified_percent} label="Verified %" />}
        </div>
        <div>
          <div className="small">AI-estimated <strong>{num(ai.percent)}</strong>
            {ai.percent != null && <span className="muted"> · confidence {conf(ai.lowest_confidence)}</span>}</div>
          {ai.percent != null ? <ProgressBar value={ai.percent} label="AI-estimated %" />
            : <div className="muted small">{ai.reasons[0] || "No AI estimate yet."}</div>}
        </div>
      </div>
      <div className="small muted">
        AI estimate covers {ai.areas_with_estimate} of {ai.area_count} areas
        {ai.needs_manual_review && <> · <strong className="warn-text">{ai.message}</strong></>}
        {p.delayed_stage_count > 0 && <> · <span className="danger-text">{p.delayed_stage_count} delayed stage(s)</span></>}
      </div>
      {p.finance && <FinanceLine f={p.finance} projectId={p.id} />}
    </div>
  );
}

function FinanceLine({ f, projectId }) {
  const [cls, label] = SPEND_BADGE[f.spend_vs_progress.status] || ["", ""];
  return (
    <div className="dash-finance">
      <div className="small">
        Spent <strong className={f.status === "over" ? "danger-text" : ""}>{formatMoney(f.spent)}</strong> of {formatMoney(f.budget)}
        {f.percent_used !== null && <span className="muted"> ({f.percent_used}%)</span>}
        {Number(f.pending) > 0 && <span className="muted"> · {formatMoney(f.pending)} pending</span>}
      </div>
      <div className="small">
        <span className={`badge ${cls}`} title={f.spend_vs_progress.explanation}>{label}</span>
        {f.alerts > 0 && <Link to={`/finance?tab=summary&project=${projectId}`} className="danger-text"> {f.alerts} budget alert(s)</Link>}
      </div>
    </div>
  );
}

function PhotoRow({ it, to, extra }) {
  return (
    <li className="dash-photo">
      <Link to={to}>
        <AuthImage src={it.image.thumbnail_url} alt={`${it.image.stage_label} photo`} className="dash-thumb" />
      </Link>
      <div>
        <div><strong>{it.image.stage_label}</strong> · {it.image.area_name} · {it.project?.name}</div>
        <div className="small muted">{extra}</div>
      </div>
    </li>
  );
}

function WorkerHome({ d }) {
  const m = d.my_photos;
  const pay = d.my_payments;
  return (
    <div className="worker-home">
      <h1 className="worker-title">Hello</h1>
      <div className="worker-actions">
        <Link to="/upload" className="btn btn-big btn-primary-big">Upload photo</Link>
        <Link to="/my-submissions" className="btn btn-big btn-light">My photos</Link>
        <Link to="/my-payments" className="btn btn-big btn-light">My payments</Link>
      </div>
      <h2>My photos</h2>
      <div className="stats">
        <Stat label="Waiting for review" value={m.waiting} />
        <Stat label="Approved" value={m.approved} tone="ok-text" />
        <Stat label="Rejected" value={m.rejected} tone={m.rejected ? "danger-text" : ""} />
      </div>
      {pay && (
        <>
          <h2>My payments</h2>
          <div className="stats">
            <Stat label="Paid (approved)" value={formatMoney(pay.approved_total)} tone="ok-text" to="/my-payments" />
            <Stat label="Waiting for approval" value={formatMoney(pay.pending_total)} to="/my-payments" />
          </div>
        </>
      )}
    </div>
  );
}

/** Home dashboard: every number comes from GET /api/dashboard (real rows); "–" means no data yet. */
export default function DashboardPage() {
  const { user } = useAuth();
  const [d, setD] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { dashboardApi.get().then(setD).catch((e) => setError(errorMessage(e))); }, []);

  if (error) return <ErrorState message={error} onRetry={() => { setError(""); dashboardApi.get().then(setD).catch((e) => setError(errorMessage(e))); }} />;
  if (!d) return <Loading what="Loading dashboard" />;
  if (d.my_photos) return <WorkerHome d={d} />;

  const isManager = user.role === ROLES.ADMIN || user.role === ROLES.PROJECT_MANAGER;
  const isEngineer = user.role === ROLES.SITE_ENGINEER;
  const q = d.review_queue;
  const ex = d.expense_approvals;
  return (
    <div>
      <div className="page-header">
        <div>
          <h1>Dashboard</h1>
          <p className="muted small">Live figures from the database. “–” means there is no data yet, never zero.</p>
        </div>
        <div className="header-actions">
          {isEngineer && <Link to="/finance?tab=add" className="btn btn-light">Add expense</Link>}
          <Link to="/reports" className="btn btn-light">Reports</Link>
          <Link to="/upload" className="btn">Upload photos</Link>
        </div>
      </div>
      <div className="stats">
        <Stat label="Projects" value={d.projects.total} to="/projects" />
        <Stat label="Active projects" value={d.projects.active} to="/projects" />
        <Stat label="Photos waiting for review" value={q.total} to="/reviews" tone={q.total ? "warn-text" : ""} />
        {d.authenticity_queue && (
          <Stat label="Authenticity flags to check" value={d.authenticity_queue.total} to="/review"
                tone={d.authenticity_queue.total ? "warn-text" : ""} />
        )}
        <Stat label="Rejected (flagged) photos" value={d.flagged_images.total}
              tone={d.flagged_images.total ? "danger-text" : ""} />
        <Stat label="Delayed stages" value={d.projects.delayed_stages}
              tone={d.projects.delayed_stages ? "danger-text" : ""} />
        {ex && (
          <Stat label={`Expenses to approve (${formatMoney(ex.amount)})`} value={ex.total} to="/finance?tab=approvals"
                tone={ex.total ? "warn-text" : ""} />
        )}
        {d.users && <Stat label="Users" value={d.users.total} to="/admin/users" />}
      </div>

      {d.users && (
        <p className="small muted">Users by role: {Object.entries(d.users.by_role).map(([r, n]) =>
          `${ROLE_NAMES[r] || r} ${n.active}${n.inactive ? ` (+${n.inactive} deactivated)` : ""}`).join(" · ")}</p>
      )}

      <h2>Progress: verified vs AI-estimated</h2>
      {d.projects.items.length === 0 && <p className="muted">No projects yet.</p>}
      <div className="card-grid">{d.projects.items.map((p) => <ProjectProgress key={p.id} p={p} />)}</div>

      {user.role === ROLES.ADMIN && d.projects.items.some((p) => p.finance) && (
        <ProjectSpendChart projects={d.projects.items} />
      )}

      {isEngineer && d.my_areas && (
        <div className="dash-columns">
          <section className="card">
            <h2>My areas</h2>
            {d.my_areas.length === 0 ? <p className="muted">No site areas in your projects yet.</p> : (
              <table className="table compact">
                <thead><tr><th>Area</th><th>Project</th><th>Current stage</th><th className="num">Verified</th></tr></thead>
                <tbody>
                  {d.my_areas.map((a) => (
                    <tr key={a.id}>
                      <td><Link to={`/areas/${a.id}/timeline`}>{a.name}</Link></td>
                      <td>{a.project.name}</td>
                      <td>{a.current_stage.label} <span className="muted small">{a.current_stage.status.replace("_", " ")}</span></td>
                      <td className="num">{num(a.verified_percent)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
          <section className="card">
            <h2>Recent uploads</h2>
            {d.recent_uploads.length === 0 ? <p className="muted">No photos uploaded yet.</p> : (
              <ul className="dash-list">
                {d.recent_uploads.map((it) => (
                  <PhotoRow key={it.image.id} it={it} to={`/reviews?image=${it.image.id}`}
                            extra={`${it.workflow.label} · by ${it.image.uploaded_by?.name || "?"}`} />
                ))}
              </ul>
            )}
          </section>
        </div>
      )}

      <div className="dash-columns">
        <section className="card">
          <h2>Review queue</h2>
          {q.total === 0 ? <p className="muted">Nothing waiting.</p> : (
            <>
              <p className="small">
                {Object.entries(q.counts_by_step).map(([k, v]) => `${STEP_LABELS[k] || k}: ${v}`).join(" · ")}
              </p>
              <ul className="dash-list">
                {q.oldest.map((it) => (
                  <PhotoRow key={it.image.id} it={it} to={`/reviews?image=${it.image.id}`}
                            extra={`${it.workflow.label} · by ${it.image.uploaded_by?.name || "?"}`} />
                ))}
              </ul>
              <Link to="/reviews" className="btn btn-light btn-sm">Open To Review</Link>
            </>
          )}
        </section>

        <section className="card">
          <h2>Flagged images</h2>
          {d.authenticity_queue && d.authenticity_queue.total > 0 && (
            <>
              <p className="small">Waiting for authenticity review: {Object.entries(d.authenticity_queue.by_verdict)
                .map(([k, v]) => `${VERDICTS[k] || k} ${v}`).join(" · ")}</p>
              <ul className="dash-list">
                {d.authenticity_queue.oldest.map((it) => (
                  <PhotoRow key={it.report.id} to="/review"
                            it={{ image: { ...it.image, stage_label: it.report.verdict_label || VERDICTS[it.report.verdict] || it.report.verdict }, project: it.project }}
                            extra={`Authenticity score ${Math.round((it.report.score ?? 0) * 100)}% · ${it.report.review_status}`} />
                ))}
              </ul>
            </>
          )}
          {d.flagged_images.total === 0 ? <p className="muted">No rejected photos.</p> : (
            <ul className="dash-list">
              {d.flagged_images.recent.map((it) => (
                <PhotoRow key={it.image.id} it={it} to={`/areas/${it.image.area_id}/images`}
                          extra={`Rejected${it.image.status_note ? `: ${it.image.status_note}` : ""}`} />
              ))}
            </ul>
          )}
        </section>
      </div>

      {isManager && d.recent_activity && (
        <section className="card">
          <h2>Recent activity</h2>
          {d.recent_activity.length === 0 ? <p className="muted">No activity yet.</p> : (
            <ul className="dash-activity">
              {d.recent_activity.map((a) => (
                <li key={a.id}>
                  <span className="muted small">{new Date(a.created_at).toLocaleString()}</span>{" "}
                  <strong>{a.actor.name}</strong> {ACTIONS[a.action] || a.action}
                  {a.project_name && <span className="muted"> · {a.project_name}</span>}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
