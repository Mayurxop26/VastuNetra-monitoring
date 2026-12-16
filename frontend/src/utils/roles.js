export const ROLES = {
  ADMIN: "admin",
  PROJECT_MANAGER: "project_manager",
  SITE_ENGINEER: "site_engineer",
  WORKER: "worker",
};

export const ROLE_LABELS = {
  admin: "Admin",
  project_manager: "Project Manager",
  site_engineer: "Site Engineer",
  worker: "Worker",
};

export const ALL_ROLES = Object.values(ROLES);

/** Sidebar items; each lists the roles that may see it. */
export const NAV_ITEMS = [
  { to: "/", label: "Dashboard", roles: [ROLES.ADMIN, ROLES.PROJECT_MANAGER, ROLES.SITE_ENGINEER] },
  { to: "/projects", label: "Projects", roles: ALL_ROLES },
  { to: "/upload", label: "Upload Photos", roles: ALL_ROLES },
  { to: "/ai-verification", label: "AI Verification", roles: [ROLES.ADMIN, ROLES.PROJECT_MANAGER, ROLES.SITE_ENGINEER] },
  { to: "/my-submissions", label: "My Photos", roles: ALL_ROLES },
  { to: "/reviews", label: "To Review", roles: [ROLES.ADMIN, ROLES.PROJECT_MANAGER, ROLES.SITE_ENGINEER] },
  { to: "/review", label: "Authenticity Queue", roles: [ROLES.ADMIN, ROLES.PROJECT_MANAGER] },
  { to: "/projects/new", label: "New Project", roles: [ROLES.ADMIN, ROLES.PROJECT_MANAGER] },
  { to: "/admin/users", label: "User Management", roles: [ROLES.ADMIN] },
  { to: "/admin/users/new", label: "Add User", roles: [ROLES.ADMIN] },
  { to: "/finance", label: "Finance", roles: [ROLES.ADMIN, ROLES.PROJECT_MANAGER, ROLES.SITE_ENGINEER] },
  { to: "/reports", label: "Reports", roles: [ROLES.ADMIN, ROLES.PROJECT_MANAGER, ROLES.SITE_ENGINEER] },
];

export function navItemsFor(role) {
  return NAV_ITEMS.filter((item) => item.roles.includes(role));
}
