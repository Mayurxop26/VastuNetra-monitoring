import { useState } from "react";
import { Link } from "react-router-dom";
import { projectsApi } from "../../api";
import { errorMessage } from "../../api/client";
import { Alert } from "../../components/ui";
import { StageChip, StageStrata } from "../../components/strata";
import { AREA_TYPE_LABELS, STAGE_STATUS_LABELS } from "../../utils/format";

/** One site area with its 8 stages, status controls and weight editor. */
export default function AreaCard({ area, permissions, onChanged }) {
  const [open, setOpen] = useState(false);
  const [editingWeights, setEditingWeights] = useState(false);
  const [weights, setWeights] = useState({});
  const [error, setError] = useState("");
  const [busyStage, setBusyStage] = useState(null);

  const weightTotal = Object.values(weights).reduce((sum, w) => sum + (Number(w) || 0), 0);

  const changeStatus = async (stage, status) => {
    setError("");
    setBusyStage(stage);
    try {
      await projectsApi.setStageStatus(area.id, stage, status);
      await onChanged();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusyStage(null);
    }
  };

  const startWeights = () => {
    setWeights(Object.fromEntries(area.stages.map((s) => [s.stage, s.weight_percent])));
    setEditingWeights(true);
  };

  const saveWeights = async () => {
    setError("");
    try {
      const payload = Object.fromEntries(Object.entries(weights).map(([k, v]) => [k, Number(v)]));
      await projectsApi.setWeights(area.id, payload);
      setEditingWeights(false);
      await onChanged();
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  const removeArea = async () => {
    if (!window.confirm(`Delete area "${area.name}" and its stage records?`)) return;
    try {
      await projectsApi.deleteArea(area.id);
      await onChanged();
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  const statusOptions = (stage) =>
    Object.entries(STAGE_STATUS_LABELS).map(([value, label]) => (
      <option key={value} value={value} disabled={value === "verified" && !permissions.can_verify_stages}>
        {label}
      </option>
    ));

  return (
    <div className="card area-card">
      <button className="area-head" onClick={() => setOpen((v) => !v)} aria-expanded={open}>
        <span className="area-title">
          <span className="area-name">{area.name}</span>
          <span className="muted small">{AREA_TYPE_LABELS[area.area_type]}
            {area.delayed_stage_count > 0 && <> · <span className="danger-text">{area.delayed_stage_count} delayed</span></>}</span>
        </span>
        <StageStrata stages={area.stages} label={area.name} />
        <span className="area-percent" title="Reported progress (stage status set by the site team)">
          {area.progress_percent == null ? "–" : `${area.progress_percent}%`}
        </span>
        <span className="chevron" aria-hidden="true">▼</span>
      </button>

      {open && (
        <div className="area-body">
          <Alert>{error}</Alert>
          <table className="stage-table">
            <thead>
              <tr><th>Stage</th><th>Weight</th><th>Status</th></tr>
            </thead>
            <tbody>
              {area.stages.map((s) => {
                const locked = s.status === "verified" && !permissions.can_verify_stages;
                return (
                  <tr key={s.stage}>
                    <td><StageChip stage={s.stage} label={s.label} /></td>
                    <td>
                      {editingWeights ? (
                        <input type="number" min="0" max="100" step="1" className="weight-input"
                               aria-label={`${s.label} weight`} value={weights[s.stage]}
                               onChange={(e) => setWeights({ ...weights, [s.stage]: e.target.value })} />
                      ) : `${s.weight_percent}%`}
                    </td>
                    <td>
                      {permissions.can_update_stages && !locked ? (
                        <select value={s.status} disabled={busyStage === s.stage}
                                aria-label={`${s.label} status`} className={`stage-select stage-${s.status}`}
                                onChange={(e) => changeStatus(s.stage, e.target.value)}>
                          {statusOptions(s)}
                        </select>
                      ) : (
                        <span className={`badge badge-${s.status}`}>{STAGE_STATUS_LABELS[s.status]}</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>

          <div className="area-actions">
            <Link to={`/areas/${area.id}/images`} className="btn btn-sm btn-light">Photo history</Link>
            <Link to={`/areas/${area.id}/timeline`} className="btn btn-sm btn-light">Timeline</Link>
            <Link to={`/upload?project=${area.project_id}&area=${area.id}`} className="btn btn-sm">Upload photos</Link>
          </div>
          {permissions.can_manage && (
            <div className="area-actions">
              {editingWeights ? (
                <>
                  <span className={weightTotal === 100 ? "ok" : "field-error"}>Total: {weightTotal}% (must be 100)</span>
                  <button className="btn btn-sm" disabled={weightTotal !== 100} onClick={saveWeights}>Save weights</button>
                  <button className="btn btn-sm btn-light" onClick={() => setEditingWeights(false)}>Cancel</button>
                </>
              ) : (
                <>
                  <button className="btn btn-sm btn-light" onClick={startWeights}>Edit weights</button>
                  <button className="btn btn-sm btn-danger" onClick={removeArea}>Delete area</button>
                </>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
