import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api", () => ({ authApi: { register: vi.fn() } }));

/* eslint-disable import/first */
import { authApi } from "../api";
import { AuthContext } from "../context/AuthContext";
import RegisterPage, { checkRegistration } from "../pages/RegisterPage";
/* eslint-enable import/first */

const logout = vi.fn();
const renderPage = (user = null) => render(
  <AuthContext.Provider value={{ user, logout }}>
    <MemoryRouter><RegisterPage /></MemoryRouter>
  </AuthContext.Provider>,
);
const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const fillValid = () => {
  type("Full name", "Mayur Patil");
  type("Email", "mayur@gmail.com");
  type("Phone (optional)", "(+91) 98765-43210");
  type("Password", "Mayur@123");
  type("Repeat password", "Mayur@123");
};
const submit = () => fireEvent.click(screen.getByRole("button", { name: "Register" }));

beforeEach(() => vi.clearAllMocks());

describe("checkRegistration", () => {
  const ok = { name: "Mayur Patil", email: "mayur@gmail.com", phone: "", password: "Mayur@123", confirm: "Mayur@123" };

  it("accepts a valid form, with or without a phone", () => {
    expect(checkRegistration(ok)).toEqual({});
    expect(checkRegistration({ ...ok, phone: "+91 98765 43210" })).toEqual({});
  });

  it("explains each problem in plain words", () => {
    const e = checkRegistration({ name: "M", email: "mayur.gmail.com", phone: "98765abc", password: "password", confirm: "x" });
    expect(e.name).toMatch(/at least 2/);
    expect(e.email).toMatch(/not valid/);
    expect(e.phone).toMatch(/9876543210/);
    expect(e.password).toBe("The password needs: a number.");
    expect(e.confirm).toBe("The two passwords are not the same.");
  });
});

describe("RegisterPage", () => {
  it("shows the mistakes before sending anything", () => {
    renderPage();
    type("Full name", "Mayur");
    type("Email", "mayur@gmail.com");
    type("Password", "12345678");
    type("Repeat password", "12345678");
    submit();
    expect(screen.getByRole("alert")).toHaveTextContent("Please fix the field marked in red below.");
    expect(screen.getByText("The password needs: a letter.")).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toHaveAttribute("aria-invalid", "true");
    expect(authApi.register).not.toHaveBeenCalled();
  });

  it("ticks off the password rules while typing", () => {
    renderPage();
    type("Password", "abc1");
    const rules = screen.getByRole("list", { name: "Password rules" });
    expect(rules).toHaveTextContent("✓ A letter");
    expect(rules).toHaveTextContent("✓ A number");
    expect(rules).toHaveTextContent("• At least 8 characters");
  });

  it("clears a field's error when it is corrected", () => {
    renderPage();
    submit();
    expect(screen.getByText("Enter your email address.")).toBeInTheDocument();
    type("Email", "mayur@gmail.com");
    expect(screen.queryByText("Enter your email address.")).not.toBeInTheDocument();
  });

  it("sends trimmed values and shows the success screen", async () => {
    authApi.register.mockResolvedValue({ user: { id: 9 } });
    renderPage();
    fillValid();
    type("Email", "  mayur@gmail.com ");
    submit();
    await screen.findByText("Registered");
    expect(authApi.register).toHaveBeenCalledWith({
      name: "Mayur Patil", email: "mayur@gmail.com", phone: "(+91) 98765-43210", password: "Mayur@123",
    });
  });

  it("offers to log in when the email is already registered", async () => {
    authApi.register.mockRejectedValue({ response: { status: 409, data: { error: {
      code: "EMAIL_EXISTS", message: "An account with this email already exists." } } } });
    renderPage();
    fillValid();
    submit();
    expect(await screen.findByText("An account with this email already exists.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Log in with this email" })).toHaveAttribute("href", "/login");
  });

  it("shows the server's field messages if it still refuses", async () => {
    authApi.register.mockRejectedValue({ response: { status: 422, data: { error: {
      code: "VALIDATION_ERROR", message: "Invalid input data.", details: { phone: ["Enter a valid phone number."] } } } } });
    renderPage();
    fillValid();
    submit();
    expect(await screen.findByText("Enter a valid phone number.")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Please fix the field marked in red below.");
  });

  it("says when the server cannot be reached", async () => {
    authApi.register.mockRejectedValue({ request: {} });
    renderPage();
    fillValid();
    submit();
    expect(await screen.findByRole("alert")).toHaveTextContent("Cannot reach the server");
  });

  it("explains instead of jumping away when someone is logged in", async () => {
    renderPage({ name: "Priya Sharma", role: "project_manager" });
    expect(screen.getByText("You are logged in")).toBeInTheDocument();
    expect(screen.getByText("Priya Sharma")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Log out and register" }));
    await waitFor(() => expect(logout).toHaveBeenCalled());
  });
});

describe("show password button", () => {
  it("shows and hides the password, separately for each field", () => {
    renderPage();
    type("Password", "Mayur@123");
    const password = screen.getByLabelText("Password");
    const repeat = screen.getByLabelText("Repeat password");
    expect(password).toHaveAttribute("type", "password");

    const [first, second] = screen.getAllByRole("button", { name: "Show password" });
    fireEvent.click(first);
    expect(password).toHaveAttribute("type", "text");
    expect(password).toHaveValue("Mayur@123");
    expect(first).toHaveAccessibleName("Hide password");
    expect(first).toHaveAttribute("aria-pressed", "true");
    expect(repeat).toHaveAttribute("type", "password");

    fireEvent.click(first);
    expect(password).toHaveAttribute("type", "password");
    expect(second).toHaveAccessibleName("Show password");
  });

  it("does not submit the form when the eye is clicked", () => {
    renderPage();
    fireEvent.click(screen.getAllByRole("button", { name: "Show password" })[0]);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(authApi.register).not.toHaveBeenCalled();
  });
});
