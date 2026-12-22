import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { analysisApi, imagesApi, projectsApi } from "../../api";
import { errorDetails, errorMessage } from "../../api/client";
import AnalysisPanel from "../../components/AnalysisPanel";
import AuthImage from "../../components/AuthImage";
import AuthenticityPanel from "../../components/AuthenticityPanel";
import ComparisonViewer from "../../components/ComparisonViewer";
import DropZone from "../../components/DropZone";
import { Alert } from "../../components/ui";
import { DEFAULT_RULES } from "../../utils/imageCheck";

export const POLL_MS = 3000;
/** How long a job may sit in the queue before we say the AI worker is probably not running. */
export const WORKER_HINT_AFTER_MS = 60000;
const ACTIVE = ["queued", "running"];
const pct = (v) => (v === null || v === undefined ? "–" : `${Math.round(v * 100)}%`);

/**
 * AI verification: upload today's photo of an area; it is compared with the area's latest approved photo from the
 * database (never a second uploaded file). One page shows the AI's stage suggestion with its confidence, the change
 * heatmap and the authenticity verdict of both photos. The photo goes through the normal upload (same checks, audit
 * log and review flow); every result comes from the AI worker.
 */
export default function AiVerificationPage() {
  const [params, setParams] = useSearchParams();
  const projectId = params.get("project") || "";
  const areaId = params.get("area") || "";

  const [rules, setRules] = useState(DEFAULT_RULES);
  const [meta, setMeta] = useState(null);
  const [projects, setProjects] = useState([]);
  const [project, setProject] = useState(null);
  const [stage, setStage] = useState("");
  const [baseline, setBaseline] = useState(null);
  const [current, setCurrent] = useState(null);
  const [progress, setProgress] = useState(null);
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] = useState({});
  const [upload, setUpload] = useState(null);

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
    imagesApi.baseline(areaId).then(setBaseline).catch((e) => setError(errorMessage(e)));
  }, [areaId]);

  const choose = (key, value) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value); else next.delete(key);
    if (key === "project") next.delete("area");
    setParams(next, { replace: true });
  };

  const stages = meta?.stages || [];
  const reference = baseline?.image || null;
  const missing = !projectId ? "Choose a project" : !areaId ? "Choose an area" : !baseline ? "Loading the reference photo"
    : !reference ? "This area needs an approved photo first" : !stage ? "Choose the stage"
    : !current ? "Add the current photo" : "";
  const busy = progress !== null;
  const fieldError = (name) => (fieldErrors[name] ? [].concat(fieldErrors[name]).join(" ") : "");

  const submit = async (e) => {
    e.preventDefault();
    if (missing || busy) return;
    setError("");
    setFieldErrors({});
    setProgress(0);
    try {
      // Only the current photo is sent; the server pairs it with the latest approved photo of the area.
      const data = await imagesApi.upload(areaId, { stage, current }, setProgress);
      setUpload(data);
    } catch (err) {
      setError(errorMessage(err));
      setFieldErrors(errorDetails(err));
    } finally {
      setProgress(null);
    }
  };

  const startOver = () => {
    setUpload(null);
    setCurrent(null);
    setError("");
  };

  if (upload) {
    return (
      <div className="ai-verify">
        <div className="page-header">
          <div>
            <h1>AI verification</h1>
            <p className="muted small">{project?.name} · {project?.areas.find((a) => String(a.id) === areaId)?.name}</p>
          </div>
          <div className="page-actions">
            <button type="button" className="btn btn-light" onClick={startOver}>Verify another photo</button>
            <Link to="/reviews" className="btn">Go to review</Link>
          </div>
        </div>
        <VerificationResult upload={upload} />
      </div>
    );
  }

  return (
    <div className="ai-verify">
      <h1>AI verification</h1>
      <p className="muted">
        Add today's photo of an area. It is compared with the last approved photo of that area, taken from the
        database. The AI suggests the construction stage with a confidence score, shows what changed, and checks
        whether each photo is genuine. A person still approves the result.
      </p>

      <form onSubmit={submit} className="card upload-form" noValidate>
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
            3. Stage in the current image
            <select value={stage} onChange={(e) => setStage(e.target.value)}>
              <option value="">Choose stage…</option>
              {stages.map((s) => <option key={s.stage} value={s.stage}>{s.label}</option>)}
            </select>
          </label>
        </div>
        {project && project.areas.length === 0 && (
          <Alert>This project has no areas yet. Add one on the project page first.</Alert>
        )}
        {fieldError("stage") && <div className="field-error">{fieldError("stage")}</div>}

        <div className="dropzones dropzones-pair">
          <div className="dropzone-col">
            <ReferencePhoto areaChosen={Boolean(areaId)} baseline={baseline} />
          </div>
          <span className="pair-arrow" aria-hidden="true">→</span>
          <div className="dropzone-col">
            <DropZone label="Current image" hint="Today's photo of the same spot" cameraOnly file={current}
                      onChange={setCurrent} rules={rules} error={fieldError("current")} />
          </div>
        </div>

        <Alert>{error}</Alert>
        <div className="form-actions">
          <span className="muted small">{missing && !busy ? `${missing} to continue.` : "Ready – the photo will be compared with the reference."}</span>
          <button className="btn" disabled={Boolean(missing) || busy}>
            {busy ? `Uploading… ${progress ?? ""}%` : "Run AI verification"}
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
          at least {rules.min_long_side}x{rules.min_short_side}. The photo is saved to the project like a normal
          upload; the same photo cannot be uploaded twice.
        </div>
      </form>
    </div>
  );
}

