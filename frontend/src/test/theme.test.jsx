import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../context/AuthContext";
import { ACCESS_KEY } from "../api/client";
import ThemeSwitch from "../components/ThemeSwitch";
import { THEME_KEY, applyTheme, resolveTheme } from "../utils/theme";

const me = vi.fn();
const setPreferences = vi.fn();
vi.mock("../api", () => ({
  authApi: { me: (...a) => me(...a), setPreferences: (...a) => setPreferences(...a) },
}));

const html = () => document.documentElement.dataset.theme;

afterEach(() => {
  localStorage.clear();
  me.mockReset();
  setPreferences.mockReset();
  delete document.documentElement.dataset.theme;
});

describe("light / dark mode", () => {
  it("resolves light and dark directly and 'system' from the computer setting", () => {
    expect(resolveTheme("dark")).toBe("dark");
    expect(resolveTheme("light")).toBe("light");
    window.matchMedia = vi.fn().mockReturnValue({ matches: true, addEventListener: vi.fn() });
    expect(resolveTheme("system")).toBe("dark");
    window.matchMedia = vi.fn().mockReturnValue({ matches: false, addEventListener: vi.fn() });
    expect(resolveTheme("system")).toBe("light");
  });

  it("applies the theme saved on the account when the user logs in", async () => {
    localStorage.setItem(ACCESS_KEY, "token");
    me.mockResolvedValue({ name: "Priya", role: "project_manager", theme: "dark" });
    render(<AuthProvider><ThemeSwitch /></AuthProvider>);
    await waitFor(() => expect(html()).toBe("dark"));
    expect(screen.getByRole("button", { name: "Dark" })).toHaveAttribute("aria-pressed", "true");
    expect(localStorage.getItem(THEME_KEY)).toBe("dark");
  });

  it("switches at once and saves the choice on the account", async () => {
    localStorage.setItem(ACCESS_KEY, "token");
    me.mockResolvedValue({ name: "Priya", role: "project_manager", theme: "light" });
    setPreferences.mockResolvedValue({ name: "Priya", role: "project_manager", theme: "dark" });
    render(<AuthProvider><ThemeSwitch /></AuthProvider>);
    await waitFor(() => expect(html()).toBe("light"));
    await userEvent.click(screen.getByRole("button", { name: "Dark" }));
    expect(html()).toBe("dark");
    expect(setPreferences).toHaveBeenCalledWith({ theme: "dark" });
    expect(screen.getByRole("button", { name: "Dark" })).toHaveAttribute("aria-pressed", "true");
  });

  it("keeps the choice on this device when saving fails", async () => {
    localStorage.setItem(ACCESS_KEY, "token");
    me.mockResolvedValue({ name: "Raju", role: "worker", theme: "light" });
    setPreferences.mockRejectedValue(new Error("offline"));
    render(<AuthProvider><ThemeSwitch simple /></AuthProvider>);
    await waitFor(() => expect(html()).toBe("light"));
    await userEvent.click(screen.getByRole("button", { name: "Dark mode" }));
    expect(html()).toBe("dark");
    expect(localStorage.getItem(THEME_KEY)).toBe("dark");
  });

  it("an unknown value falls back to following the computer", () => {
    act(() => applyTheme("purple"));
    expect(localStorage.getItem(THEME_KEY)).toBe("system");
  });
});
