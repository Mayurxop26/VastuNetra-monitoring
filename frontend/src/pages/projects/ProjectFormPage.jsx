import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { projectsApi } from "../../api";
import { errorDetails, errorMessage } from "../../api/client";
import { Alert, FieldError } from "../../components/ui";
import { PROJECT_STATUS_LABELS } from "../../utils/format";

const EMPTY = { name: "", client_name: "", location: "", start_date: "", end_date: "", budget: "", status: "planning" };

export default function ProjectFormPage() {
  const { id } = useParams();
  const isEdit = Boolean(id);
  const navigate = useNavigate();
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] = useState({});
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(isEdit);

  useEffect(() => {
    if (!isEdit) return;
    projectsApi
      .get(id)
      .then((p) => {
        if (!p.permissions.can_manage) {
          navigate("/forbidden", { replace: true });
          return;
        }
        setForm({
          name: p.name, client_name: p.client_name, location: p.location, start_date: p.start_date,
          end_date: p.end_date || "", budget: p.budget, status: p.status,
        });
      })
      .catch((err) => setError(errorMessage(err)))
      .finally(() => setLoading(false));
  }, [id, isEdit, navigate]);

  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setFieldErrors({});
    setBusy(true);
    const payload = { ...form, end_date: form.end_date || null };
    try {
      const project = isEdit ? await projectsApi.update(id, payload) : await projectsApi.create(payload);
      navigate(`/projects/${project.id}`);
    } catch (err) {
      setError(errorMessage(err));
      setFieldErrors(errorDetails(err));
    } finally {
      setBusy(false);
    }
  };

  if (loading) return <p className="muted">Loading…</p>;

  return (
    <div>
      <div className="page-header">
        <h1>{isEdit ? "Edit project" : "New project"}</h1>
        <Link to={isEdit ? `/projects/${id}` : "/projects"} className="btn btn-light">Cancel</Link>
      </div>
      <form className="card form-grid" onSubmit={submit} noValidate>
        <Alert>{error}</Alert>
        <label>Project name<input value={form.name} onChange={set("name")} required /></label>
        <FieldError errors={fieldErrors} name="name" />
        <label>Client<input value={form.client_name} onChange={set("client_name")} required /></label>
        <FieldError errors={fieldErrors} name="client_name" />
        <label>Location<input value={form.location} onChange={set("location")} required /></label>
        <FieldError errors={fieldErrors} name="location" />
        <label>Start date<input type="date" value={form.start_date} onChange={set("start_date")} required /></label>
        <FieldError errors={fieldErrors} name="start_date" />
        <label>Planned end date<input type="date" value={form.end_date} onChange={set("end_date")} /></label>
        <FieldError errors={fieldErrors} name="end_date" />
        <label>Budget (₹)<input type="number" min="0" step="0.01" value={form.budget} onChange={set("budget")} required /></label>
        <FieldError errors={fieldErrors} name="budget" />
        <label>
          Status
          <select value={form.status} onChange={set("status")}>
            {Object.entries(PROJECT_STATUS_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <FieldError errors={fieldErrors} name="status" />
        <div><button className="btn" disabled={busy}>{busy ? "Saving…" : isEdit ? "Save changes" : "Create project"}</button></div>
      </form>
    </div>
  );
}
