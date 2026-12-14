import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AuthContext } from "../context/AuthContext";
import UserManagementPage from "../pages/admin/UserManagementPage";

const list = vi.fn();
const create = vi.fn();
const update = vi.fn();
vi.mock("../api", () => ({
  usersApi: { list: (...a) => list(...a), create: (...a) => create(...a), update: (...a) => update(...a), changeRole: vi.fn(), setActive: vi.fn() },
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

afterEach(() => { list.mockReset(); create.mockReset(); update.mockReset(); });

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
    await waitFor(() => expect(screen.queryByRole("button", { name: "Create user" })).not.toBeInTheDocument());
  });
});

describe("Edit user", () => {
  const raju = { id: 9, name: "Raju Kale", email: "raju@example.com", phone: null, role: "worker", is_active: true };

  it("edits a user's phone number in the list", async () => {
    list.mockResolvedValue({ items: [raju], page: 1, pages: 1, total: 1 });
    update.mockResolvedValue({ ...raju, phone: "9876543210" });
    renderAt("/admin/users");
    fireEvent.click(await screen.findByRole("button", { name: "Edit Raju Kale" }));
    expect(screen.getByLabelText("Name")).toHaveValue("Raju Kale");
    fireEvent.change(screen.getByLabelText("Phone"), { target: { value: "9876543210" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(update).toHaveBeenCalledWith(9,
      { name: "Raju Kale", email: "raju@example.com", phone: "9876543210" }));
    expect(await screen.findByText("Saved changes for Raju Kale.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save" })).not.toBeInTheDocument();
  });

  it("shows the server's message and keeps the form open when saving fails", async () => {
    list.mockResolvedValue({ items: [raju], page: 1, pages: 1, total: 1 });
    update.mockRejectedValue({ response: { data: { error: {
      code: "VALIDATION_ERROR", message: "Invalid input data.", details: { phone: ["Enter a valid phone number."] } } } } });
    renderAt("/admin/users");
    fireEvent.click(await screen.findByRole("button", { name: "Edit Raju Kale" }));
    fireEvent.change(screen.getByLabelText("Phone"), { target: { value: "abc" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByText("Enter a valid phone number.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeInTheDocument();
  });

  it("cancel closes the form without saving", async () => {
    list.mockResolvedValue({ items: [raju], page: 1, pages: 1, total: 1 });
    renderAt("/admin/users");
    fireEvent.click(await screen.findByRole("button", { name: "Edit Raju Kale" }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(update).not.toHaveBeenCalled();
    expect(screen.getByText("Raju Kale")).toBeInTheDocument();
  });
});
