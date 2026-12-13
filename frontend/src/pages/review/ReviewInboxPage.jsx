import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { workflowApi } from "../../api";
import { errorMessage } from "../../api/client";
import AuthImage from "../../components/AuthImage";
import { VerdictBadge } from "../../components/AuthenticityPanel";
import { WorkflowSteps } from "../../components/WorkflowPanel";
import { Alert, Pagination } from "../../components/ui";
import { ImageModal } from "../images/AreaGalleryPage";

const pct = (v) => (v === null || v === undefined ? "–" : `${Math.round(v * 100)}%`);

const STEP_TABS = [
  ["site_review", "Ready to review"],
  ["authenticity_review", "Authenticity review"],
  ["ai_analysis", "AI running"],
  ["authenticity_check", "Checking"],
  ["", "All open"],
];

/** Photos waiting for a decision, for Engineers, PMs and Admins. */
export default function ReviewInboxPage() {
  const [params, setParams] = useSearchParams();
  const [step, setStep] = useState("site_review");
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const selected = Number(params.get("image")) || null;

  const load = useCallback(() => {
    workflowApi.inbox({ step: step || undefined, page, per_page: 20 })
      .then(setData).catch((e) => setError(errorMessage(e)));
  }, [step, page]);
  useEffect(() => { load(); }, [load]);

  const open = (id) => setParams(id ? { image: String(id) } : {});
  const counts = data?.counts_by_step || {};
  const allOpen = Object.values(counts).reduce((a, b) => a + b, 0);

  return (
    <div>
      <div className="page-header"><h1>Photos to review</h1></div>
      <p className="muted">Approve or reject site photos, and update stage status from what they show. The AI suggestion
        is only a starting point – you decide.</p>
      <div className="tabs" role="tablist">
        {STEP_TABS.map(([key, label]) => (
          <button key={key || "all"} role="tab" aria-selected={step === key} className={step === key ? "tab active" : "tab"}
                  onClick={() => { setStep(key); setPage(1); }}>
            {label} ({key ? counts[key] || 0 : allOpen})
          </button>
        ))}
      </div>
      <Alert>{error}</Alert>
      {data && data.items.length === 0 && <div className="card muted center">Nothing here.</div>}
      {data?.items.map(({ image, workflow, project, ai_suggestion: s }) => (
        <div key={image.id} className="card queue-item">
          <button className="gallery-item" onClick={() => open(image.id)} aria-label={`Open photo ${image.id}`}>
            <AuthImage src={image.thumbnail_url} alt={`Photo ${image.id}`} className="gallery-thumb" />
          </button>
          <div className="queue-body">
            <div className="queue-title">
              <strong>{project.name} · {image.area_name}</strong>
              <VerdictBadge badge={workflow.authenticity} compact />
            </div>
            <div className="small">{image.stage_label} (uploader) · {image.uploaded_by?.name} ·{" "}
              {new Date(image.uploaded_at).toLocaleString("en-IN")}</div>
            <WorkflowSteps workflow={workflow} />
            {s?.available && (
              <div className="small">AI: {s.stage_label}, confidence {pct(s.confidence)}
                {s.needs_manual_review && <strong className="warn-text"> · Requires manual verification</strong>}
              </div>
            )}
            <button className="btn btn-sm" onClick={() => open(image.id)}>
              {workflow.step === "site_review" ? "Review" : "Open"}
            </button>
          </div>
        </div>
      ))}
      {data && <Pagination page={data.page} pages={data.pages} onChange={setPage} />}
      {selected && <ImageModal imageId={selected} onClose={() => open(null)} onChanged={load} />}
    </div>
  );
}
