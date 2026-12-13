import { Link } from "react-router-dom";

export function ForbiddenPage() {
  return (
    <div className="card narrow center">
      <h1>Access denied</h1>
      <p className="muted">Your role does not allow access to this page.</p>
      <Link to="/projects" className="btn">Go to projects</Link>
    </div>
  );
}

export function NotFoundPage() {
  return (
    <div className="card narrow center">
      <h1>Page not found</h1>
      <Link to="/projects" className="btn">Go to projects</Link>
    </div>
  );
}
