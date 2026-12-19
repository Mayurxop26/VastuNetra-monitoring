import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { dashboardApi, projectsApi } from "../api";
import { errorMessage } from "../api/client";
import AuthImage from "../components/AuthImage";
import { ProjectSpendChart } from "../components/charts";
import { ErrorState, Loading } from "../components/states";
import { CameraIcon, PhotosIcon, RupeeIcon } from "../components/icons";
import { LevelLine, StageStrata } from "../components/strata";
import { formatMoney, formatDateTime } from "../utils/format";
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

/** The project's areas, each drawn as its eight stages (reported status, coloured by material). */
function AreaStrata({ projectId }) {
  const [areas, setAreas] = useState(null);
  useEffect(() => { projectsApi.get(projectId).then((p) => setAreas(p.areas)).catch(() => setAreas([])); }, [projectId]);
  if (!areas?.length) return null;
  return (
    <ul className="area-strata">
      {areas.map((a) => (
        <li key={a.id}>
          <Link to={`/projects/${projectId}`} className="area-strata-name">{a.name}</Link>
          <StageStrata stages={a.stages} compact label={a.name} />
          <span className="area-strata-pct">{a.progress_percent == null ? "–" : `${a.progress_percent}%`}</span>
        </li>
      ))}
    </ul>
  );
}

/** One row of the site register: the project, its three readings on one level line, and its money. */
function ProjectRow({ p }) {
  const ai = p.ai_estimate;
  return (
    <div className="register-row dash-project">
      <div className="register-name">
        <Link to={`/projects/${p.id}?tab=progress`}>{p.name}</Link>
        <span className={`badge badge-${p.status}`}>{p.status.replace("_", " ")}</span>
        {p.delayed_stage_count > 0 && <span className="small danger-text">{p.delayed_stage_count} delayed stage(s)</span>}
      </div>
      <div>
        <LevelLine verified={p.verified_percent} reported={p.reported_percent} ai={ai.percent}
                   aiConfidence={ai.lowest_confidence} aiNeedsReview={ai.needs_manual_review} />
        <div className="register-note">
          {ai.percent != null
            ? <>AI estimate covers {ai.areas_with_estimate} of {ai.area_count} areas</>
            : (ai.reasons[0] || "No AI estimate yet.")}
          {ai.needs_manual_review && ai.percent != null && <> · <strong className="warn-text">{ai.message}</strong></>}
        </div>
        <AreaStrata projectId={p.id} />
      </div>
      {p.finance ? <FinanceLine f={p.finance} projectId={p.id} /> : <div />}
    </div>
  );
}

function FinanceLine({ f, projectId }) {
  const [cls, label] = SPEND_BADGE[f.spend_vs_progress.status] || ["", ""];
  return (
    <div className="register-money dash-finance-line">
      <span className="muted small">Spent</span>
      <strong className={f.status === "over" ? "danger-text" : ""}>{formatMoney(f.spent)}</strong>
      <span className="small muted">of {formatMoney(f.budget)}{f.percent_used !== null && <> ({f.percent_used}%)</>}
        {Number(f.pending) > 0 && <> · {formatMoney(f.pending)} pending</>}</span>
      <span className={`badge ${cls}`} title={f.spend_vs_progress.explanation}>{label}</span>
      {f.alerts > 0 && <Link to={`/finance?tab=summary&project=${projectId}`} className="small danger-text">{f.alerts} budget alert(s)</Link>}
    </div>
  );
}

function PhotoRow({ it, to, extra, flag, showProject = true }) {
  return (
    <li className="dash-photo">
      <Link to={to}>
        <AuthImage src={it.image.thumbnail_url} alt={`${it.image.stage_label} photo`} className="dash-thumb" />
      </Link>
      <div>
        <div><strong>{it.image.stage_label}</strong> · {it.image.area_name}{showProject && it.project?.name && <> · {it.project.name}</>}</div>
        <div className="small muted">{extra}</div>
        {flag && <div className="small dash-flag"><span className={`badge badge-${flag.verdict}`}>{flag.label}</span> {flag.note}</div>}
      </div>
    </li>
  );
}

