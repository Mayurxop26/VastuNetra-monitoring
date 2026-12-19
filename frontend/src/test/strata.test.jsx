import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { LevelLine, StageStrata, STAGE_ORDER } from "../components/strata";

const stages = STAGE_ORDER.map((stage, i) => ({
  stage, label: stage, weight_percent: [5, 10, 20, 15, 15, 12, 13, 10][i],
  status: i < 2 ? "verified" : i === 2 ? "in_progress" : "not_started",
}));

describe("StageStrata", () => {
  it("draws one segment per stage, sized by weight, and names the current stage", () => {
    const { container } = render(<StageStrata stages={stages} label="Kitchen" />);
    const segs = container.querySelectorAll(".strata-seg");
    expect(segs).toHaveLength(8);
    expect(segs[2].className).toContain("strata-in_progress");
    expect(segs[2].style.flexGrow).toBe("20");
    expect(screen.getByRole("img").getAttribute("aria-label")).toMatch(/Kitchen/);
  });
});

describe("LevelLine", () => {
  it("keeps verified, reported and AI readings apart and shows a dash for missing values", () => {
    render(<LevelLine verified={11.2} reported={25.6} ai={null} />);
    expect(screen.getByText("11.2%")).toBeInTheDocument();
    expect(screen.getByText("25.6%")).toBeInTheDocument();
    expect(screen.getByText("–")).toBeInTheDocument();
    expect(screen.queryByText(/0%/)).not.toBeInTheDocument();
  });

  it("shows the AI confidence and can hide the AI reading", () => {
    const { rerender } = render(<LevelLine verified={5} reported={20} ai={56.8} aiConfidence={0.55} aiNeedsReview />);
    expect(screen.getByText(/at 55% confidence/)).toBeInTheDocument();
    rerender(<LevelLine verified={5} reported={20} ai={56.8} showAi={false} />);
    expect(screen.queryByText("AI estimate")).not.toBeInTheDocument();
  });
});
