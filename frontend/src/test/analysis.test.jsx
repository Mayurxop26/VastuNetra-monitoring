import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api", () => ({
  analysisApi: { forComparison: vi.fn(), start: vi.fn() },
  imagesApi: { blob: vi.fn(() => Promise.resolve(new Blob(["x"], { type: "image/png" }))) },
}));

// eslint-disable-next-line import/first
import { analysisApi } from "../api";
// eslint-disable-next-line import/first
import AnalysisPanel from "../components/AnalysisPanel";

beforeAll(() => {
  URL.createObjectURL = vi.fn(() => "blob:heatmap");
  URL.revokeObjectURL = vi.fn();
});
beforeEach(() => vi.clearAllMocks());

const result = (overrides = {}) => ({
  id: 7,
  detected_stage: "plastering",
  detected_stage_label: "Plastering",
  previous_detected_stage_label: "Brickwork",
  progress_estimate: 57.5,
  progress_delta: 15,
  confidence: 0.82,
  confidence_threshold: 0.6,
  needs_manual_review: false,
  reasons: [],
  confidence_components: { classification: 0.9, alignment: 0.7 },
  progress_calculation: {
    rule: "rule text",
    current: {
      formula: "5×1 + 10×1 + 20×1 + 15×1 + 15×0.5 = 57.5",
      rows: [{ stage: "plastering", label: "Plastering", weight: 15, inferred_status: "in_progress", factor: 0.5, contribution: 7.5 }],
    },
  },
  change_summary: { ssim_mean: 0.71, changed_fraction: 0.2, notes: ["wall: became lighter (L +12.0)."] },
  change_regions: [{ area_fraction: 0.1, dominant_surface: "wall" }],
  heatmap_url: "/api/analysis/results/7/heatmap",
  model_versions: { segmentation: { model: "seg" }, classifier: { model: "clip" } },
  ...overrides,
});

describe("AnalysisPanel", () => {
  it("shows a confident result with the calculation and heatmap", async () => {
    analysisApi.forComparison.mockResolvedValue({ job: { status: "completed" }, result: result() });
    render(<AnalysisPanel comparisonId={1} canStart />);
    expect(await screen.findByText("Plastering")).toBeInTheDocument();
    expect(screen.queryByText("Requires manual verification")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /show details/i }));
    expect(screen.getByText(/= 57.5/)).toBeInTheDocument();
    expect(screen.getByText(/became lighter/)).toBeInTheDocument();
    expect(await screen.findByAltText("Change heatmap")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /re-run analysis/i })).toBeInTheDocument();
  });

  it("shows 'Requires manual verification' with reasons for low confidence", async () => {
    analysisApi.forComparison.mockResolvedValue({
      job: { status: "completed" },
      result: result({ confidence: 0.31, needs_manual_review: true, reasons: ["Photos could not be aligned."] }),
    });
    render(<AnalysisPanel comparisonId={1} canStart={false} />);
    expect(await screen.findByText("Requires manual verification")).toBeInTheDocument();
    expect(screen.getByText("Photos could not be aligned.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /run analysis/i })).not.toBeInTheDocument();
  });

  it("starts an analysis and shows the queued state", async () => {
    analysisApi.forComparison
      .mockResolvedValueOnce({ job: null, result: null })
      .mockResolvedValue({ job: { status: "queued" }, result: null });
    analysisApi.start.mockResolvedValue({ id: 3, status: "queued" });
    render(<AnalysisPanel comparisonId={5} canStart />);
    await userEvent.click(await screen.findByRole("button", { name: "Run analysis" }));
    expect(analysisApi.start).toHaveBeenCalledWith(5);
    expect(await screen.findByText(/waiting for the ai worker/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /run analysis/i })).not.toBeInTheDocument();
  });

  it("shows a failed job without inventing a result", async () => {
    analysisApi.forComparison.mockResolvedValue({ job: { status: "failed", error: "OSError: bad file" }, result: null });
    render(<AnalysisPanel comparisonId={1} canStart />);
    expect(await screen.findByText(/OSError: bad file/)).toBeInTheDocument();
    expect(screen.getByText(/no result was saved/i)).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText(/AI stage/)).not.toBeInTheDocument());
  });
});