/** Consecutive audit events by the same person doing the same thing in the same minute become one line. */
function groupActivity(items) {
  const out = [];
  for (const a of items) {
    const minute = (a.created_at || "").slice(0, 16);
    const last = out[out.length - 1];
    if (last && last.actor.name === a.actor.name && last.action === a.action && last.minute === minute
        && last.project_name === a.project_name) last.count += 1;
    else out.push({ ...a, minute, count: 1 });
  }
  return out;
}

function WorkerHome({ d }) {
  const { user } = useAuth();
  const m = d.my_photos;
  const pay = d.my_payments;
  return (
    <div className="worker-home">
      <p className="worker-greet">Namaste</p>
      <h1 className="worker-title">{user.name?.split(" ")[0] || "Hello"}</h1>
      <div className="worker-actions">
        <Link to="/upload" className="btn btn-big btn-primary-big"><CameraIcon />Upload photo</Link>
        <Link to="/my-submissions" className="btn btn-big btn-light worker-home-extra"><PhotosIcon />My photos</Link>
        <Link to="/my-payments" className="btn btn-big btn-light worker-home-extra"><RupeeIcon />My payments</Link>
      </div>
      <h2>My photos</h2>
      <div className="worker-counts">
        <Stat label="Waiting for review" value={m.waiting} />
        <Stat label="Approved" value={m.approved} tone="ok-text" />
        <Stat label="Rejected" value={m.rejected} tone={m.rejected ? "danger-text" : ""} />
      </div>
      {pay && (
        <>
          <h2>My payments</h2>
          <div className="stats stats-money">
            <Stat label="Paid (approved)" value={formatMoney(pay.approved_total)} tone="ok-text" to="/my-payments" />
            <Stat label="Waiting for approval" value={formatMoney(pay.pending_total)} to="/my-payments" />
          </div>
        </>
      )}
    </div>
  );
}

/** One line of "Waiting for you": a count, what it is, and where to act on it. */
function InboxRow({ count, title, note, to, action, tone }) {
  const body = (
    <>
      <span className={`inbox-count ${count ? tone || "" : "zero"}`}>{count}</span>
      <span><span className="inbox-title">{title}</span>{note && <span className="small muted"><br />{note}</span>}</span>
      {to && count > 0 ? <span className="btn btn-light btn-sm" aria-hidden="true">{action}</span> : <span />}
    </>
  );
  return to && count > 0 ? <Link to={to} className="inbox-row">{body}</Link> : <div className="inbox-row">{body}</div>;
}

