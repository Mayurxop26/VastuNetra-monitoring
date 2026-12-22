import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { imagesApi, projectsApi } from "../../api";
import { errorDetails, errorMessage } from "../../api/client";
import AuthImage from "../../components/AuthImage";
import DropZone from "../../components/DropZone";
import { Alert } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import { DEFAULT_RULES } from "../../utils/imageCheck";
import { ROLES } from "../../utils/roles";

/** Choose project -> area -> stage, then upload a current photo (and optionally a previous one). */
export default function UploadPage() {
  const { user } = useAuth();
  const isWorker = user.role === ROLES.WORKER;
  const [params, setParams] = useSearchParams();
  const projectId = params.get("project") || "";
  const areaId = params.get("area") || "";

  const [rules, setRules] = useState(DEFAULT_RULES);
  const [meta, setMeta] = useState(null);
  const [projects, setProjects] = useState([]);
  const [project, setProject] = useState(null);
  const [baseline, setBaseline] = useState(null);
  const [stage, setStage] = useState("");
  const [previousStage, setPreviousStage] = useState("");
  const [current, setCurrent] = useState(null);
  const [previous, setPrevious] = useState(null);
  const [showPrevious, setShowPrevious] = useState(!isWorker);
  const [progress, setProgress] = useState(null);
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] = useState({});
  const [result, setResult] = useState(null);

  useEffect(() => {
    imagesApi.rules().then(setRules).catch(() => {});
    projectsApi.meta().then(setMeta).catch(() => {});
    projectsApi.list({ per_page: 100 }).then((d) => setProjects(d.items)).catch((e) => setError(errorMessage(e)));
  }, []);

  useEffect(() => {
    setProject(null);
    if (!projectId) return;
    projectsApi.get(projectId).then(setProject).catch((e) => setError(errorMessage(e)));
  }, [projectId]);

  useEffect(() => {
    setBaseline(null);
    if (!areaId) return;
    imagesApi.baseline(areaId).then(setBaseline).catch(() => {});
  }, [areaId, result]);

  const choose = (key, value) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value); else next.delete(key);
    if (key === "project") next.delete("area");
    setParams(next, { replace: true });
    setResult(null);
  };

  const canSubmit = projectId && areaId && stage && current && progress === null;

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setFieldErrors({});
    setResult(null);
    setProgress(0);
    try {
      const data = await imagesApi.upload(
        areaId,
        { stage, previousStage: previous ? previousStage || stage : null, current, previous },
        setProgress
      );
      setResult(data);
      setCurrent(null);
      setPrevious(null);
    } catch (err) {
      setError(errorMessage(err));
      setFieldErrors(errorDetails(err));
    } finally {
      setProgress(null);
    }
  };

  const stages = meta?.stages || [];
  const fieldError = (name) => (fieldErrors[name] ? [].concat(fieldErrors[name]).join(" ") : "");

  return (
    <div className={isWorker ? "upload-page worker-upload" : "upload-page"}>
      <h1 className={isWorker ? "worker-title" : ""}>Upload photos</h1>

      <form onSubmit={submit} className="card upload-form">
        <div className="upload-selects">
          <label>
            1. Project
            <select value={projectId} onChange={(e) => choose("project", e.target.value)}>
              <option value="">Choose project…</option>
              {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </label>
          <label>
            2. Area
            <select value={areaId} onChange={(e) => choose("area", e.target.value)} disabled={!project}>
              <option value="">Choose area…</option>
              {project?.areas.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select>
          </label>
          <label>
            3. Stage shown in the photo
            <select value={stage} onChange={(e) => setStage(e.target.value)}>
              <option value="">Choose stage…</option>
              {stages.map((s) => <option key={s.stage} value={s.stage}>{s.label}</option>)}
            </select>
          </label>
        </div>
        {project && project.areas.length === 0 && (
          <Alert>This project has no areas yet. Ask the Project Manager to add one.</Alert>
        )}
        {fieldError("stage") && <div className="field-error">{fieldError("stage")}</div>}

        {areaId && baseline && (
          <div className="baseline muted small">
            {baseline.image ? (
              <>
                {baseline.image.thumbnail_url && (
                  <AuthImage src={baseline.image.thumbnail_url} alt="Baseline" className="baseline-thumb" />
                )}
                <span>
                  A single photo will be compared with the last approved photo
                  ({baseline.image.stage_label}, uploaded {new Date(baseline.image.uploaded_at).toLocaleDateString("en-IN")}).
                </span>
              </>
            ) : (
              <span>{baseline.reason} A single photo will be saved without a comparison.</span>
            )}
          </div>
        )}

        <div className={`dropzones ${showPrevious ? "dropzones-pair" : ""}`}>
          {showPrevious && (
            <div className="dropzone-col">
              <DropZone label="Previous photo (optional)" hint="Earlier photo of the same spot" file={previous}
                        onChange={setPrevious} rules={rules} error={fieldError("previous")} />
              {previous && (
                <label className="small">
                  Stage in previous photo
                  <select value={previousStage} onChange={(e) => setPreviousStage(e.target.value)}>
                    <option value="">Same as current</option>
                    {stages.map((s) => <option key={s.stage} value={s.stage}>{s.label}</option>)}
                  </select>
                </label>
              )}
            </div>
          )}
          {showPrevious && <span className="pair-arrow" aria-hidden="true">→</span>}
          <div className="dropzone-col">
            <DropZone label="Current photo" hint="Today's photo" file={current} onChange={setCurrent} rules={rules}
                      error={fieldError("current")} big={isWorker} />
          </div>
        </div>
        {!showPrevious && (
          <button type="button" className="link-button" onClick={() => setShowPrevious(true)}>
            Also add a previous photo
          </button>
        )}

        <Alert>{error}</Alert>
        <div className={isWorker ? "" : "form-actions form-actions-end"}>
          <button className={`btn ${isWorker ? "btn-big btn-block" : ""}`} disabled={!canSubmit}>
            {progress !== null ? `Uploading… ${progress ?? ""}%` : "Upload"}
          </button>
        </div>
        {rules.gps_required && (
          <p className="gps-note small">
            <b>Location needed.</b> Every photo must have GPS in it. Turn on location in your phone camera and upload
            the original photo – screenshots, downloaded images and WhatsApp copies have no location and are refused.
          </p>
        )}
        <div className="muted tiny">
          Allowed: {rules.allowed_extensions.join(", ")} · max {Math.round(rules.max_bytes / 1048576)} MB ·
          at least {rules.min_long_side}x{rules.min_short_side}
        </div>
      </form>

      {result && <UploadResult result={result} areaId={areaId} />}
    </div>
  );
}

function UploadResult({ result, areaId }) {
  return (
    <div className="card" role="status">
      <h2>Uploaded ✓</h2>
      <p>
        {result.images.length} photo{result.images.length > 1 ? "s" : ""} saved, waiting for analysis.{" "}
        {result.comparison
          ? `Paired for comparison (${result.paired_with === "latest_approved" ? "with the last approved photo" : "with your previous photo"}).`
          : result.comparison_reason}
      </p>
      {result.warnings.length > 0 && (
        <div className="alert alert-warning">
          <strong>Please note:</strong>
          <ul>{result.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
        </div>
      )}
      <Link to={`/areas/${areaId}/images`} className="btn btn-light">View photo history</Link>
    </div>
  );
}
