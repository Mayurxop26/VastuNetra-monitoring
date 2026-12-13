import { useState } from "react";
import { workflowApi } from "../../api";
import { errorMessage } from "../../api/client";
import { Alert } from "../../components/ui";
import { STAGE_STATUS_LABELS, formatDate } from "../../utils/format";

const DELAY_CLASS = { late_start: "delay-bad", overdue: "delay-bad", completed_late: "delay-warn",
                      completed_on_time: "delay-ok", on_track: "delay-ok", no_plan: "muted" };

function PlanRow({ area, stage, canManage, onSaved }) {
  const [editing, setEditing] = useState(false);
  const [plan, setPlan] = useState({ planned_start: stage.planned_start || "", planned_end: stage.planned_end || "" });
  const [error, setError] = useState("");

  const save = async () => {
    setError("");
    try {
      await workflowApi.setPlan(area.id, stage.stage, {
        planned_start: plan.planned_start || null, planned_end: plan.planned_end || null,
      });
      setEditing(false);
      onSaved();
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  return (
    <tr className={stage.delay.delayed ? "row-delayed" : undefined}>
      <td>{stage.label}</td>
      <td><span className={`badge badge-${stage.status}`}>{STAGE_STATUS_LABELS[stage.status]}</span></td>
      {editing ? (
        <>
          <td><input type="date" value={plan.planned_start} aria-label={`${stage.label} planned start`}
                     onChange={(e) => setPlan({ ...plan, planned_start: e.target.value })} /></td>
          <td><input type="date" value={plan.planned_end} aria-label={`${stage.label} planned end`}
                     onChange={(e) => setPlan({ ...plan, planned_end: e.target.value })} /></td>
        </>
      ) : (
        <>
          <td>{formatDate(stage.planned_start)}</td>
          <td>{formatDate(stage.planned_end)}</td>
        </>
      )}
      <td>{formatDate(stage.actual_start)}</td>
      <td>{formatDate(stage.actual_end)}</td>
      <td className={DELAY_CLASS[stage.delay.state]}>{stage.delay.delayed ? "⚠ " : ""}{stage.delay.label}</td>
      {canManage && (
        <td>
          {editing ? (
            <>
              <button className="btn btn-sm" onClick={save}>Save</button>{" "}
              <button className="btn btn-sm btn-light" onClick={() => setEditing(false)}>Cancel</button>
              <Alert>{error}</Alert>
            </>
          ) : (
            <button className="btn btn-sm btn-light" onClick={() => setEditing(true)}
                    aria-label={`Edit plan for ${stage.label}`}>Edit plan</button>
          )}
        </td>
      )}
    </tr>
  );
}

/** Planned vs actual dates per stage. Actual dates come from stage status changes. */
export default function SchedulePanel({ project, onChanged }) {
  const canManage = project.permissions.can_manage;
  const delayed = project.delayed_stage_count;
  return (
    <div>
      <p className="small muted">
        Planned dates are entered by the Project Manager. Actual start/finish are recorded automatically when a stage
        is set to "In progress" and "Completed". Stages without planned dates are never flagged.
      </p>
      {delayed > 0 && <div className="alert alert-warning">{delayed} delayed stage{delayed > 1 ? "s" : ""}.</div>}
      {project.areas.length === 0 && <div className="card muted center">No site areas yet.</div>}
      {project.areas.map((area) => (
        <div key={area.id} className="card table-wrap">
          <h3>{area.name}</h3>
          <table className="schedule">
            <thead>
              <tr><th>Stage</th><th>Status</th><th>Planned start</th><th>Planned end</th><th>Actual start</th>
                <th>Actual end</th><th>Schedule</th>{canManage && <th />}</tr>
            </thead>
            <tbody>
              {area.stages.map((s) => (
                <PlanRow key={s.stage} area={area} stage={s} canManage={canManage} onSaved={onChanged} />
              ))}
            </tbody>
          </table>
        </div>
      ))}
    </div>
  );
}