/** One list of photos that need a person: site review and authenticity review merged by photo. */
function PhotosWaiting({ q, auth, flagged, showProject }) {
  const flags = new Map((auth?.oldest || []).map((it) => [it.image.id, {
    verdict: it.report.verdict, label: it.report.verdict_label || VERDICTS[it.report.verdict] || it.report.verdict,
    note: `authenticity score ${Math.round((it.report.score ?? 0) * 100)}%`, it }]));
  const rows = q.oldest.map((it) => ({ it, flag: flags.get(it.image.id), to: `/reviews?image=${it.image.id}`,
    extra: `${it.workflow.label} · by ${it.image.uploaded_by?.name || "?"}` }));
  const inQueue = new Set(q.oldest.map((it) => it.image.id));
  for (const [id, f] of flags) {
    if (!inQueue.has(id)) rows.push({ it: f.it, flag: f, to: "/review", extra: "Waiting for authenticity review" });
  }
  return (
    <section className="card">
      <div className="section-head">
        <h2>Photos waiting</h2>
        {(q.total > 0 || auth?.total > 0) && <Link to="/reviews" className="link-btn">Open To review</Link>}
      </div>
      {q.total > 0 && (
        <p className="small muted">{Object.entries(q.counts_by_step).map(([k, v]) => `${STEP_LABELS[k] || k}: ${v}`).join(" · ")}
          {auth?.total > 0 && <> · authenticity flags: {Object.entries(auth.by_verdict)
            .map(([k, v]) => `${VERDICTS[k] || k} ${v}`).join(", ")}</>}</p>
      )}
      {rows.length === 0 ? <p className="muted">Nothing waiting.</p> : (
        <ul className="dash-list dash-list-grid">
          {rows.map((r) => <PhotoRow key={r.it.image.id} it={r.it} to={r.to} extra={r.extra} flag={r.flag} showProject={showProject} />)}
        </ul>
      )}
      {flagged.total > 0 && (
        <>
          <h3 className="dash-subhead">Rejected photos</h3>
          <ul className="dash-list dash-list-grid">
            {flagged.recent.map((it) => (
              <PhotoRow key={it.image.id} it={it} to={`/areas/${it.image.area_id}/images`} showProject={showProject}
                        extra={`Rejected${it.image.status_note ? `: ${it.image.status_note}` : ""}`} />
            ))}
          </ul>
        </>
      )}
    </section>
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
  const auth = d.authenticity_queue;
  const today = new Date().toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long" });
  const waitingTotal = q.total + (auth?.total || 0) + (ex?.total || 0);
  return (
    <div>
      <div className="page-header">
        <div>
          <h1>{isEngineer ? "Your site work" : "Your sites"}</h1>
          <p className="muted small">{today} · {d.projects.active} active of {d.projects.total} {d.projects.total === 1 ? "project" : "projects"}.
            Figures are live; “–” means no data yet, never zero.</p>
        </div>
        <div className="header-actions">
          {isEngineer && <Link to="/finance?tab=add" className="btn btn-light">Add expense</Link>}
          <Link to="/reports" className="btn btn-light">Reports</Link>
          <Link to="/upload" className="btn">Upload photos</Link>
        </div>
      </div>

      <div className="dash-columns dash-top">
        <section className="card">
          <h2>{waitingTotal ? "Waiting for you" : "Nothing is waiting for you"}</h2>
          <div className="inbox">
            <InboxRow count={q.total} title="Photos waiting for review" to="/reviews" action="Review"
                      tone="warn-text" note="Site review after AI analysis and the authenticity check" />
            {auth && (
              <InboxRow count={auth.total} title="Authenticity flags to check" to="/review" action="Check"
                        tone="warn-text" note="Photos the checks marked suspicious or likely edited" />
            )}
            {ex && (
              <InboxRow count={ex.total} title={`Expenses to approve (${formatMoney(ex.amount)})`} to="/finance?tab=approvals"
                        action="Approve" tone="warn-text" />
            )}
          </div>
        </section>
        <section className="card">
          <h2>Site health</h2>
          <div className="inbox">
            <InboxRow count={d.projects.delayed_stages} title="Delayed stages" tone="danger-text"
                      note="Started late, overdue, or finished after the planned date" />
            <InboxRow count={d.flagged_images.total} title="Rejected (flagged) photos" tone="danger-text"
                      note="Turned down at site or authenticity review" />
            {d.users && <InboxRow count={d.users.total} title="Users" to="/admin/users" action="Manage"
                      note={Object.entries(d.users.by_role).map(([r, n]) =>
                        `${ROLE_NAMES[r] || r} ${n.active}${n.inactive ? ` (+${n.inactive} deactivated)` : ""}`).join(" · ")} />}
          </div>
        </section>
      </div>

      <div className="register-head">
        <h2>Progress: verified, reported and AI-estimated</h2>
        <span className="small muted">Solid: verified by PM/Admin · hatched: reported by the site team · marker: AI estimate from photos</span>
      </div>
      {d.projects.items.length === 0
        ? <p className="muted">No projects yet.</p>
        : <div className="register">{d.projects.items.map((p) => <ProjectRow key={p.id} p={p} />)}</div>}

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

      <PhotosWaiting q={q} auth={d.authenticity_queue} flagged={d.flagged_images} showProject={d.projects.total > 1} />

      {isManager && d.recent_activity && (
        <section className="card">
          <h2>Recent activity</h2>
          {d.recent_activity.length === 0 ? <p className="muted">No activity yet.</p> : (
            <ul className="dash-activity">
              {groupActivity(d.recent_activity).map((a) => (
                <li key={a.id}>
                  <span className="muted small dash-when">{formatDateTime(a.created_at).replace(/ \d{4},/, ",")}</span>
                  <span><strong>{a.actor.name}</strong> {ACTIONS[a.action] || a.action}
                    {a.count > 1 && <span className="dash-times"> ×{a.count}</span>}
                    {d.projects.total > 1 && a.project_name && <span className="muted"> · {a.project_name}</span>}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
