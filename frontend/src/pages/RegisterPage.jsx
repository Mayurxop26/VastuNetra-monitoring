import AuthFrame from "../components/AuthFrame";
import { useState } from "react";
import { Link } from "react-router-dom";
import { authApi } from "../api";
import { errorDetails, errorMessage } from "../api/client";
import { Alert, FieldError } from "../components/ui";
import PasswordInput from "../components/PasswordInput";
import { useAuth } from "../context/AuthContext";

const EMPTY = { name: "", email: "", phone: "", password: "", confirm: "" };
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
// Same rule as the server (backend/app/schemas/auth.py → is_valid_phone).
const PHONE_CHARS_RE = /^\(?\+?[0-9\s().-]+$/;

export const PASSWORD_RULES = [
  { key: "length", text: "At least 8 characters", test: (p) => p.length >= 8 },
  { key: "letter", text: "A letter", test: (p) => /[A-Za-z]/.test(p) },
  { key: "number", text: "A number", test: (p) => /[0-9]/.test(p) },
];

function validPhone(value) {
  if (!PHONE_CHARS_RE.test(value)) return false;
  const digits = value.replace(/\D/g, "").length;
  return digits >= 7 && digits <= 15;
}

/** The same checks the server makes, so most mistakes are shown before anything is sent. */
export function checkRegistration(form) {
  const errors = {};
  if (form.name.trim().length < 2) errors.name = "Enter your full name (at least 2 letters).";
  if (!form.email.trim()) errors.email = "Enter your email address.";
  else if (!EMAIL_RE.test(form.email.trim())) errors.email = "This email is not valid. Example: name@gmail.com";
  if (form.phone.trim() && !validPhone(form.phone.trim())) {
    errors.phone = "Enter 7 to 15 digits, e.g. 9876543210 or +91 98765 43210 – or leave it empty.";
  }
  const missing = PASSWORD_RULES.filter((r) => !r.test(form.password)).map((r) => r.text.toLowerCase());
  if (!form.password) errors.password = "Choose a password.";
  else if (missing.length) errors.password = `The password needs: ${missing.join(", ")}.`;
  if (form.password && form.confirm !== form.password) errors.confirm = "The two passwords are not the same.";
  return errors;
}

function topMessage(fieldErrors) {
  const n = Object.keys(fieldErrors).length;
  return n === 1 ? "Please fix the field marked in red below." : `Please fix the ${n} fields marked in red below.`;
}

export default function RegisterPage() {
  const { user, logout } = useAuth();
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] = useState({});
  const [emailTaken, setEmailTaken] = useState(false);
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  if (user) {
    return (
      <AuthFrame>
        <div className="card auth-card">
          <h1>You are logged in</h1>
          <p>
            This browser is logged in as <strong>{user.name}</strong>. All tabs share one login, so log out
            first to create a new account (or use a private window).
          </p>
          <button type="button" className="btn btn-block" onClick={() => logout()}>Log out and register</button>
          <Link className="btn btn-light btn-block" to="/">Back to the dashboard</Link>
        </div>
      </AuthFrame>
    );
  }

  const set = (key) => (e) => {
    setForm({ ...form, [key]: e.target.value });
    if (fieldErrors[key]) {
      const rest = { ...fieldErrors };
      delete rest[key];
      setFieldErrors(rest);
      if (Object.keys(rest).length === 0) setError("");
    }
    if (key === "email") setEmailTaken(false);
  };

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setEmailTaken(false);
    const local = checkRegistration(form);
    if (Object.keys(local).length) {
      setFieldErrors(local);
      setError(topMessage(local));
      return;
    }
    setFieldErrors({});
    setBusy(true);
    try {
      await authApi.register({
        name: form.name.trim(), email: form.email.trim(), phone: form.phone.trim() || null, password: form.password,
      });
      setDone(true);
    } catch (err) {
      const code = err?.response?.data?.error?.code;
      if (code === "EMAIL_EXISTS") {
        setEmailTaken(true);
        setFieldErrors({ email: "An account with this email already exists." });
      } else {
        const details = errorDetails(err);
        setFieldErrors(details);
        setError(Object.keys(details).length ? topMessage(details) : errorMessage(err));
      }
    } finally {
      setBusy(false);
    }
  };

  if (done) {
    return (
      <AuthFrame>
        <div className="card auth-card center">
          <h1>Registered</h1>
          <p>Your account was created as a <strong>Worker</strong>. An Admin can change your role.</p>
          <Link className="btn btn-block" to="/login">Go to login</Link>
        </div>
      </AuthFrame>
    );
  }

  const invalid = (name) => (fieldErrors[name] ? { "aria-invalid": true, className: "input-invalid" } : {});

  return (
    <AuthFrame>
      <form className="card auth-card" onSubmit={submit} noValidate>
        <h1>Create account</h1>
        <Alert>{error}</Alert>
        <label>Full name<input autoComplete="name" value={form.name} onChange={set("name")} {...invalid("name")} /></label>
        <FieldError errors={fieldErrors} name="name" />
        <label>Email<input type="email" autoComplete="email" value={form.email} onChange={set("email")} {...invalid("email")} /></label>
        <FieldError errors={fieldErrors} name="email" />
        {emailTaken && (
          <div className="small">
            Is it yours? <Link to="/login">Log in with this email</Link>, or ask the Admin to reset the password.
          </div>
        )}
        <label>Phone (optional)<input type="tel" autoComplete="tel" value={form.phone} onChange={set("phone")} {...invalid("phone")} /></label>
        <FieldError errors={fieldErrors} name="phone" />
        <label>
          Password
          <PasswordInput autoComplete="new-password" value={form.password} onChange={set("password")}
                 aria-describedby="password-rules" {...invalid("password")} />
        </label>
        <ul className="password-rules small" id="password-rules" aria-label="Password rules">
          {PASSWORD_RULES.map((r) => {
            const ok = r.test(form.password);
            return <li key={r.key} className={ok ? "rule-ok" : "rule-todo"}>{ok ? "✓" : "•"} {r.text}</li>;
          })}
        </ul>
        <FieldError errors={fieldErrors} name="password" />
        <label>
          Repeat password
          <PasswordInput autoComplete="new-password" value={form.confirm} onChange={set("confirm")} {...invalid("confirm")} />
        </label>
        <FieldError errors={fieldErrors} name="confirm" />
        <button className="btn btn-block" disabled={busy}>{busy ? "Creating…" : "Register"}</button>
        <p className="small center">Already registered? <Link to="/login">Log in</Link></p>
      </form>
    </AuthFrame>
  );
}
