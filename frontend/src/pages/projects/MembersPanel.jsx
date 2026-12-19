import { useCallback, useEffect, useState } from "react";
import { projectsApi } from "../../api";
import { errorMessage } from "../../api/client";
import { Alert } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import { ROLE_LABELS } from "../../utils/roles";

const RANK = { worker: 1, site_engineer: 2, project_manager: 3 };

export default function MembersPanel({ projectId, canManage, onChanged }) {
  const { user: me } = useAuth();
  const [members, setMembers] = useState([]);
  const [search, setSearch] = useState("");
  const [candidates, setCandidates] = useState([]);
  const [selected, setSelected] = useState("");
  const [projectRole, setProjectRole] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setMembers(await projectsApi.members(projectId));
    } catch (err) {
      setError(errorMessage(err));
    }
  }, [projectId]);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    if (!canManage) return;
    const t = setTimeout(() => {
      projectsApi.assignable(projectId, search || undefined).then(setCandidates).catch(() => setCandidates([]));
    }, 250);
    return () => clearTimeout(t);
  }, [projectId, search, canManage, members]);

  const candidate = candidates.find((c) => String(c.id) === selected);

  const add = async (e) => {
    e.preventDefault();
    if (!selected) return;
    setError("");
    try {
      await projectsApi.addMember(projectId, Number(selected), projectRole);
      setSelected("");
      setProjectRole("");
      await load();
      onChanged?.();
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  const remove = async (m) => {
    if (!window.confirm(`Remove ${m.user.name} from this project?`)) return;
    try {
      await projectsApi.removeMember(projectId, m.user_id);
      await load();
      onChanged?.();
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  return (
    <div className="card">
      <h2>Team</h2>
      <Alert>{error}</Alert>
      <div className="table-wrap">
      <table>
        <thead><tr><th>Name</th><th>Email</th><th>Project role</th><th /></tr></thead>
        <tbody>
          {members.map((m) => (
            <tr key={m.user_id}>
              <td>{m.user.name}</td>
              <td>{m.user.email}</td>
              <td>{ROLE_LABELS[m.project_role]}</td>
              <td>
                {canManage && m.user_id !== me.id && (
                  <button className="btn btn-sm btn-light" onClick={() => remove(m)}>Remove</button>
                )}
              </td>
            </tr>
          ))}
          {members.length === 0 && <tr><td colSpan={4} className="muted center">No members assigned yet.</td></tr>}
        </tbody>
      </table>
      </div>

      {canManage && (
        <form className="member-form" onSubmit={add}>
          <input placeholder="Search users to add" value={search} onChange={(e) => setSearch(e.target.value)} />
          <select value={selected} onChange={(e) => { setSelected(e.target.value); setProjectRole(""); }}
                  aria-label="User to add">
            <option value="">Select user…</option>
            {candidates.map((c) => (
              <option key={c.id} value={c.id}>{c.name} ({ROLE_LABELS[c.role]})</option>
            ))}
          </select>
          <select value={projectRole} onChange={(e) => setProjectRole(e.target.value)} aria-label="Project role"
                  disabled={!candidate}>
            <option value="">Same as system role</option>
            {candidate && Object.keys(RANK).filter((r) => RANK[r] <= RANK[candidate.role]).map((r) => (
              <option key={r} value={r}>{ROLE_LABELS[r]}</option>
            ))}
          </select>
          <button className="btn btn-sm" disabled={!selected}>Add member</button>
        </form>
      )}
    </div>
  );
}
