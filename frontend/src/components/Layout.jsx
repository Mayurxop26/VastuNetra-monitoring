import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { PHASE2_LABEL, ROLE_LABELS, ROLES, navItemsFor } from "../utils/roles";
import NotificationBell from "./NotificationBell";

/** Role-aware layout. Workers get a deliberately minimal, large-button UI. */
export default function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  if (user.role === ROLES.WORKER) {
    return (
      <div className="worker-shell">
        <header className="worker-bar">
          <Link to="/" className="worker-brand">VastuNetra</Link>
          <span className="worker-name">{user.name}</span>
          <Link to="/upload" className="btn btn-big">Upload photo</Link>
          <Link to="/my-submissions" className="btn btn-big btn-light">My photos</Link>
          <NotificationBell big />
          <button className="btn btn-big btn-light" onClick={handleLogout}>Log out</button>
        </header>
        <main className="worker-main">
          <Outlet />
        </main>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-row">
          <Link to="/" className="brand">VastuNetra</Link>
          <NotificationBell />
        </div>
        <nav aria-label="Main">
          {navItemsFor(user.role).map((item) => (
            <NavLink key={item.to} to={item.to} end className={`nav-link${item.phase2 ? " nav-phase2" : ""}`}
                     title={item.phase2 ? PHASE2_LABEL : undefined}>
              {item.label}
              {item.phase2 && <span className="nav-badge">{PHASE2_LABEL}</span>}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-user">
          <div className="sidebar-user-name">{user.name}</div>
          <div className="muted small">{ROLE_LABELS[user.role]}</div>
          <button className="btn btn-light btn-sm" onClick={handleLogout}>Log out</button>
        </div>
      </aside>
      <main className="content">
        <Outlet />
      </main>
    </div>
  );
}
