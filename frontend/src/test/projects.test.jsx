import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ProgressBar } from "../components/ui";
import AreaCard from "../pages/projects/AreaCard";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";

const AREA = {
  id: 1,
  name: "Ground Floor - Bedroom 1",
  area_type: "room",
  progress_percent: 7.5,
  stages: [
    { stage: "brickwork", label: "Brickwork", weight_percent: 15, status: "in_progress" },
    { stage: "plastering", label: "Plastering", weight_percent: 15, status: "verified" },
  ],
};

describe("ProgressBar", () => {
  it("shows the percentage", () => {
    render(<ProgressBar value={42.5} />);
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "42.5");
    expect(screen.getByText("42.5%")).toBeInTheDocument();
  });

  it("does not invent a number when progress is unavailable", () => {
    render(<ProgressBar value={null} />);
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
    expect(screen.getByText(/progress not available/i)).toBeInTheDocument();
  });
});

describe("AreaCard permissions", () => {
  const open = async () => userEvent.click(screen.getByRole("button", { name: /Bedroom 1/ }));

  it("is read-only for workers", async () => {
    render(<MemoryRouter><AreaCard area={AREA} onChanged={vi.fn()}
      permissions={{ can_manage: false, can_update_stages: false, can_verify_stages: false }} /></MemoryRouter>);
    await open();
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
    expect(screen.queryByText("Edit weights")).not.toBeInTheDocument();
  });

  it("lets engineers change status but not verify", async () => {
    render(<MemoryRouter><AreaCard area={AREA} onChanged={vi.fn()}
      permissions={{ can_manage: false, can_update_stages: true, can_verify_stages: false }} /></MemoryRouter>);
    await open();
    const select = screen.getByRole("combobox", { name: "Brickwork status" });
    expect(screen.getByRole("option", { name: "Verified" })).toBeDisabled();
    expect(select).toBeEnabled();
    // A verified stage is locked for engineers.
    expect(screen.queryByRole("combobox", { name: "Plastering status" })).not.toBeInTheDocument();
  });

  it("shows weight editing for managers", async () => {
    render(<MemoryRouter><AreaCard area={AREA} onChanged={vi.fn()}
      permissions={{ can_manage: true, can_update_stages: true, can_verify_stages: true }} /></MemoryRouter>);
    await open();
    expect(screen.getByText("Edit weights")).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Plastering status" })).toBeInTheDocument();
  });
});
