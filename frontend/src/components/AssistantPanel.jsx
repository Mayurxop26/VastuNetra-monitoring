import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { assistantApi } from "../api";
import { errorMessage } from "../api/client";

/** Where an answer's link goes on the website (the server only names the page). */
export function linkPath(link) {
  if (!link) return null;
  const q = (pairs) => {
    const s = new URLSearchParams(Object.entries(pairs).filter(([, v]) => v != null && v !== "")).toString();
    return s ? `?${s}` : "";
  };
  switch (link.page) {
    case "dashboard": return "/";
    case "projects": return "/projects";
    case "project": return `/projects/${link.project_id}${q({ tab: link.tab })}`;
    case "photo": return `/areas/${link.area_id}/images`;
    case "upload": return "/upload";
    case "ai_verification": return "/ai-verification";
    case "review": return "/reviews";
    case "authenticity": return "/review";
    case "my_photos": return "/my-submissions";
    case "finance": return `/finance${q({ project: link.project_id, tab: link.tab })}`;
    case "my_payments": return "/my-payments";
    case "reports": return "/reports";
    case "users": return "/admin/users";
    default: return null;
  }
}

function Answer({ reply, onAsk, onOpen, busy }) {
  const path = linkPath(reply.link);
  return (
    <div className="ask-answer">
      <p className="ask-answer-text">{reply.answer}</p>
      {reply.lines.length > 0 && (
        <ul className="ask-lines">{reply.lines.map((l, i) => <li key={i}>{l}</li>)}</ul>
      )}
      {reply.note && <p className="ask-note">{reply.note}</p>}
      {reply.confirm && (
        <div className="ask-actions">
          <button type="button" className="btn btn-sm" disabled={busy}
                  onClick={() => onAsk(reply.question, { intent: reply.confirm.intent, label: "Yes" })}>Yes</button>
          <button type="button" className="btn btn-light btn-sm" disabled={busy}
                  onClick={() => onAsk(null, { label: "No" })}>No</button>
        </div>
      )}
      {reply.choices.length > 0 && (
        <div className="ask-actions">
          {reply.choices.map((c) => (
            <button key={c.label} type="button" className="btn btn-light btn-sm" disabled={busy}
                    onClick={() => onAsk(c.text || reply.question, { context: c.context, label: c.label })}>
              {c.label}
            </button>
          ))}
        </div>
      )}
      {(path || reply.sources.length > 0 || reply.understood) && (
        <div className="ask-meta">
          {reply.understood && <span>Understood: {reply.understood}</span>}
          {reply.sources.length > 0 && <span>From: {reply.sources.join("; ")}</span>}
          {path && <button type="button" className="link-button" onClick={() => onOpen(path)}>{reply.link.label}</button>}
        </div>
      )}
    </div>
  );
}

/**
 * "Ask VastuNetra" - a side drawer where the user types a question in English.
 * Every answer comes from the server's real data (same permissions as the pages); nothing here invents text.
 */
export default function AssistantPanel({ open, onClose }) {
  const navigate = useNavigate();
  const [status, setStatus] = useState(null);
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const context = useRef(null);
  const input = useRef(null);
  const log = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    if (!status) assistantApi.status().then(setStatus).catch((e) => setError(errorMessage(e)));
    input.current?.focus();
    const onKey = (e) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, status, onClose]);

  useEffect(() => { log.current?.scrollTo?.(0, log.current.scrollHeight); }, [messages, busy]);

  const openPath = (path) => { onClose(); navigate(path); };

  const ask = async (question, { intent = null, context: chosen = null, label = null } = {}) => {
    if (question === null) {                       // "No" to "Did you mean ...?"
      setMessages((m) => [...m, { who: "you", text: label },
        { who: "bot", reply: { answer: "Okay. Please ask again in other words, or pick one of the suggestions.",
          lines: [], note: null, sources: [], choices: [], link: null, understood: null, confirm: null } }]);
      return;
    }
    const q = question.trim();
    if (!q || busy) return;
    setError("");
    setBusy(true);
    setMessages((m) => [...m, { who: "you", text: label || q }]);
    setText("");
    try {
      const ctx = chosen ? { ...(context.current || {}), ...chosen } : context.current;
      const reply = await assistantApi.ask(q, { context: ctx, intent });
      context.current = { ...reply.context, reuse_area: Boolean(reply.area) };
      setMessages((m) => [...m, { who: "bot", reply: { ...reply, question: q } }]);
      const path = linkPath(reply.link);
      if (reply.link?.auto && path) openPath(path);
    } catch (e) {
      setError(errorMessage(e, "Could not get an answer. Please try again."));
    } finally {
      setBusy(false);
      input.current?.focus();
    }
  };

  if (!open) return null;
  const disabled = status && !status.enabled;
  return (
    <div className="ask-scrim" onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <aside className="ask-panel" role="dialog" aria-modal="true" aria-labelledby="ask-title">
        <header className="ask-head">
          <div>
            <h2 id="ask-title">Ask VastuNetra</h2>
            <p>Answers come only from your live project data. I can read, never change anything.</p>
          </div>
          <button type="button" className="btn btn-ghost btn-sm" onClick={onClose}>Close</button>
        </header>
        <div className="ask-log" ref={log} aria-live="polite">
          {messages.length === 0 && status?.suggestions && (
            <div className="ask-start">
              <p>Try asking:</p>
              <div className="ask-actions">
                {status.suggestions.map((s) => (
                  <button key={s} type="button" className="btn btn-light btn-sm" disabled={busy || disabled}
                          onClick={() => ask(s)}>{s}</button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m, i) => m.who === "you"
            ? <p key={i} className="ask-q"><span className="ask-who">You</span>{m.text}</p>
            : <Answer key={i} reply={m.reply} onAsk={ask} onOpen={openPath} busy={busy} />)}
          {busy && <p className="ask-wait">Looking it up…</p>}
        </div>
        {error && <div className="alert alert-error ask-error" role="alert">{error}</div>}
        {disabled && <div className="alert alert-info ask-error">The assistant is switched off by the Admin.</div>}
        <form className="ask-form" onSubmit={(e) => { e.preventDefault(); ask(text); }}>
          <label htmlFor="ask-input" className="sr-only">Your question</label>
          <input id="ask-input" ref={input} value={text} maxLength={300} autoComplete="off" disabled={disabled}
                 placeholder="e.g. How much was spent on RCC?" onChange={(e) => setText(e.target.value)} />
          <button type="submit" className="btn" disabled={busy || disabled || !text.trim()}>Ask</button>
        </form>
      </aside>
    </div>
  );
}
