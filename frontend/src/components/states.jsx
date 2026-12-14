/** Shared loading / empty / error states so every page looks and behaves the same. */
import { Component } from "react";

export function Loading({ what = "Loading" }) {
  return <div className="state state-loading" role="status" aria-live="polite"><span className="spinner" aria-hidden="true" />{what}…</div>;
}

export function Empty({ title, children }) {
  return (
    <div className="state state-empty">
      {title && <strong>{title}</strong>}
      {children && <div className="muted">{children}</div>}
    </div>
  );
}

export function ErrorState({ message, onRetry }) {
  return (
    <div className="state state-error" role="alert">
      <span>{message}</span>
      {onRetry && <button type="button" className="btn btn-light btn-sm" onClick={onRetry}>Try again</button>}
    </div>
  );
}

/** Catches render errors so one broken widget never blanks the whole app. */
export class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error) {
    return { error };
  }

  componentDidCatch(error, info) {
    console.error("Page error:", error, info?.componentStack);
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="card state state-error" role="alert">
        <div>
          <strong>Something went wrong on this page.</strong>
          <p className="muted small">The error has been written to the browser console. Your data is safe.</p>
        </div>
        <button type="button" className="btn" onClick={() => { this.setState({ error: null }); window.location.assign("/"); }}>
          Back to the dashboard</button>
      </div>
    );
  }
}
