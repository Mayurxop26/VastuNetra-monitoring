import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { workflowApi } from "../../api";
import { errorMessage } from "../../api/client";
import { Alert } from "../../components/ui";
import { LevelLine } from "../../components/strata";

export const LOW_CONFIDENCE_MESSAGE = "Requires manual verification";
const pct = (v) => (v === null || v === undefined ? "–" : `${Math.round(v * 100)}%`);
const num = (v) => (v === null || v === undefined ? "–" : `${v}%`);

function Figure({ title, value, note, kind, children }) {
  return (
    <div className={`reading reading-${kind}`}>
      <div className="reading-title"><span className={`key key-${kind}`} aria-hidden="true" />{title}</div>
      <div className="reading-value">{num(value)}</div>
      {note && <div className="small muted">{note}</div>}
      {children}
    </div>
  );
}

/** Module 6 roll-up: verified %, reported % and AI-estimated % shown side by side, never mixed. */
export default function ProgressPanel({ projectId }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    workflowApi.progress(projectId).then(setData).catch((e) => setError(errorMessage(e)));
  }, [projectId]);

  if (error) return <Alert>{error}</Alert>;
  if (!data) return <p className="muted">Loading progress…</p>;
  const p = data.project;
  const ai = p.ai_estimate;

  return (
    <div>
      <section className="card readings-card" aria-label="Project progress">
      <LevelLine verified={p.verified_percent} reported={p.reported_percent} ai={ai.percent}
                 aiConfidence={ai.lowest_confidence} aiNeedsReview={ai.needs_manual_review} size="lg" readings={false} />
      <div className="readings">
        <Figure kind="verified" title="Verified %" value={p.verified_percent} note="Stages signed off as verified by a PM/Admin." />
        <Figure kind="reported" title="Reported %" value={p.reported_percent} note="Stage status set by the site team." />
        <Figure kind="ai" title="AI-estimated %" value={ai.percent}
                note={`From photos · ${ai.areas_with_estimate} of ${ai.area_count} areas estimated` +
                      (ai.lowest_confidence != null ? ` · lowest confidence ${pct(ai.lowest_confidence)}` : "")}>
          {ai.needs_manual_review && (
            <div className="alert alert-warning small" role="note">
              <strong>{ai.message}</strong>
              <ul>{ai.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
            </div>
          )}
        </Figure>
      </div>
      </section>

      <div className="card table-wrap">
        <table>
          <thead>
            <tr><th>Area</th><th>Verified</th><th>Reported</th><th>AI estimate</th><th>Delays</th><th /></tr>
          </thead>
          <tbody>
            {data.areas.map((a) => (
              <tr key={a.id}>
                <td>{a.name}</td>
                <td className="num">{num(a.verified_percent)}</td>
                <td className="num">{num(a.reported_percent)}</td>
                <td>
                  {a.ai_estimate.percent != null ? (
                    <>
                      <strong>{num(a.ai_estimate.percent)}</strong>{" "}
                      <span className="small">({a.ai_estimate.detected_stage_label}, confidence {pct(a.ai_estimate.confidence)})</span>
                      {a.ai_estimate.needs_manual_review && (
                        <div className="small warn-text">{LOW_CONFIDENCE_MESSAGE}</div>
                      )}
                    </>
                  ) : <span className="small muted">Not estimated – {a.ai_estimate.reason}</span>}
                </td>
                <td>
                  {a.delayed_stages.length === 0 ? <span className="muted small">None</span> : (
                    <ul className="plain small">
                      {a.delayed_stages.map((d) => <li key={d.stage} className="warn-text">{d.stage_label}: {d.label}</li>)}
                    </ul>
                  )}
                </td>
                <td><Link className="btn btn-light btn-sm" to={`/areas/${a.id}/timeline`}>Timeline</Link></td>
              </tr>
            ))}
          </tbody>
        </table>
        {data.areas.length === 0 && <p className="muted center">No areas yet.</p>}
      </div>
      <details className="small muted formulas">
        <summary>How these figures are calculated</summary>
        <ul>{Object.entries(data.formulas).map(([k, v]) => <li key={k}><strong>{k}:</strong> {v}</li>)}</ul>
      </details>
    </div>
  );
}