/** The "previous" side: the area's latest approved photo from the database, or why there is none. */
function ReferencePhoto({ areaChosen, baseline }) {
  const image = baseline?.image;
  return (
    <div className="reference-photo" aria-label="Previous image from the database">
      <div className="reference-photo-label">Previous image <span className="muted">· from the database</span></div>
      {!areaChosen ? (
        <p className="muted small">Choose an area to see the photo it will be compared with.</p>
      ) : !baseline ? (
        <p className="muted small">Loading the reference photo…</p>
      ) : !image ? (
        <p className="small">
          <b>No approved photo for this area yet.</b> Upload a first photo on the Upload page and approve it in Review;
          it then becomes the reference for AI verification.
        </p>
      ) : (
        <>
          {image.thumbnail_url && <AuthImage src={image.thumbnail_url} alt="Latest approved photo of this area" className="reference-photo-img" />}
          <p className="small">
            Latest approved photo · {image.stage_label} · uploaded {new Date(image.uploaded_at).toLocaleDateString("en-IN")}
          </p>
        </>
      )}
    </div>
  );
}

/** Live status and results for the uploaded photo and its reference. */
export function VerificationResult({ upload }) {
  const comparison = upload.comparison;
  const [state, setState] = useState(null);
  const [error, setError] = useState("");
  const [waitedLong, setWaitedLong] = useState(false);
  const [checks, setChecks] = useState(0); // counts finished status checks, so each one schedules the next
  const waitingSince = useRef(Date.now());

  const load = useCallback(() => {
    if (!comparison) return;
    analysisApi.forComparison(comparison.id)
      .then((d) => { setState(d); setError(""); })
      .catch((e) => setError(errorMessage(e)))
      .finally(() => setChecks((n) => n + 1));
  }, [comparison]);

  useEffect(() => { load(); }, [load]);

  const jobStatus = state?.job?.status;
  useEffect(() => {
    if (!state || !ACTIVE.includes(jobStatus)) return undefined;
    const t = setTimeout(() => {
      if (jobStatus === "queued" && Date.now() - waitingSince.current >= WORKER_HINT_AFTER_MS) setWaitedLong(true);
      load();
    }, POLL_MS);
    return () => clearTimeout(t);
  }, [checks, state, jobStatus, load]);
  useEffect(() => { if (jobStatus !== "queued") setWaitedLong(false); }, [jobStatus]);

  if (!comparison) {
    return <Alert>The photos were saved, but no comparison was made: {upload.comparison_reason}</Alert>;
  }

  const result = state?.result;
  const steps = [
    { key: "upload", label: "Photos uploaded", state: "done" },
    {
      key: "ai",
      label: !state ? "Checking status…" : !state.job ? "AI analysis not started"
        : jobStatus === "queued" ? "Waiting for the AI worker…" : jobStatus === "running" ? "AI is analysing…"
        : jobStatus === "completed" ? "AI analysis done" : "AI analysis failed",
      state: jobStatus === "completed" ? "done" : jobStatus === "failed" ? "failed" : "active",
    },
  ];

  return (
    <div className="ai-verify-result">
      <ol className="verify-steps" aria-label="Verification status">
        {steps.map((s) => (
          <li key={s.key} className={`verify-step verify-step-${s.state}`}>
            <span className="verify-dot" aria-hidden="true">{s.state === "done" ? "✓" : s.state === "failed" ? "!" : ""}</span>
            {s.label}
          </li>
        ))}
      </ol>
      {upload.warnings?.length > 0 && (
        <div className="alert alert-warning">
          <strong>Please note:</strong>
          <ul>{upload.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
        </div>
      )}
      <Alert>{error}</Alert>
      {waitedLong && (
        <div className="alert alert-warning" role="alert">
          Still waiting after a minute. If the AI worker is not running, start it in a new PowerShell window with{" "}
          <code>cd backend; flask ai-worker</code>. If it has just started, loading the AI models takes 2–3 minutes.
          This page updates by itself when the result is ready.
        </div>
      )}

      {result && (
        <div className="stats stats-money verify-summary">
          <div className="stat card">
            <div className="stat-value">{result.detected_stage_label || "Not recognised"}</div>
            <div className="stat-label">AI-detected stage (previous: {result.previous_detected_stage_label || "not recognised"})</div>
          </div>
          <div className="stat card">
            <div className={`stat-value ${result.needs_manual_review ? "warn-text" : "ok-text"}`}>{pct(result.confidence)}</div>
            <div className="stat-label">Confidence (threshold {pct(result.confidence_threshold)})</div>
          </div>
          <div className="stat card">
            <div className="stat-value">{result.progress_estimate != null ? `${result.progress_estimate}%` : "–"}</div>
            <div className="stat-label">AI progress estimate for this area</div>
          </div>
        </div>
      )}

      <section className="card">
        <h2 className="card-title">AI analysis</h2>
        <AnalysisPanel comparisonId={comparison.id} canStart />
      </section>

      {result && (
        <section className="card">
          <h2 className="card-title">Before / after</h2>
          <ComparisonViewer key={result.id} comparison={comparison} />
        </section>
      )}

      <div className="verify-auth">
        <section className="card">
          <h2 className="card-title">Previous image (from the database)</h2>
          <AuthenticityPanel imageId={comparison.previous_image.id} />
        </section>
        <section className="card">
          <h2 className="card-title">Current image</h2>
          <AuthenticityPanel imageId={comparison.current_image.id} />
        </section>
      </div>
    </div>
  );
}
