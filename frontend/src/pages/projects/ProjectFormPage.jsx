import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { projectsApi } from "../../api";
import { errorDetails, errorMessage } from "../../api/client";
import { Alert, FieldError } from "../../components/ui";
import { PROJECT_STATUS_LABELS } from "../../utils/format";

const EMPTY = {
  name: "", client_name: "", location: "", start_date: "", end_date: "", budget: "", status: "planning",
  latitude: "", longitude: "", site_radius_m: 500,
};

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
          latitude: p.latitude ?? "", longitude: p.longitude ?? "", site_radius_m: p.site_radius_m ?? 500,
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
    const num = (v) => (v === "" || v === null ? null : Number(v));
    const payload = {
      ...form, end_date: form.end_date || null,
      latitude: num(form.latitude), longitude: num(form.longitude), site_radius_m: Number(form.site_radius_m) || 500,
    };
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
        <fieldset className="coords">
          <legend>Site position (optional – used to check photo GPS)</legend>
          <p className="small muted">Copy the coordinates from a map app (long-press the site in Google Maps / OpenStreetMap).</p>
          <label>Latitude<input type="number" step="any" min="-90" max="90" value={form.latitude}
                                onChange={set("latitude")} placeholder="e.g. 18.5204" /></label>
          <FieldError errors={fieldErrors} name="latitude" />
          <label>Longitude<input type="number" step="any" min="-180" max="180" value={form.longitude}
                                 onChange={set("longitude")} placeholder="e.g. 73.8567" /></label>
          <FieldError errors={fieldErrors} name="longitude" />
          <label>Allowed radius (m)<input type="number" min="50" max="50000" value={form.site_radius_m}
                                          onChange={set("site_radius_m")} /></label>
          <FieldError errors={fieldErrors} name="site_radius_m" />
        </fieldset>
        <div><button className="btn" disabled={busy}>{busy ? "Saving…" : isEdit ? "Save changes" : "Create project"}</button></div>
      </form>
    </div>
  );
}
