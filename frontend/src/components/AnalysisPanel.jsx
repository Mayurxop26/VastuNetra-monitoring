import { useCallback, useEffect, useRef, useState } from "react";
import { analysisApi } from "../api";
import { errorMessage } from "../api/client";
import AuthImage from "./AuthImage";
import { Alert } from "./ui";

export const LOW_CONFIDENCE_MESSAGE = "Requires manual verification";
const POLL_MS = 3000;
const ACTIVE = ["queued", "running"];

const JOB_LABELS = {
  queued: "Waiting for the AI worker…",
  running: "Analysing…",
  completed: "Analysed",
  failed: "Analysis failed",
};

const COMPONENT_LABELS = {
  classification: "Stage prediction",
  view_agreement: "Views agree",
  previous_classification: "Previous photo prediction",
  alignment: "Photo alignment",
  image_quality: "Image quality",
  stage_consistency: "Stage order",
};

const pct = (v) => (v === null || v === undefined ? "–" : `${Math.round(v * 100)}%`);

/** AI analysis of one comparison: status (polled while running), start button and result. */
export default function AnalysisPanel({ comparisonId, canStart }) {
  const [state, setState] = useState(null);
  const [error, setError] = useState("");
  const [starting, setStarting] = useState(false);
  const [open, setOpen] = useState(false);
  const timer = useRef(null);

  const load = useCallback(() => {
    analysisApi
      .forComparison(comparisonId)
      .then((d) => { setState(d); setError(""); })
      .catch((e) => setError(errorMessage(e)));
  }, [comparisonId]);

  useEffect(() => { load(); }, [load]);

  const jobStatus = state?.job?.status;
  useEffect(() => {
    if (!ACTIVE.includes(jobStatus)) return undefined;
    timer.current = setTimeout(load, POLL_MS);
    return () => clearTimeout(timer.current);
  }, [jobStatus, state, load]);

  const start = async () => {
    setStarting(true);
    try {
      await analysisApi.start(comparisonId);
      load();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setStarting(false);
    }
  };

  if (!state) return error ? <Alert>{error}</Alert> : <div className="muted small">Loading analysis…</div>;

  const { job, result } = state;
  const busy = ACTIVE.includes(jobStatus);

  return (
    <div className="analysis">
      <div className="analysis-head">
        <span className={`badge badge-${jobStatus || "none"}`}>{job ? JOB_LABELS[job.status] : "Not analysed"}</span>
        {result && (
          <span className="small">
            AI stage: <strong>{result.detected_stage_label || "Not recognised"}</strong>
            {" · "}confidence <strong>{pct(result.confidence)}</strong>
          </span>
        )}
        {canStart && !busy && (
          <button className="btn btn-light btn-sm" onClick={start} disabled={starting}>
            {result ? "Re-run analysis" : "Run analysis"}
          </button>
        )}
        {result && (
          <button className="btn btn-light btn-sm" onClick={() => setOpen(!open)} aria-expanded={open}>
            {open ? "Hide details" : "Show details"}
          </button>
        )}
      </div>
      {job?.status === "failed" && <Alert>{job.error || "The analysis failed."} No result was saved.</Alert>}
      <Alert>{error}</Alert>
      {result?.warnings?.map((w) => <div key={w} className="alert alert-error small" role="alert">{w}</div>)}
      {result && result.needs_manual_review && (
        <div className="alert alert-warning review-banner" role="alert">
          <strong>{LOW_CONFIDENCE_MESSAGE}</strong>
          {result.reasons?.length > 0 && (
            <ul>{result.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
          )}
        </div>
      )}
      {result && open && <ResultDetails result={result} />}
    </div>
  );
}

export function ResultDetails({ result }) {
  const [heatmap, setHeatmap] = useState(true);
  const calc = result.progress_calculation;
  const cs = result.change_summary || {};
  return (
    <div className="analysis-details">
      <div className="analysis-grid">
        <div>
          <h4>Stage</h4>
          <p>
            Previous: <strong>{result.previous_detected_stage_label || "Not recognised"}</strong> → Current:{" "}
            <strong>{result.detected_stage_label || "Not recognised"}</strong>
          </p>
          <p>
            AI progress estimate: <strong>{result.progress_estimate ?? "–"}{result.progress_estimate != null && "%"}</strong>
            {result.progress_delta != null && <> ({result.progress_delta >= 0 ? "+" : ""}{result.progress_delta}%)</>}
          </p>
          <p className="muted small">
            AI estimate only – it does not change the stage statuses. Threshold {pct(result.confidence_threshold)}.
          </p>
          <h4>Confidence {pct(result.confidence)}</h4>
          <table className="table compact">
            <tbody>
              {Object.entries(result.confidence_components || {}).map(([k, v]) => (
                <tr key={k}>
                  <td>{COMPONENT_LABELS[k] || k}</td>
                  <td>
                    <div className="mini-bar"><div style={{ width: pct(v) }} /></div>
                  </td>
                  <td className="num">{pct(v)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div>
          <div className="heatmap-head">
            <h4>Change heatmap</h4>
            <label className="small">
              <input type="checkbox" checked={heatmap} onChange={(e) => setHeatmap(e.target.checked)} /> Show
            </label>
          </div>
          {heatmap && <AuthImage src={result.heatmap_url} alt="Change heatmap" className="heatmap" />}
          <p className="small muted">
            Similarity (SSIM) {cs.ssim_mean?.toFixed?.(2) ?? "–"} · changed area {pct(cs.changed_fraction)}
            {cs.alignment_success === false && <> · <strong>not aligned</strong>: {cs.alignment_reason}</>}
          </p>
          {cs.notes?.length > 0 && <ul className="small">{cs.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
        </div>
      </div>

      {calc?.current && (
        <>
          <h4>Progress calculation (current photo)</h4>
          <table className="table compact">
            <thead>
              <tr><th>Stage</th><th className="num">Weight</th><th>Inferred</th><th className="num">Factor</th><th className="num">Contribution</th></tr>
            </thead>
            <tbody>
              {calc.current.rows.map((row) => (
                <tr key={row.stage} className={row.stage === result.detected_stage ? "highlight" : ""}>
                  <td>{row.label}</td>
                  <td className="num">{row.weight}</td>
                  <td>{row.inferred_status.replace("_", " ")}</td>
                  <td className="num">{row.factor}</td>
                  <td className="num">{row.contribution}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="small"><code>{calc.current.formula}</code></p>
          <p className="small muted">{calc.rule}</p>
        </>
      )}

      {result.change_regions?.length > 0 && (
        <>
          <h4>Change regions ({result.change_regions.length})</h4>
          <ol className="small">
            {result.change_regions.map((r, i) => (
              <li key={i}>
                {pct(r.area_fraction)} of the image{r.dominant_surface && <> · mostly {r.dominant_surface}</>}
              </li>
            ))}
          </ol>
        </>
      )}
      <p className="small muted">
        Models: {result.model_versions?.segmentation?.model} · {result.model_versions?.classifier?.model}
      </p>
    </div>
  );
}
