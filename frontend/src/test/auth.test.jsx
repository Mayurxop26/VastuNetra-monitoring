import { render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";
import Layout from "../components/Layout";
import ProtectedRoute from "../components/ProtectedRoute";
import { AuthContext } from "../context/AuthContext";
import { navItemsFor } from "../utils/roles";

function renderWithAuth(ui, { user = null, loading = false, path = "/" } = {}) {
  const value = { user, loading, login: async () => {}, logout: async () => {} };
  return render(
    <AuthContext.Provider value={value}>
      <MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter>
    </AuthContext.Provider>
  );
}

const routes = (
  <Routes>
    <Route path="/login" element={<div>Login page</div>} />
    <Route path="/forbidden" element={<div>Forbidden page</div>} />
    <Route path="/admin" element={<ProtectedRoute roles={["admin"]}><div>Admin area</div></ProtectedRoute>} />
    <Route path="/" element={<ProtectedRoute><div>Home</div></ProtectedRoute>} />
  </Routes>
);

describe("ProtectedRoute", () => {
  it("redirects anonymous users to login", () => {
    renderWithAuth(routes, { path: "/" });
    expect(screen.getByText("Login page")).toBeInTheDocument();
  });

  it("shows content to a logged-in user", () => {
    renderWithAuth(routes, { path: "/", user: { name: "W", role: "worker" } });
    expect(screen.getByText("Home")).toBeInTheDocument();
  });

  it("blocks users without the required role", () => {
    renderWithAuth(routes, { path: "/admin", user: { name: "E", role: "site_engineer" } });
    expect(screen.getByText("Forbidden page")).toBeInTheDocument();
  });

  it("allows users with the required role", () => {
    renderWithAuth(routes, { path: "/admin", user: { name: "A", role: "admin" } });
    expect(screen.getByText("Admin area")).toBeInTheDocument();
  });

  it("shows a loading state while the session is restored", () => {
    renderWithAuth(routes, { path: "/", loading: true });
    expect(screen.getByText(/loading/i)).toBeInTheDocument();
  });
});

describe("role-aware navigation", () => {
  it("gives each role the right menu", () => {
    const labels = (role) => navItemsFor(role).map((i) => i.label);
    expect(labels("admin")).toEqual(["Dashboard", "Projects", "Upload Photos", "AI Verification", "My Photos", "To Review",
      "Authenticity Queue", "New Project", "User Management", "Add User", "Finance", "Reports"]);
    expect(labels("project_manager")).toEqual(["Dashboard", "Projects", "Upload Photos", "AI Verification", "My Photos", "To Review",
      "Authenticity Queue", "New Project", "Finance", "Reports"]);
    expect(labels("site_engineer")).toEqual(["Dashboard", "Projects", "Upload Photos", "AI Verification", "My Photos", "To Review",
      "Finance", "Reports"]);
    expect(labels("worker")).toEqual(["Projects", "Upload Photos", "My Photos"]);
  });

  it("renders the admin sidebar with User Management", () => {
    renderWithAuth(<Routes><Route path="/" element={<Layout />} /></Routes>,
      { user: { name: "Asha Admin", role: "admin" } });
    expect(screen.getByRole("link", { name: "User Management" })).toBeInTheDocument();
    expect(screen.getByText("Asha Admin")).toBeInTheDocument();
  });

  it("renders the simple worker layout without a sidebar", () => {
    renderWithAuth(<Routes><Route path="/" element={<Layout />} /></Routes>,
      { user: { name: "Raju Worker", role: "worker" } });
    expect(screen.queryByRole("navigation", { name: "Main" })).not.toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Worker" });
    expect(within(nav).getAllByRole("link").map((l) => l.textContent)).toEqual(["Upload photo", "My photos", "My payments"]);
    expect(screen.queryByText("User Management")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Log out" })).toBeInTheDocument();
  });
});
