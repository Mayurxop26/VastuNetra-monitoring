import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { errorMessage } from "../api/client";
import { Alert } from "../components/ui";
import AuthFrame from "../components/AuthFrame";
import PasswordInput from "../components/PasswordInput";
import { useAuth } from "../context/AuthContext";

export default function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [form, setForm] = useState({ email: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/" replace />;

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await login(form.email, form.password);
      navigate(location.state?.from?.pathname || "/", { replace: true });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthFrame>
      <form className="card auth-card" onSubmit={submit}>
        <h1>Log in</h1>
        <p className="muted">Use the email and password your Admin gave you, or the ones you registered with.</p>
        <Alert>{error}</Alert>
        <label>
          Email
          <input type="email" autoComplete="username" required value={form.email}
                 onChange={(e) => setForm({ ...form, email: e.target.value })} />
        </label>
        <label>
          Password
          <PasswordInput autoComplete="current-password" required value={form.password}
                 onChange={(e) => setForm({ ...form, password: e.target.value })} />
        </label>
        <button className="btn btn-block" disabled={busy}>{busy ? "Logging in…" : "Log in"}</button>
        <p className="small center">No account? <Link to="/register">Register</Link></p>
      </form>
    </AuthFrame>
  );
}
