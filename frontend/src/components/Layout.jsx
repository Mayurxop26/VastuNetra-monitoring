import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { ROLE_LABELS, ROLES, navItemsFor } from "../utils/roles";
import { ErrorBoundary } from "./states";

function Brand({ className = "brand" }) {
  return (
    <Link to="/" className={className} aria-label="VastuNetra home">
      <span className="brand-mark" aria-hidden="true">VN</span>
      <span>VastuNetra</span>
    </Link>
  );
}

/** Role-aware layout. Workers get a deliberately minimal, large-button UI. On phones the menu folds away. */
export default function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);
  useEffect(() => setMenuOpen(false), [location.pathname, location.search]);

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  if (user.role === ROLES.WORKER) {
    return (
      <div className="worker-shell">
        <header className="worker-bar">
          <Brand className="worker-brand" />
          <span className="worker-name">{user.name}</span>
          <button className="btn btn-ghost" onClick={handleLogout}>Log out</button>
        </header>
        <nav className="worker-nav" aria-label="Worker">
          <NavLink to="/upload" className="worker-nav-btn">Upload photo</NavLink>
          <NavLink to="/my-submissions" className="worker-nav-btn">My photos</NavLink>
          <NavLink to="/my-payments" className="worker-nav-btn">My payments</NavLink>
        </nav>
        <main className="worker-main">
          <ErrorBoundary><Outlet /></ErrorBoundary>
        </main>
      </div>
    );
  }

  return (
    <div className={`app-shell ${menuOpen ? "menu-open" : ""}`}>
      <header className="topbar">
        <Brand />
        <button type="button" className="btn btn-ghost menu-toggle" aria-expanded={menuOpen} aria-controls="sidebar"
                onClick={() => setMenuOpen(!menuOpen)}>{menuOpen ? "Close" : "Menu"}</button>
      </header>
      <aside className="sidebar" id="sidebar">
        <div className="brand-row"><Brand /></div>
        <nav aria-label="Main">
          {navItemsFor(user.role).map((item) => (
            <NavLink key={item.to} to={item.to} end className="nav-link">
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-user">
          <div className="sidebar-user-name">{user.name}</div>
          <div className="sidebar-role">{ROLE_LABELS[user.role]}</div>
          <button className="btn btn-ghost btn-sm" onClick={handleLogout}>Log out</button>
        </div>
      </aside>
      <main className="content">
        <ErrorBoundary><Outlet /></ErrorBoundary>
      </main>
    </div>
  );
}
