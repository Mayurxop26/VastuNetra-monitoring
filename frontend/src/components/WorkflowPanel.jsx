import { useCallback, useEffect, useState } from "react";
import { workflowApi } from "../api";
import { errorMessage } from "../api/client";
import { STAGE_STATUS_LABELS, formatDateTime } from "../utils/format";
import { Alert } from "./ui";

export const LOW_CONFIDENCE_MESSAGE = "Requires manual verification";
const pct = (v) => (v === null || v === undefined ? "–" : `${Math.round(v * 100)}%`);

const ACTION_LABELS = {
  "image.uploaded": "Uploaded",
  "analysis.completed": "AI analysis completed",
  "analysis.failed": "AI analysis failed",
  "authenticity.check_requested": "Authenticity re-check requested",
  "authenticity.report_created": "Authenticity check completed",
  "authenticity.review_approved": "Authenticity review: approved",
  "authenticity.review_rejected": "Authenticity review: rejected",
  "image.approved": "Photo approved",
  "image.flagged": "Photo rejected",
  "stage.status_changed": "Stage status changed",
};

/** Small step indicator: Uploaded → AI analysis → Authenticity → Site review. */
export function WorkflowSteps({ workflow }) {
  if (!workflow) return null;
  return (
    <ol className="steps" aria-label={`Workflow: ${workflow.label}`}>
      {workflow.steps.map((s, i) => (
        <li key={s.key} className={`step step-${s.state}`}>
          <span className="step-num" aria-hidden="true">{["done", "approved"].includes(s.state) ? "✓" : i + 1}</span>
          <span className="step-label">{s.label}</span>
          {s.state_label && <span className="step-state">{s.state_label}</span>}
        </li>
      ))}
    </ol>
  );
}

function describe(e) {
  const d = e.details || {};
  if (e.action === "stage.status_changed") {
    return `${d.stage}: ${STAGE_STATUS_LABELS[d.status_before] || d.status_before} → ${STAGE_STATUS_LABELS[d.status_after] || d.status_after}`;
  }
  if (e.action === "analysis.completed") {
    return `stage ${d.detected_stage || "not recognised"} · confidence ${pct(d.confidence)}${d.needs_manual_review ? ` · ${LOW_CONFIDENCE_MESSAGE}` : ""}`;
  }
  const parts = [];
  if (d.verdict) parts.push(`verdict: ${d.verdict.replace("_", " ")}`);
  if (d.note) parts.push(`“${d.note}”`);
  if (d.error) parts.push(d.error);
  return parts.join(" · ");
}

/** The photo's workflow (for everyone) plus the site review form (Engineer / PM / Admin). */
export default function WorkflowPanel({ imageId, onChanged }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [update, setUpdate] = useState({ stage: "", status: "" });
  const [busy, setBusy] = useState(false);
  const [showHistory, setShowHistory] = useState(false);

  const load = useCallback(() => {
    workflowApi.forImage(imageId).then((d) => {
      setData(d);
      const s = d.ai_suggestion;
      if (s?.available && s.suggested_status) setUpdate({ stage: s.stage, status: s.suggested_status });
    }).catch((e) => setError(errorMessage(e)));
  }, [imageId]);
  useEffect(() => { load(); }, [load]);

  if (!data) return error ? <Alert>{error}</Alert> : <div className="muted small">Loading workflow…</div>;
  const { workflow, ai_suggestion: suggestion, permissions, stages, history } = data;
  const open = !["approved", "rejected"].includes(workflow.step);

  const submit = async (decision) => {
    setError("");
    if (decision === "rejected" && !note.trim()) {
      setError("Please write why the photo is rejected.");
      return;
    }
    setBusy(true);
    try {
      const stageUpdate = decision === "approved" && update.stage && update.status ? update : null;
      await workflowApi.review(imageId, { decision, note, stageUpdate });
      setNote("");
      load();
      onChanged?.();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const currentStatus = stages?.find((s) => s.stage === update.stage)?.status;
  return (
    <section className="workflow" aria-label="Photo workflow">
      <h3>Workflow · <span className="muted">{workflow.label}</span></h3>
      <WorkflowSteps workflow={workflow} />

      {permissions.can_review && open && (
        <div className="site-review">
          <h4>Site review</h4>
          {suggestion?.available ? (
            <div className={suggestion.needs_manual_review ? "alert alert-warning small" : "suggestion small"}>
              <strong>AI suggestion</strong> (confidence {pct(suggestion.confidence)}): {suggestion.explanation}
              {suggestion.needs_manual_review && <div><strong>{LOW_CONFIDENCE_MESSAGE}</strong></div>}
              {!suggestion.matches_declared_stage && (
                <div>The uploader labelled this photo as a different stage – check which is right.</div>
              )}
            </div>
          ) : (
            <div className="muted small">No AI suggestion: {suggestion?.reason}</div>
          )}
          <div className="stage-update">
            <label>
              Update stage (optional)
              <select value={update.stage} aria-label="Stage to update"
                      onChange={(e) => setUpdate({ stage: e.target.value, status: "" })}>
                <option value="">No stage change</option>
                {stages.map((s) => (
                  <option key={s.stage} value={s.stage}>{s.label} (now: {STAGE_STATUS_LABELS[s.status]})</option>
                ))}
              </select>
            </label>
            {update.stage && (
              <label>
                New status
                <select value={update.status} aria-label="New stage status"
                        onChange={(e) => setUpdate({ ...update, status: e.target.value })}>
                  <option value="">Choose…</option>
                  {Object.entries(STAGE_STATUS_LABELS).map(([k, v]) => (
                    <option key={k} value={k} disabled={k === currentStatus || (k === "verified" && !permissions.can_verify_stages)}>
                      {v}{k === "verified" && !permissions.can_verify_stages ? " (PM/Admin only)" : ""}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
          <input placeholder="Note (required to reject)" value={note} maxLength={500} aria-label="Site review note"
                 onChange={(e) => setNote(e.target.value)} />
          <div className="review-actions">
            <button className="btn btn-sm" disabled={busy || !workflow.can_approve} onClick={() => submit("approved")}>
              Approve{update.stage && update.status ? " and update stage" : ""}
            </button>
            <button className="btn btn-sm btn-danger" disabled={busy} onClick={() => submit("rejected")}>Reject</button>
          </div>
          {!workflow.can_approve && (
            <p className="small muted">Approval is possible after the authenticity review (Admin/PM).</p>
          )}
        </div>
      )}
      <Alert>{error}</Alert>

      <button className="btn btn-light btn-sm" onClick={() => setShowHistory(!showHistory)} aria-expanded={showHistory}>
        {showHistory ? "Hide history" : `History (${history.length})`}
      </button>
      {showHistory && (
        <ol className="history">
          {history.map((e) => (
            <li key={e.id}>
              <span className="small muted">{formatDateTime(e.created_at)}</span>{" "}
              <strong>{ACTION_LABELS[e.action] || e.action}</strong> – {e.actor.name}
              {describe(e) && <div className="small">{describe(e)}</div>}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
