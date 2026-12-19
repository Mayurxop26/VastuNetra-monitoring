import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { ROLE_LABELS, ROLES, navGroupsFor } from "../utils/roles";
import { CameraIcon, PhotosIcon, RupeeIcon } from "./icons";
import { ErrorBoundary } from "./states";
import { StrataMark } from "./strata";
import ThemeSwitch from "./ThemeSwitch";

function Brand({ className = "brand" }) {
  return (
    <Link to="/" className={className} aria-label="VastuNetra home">
      <StrataMark />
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
          <ThemeSwitch simple />
          <button className="btn btn-light btn-sm" onClick={handleLogout}>Log out</button>
        </header>
        <nav className="worker-nav" aria-label="Worker">
          <NavLink to="/upload" className="worker-nav-btn"><CameraIcon />Upload photo</NavLink>
          <NavLink to="/my-submissions" className="worker-nav-btn"><PhotosIcon />My photos</NavLink>
          <NavLink to="/my-payments" className="worker-nav-btn"><RupeeIcon />My payments</NavLink>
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
        <button type="button" className="btn btn-light btn-sm menu-toggle" aria-expanded={menuOpen} aria-controls="sidebar"
                onClick={() => setMenuOpen(!menuOpen)}>{menuOpen ? "Close menu" : "Menu"}</button>
      </header>
      <aside className="sidebar" id="sidebar">
        <div className="brand-row"><Brand /></div>
        <nav aria-label="Main">
          {navGroupsFor(user.role).map(({ group, items }) => (
            <div className="nav-group" key={group} role="group" aria-label={group}>
              <div className="nav-group-title" aria-hidden="true">{group}</div>
              {items.map((item) => (
                <NavLink key={item.to} to={item.to} end className="nav-link">{item.label}</NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="sidebar-user">
          <div className="sidebar-user-name">{user.name}</div>
          <div className="sidebar-role">{ROLE_LABELS[user.role]}</div>
          <ThemeSwitch />
          <button className="btn btn-light btn-sm" onClick={handleLogout}>Log out</button>
        </div>
      </aside>
      <main className="content">
        <ErrorBoundary><Outlet /></ErrorBoundary>
      </main>
    </div>
  );
}
