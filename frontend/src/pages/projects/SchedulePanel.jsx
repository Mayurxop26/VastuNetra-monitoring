import { useState } from "react";
import { workflowApi } from "../../api";
import { errorMessage } from "../../api/client";
import { Alert } from "../../components/ui";
import { StageChip, StageStrata } from "../../components/strata";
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
      <td><StageChip stage={stage.stage} label={stage.label} /></td>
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
      <td className={DELAY_CLASS[stage.delay.state]}>{stage.delay.label}</td>
      {canManage && (
        <td>
          {editing ? (
            <>
              <button className="btn btn-sm" onClick={save}>Save</button>{" "}
              <button className="btn btn-sm btn-light" onClick={() => setEditing(false)}>Cancel</button>
              <Alert>{error}</Alert>
            </>
          ) : (
            <button className="link-btn" onClick={() => setEditing(true)}
                    aria-label={`Edit plan for ${stage.label}`}>Edit</button>
          )}
        </td>
      )}
    </tr>
  );
}

/** A stage is worth a row when it has dates, is under way, or is late. The rest fold away. */
const relevant = (s) => s.planned_start || s.planned_end || s.actual_start || s.actual_end
  || s.status !== "not_started" || s.delay.delayed;

function AreaSchedule({ area, canManage, onChanged }) {
  const [showAll, setShowAll] = useState(false);
  const shown = showAll ? area.stages : area.stages.filter(relevant);
  const hidden = area.stages.length - area.stages.filter(relevant).length;
  return (
    <section className="card schedule-card">
      <div className="schedule-head">
        <h3>{area.name}</h3>
        <StageStrata stages={area.stages} compact label={area.name} />
      </div>
      <div className="table-wrap">
        <table className="schedule">
          <colgroup>
            <col className="c-stage" /><col className="c-status" /><col className="c-date" /><col className="c-date" />
            <col className="c-date" /><col className="c-date" /><col />{canManage && <col className="c-edit" />}
          </colgroup>
          <thead>
            <tr><th>Stage</th><th>Status</th><th>Planned start</th><th>Planned end</th><th>Actual start</th>
              <th>Actual end</th><th>Schedule</th>{canManage && <th />}</tr>
          </thead>
          <tbody>
            {shown.map((s) => (
              <PlanRow key={s.stage} area={area} stage={s} canManage={canManage} onSaved={onChanged} />
            ))}
            {shown.length === 0 && (
              <tr><td colSpan={canManage ? 8 : 7} className="muted small">No stage has dates or has started yet.</td></tr>
            )}
          </tbody>
        </table>
      </div>
      {hidden > 0 && (
        <button className="link-btn schedule-more" onClick={() => setShowAll((v) => !v)} aria-expanded={showAll}>
          {showAll ? "Show only stages with dates" : `Show all ${area.stages.length} stages (${hidden} not planned or started)`}
        </button>
      )}
    </section>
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
        <AreaSchedule key={area.id} area={area} canManage={canManage} onChanged={onChanged} />
      ))}
    </div>
  );
}
