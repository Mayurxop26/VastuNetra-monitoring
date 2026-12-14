import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { dashboardApi } from "../api";
import { errorMessage } from "../api/client";
import AuthImage from "../components/AuthImage";
import { Alert, ProgressBar } from "../components/ui";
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
  "user.updated": "edited a user's details",
};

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
  return (
    <div className="worker-home">
      <h1>Hello</h1>
      <div className="worker-actions">
        <Link to="/upload" className="btn btn-big">Upload photo</Link>
        <Link to="/my-submissions" className="btn btn-big btn-light">My photos</Link>
        <Link to="/my-payments" className="btn btn-big btn-light">My payments</Link>
      </div>
      <div className="stats">
        <Stat label="Waiting for review" value={m.waiting} />
        <Stat label="Approved" value={m.approved} tone="ok-text" />
        <Stat label="Rejected" value={m.rejected} tone={m.rejected ? "danger-text" : ""} />
      </div>
    </div>
  );
}

/** Home dashboard: every number comes from GET /api/dashboard (real rows); "–" means no data yet. */
export default function DashboardPage() {
  const { user } = useAuth();
  const [d, setD] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { dashboardApi.get().then(setD).catch((e) => setError(errorMessage(e))); }, []);

  if (error) return <Alert>{error}</Alert>;
  if (!d) return <p className="muted">Loading dashboard…</p>;
  if (d.my_photos) return <WorkerHome d={d} />;

  const isManager = user.role === ROLES.ADMIN || user.role === ROLES.PROJECT_MANAGER;
  const q = d.review_queue;
  return (
    <div>
      <h1>Dashboard</h1>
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
      </div>

      <h2>Progress: verified vs AI-estimated</h2>
      {d.projects.items.length === 0 && <p className="muted">No projects yet.</p>}
      <div className="card-grid">{d.projects.items.map((p) => <ProjectProgress key={p.id} p={p} />)}</div>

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
