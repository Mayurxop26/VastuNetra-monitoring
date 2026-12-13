import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { imagesApi, projectsApi } from "../../api";
import { errorMessage } from "../../api/client";
import AnalysisPanel from "../../components/AnalysisPanel";
import AuthImage from "../../components/AuthImage";
import AuthenticityPanel, { VerdictBadge } from "../../components/AuthenticityPanel";
import ComparisonViewer from "../../components/ComparisonViewer";
import WorkflowPanel from "../../components/WorkflowPanel";
import { Alert, Badge, Pagination } from "../../components/ui";
import { IMAGE_STATUS_LABELS } from "../../utils/format";
import { formatBytes } from "../../utils/imageCheck";

/** Photo history of one site area, grouped by upload date, plus comparisons. */
export default function AreaGalleryPage() {
  const { areaId } = useParams();
  const [area, setArea] = useState(null);
  const [project, setProject] = useState(null);
  const [filters, setFilters] = useState({ stage: "", status: "" });
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [comparisons, setComparisons] = useState([]);
  const [selected, setSelected] = useState(null);
  const [viewer, setViewer] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    projectsApi.getArea(areaId)
      .then((a) => { setArea(a); return projectsApi.get(a.project_id); })
      .then(setProject)
      .catch((e) => setError(errorMessage(e)));
  }, [areaId]);

  const load = useCallback(() => {
    const params = { page, per_page: 24 };
    if (filters.stage) params.stage = filters.stage;
    if (filters.status) params.status = filters.status;
    imagesApi.list(areaId, params).then(setData).catch((e) => setError(errorMessage(e)));
    imagesApi.comparisons(areaId).then(setComparisons).catch(() => {});
  }, [areaId, filters, page]);

  useEffect(() => { load(); }, [load]);

  const groups = groupByDate(data?.items || []);
  const setFilter = (key) => (e) => { setPage(1); setFilters({ ...filters, [key]: e.target.value }); };

  if (error && !area) return <Alert>{error}</Alert>;

  return (
    <div>
      <div className="page-header">
        <div>
          {project && <Link to={`/projects/${project.id}`} className="small">← {project.name}</Link>}
          <h1>{area ? `${area.name} – photos` : "Photos"}</h1>
        </div>
        {area && (
          <div className="header-actions">
            <Link to={`/areas/${area.id}/timeline`} className="btn btn-light">Timeline</Link>
            <Link to={`/upload?project=${area.project_id}&area=${area.id}`} className="btn">Upload photos</Link>
          </div>
        )}
      </div>
      <Alert>{error}</Alert>

      <div className="toolbar">
        <select value={filters.stage} onChange={setFilter("stage")} aria-label="Filter by stage">
          <option value="">All stages</option>
          {area?.stages.map((s) => <option key={s.stage} value={s.stage}>{s.label}</option>)}
        </select>
        <select value={filters.status} onChange={setFilter("status")} aria-label="Filter by status">
          <option value="">All statuses</option>
          {Object.entries(IMAGE_STATUS_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        {data && <span className="muted">{data.total} photos</span>}
      </div>

      {data?.items.length === 0 && <div className="card center muted">No photos yet.</div>}
      {groups.map(([date, items]) => (
        <section key={date} className="gallery-group">
          <h2 className="gallery-date">{date}</h2>
          <div className="gallery-grid">
            {items.map((img) => (
              <button key={img.id} className="gallery-item" onClick={() => setSelected(img.id)}
                      aria-label={`Open photo ${img.id}`}>
                <AuthImage src={img.thumbnail_url} alt={`${img.stage_label} photo`} className="gallery-thumb" />
                <div className="gallery-caption">
                  <span>{img.stage_label}</span>
                  <Badge value={img.status} labels={IMAGE_STATUS_LABELS} />
                </div>
                {img.authenticity?.verdict && img.authenticity.verdict !== "authentic" && (
                  <VerdictBadge badge={img.authenticity} compact />
                )}
              </button>
            ))}
          </div>
        </section>
      ))}
      {data && <Pagination page={data.page} pages={data.pages} onChange={setPage} />}

      {comparisons.length > 0 && (
        <section>
          <h2>Comparisons (previous → current)</h2>
          {comparisons.map((c) => (
            <div key={c.id} className="card comparison">
              <button className="gallery-item" onClick={() => setSelected(c.previous_image.id)}>
                <AuthImage src={c.previous_image.thumbnail_url} alt="Previous" className="gallery-thumb" />
                <div className="small">Previous · {c.previous_image.stage_label}</div>
              </button>
              <div className="comparison-arrow">→</div>
              <button className="gallery-item" onClick={() => setSelected(c.current_image.id)}>
                <AuthImage src={c.current_image.thumbnail_url} alt="Current" className="gallery-thumb" />
                <div className="small">Current · {c.current_image.stage_label}</div>
              </button>
              <AnalysisPanel comparisonId={c.id} canStart={Boolean(project?.permissions?.can_update_stages)} />
              <button className="btn btn-light btn-sm viewer-toggle" aria-expanded={viewer === c.id}
                      onClick={() => setViewer(viewer === c.id ? null : c.id)}>
                {viewer === c.id ? "Close viewer" : "Compare (slider / overlays)"}
              </button>
              {viewer === c.id && <ComparisonViewer comparison={c} />}
            </div>
          ))}
        </section>
      )}

      {selected && <ImageModal imageId={selected} onClose={() => setSelected(null)} onChanged={load} />}
    </div>
  );
}

function groupByDate(items) {
  const map = new Map();
  for (const img of items) {
    const key = new Date(img.uploaded_at).toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric" });
    if (!map.has(key)) map.set(key, []);
    map.get(key).push(img);
  }
  return [...map.entries()];
}

export function ImageModal({ imageId, onClose, onChanged }) {
  const [data, setData] = useState(null);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    imagesApi.get(imageId).then(setData).catch((e) => setError(errorMessage(e)));
  }, [imageId]);

  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const review = async (status) => {
    try {
      const image = await imagesApi.review(imageId, status, note);
      setData({ ...data, image });
      onChanged?.();
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  const img = data?.image;
  const exif = img?.exif || {};
  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" role="dialog" aria-modal="true" aria-label="Photo details" onClick={(e) => e.stopPropagation()}>
        <button className="modal-close" onClick={onClose} aria-label="Close">×</button>
        <Alert>{error}</Alert>
        {img && (
          <div className="modal-body">
            <AuthImage src={img.file_url} alt={`${img.stage_label} full size`} className="modal-image" />
            <div className="modal-info">
              <h2>{img.stage_label} <Badge value={img.status} labels={IMAGE_STATUS_LABELS} /></h2>
              {img.status_note && <p className="small">Note: {img.status_note}</p>}
              <dl className="meta-list">
                <dt>Uploaded</dt><dd>{new Date(img.uploaded_at).toLocaleString("en-IN")} by {img.uploaded_by?.name}</dd>
                <dt>Captured</dt><dd>{img.captured_at ? `${img.captured_at.replace("T", " ")}${exif.offset_time ? ` (${exif.offset_time})` : ""}` : "Unknown (no EXIF time)"}</dd>
                <dt>Camera</dt><dd>{img.camera || "Unknown"}</dd>
                <dt>Software</dt><dd>{img.software || "–"}</dd>
                <dt>GPS</dt>
                <dd>
                  {img.gps ? (
                    <a href={`https://www.openstreetmap.org/?mlat=${img.gps.latitude}&mlon=${img.gps.longitude}#map=18/${img.gps.latitude}/${img.gps.longitude}`}
                       target="_blank" rel="noreferrer">
                      {img.gps.latitude}, {img.gps.longitude}
                    </a>
                  ) : "Not available"}
                </dd>
                <dt>Size</dt><dd>{img.width}×{img.height} · {formatBytes(img.size_bytes)} · {img.mime_type}</dd>
                <dt>File</dt><dd className="break">{img.original_filename || "–"}</dd>
                <dt>SHA-256</dt><dd className="mono break">{img.sha256}</dd>
              </dl>
              {!img.has_exif && <div className="alert alert-warning small">No EXIF metadata in this photo.</div>}
              <AuthenticityPanel imageId={img.id} onChanged={() => {
                setError("");
                imagesApi.get(imageId).then(setData).catch(() => {});
                onChanged?.();
              }} />
              <WorkflowPanel imageId={img.id} onChanged={() => {
                setError("");
                imagesApi.get(imageId).then(setData).catch(() => {});
                onChanged?.();
              }} />
              {data.permissions.can_review && ["approved", "flagged"].includes(img.status) && (
                <div className="review-box">
                  <span className="small muted">Change the decision:</span>
                  <input placeholder="Note (optional)" value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} />
                  <button className="btn btn-sm" onClick={() => review("approved")} disabled={img.status === "approved"}>Approve</button>
                  <button className="btn btn-sm btn-danger" onClick={() => review("flagged")} disabled={img.status === "flagged"}>Flag</button>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
