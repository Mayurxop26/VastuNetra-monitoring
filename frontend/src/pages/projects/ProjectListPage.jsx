import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { projectsApi } from "../../api";
import { errorMessage } from "../../api/client";
import { Alert, Badge, Pagination, ProgressBar } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import { PROJECT_STATUS_LABELS, formatDate } from "../../utils/format";
import { ROLES } from "../../utils/roles";

export default function ProjectListPage() {
  const { user } = useAuth();
  const isWorker = user.role === ROLES.WORKER;
  const canCreate = [ROLES.ADMIN, ROLES.PROJECT_MANAGER].includes(user.role);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    // Small delay so typing in the search box doesn't send a request per key.
    const t = setTimeout(() => {
      const params = { page, per_page: isWorker ? 50 : 9 };
      if (search) params.search = search;
      if (status) params.status = status;
      projectsApi.list(params).then(setData).catch((err) => setError(errorMessage(err)));
    }, 250);
    return () => clearTimeout(t);
  }, [search, status, page, isWorker]);

  if (isWorker) {
    return (
      <div>
        <h1 className="worker-title">My Projects</h1>
        <Alert>{error}</Alert>
        {data?.items.length === 0 && <p className="worker-empty">You are not assigned to any project yet.</p>}
        <div className="worker-list">
          {data?.items.map((p) => (
            <Link key={p.id} to={`/projects/${p.id}`} className="worker-card">
              <div className="worker-card-name">{p.name}</div>
              <div className="worker-card-loc">{p.location}</div>
              <ProgressBar value={p.progress_percent} />
            </Link>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div>
      <div className="page-header">
        <h1>Projects</h1>
        {canCreate && <Link to="/projects/new" className="btn">New project</Link>}
      </div>
      <div className="toolbar">
        <input placeholder="Search name, client or location" value={search}
               onChange={(e) => { setPage(1); setSearch(e.target.value); }} />
        <select value={status} onChange={(e) => { setPage(1); setStatus(e.target.value); }} aria-label="Filter by status">
          <option value="">All (except cancelled)</option>
          {Object.entries(PROJECT_STATUS_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        {data && <span className="muted">{data.total} projects</span>}
      </div>
      <Alert>{error}</Alert>
      {!data && !error && <p className="muted">Loading…</p>}
      {data?.items.length === 0 && (
        <div className="card center muted">
          {canCreate ? "No projects yet. Create the first one." : "You are not assigned to any project yet."}
        </div>
      )}
      <div className="card-grid">
        {data?.items.map((p) => (
          <Link key={p.id} to={`/projects/${p.id}`} className="card project-card">
            <div className="project-card-head">
              <h2>{p.name}</h2>
              <Badge value={p.status} labels={PROJECT_STATUS_LABELS} />
            </div>
            <div className="muted small">{p.client_name} · {p.location}</div>
            <ProgressBar value={p.progress_percent} label={`${p.name} progress`} />
            <div className="project-card-meta small">
              <span>{p.area_count} areas</span>
              <span>{formatDate(p.start_date)} – {formatDate(p.end_date)}</span>
            </div>
            <div className="muted tiny">Progress from manually reported stage status</div>
          </Link>
        ))}
      </div>
      {data && <Pagination page={data.page} pages={data.pages} onChange={setPage} />}
    </div>
  );
}
