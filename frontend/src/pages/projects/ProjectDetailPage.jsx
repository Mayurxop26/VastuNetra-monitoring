import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { projectsApi } from "../../api";
import { errorMessage } from "../../api/client";
import { Alert, Badge } from "../../components/ui";
import { AREA_TYPE_LABELS, PROJECT_STATUS_LABELS, formatDate, formatINR } from "../../utils/format";
import AreaCard from "./AreaCard";
import { LevelLine } from "../../components/strata";
import AuditLogPanel from "../../components/AuditLogPanel";
import MembersPanel from "./MembersPanel";
import ProgressPanel from "./ProgressPanel";
import SchedulePanel from "./SchedulePanel";

const TABS = ["areas", "progress", "schedule", "members", "audit"];

export default function ProjectDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [project, setProject] = useState(null);
  const [error, setError] = useState("");
  const [params, setParams] = useSearchParams();
  const tab = TABS.includes(params.get("tab")) ? params.get("tab") : "areas";
  const setTab = (t) => setParams(t === "areas" ? {} : { tab: t }, { replace: true });
  const [newArea, setNewArea] = useState({ name: "", area_type: "room" });
  const [areaError, setAreaError] = useState("");

  const load = useCallback(async () => {
    try {
      setProject(await projectsApi.get(id));
      setError("");
    } catch (err) {
      setError(errorMessage(err));
    }
  }, [id]);

  useEffect(() => { load(); }, [load]);

  const addArea = async (e) => {
    e.preventDefault();
    setAreaError("");
    try {
      await projectsApi.addArea(id, newArea);
      setNewArea({ name: "", area_type: newArea.area_type });
      await load();
    } catch (err) {
      setAreaError(errorMessage(err));
    }
  };

  const cancelProject = async () => {
    if (!window.confirm("Cancel this project? It will be hidden from the list but its data is kept.")) return;
    try {
      await projectsApi.cancel(id);
      navigate("/projects");
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  if (error && !project) {
    return (
      <div>
        <Alert>{error}</Alert>
        <Link to="/projects" className="btn btn-light">Back to projects</Link>
      </div>
    );
  }
  if (!project) return <p className="muted">Loading…</p>;

  const perms = project.permissions;

  return (
    <div>
      <div className="page-header">
        <div>
          <Link to="/projects" className="small">← Projects</Link>
          <h1>{project.name} <Badge value={project.status} labels={PROJECT_STATUS_LABELS} /></h1>
        </div>
        <div className="header-actions">
          {project.status !== "cancelled" && (
            <Link to={`/upload?project=${id}`} className="btn">Upload photos</Link>
          )}
          {perms.can_manage && (
            <>
            <Link to={`/projects/${id}/edit`} className="btn btn-light">Edit</Link>
            {project.status !== "cancelled" && (
              <button className="btn btn-danger" onClick={cancelProject}>Cancel project</button>
            )}
            </>
          )}
        </div>
      </div>
      <Alert>{error}</Alert>

      <div className="card info-grid">
        <div><div className="muted small">Client</div>{project.client_name}</div>
        <div><div className="muted small">Location</div>{project.location}</div>
        <div><div className="muted small">Schedule</div>{formatDate(project.start_date)} – {formatDate(project.end_date)}</div>
        <div><div className="muted small">Budget</div>{formatINR(project.budget)}</div>
        <div><div className="muted small">Site position (GPS check)</div>
          {project.latitude != null ? `${project.latitude}, ${project.longitude} (±${project.site_radius_m} m)` : "Not set"}</div>
        <div className="info-progress">
          <LevelLine verified={project.verified_progress_percent} reported={project.progress_percent} showAi={false} />
          <div className="muted small">Verified: stages signed off by a PM or Admin. Reported: stage status set by the site team.
            The AI estimate from photos is on the Progress tab.</div>
        </div>
      </div>

      <div className="tabs" role="tablist">
        <button role="tab" aria-selected={tab === "areas"} className={tab === "areas" ? "tab active" : "tab"}
                onClick={() => setTab("areas")}>Areas &amp; stages ({project.area_count})</button>
        <button role="tab" aria-selected={tab === "progress"} className={tab === "progress" ? "tab active" : "tab"}
                onClick={() => setTab("progress")}>Progress</button>
        <button role="tab" aria-selected={tab === "schedule"} className={tab === "schedule" ? "tab active" : "tab"}
                onClick={() => setTab("schedule")}>
          Schedule{project.delayed_stage_count > 0 ? ` (⚠ ${project.delayed_stage_count})` : ""}
        </button>
        <button role="tab" aria-selected={tab === "members"} className={tab === "members" ? "tab active" : "tab"}
                onClick={() => setTab("members")}>Team ({project.member_count})</button>
        {perms.can_manage && (
          <button role="tab" aria-selected={tab === "audit"} className={tab === "audit" ? "tab active" : "tab"}
                  onClick={() => setTab("audit")}>Audit log</button>
        )}
      </div>

      {tab === "areas" && (
        <div>
          {perms.can_manage && (
            <form className="card add-area" onSubmit={addArea}>
              <input placeholder="Area name, e.g. Ground Floor – Bedroom 1" value={newArea.name}
                     onChange={(e) => setNewArea({ ...newArea, name: e.target.value })} required />
              <select value={newArea.area_type} aria-label="Area type"
                      onChange={(e) => setNewArea({ ...newArea, area_type: e.target.value })}>
                {Object.entries(AREA_TYPE_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
              <button className="btn">Add area</button>
              <Alert>{areaError}</Alert>
            </form>
          )}
          {project.areas.length === 0 && <div className="card muted center">No site areas yet.</div>}
          {project.areas.map((area) => (
            <AreaCard key={area.id} area={area} permissions={perms} onChanged={load} />
          ))}
        </div>
      )}

      {tab === "progress" && <ProgressPanel projectId={id} />}
      {tab === "schedule" && <SchedulePanel project={project} onChanged={load} />}
      {tab === "members" && <MembersPanel projectId={id} canManage={perms.can_manage} onChanged={load} />}
      {tab === "audit" && perms.can_manage && <AuditLogPanel projectId={id} />}
    </div>
  );
}
