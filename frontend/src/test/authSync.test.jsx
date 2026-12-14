import { act, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AuthProvider, useAuth } from "../context/AuthContext";
import { ACCESS_KEY } from "../api/client";

const me = vi.fn();
vi.mock("../api", () => ({ authApi: { me: (...args) => me(...args) } }));

function WhoAmI() {
  const { user, loading } = useAuth();
  if (loading) return <p>loading</p>;
  return <p>{user ? `${user.name} (${user.role})` : "nobody"}</p>;
}

function storageEvent(key) {
  act(() => {
    window.dispatchEvent(new StorageEvent("storage", { key }));
  });
}

afterEach(() => {
  localStorage.clear();
  me.mockReset();
});

describe("login shared between tabs", () => {
  it("follows a login as another role made in a different tab", async () => {
    localStorage.setItem(ACCESS_KEY, "admin-token");
    me.mockResolvedValueOnce({ name: "Admin", role: "admin" });
    render(<AuthProvider><WhoAmI /></AuthProvider>);
    expect(await screen.findByText("Admin (admin)")).toBeInTheDocument();

    // Another tab logs in as the project manager and overwrites the shared token.
    localStorage.setItem(ACCESS_KEY, "pm-token");
    me.mockResolvedValueOnce({ name: "Priya", role: "project_manager" });
    storageEvent(ACCESS_KEY);
    expect(await screen.findByText("Priya (project_manager)")).toBeInTheDocument();
  });

  it("logs out when another tab logs out", async () => {
    localStorage.setItem(ACCESS_KEY, "admin-token");
    me.mockResolvedValueOnce({ name: "Admin", role: "admin" });
    render(<AuthProvider><WhoAmI /></AuthProvider>);
    expect(await screen.findByText("Admin (admin)")).toBeInTheDocument();

    localStorage.removeItem(ACCESS_KEY);
    storageEvent(ACCESS_KEY);
    await waitFor(() => expect(screen.getByText("nobody")).toBeInTheDocument());
  });

  it("ignores unrelated storage changes", async () => {
    localStorage.setItem(ACCESS_KEY, "admin-token");
    me.mockResolvedValueOnce({ name: "Admin", role: "admin" });
    render(<AuthProvider><WhoAmI /></AuthProvider>);
    expect(await screen.findByText("Admin (admin)")).toBeInTheDocument();

    storageEvent("something_else");
    expect(me).toHaveBeenCalledTimes(1);
    expect(screen.getByText("Admin (admin)")).toBeInTheDocument();
  });
});
