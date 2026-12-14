import { useState } from "react";

function EyeIcon({ crossed }) {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
         strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z" />
      <circle cx="12" cy="12" r="3" />
      {crossed && <line x1="3" y1="3" x2="21" y2="21" />}
    </svg>
  );
}

/**
 * Password field with an eye button that shows or hides what was typed.
 * Takes the same props as <input>; the type is managed here. Put it inside the field's <label>.
 */
export default function PasswordInput({ className = "", ...props }) {
  const [visible, setVisible] = useState(false);
  return (
    <span className="password-field">
      <input {...props} type={visible ? "text" : "password"} className={className}
             autoCapitalize="off" autoCorrect="off" spellCheck={false} />
      <button type="button" className="password-toggle" onClick={() => setVisible((v) => !v)}
              aria-label={visible ? "Hide password" : "Show password"} aria-pressed={visible}
              title={visible ? "Hide password" : "Show password"}>
        <EyeIcon crossed={visible} />
      </button>
    </span>
  );
}
