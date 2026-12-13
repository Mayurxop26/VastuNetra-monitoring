import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { workflowApi } from "../../api";
import { errorMessage } from "../../api/client";
import AuthImage from "../../components/AuthImage";
import { VerdictBadge } from "../../components/AuthenticityPanel";
import { Alert } from "../../components/ui";
import { STAGE_STATUS_LABELS } from "../../utils/format";
import { ImageModal } from "./AreaGalleryPage";

const pct = (v) => (v === null || v === undefined ? "–" : `${Math.round(v * 100)}%`);
// "when" is already in site time without a zone: show it as written, never re-convert it
const showWhen = (when) => when.replace("T", " ");

/** Photos of one area in date order with stage, AI confidence and authenticity verdict. */
export default function AreaTimelinePage() {
  const { areaId } = useParams();
  const [order, setOrder] = useState("asc");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    workflowApi.timeline(areaId, order).then(setData).catch((e) => setError(errorMessage(e)));
  }, [areaId, order, tick]);

  return (
    <div>
      <div className="page-header">
        <div>
          {data && <Link to={`/projects/${data.area.project_id}`} className="small">← Project</Link>}
          <h1>{data ? `${data.area.name} – timeline` : "Timeline"}</h1>
        </div>
        <div className="header-actions">
          <select value={order} onChange={(e) => setOrder(e.target.value)} aria-label="Order">
            <option value="asc">Oldest first</option>
            <option value="desc">Newest first</option>
          </select>
          <Link to={`/areas/${areaId}/images`} className="btn btn-light">Photos &amp; comparisons</Link>
        </div>
      </div>
      <Alert>{error}</Alert>
      {data && <p className="small muted">{data.times}</p>}
      {data && data.items.length === 0 && <div className="card muted center">No photos yet.</div>}
      <ol className="timeline">
        {data?.items.map((e) => (e.type === "photo" ? (
          <li key={`p${e.image.id}`} className="tl-item">
            <div className="tl-when">{showWhen(e.when)}<div className="small muted">{e.when_source}</div></div>
            <div className="tl-card card">
              <button className="gallery-item tl-thumb" onClick={() => setSelected(e.image.id)}
                      aria-label={`Open photo ${e.image.id}`}>
                <AuthImage src={e.image.thumbnail_url} alt={`${e.image.stage_label} photo`} className="gallery-thumb" />
              </button>
              <div>
                <div><strong>{e.image.stage_label}</strong> <span className="small muted">(uploader's label)</span></div>
                <div className="small">
                  {e.workflow.ai.state === "done" ? (
                    <>AI: {e.workflow.ai.detected_stage_label || "no stage recognised"} · confidence {pct(e.workflow.ai.confidence)}
                      {e.workflow.ai.needs_manual_review && <strong className="warn-text"> · Requires manual verification</strong>}</>
                  ) : <span className="muted">AI: {e.workflow.steps[1].state_label}</span>}
                </div>
                <div className="tl-badges">
                  <VerdictBadge badge={e.workflow.authenticity} compact />
                  <span className={`badge step-badge step-${e.workflow.step}`}>{e.workflow.label}</span>
                </div>
                {e.image.status_note && <div className="small">Note: {e.image.status_note}</div>}
                <div className="small muted">by {e.image.uploaded_by?.name}</div>
              </div>
            </div>
          </li>
        ) : (
          <li key={`s${e.when}${e.stage}${e.status_after}`} className="tl-item tl-stage">
            <div className="tl-when">{showWhen(e.when)}</div>
            <div className="tl-event">
              <strong>{e.stage_label}</strong>: {STAGE_STATUS_LABELS[e.status_before]} → {STAGE_STATUS_LABELS[e.status_after]}
              <span className="small muted"> · {e.actor}{e.via === "photo_review" ? " (photo review)" : ""}</span>
            </div>
          </li>
        )))}
      </ol>
      {selected && <ImageModal imageId={selected} onClose={() => setSelected(null)} onChanged={() => setTick(tick + 1)} />}
    </div>
  );
}
