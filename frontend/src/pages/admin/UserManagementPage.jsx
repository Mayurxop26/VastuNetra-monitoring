import { useCallback, useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { usersApi } from "../../api";
import { errorDetails, errorMessage } from "../../api/client";
import { Alert, FieldError, Pagination } from "../../components/ui";
import PasswordInput from "../../components/PasswordInput";
import { useAuth } from "../../context/AuthContext";
import { ALL_ROLES, ROLE_LABELS } from "../../utils/roles";

const EMPTY_FORM = { name: "", email: "", phone: "", password: "", role: "worker" };
const LIST_PATH = "/admin/users";
const ADD_PATH = "/admin/users/new";

export default function UserManagementPage() {
  const { user: me } = useAuth();
  const [filters, setFilters] = useState({ search: "", role: "", is_active: "" });
  const [page, setPage] = useState(1);
  const [data, setData] = useState({ items: [], page: 1, pages: 0, total: 0 });
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  // The form is open on /admin/users/new (the "Add User" menu item) and closed on /admin/users.
  const navigate = useNavigate();
  const showForm = useLocation().pathname === ADD_PATH;
  const setShowForm = (open) => navigate(open ? ADD_PATH : LIST_PATH);
  const [form, setForm] = useState(EMPTY_FORM);
  const [formErrors, setFormErrors] = useState({});
  // Inline edit of one row: { id, name, email, phone } while editing, otherwise null.
  const [editing, setEditing] = useState(null);
  const [editErrors, setEditErrors] = useState({});

  const load = useCallback(async () => {
    try {
      const params = { page, per_page: 10 };
      Object.entries(filters).forEach(([k, v]) => { if (v) params[k] = v; });
      setData(await usersApi.list(params));
      setError("");
    } catch (err) {
      setError(errorMessage(err));
    }
  }, [filters, page]);

  useEffect(() => { load(); }, [load]);

  const setFilter = (key) => (e) => { setPage(1); setFilters({ ...filters, [key]: e.target.value }); };

  const createUser = async (e) => {
    e.preventDefault();
    setFormErrors({});
    try {
      const created = await usersApi.create({ ...form, phone: form.phone || null });
      setNotice(`Created ${created.email} as ${ROLE_LABELS[created.role]}.`);
      setForm(EMPTY_FORM);
      setShowForm(false);
      load();
    } catch (err) {
      setError(errorMessage(err));
      setFormErrors(errorDetails(err));
    }
  };

  const startEdit = (u) => {
    setEditErrors({});
    setEditing({ id: u.id, name: u.name, email: u.email, phone: u.phone || "" });
  };

  const saveEdit = async (e) => {
    e.preventDefault();
    setEditErrors({});
    try {
      const { id, ...fields } = editing;
      const saved = await usersApi.update(id, { ...fields, phone: fields.phone || null });
      setNotice(`Saved changes for ${saved.name}.`);
      setError("");
      setEditing(null);
      load();
    } catch (err) {
      setError(errorMessage(err));
      setEditErrors(errorDetails(err));
    }
  };

  const changeRole = async (u, role) => {
    try {
      await usersApi.changeRole(u.id, role);
      setNotice(`${u.name} is now ${ROLE_LABELS[role]}.`);
      load();
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  const toggleActive = async (u) => {
    const action = u.is_active ? "deactivate" : "reactivate";
    if (!window.confirm(`Are you sure you want to ${action} ${u.name}?`)) return;
    try {
      await usersApi.setActive(u.id, !u.is_active);
      setNotice(`${u.name} ${u.is_active ? "deactivated" : "reactivated"}.`);
      load();
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  return (
    <div>
      <div className="page-header">
        <h1>User management</h1>
        <button className="btn" onClick={() => setShowForm(!showForm)}>{showForm ? "Close" : "Add user"}</button>
      </div>
      <Alert>{error}</Alert>
      <Alert kind="success">{notice}</Alert>

      {showForm && (
        <form className="card form-grid" onSubmit={createUser} noValidate>
          <label>Name<input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
          <label>Email<input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></label>
          <label>Phone<input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} /></label>
          <label>Temporary password
            <PasswordInput autoComplete="new-password" value={form.password}
                   onChange={(e) => setForm({ ...form, password: e.target.value })} />
          </label>
          <label>Role
            <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
              {ALL_ROLES.map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
            </select>
          </label>
          <div className="form-errors">
            {["name", "email", "phone", "password", "role"].map((f) => <FieldError key={f} errors={formErrors} name={f} />)}
          </div>
          <div><button className="btn">Create user</button></div>
        </form>
      )}

      <div className="toolbar">
        <input placeholder="Search name or email" value={filters.search} onChange={setFilter("search")} />
        <select value={filters.role} onChange={setFilter("role")} aria-label="Filter by role">
          <option value="">All roles</option>
          {ALL_ROLES.map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
        </select>
        <select value={filters.is_active} onChange={setFilter("is_active")} aria-label="Filter by status">
          <option value="">All statuses</option>
          <option value="true">Active</option>
          <option value="false">Inactive</option>
        </select>
        <span className="muted">{data.total} users</span>
      </div>

      <div className="card table-wrap">
        <table>
          <thead>
            <tr><th>Name</th><th>Email</th><th>Phone</th><th>Role</th><th>Status</th><th /></tr>
          </thead>
          <tbody>
            {data.items.map((u) => {
              const isMe = u.id === me.id;
              if (editing?.id === u.id) {
                const set = (key) => (e) => setEditing({ ...editing, [key]: e.target.value });
                return (
                  <tr key={u.id} className="row-editing">
                    <td colSpan={6}>
                      <form className="edit-user-form" onSubmit={saveEdit} noValidate>
                        <label>Name<input value={editing.name} onChange={set("name")} /></label>
                        <label>Email<input type="email" value={editing.email} onChange={set("email")} /></label>
                        <label>Phone<input value={editing.phone} onChange={set("phone")} placeholder="optional" /></label>
                        <div className="edit-user-actions">
                          <button className="btn btn-sm">Save</button>
                          <button type="button" className="btn btn-sm btn-light" onClick={() => setEditing(null)}>Cancel</button>
                        </div>
                        <div className="form-errors">
                          {["name", "email", "phone"].map((f) => <FieldError key={f} errors={editErrors} name={f} />)}
                        </div>
                      </form>
                    </td>
                  </tr>
                );
              }
              return (
                <tr key={u.id} className={u.is_active ? "" : "row-inactive"}>
                  <td>{u.name}{isMe && <span className="muted small"> (you)</span>}</td>
                  <td>{u.email}</td>
                  <td>{u.phone || "-"}</td>
                  <td>
                    <select value={u.role} disabled={isMe} onChange={(e) => changeRole(u, e.target.value)}
                            aria-label={`Role for ${u.name}`}>
                      {ALL_ROLES.map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
                    </select>
                  </td>
                  <td><span className={`badge ${u.is_active ? "badge-active" : "badge-cancelled"}`}>
                    {u.is_active ? "Active" : "Inactive"}</span></td>
                  <td><div className="row-actions">
                    <button className="btn btn-sm btn-light" onClick={() => startEdit(u)}
                            aria-label={`Edit ${u.name}`}>Edit</button>
                    {!isMe && (
                      <button className={`btn btn-sm ${u.is_active ? "btn-danger-quiet" : "btn-light"}`} onClick={() => toggleActive(u)}>
                        {u.is_active ? "Deactivate" : "Reactivate"}
                      </button>
                    )}
                  </div></td>
                </tr>
              );
            })}
            {data.items.length === 0 && <tr><td colSpan={6} className="muted center">No users found.</td></tr>}
          </tbody>
        </table>
      </div>
      <Pagination page={data.page} pages={data.pages} onChange={setPage} />
    </div>
  );
}
