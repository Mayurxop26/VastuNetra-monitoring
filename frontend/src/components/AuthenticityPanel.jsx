import { useCallback, useEffect, useState } from "react";
import { authenticityApi } from "../api";
import { errorMessage } from "../api/client";
import AuthImage from "./AuthImage";
import { Alert } from "./ui";

export const VERDICT_LABELS = {
  authentic: "Authentic – no signs of manipulation found",
  suspicious: "Suspicious",
  likely_manipulated: "Likely Manipulated",
  inconclusive: "Inconclusive – manual verification required",
};
export const REVIEW_LABELS = {
  not_required: "No review needed",
  pending: "Waiting for review",
  approved: "Approved by reviewer",
  rejected: "Rejected by reviewer",
  superseded: "Replaced by a newer check",
};
const STATUS_LABELS = { triggered: "Found", clear: "OK", not_applicable: "Not applicable", error: "Could not run" };
const pct = (v) => (v === null || v === undefined ? "–" : `${Math.round(v * 100)}%`);

/** Small verdict pill used on thumbnails, comparisons and the review queue. */
export function VerdictBadge({ badge, compact = false }) {
  if (!badge) return null;
  if (!badge.verdict) {
    const text = { queued: "Checking…", running: "Checking…", failed: "Check failed", not_checked: "Not checked" };
    return <span className="badge badge-none">{text[badge.state] || badge.state}</span>;
  }
  const label = compact ? VERDICT_LABELS[badge.verdict].split(" –")[0] : VERDICT_LABELS[badge.verdict];
  return (
    <span className={`badge verdict-${badge.verdict}`} title={REVIEW_LABELS[badge.review_status] || ""}>
      {label}{badge.review_status === "rejected" ? " · rejected" : ""}
    </span>
  );
}

/** Approve / reject buttons for a report that is waiting for review (Admin / PM). */
export function ReviewActions({ report, onDone }) {
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const decide = async (decision) => {
    if (decision === "rejected" && !note.trim()) {
      setError("Please write why the photo is rejected.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const updated = await authenticityApi.review(report.id, decision, note);
      onDone?.(updated);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="review-actions">
      <input placeholder="Review note (required to reject)" value={note} maxLength={1000}
             onChange={(e) => setNote(e.target.value)} aria-label="Review note" />
      <button className="btn btn-sm" disabled={busy} onClick={() => decide("approved")}>Approve photo</button>
      <button className="btn btn-sm btn-danger" disabled={busy} onClick={() => decide("rejected")}>Reject photo</button>
      <Alert>{error}</Alert>
    </div>
  );
}

/** Authenticity report of one photo (shown in the photo modal). */
export default function AuthenticityPanel({ imageId, onChanged }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [showAll, setShowAll] = useState(false);
  const [view, setView] = useState(null); // "ela" | "copymove" | null

  const load = useCallback(() => {
    authenticityApi.forImage(imageId).then(setData).catch((e) => setError(errorMessage(e)));
  }, [imageId]);
  useEffect(() => { load(); }, [load]);

  const jobStatus = data?.job?.status;
  useEffect(() => {
    if (!["queued", "running"].includes(jobStatus)) return undefined;
    const t = setTimeout(load, 3000);
    return () => clearTimeout(t);
  }, [jobStatus, data, load]);

  if (error) return <Alert>{error}</Alert>;
  if (!data) return <div className="muted small">Loading authenticity check…</div>;
  const { report, job, permissions } = data;
  const busy = ["queued", "running"].includes(jobStatus);

  const rerun = async () => {
    try {
      await authenticityApi.rerun(imageId);
      load();
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  return (
    <section className="authenticity" aria-label="Authenticity check">
      <div className="authenticity-head">
        <h3>Authenticity</h3>
        {busy && <span className="badge badge-queued">Checking…</span>}
        {!report && !busy && job?.status === "failed" && <span className="badge badge-failed">Check failed</span>}
        {!report && !busy && !job && <span className="muted small">Not checked yet.</span>}
        {permissions.can_rerun && !busy && (
          <button className="btn btn-light btn-sm" onClick={rerun}>{report ? "Re-check" : "Run check"}</button>
        )}
      </div>
      {job?.status === "failed" && <Alert>{job.error} No report was saved.</Alert>}
      {report && (
        <>
          <div className={`verdict-box verdict-${report.verdict}`}>
            <strong>{VERDICT_LABELS[report.verdict]}</strong>
            {!report.details_hidden && <span> · authenticity score {pct(report.score)} · checks run {pct(report.coverage)}</span>}
            <div className="small">{REVIEW_LABELS[report.review_status]}
              {report.reviewed_by && <> by {report.reviewed_by.name}</>}
              {report.review_note && <> – “{report.review_note}”</>}
            </div>
            {report.needs_review && report.review_status === "pending" && (
              <div className="small"><strong>{report.message}</strong></div>
            )}
          </div>

          {report.details_hidden ? (
            <p className="muted small">A project manager reviews photos that need checking.</p>
          ) : (
            <>
              <ul className="signal-list">
                {report.signals
                  .filter((s) => showAll || s.status === "triggered" || s.status === "error")
                  .map((s) => (
                    <li key={s.key} className={`signal signal-${s.status}`}>
                      <span className="signal-status">{STATUS_LABELS[s.status]}</span>
                      <span className="signal-label">{s.label}</span>
                      {s.status === "triggered" && <span className="muted small"> (strength {pct(s.strength)}, weight {s.weight})</span>}
                      <div className="small">{s.explanation}</div>
                    </li>
                  ))}
                {!showAll && report.triggered.length === 0 && <li className="muted small">No check found a problem.</li>}
              </ul>
              <div className="authenticity-tools">
                <button className="btn btn-light btn-sm" onClick={() => setShowAll(!showAll)}>
                  {showAll ? "Show findings only" : `Show all ${report.signals.length} checks`}
                </button>
                {report.ela_url && (
                  <button className="btn btn-light btn-sm" aria-pressed={view === "ela"}
                          onClick={() => setView(view === "ela" ? null : "ela")}>ELA image</button>
                )}
                {report.copymove_url && (
                  <button className="btn btn-light btn-sm" aria-pressed={view === "copymove"}
                          onClick={() => setView(view === "copymove" ? null : "copymove")}>Cloned regions</button>
                )}
              </div>
              {view && (
                <AuthImage src={view === "ela" ? report.ela_url : report.copymove_url}
                           alt={view === "ela" ? "Error level analysis" : "Cloned regions"} className="forensic-image" />
              )}
              {view === "ela" && (
                <p className="small muted">Bright areas changed most when re-saved. Edges are always bright; look
                  for one patch that is much brighter or darker than similar surfaces.</p>
              )}
            </>
          )}
          {permissions.can_review && report.review_status === "pending" && (
            <ReviewActions report={report} onDone={() => { load(); onChanged?.(); }} />
          )}
        </>
      )}
    </section>
  );
}
