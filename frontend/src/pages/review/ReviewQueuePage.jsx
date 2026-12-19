import { formatDateTime } from "../../utils/format";
import { useCallback, useEffect, useState } from "react";
import { authenticityApi } from "../../api";
import { errorMessage } from "../../api/client";
import AuthImage from "../../components/AuthImage";
import { ReviewActions, REVIEW_LABELS, VERDICT_LABELS, VerdictBadge } from "../../components/AuthenticityPanel";
import { Alert, Pagination } from "../../components/ui";
import { ImageModal } from "../images/AreaGalleryPage";

/** Photos whose authenticity check needs a person (Admin / Project Manager). */
export default function ReviewQueuePage() {
  const [filters, setFilters] = useState({ verdict: "", status: "pending" });
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState(null);

  const load = useCallback(() => {
    const params = { page, per_page: 20, status: filters.status };
    if (filters.verdict) params.verdict = filters.verdict;
    authenticityApi.queue(params).then(setData).catch((e) => setError(errorMessage(e)));
  }, [filters, page]);
  useEffect(() => { load(); }, [load]);

  const set = (key) => (e) => { setPage(1); setFilters({ ...filters, [key]: e.target.value }); };

  return (
    <div>
      <div className="page-header">
        <h1>Photo review queue</h1>
      </div>
      <p className="muted">Photos where the automatic authenticity checks found something, or could not decide.
        The checks only point at evidence – you make the decision.</p>
      <div className="filters">
        <select value={filters.status} onChange={set("status")} aria-label="Review status">
          {["pending", "approved", "rejected"].map((s) => <option key={s} value={s}>{REVIEW_LABELS[s]}</option>)}
        </select>
        <select value={filters.verdict} onChange={set("verdict")} aria-label="Verdict">
          <option value="">All verdicts</option>
          {["likely_manipulated", "suspicious", "inconclusive"].map((v) => <option key={v} value={v}>{VERDICT_LABELS[v]}</option>)}
        </select>
      </div>
      <Alert>{error}</Alert>
      {data && data.items.length === 0 && <div className="card muted center">Nothing to review.</div>}
      {data?.items.map(({ report, image, project }) => (
        <div key={report.id} className="card queue-item">
          <button className="gallery-item" onClick={() => setSelected(image.id)} aria-label={`Open photo ${image.id}`}>
            <AuthImage src={image.thumbnail_url} alt={`Photo ${image.id}`} className="gallery-thumb" />
          </button>
          <div className="queue-body">
            <div className="queue-title">
              <VerdictBadge badge={{ verdict: report.verdict, review_status: report.review_status }} />
              <span className="small">score {Math.round(report.score * 100)}%</span>
            </div>
            <div className="small">{project.name} · {image.area_name} · uploaded by {image.uploaded_by?.name}{" "}
              {image.uploaded_at && formatDateTime(image.uploaded_at)}</div>
            <ul className="small findings">
              {report.signals.filter((s) => s.status === "triggered" || s.status === "error").map((s) => (
                <li key={s.key}><strong>{s.label}:</strong> {s.explanation}</li>
              ))}
            </ul>
            {report.review_status === "pending" ? (
              <ReviewActions report={report} onDone={load} />
            ) : (
              <div className="small">{REVIEW_LABELS[report.review_status]}{report.review_note && ` – “${report.review_note}”`}</div>
            )}
          </div>
        </div>
      ))}
      {data && <Pagination page={data.page} pages={data.pages} onChange={setPage} />}
      {selected && <ImageModal imageId={selected} onClose={() => setSelected(null)} onChanged={load} />}
    </div>
  );
}
