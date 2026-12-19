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

/** Sidebar items, in groups; each lists the roles that may see it. */
const STAFF = [ROLES.ADMIN, ROLES.PROJECT_MANAGER, ROLES.SITE_ENGINEER];
const MANAGERS = [ROLES.ADMIN, ROLES.PROJECT_MANAGER];

export const NAV_ITEMS = [
  { to: "/", label: "Dashboard", group: "Overview", roles: STAFF },
  { to: "/projects", label: "Projects", group: "Site work", roles: ALL_ROLES },
  { to: "/upload", label: "Upload photos", group: "Site work", roles: ALL_ROLES },
  { to: "/ai-verification", label: "AI verification", group: "Site work", roles: STAFF },
  { to: "/my-submissions", label: "My photos", group: "Site work", roles: ALL_ROLES },
  { to: "/projects/new", label: "New project", group: "Site work", roles: MANAGERS },
  { to: "/reviews", label: "To review", group: "Checks", roles: STAFF },
  { to: "/review", label: "Authenticity queue", group: "Checks", roles: MANAGERS },
  { to: "/finance", label: "Finance", group: "Money and reports", roles: STAFF },
  { to: "/reports", label: "Reports", group: "Money and reports", roles: STAFF },
  { to: "/admin/users", label: "User management", group: "Admin", roles: [ROLES.ADMIN] },
  { to: "/admin/users/new", label: "Add user", group: "Admin", roles: [ROLES.ADMIN] },
];

export function navItemsFor(role) {
  return NAV_ITEMS.filter((item) => item.roles.includes(role));
}

/** The same items grouped for the sidebar: [{ group, items }] in menu order. */
export function navGroupsFor(role) {
  const groups = [];
  for (const item of navItemsFor(role)) {
    const last = groups[groups.length - 1];
    if (last && last.group === item.group) last.items.push(item);
    else groups.push({ group: item.group, items: [item] });
  }
  return groups;
}
