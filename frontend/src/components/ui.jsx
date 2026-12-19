/** Small shared UI pieces. */

export function Alert({ kind = "error", children }) {
  if (!children) return null;
  return <div className={`alert alert-${kind}`} role={kind === "error" ? "alert" : "status"}>{children}</div>;
}

export function ProgressBar({ value, label }) {
  if (value === null || value === undefined) {
    return <div className="progress-empty muted small">No areas yet – progress not available</div>;
  }
  const pct = Math.max(0, Math.min(100, value));
  return (
    <div className="progress" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}
         aria-label={label || "Progress"}>
      <div className="progress-track"><div className="progress-fill" style={{ width: `${pct}%` }} /></div>
      <span className="progress-text">{pct}%</span>
    </div>
  );
}

export function Badge({ value, labels }) {
  return <span className={`badge badge-${value}`}>{labels?.[value] ?? value}</span>;
}

export function Pagination({ page, pages, onChange }) {
  if (!pages || pages <= 1) return null;
  return (
    <div className="pagination">
      <button className="btn btn-light btn-sm" disabled={page <= 1} onClick={() => onChange(page - 1)}>Previous</button>
      <span className="muted">Page {page} of {pages}</span>
      <button className="btn btn-light btn-sm" disabled={page >= pages} onClick={() => onChange(page + 1)}>Next</button>
    </div>
  );
}

export function FieldError({ errors, name }) {
  const msg = errors?.[name];
  if (!msg) return null;
  return <div className="field-error">{Array.isArray(msg) ? msg.join(" ") : String(msg)}</div>;
}
