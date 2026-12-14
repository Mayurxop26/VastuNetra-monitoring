import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AuthContext } from "../context/AuthContext";
import UserManagementPage from "../pages/admin/UserManagementPage";

const list = vi.fn();
const create = vi.fn();
vi.mock("../api", () => ({
  usersApi: { list: (...a) => list(...a), create: (...a) => create(...a), changeRole: vi.fn(), setActive: vi.fn() },
}));

const EMPTY = { items: [], page: 1, pages: 0, total: 0 };

function renderAt(path) {
  const admin = { id: 1, name: "Admin", role: "admin" };
  return render(
    <AuthContext.Provider value={{ user: admin, loading: false, login: vi.fn(), logout: vi.fn() }}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/admin/users" element={<UserManagementPage />} />
          <Route path="/admin/users/new" element={<UserManagementPage />} />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>
  );
}

afterEach(() => { list.mockReset(); create.mockReset(); });

describe("Add User", () => {
  it("opens the form straight away from the Add User menu address", async () => {
    list.mockResolvedValue(EMPTY);
    renderAt("/admin/users/new");
    expect(await screen.findByRole("button", { name: "Create user" })).toBeInTheDocument();
  });

  it("keeps the form closed on the user list", async () => {
    list.mockResolvedValue(EMPTY);
    renderAt("/admin/users");
    expect(await screen.findByRole("button", { name: "Add user" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Create user" })).not.toBeInTheDocument();
  });

  it("creates the user and goes back to the list", async () => {
    list.mockResolvedValue(EMPTY);
    create.mockResolvedValue({ email: "gaurav@example.com", role: "project_manager" });
    renderAt("/admin/users/new");
    fireEvent.change(await screen.findByLabelText("Name"), { target: { value: "Gaurav Pawar" } });
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "gaurav@example.com" } });
    fireEvent.change(screen.getByLabelText("Temporary password"), { target: { value: "Temp12345" } });
    fireEvent.change(screen.getByLabelText("Role"), { target: { value: "project_manager" } });
    fireEvent.click(screen.getByRole("button", { name: "Create user" }));

    await waitFor(() => expect(create).toHaveBeenCalledWith(expect.objectContaining({
      name: "Gaurav Pawar", email: "gaurav@example.com", role: "project_manager", phone: null })));
    expect(await screen.findByText("Created gaurav@example.com as Project Manager.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Create user" })).not.toBeInTheDocument();
  });
});
