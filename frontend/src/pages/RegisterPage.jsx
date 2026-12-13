import { useState } from "react";
import { Link, Navigate } from "react-router-dom";
import { authApi } from "../api";
import { errorDetails, errorMessage } from "../api/client";
import { Alert, FieldError } from "../components/ui";
import { useAuth } from "../context/AuthContext";

const EMPTY = { name: "", email: "", phone: "", password: "" };

export default function RegisterPage() {
  const { user } = useAuth();
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] = useState({});
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/projects" replace />;

  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setFieldErrors({});
    setBusy(true);
    try {
      await authApi.register({ ...form, phone: form.phone || null });
      setDone(true);
    } catch (err) {
      setError(errorMessage(err));
      setFieldErrors(errorDetails(err));
    } finally {
      setBusy(false);
    }
  };

  if (done) {
    return (
      <div className="auth-page">
        <div className="card auth-card center">
          <h1>Registered</h1>
          <p>Your account was created as a <strong>Worker</strong>. An Admin can change your role.</p>
          <Link className="btn btn-block" to="/login">Go to login</Link>
        </div>
      </div>
    );
  }

  return (
    <div className="auth-page">
      <form className="card auth-card" onSubmit={submit} noValidate>
        <h1>Create account</h1>
        <Alert>{error}</Alert>
        <label>Full name<input required value={form.name} onChange={set("name")} /></label>
        <FieldError errors={fieldErrors} name="name" />
        <label>Email<input type="email" required value={form.email} onChange={set("email")} /></label>
        <FieldError errors={fieldErrors} name="email" />
        <label>Phone (optional)<input type="tel" value={form.phone} onChange={set("phone")} /></label>
        <FieldError errors={fieldErrors} name="phone" />
        <label>
          Password
          <input type="password" autoComplete="new-password" required value={form.password} onChange={set("password")} />
        </label>
        <div className="muted small">At least 8 characters, with a letter and a number.</div>
        <FieldError errors={fieldErrors} name="password" />
        <button className="btn btn-block" disabled={busy}>{busy ? "Creating…" : "Register"}</button>
        <p className="small center">Already registered? <Link to="/login">Log in</Link></p>
      </form>
    </div>
  );
}
