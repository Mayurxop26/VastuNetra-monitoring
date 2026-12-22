import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api", () => ({
  imagesApi: { rules: vi.fn(), upload: vi.fn(), baseline: vi.fn() },
  projectsApi: { meta: vi.fn(), list: vi.fn(), get: vi.fn() },
  analysisApi: { forComparison: vi.fn() },
}));
// The real drop zone decodes images, which jsdom cannot do; a plain file input is enough here.
vi.mock("../components/DropZone", () => ({
  default: ({ label, onChange }) => (
    <label>{label}<input type="file" aria-label={label} onChange={(e) => onChange(e.target.files[0])} /></label>
  ),
}));
vi.mock("../components/AnalysisPanel", () => ({ default: ({ comparisonId }) => <div>Analysis panel {comparisonId}</div> }));
vi.mock("../components/AuthenticityPanel", () => ({ default: ({ imageId }) => <div>Authenticity of image {imageId}</div> }));
vi.mock("../components/ComparisonViewer", () => ({ default: () => <div>Before/after viewer</div> }));
vi.mock("../components/AuthImage", () => ({ default: ({ alt }) => <img alt={alt} /> }));

/* eslint-disable import/first */
import { analysisApi, imagesApi, projectsApi } from "../api";
import AiVerificationPage, { POLL_MS, WORKER_HINT_AFTER_MS } from "../pages/images/AiVerificationPage";
/* eslint-enable import/first */

const UPLOAD = {
  images: [{ id: 11 }, { id: 12 }],
  comparison: { id: 5, previous_image: { id: 11 }, current_image: { id: 12 } },
  paired_with: "your_previous",
  warnings: [],
};
const RESULT = {
  id: 9, detected_stage_label: "Brickwork", previous_detected_stage_label: "Foundation",
  confidence: 0.55, confidence_threshold: 0.6, progress_estimate: 42.5, needs_manual_review: true,
};

function renderPage() {
  return render(<MemoryRouter initialEntries={["/ai-verification?project=1&area=3"]}><AiVerificationPage /></MemoryRouter>);
}
const file = (name) => new File(["x"], name, { type: "image/jpeg" });
async function fillAndRun() {
  renderPage();
  await screen.findByRole("option", { name: "Kitchen walls" });
  fireEvent.change(screen.getByLabelText("3. Stage in the current image"), { target: { value: "brickwork" } });
  await screen.findByText(/Latest approved photo · Foundation/);
  fireEvent.change(screen.getByLabelText("Current image"), { target: { files: [file("after.jpg")] } });
  fireEvent.click(screen.getByRole("button", { name: "Run AI verification" }));
}

beforeEach(() => {
  vi.clearAllMocks();
  imagesApi.rules.mockResolvedValue({ allowed_extensions: ["jpg"], max_bytes: 10485760, min_long_side: 640, min_short_side: 480 });
  projectsApi.meta.mockResolvedValue({ stages: [{ stage: "brickwork", label: "Brickwork" }, { stage: "foundation", label: "Foundation" }] });
  projectsApi.list.mockResolvedValue({ items: [{ id: 1, name: "Demo House" }] });
  projectsApi.get.mockResolvedValue({ id: 1, name: "Demo House", areas: [{ id: 3, name: "Kitchen walls" }] });
  imagesApi.baseline.mockResolvedValue({ image: { id: 7, stage: "foundation", stage_label: "Foundation",
    uploaded_at: "2026-12-01T10:00:00", thumbnail_url: "/api/images/7/thumbnail" }, reason: null });
});
afterEach(() => vi.useRealTimers());

describe("AI verification page", () => {
  it("takes the previous image from the database and asks only for the current one", async () => {
    renderPage();
    await screen.findByRole("option", { name: "Kitchen walls" });
    expect(await screen.findByAltText("Latest approved photo of this area")).toBeInTheDocument();
    expect(imagesApi.baseline).toHaveBeenCalledWith("3");
    expect(screen.queryByLabelText("Previous image")).not.toBeInTheDocument();   // no upload slot for it
    const run = screen.getByRole("button", { name: "Run AI verification" });
    expect(run).toBeDisabled();
    expect(screen.getByText("Choose the stage to continue.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("3. Stage in the current image"), { target: { value: "brickwork" } });
    expect(screen.getByText("Add the current photo to continue.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Current image"), { target: { files: [file("b.jpg")] } });
    expect(run).toBeEnabled();
  });

  it("cannot run while the area has no approved photo", async () => {
    imagesApi.baseline.mockResolvedValue({ image: null, reason: "No approved baseline image for this area yet." });
    renderPage();
    expect(await screen.findByText("No approved photo for this area yet.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("3. Stage in the current image"), { target: { value: "brickwork" } });
    fireEvent.change(screen.getByLabelText("Current image"), { target: { files: [file("b.jpg")] } });
    expect(screen.getByRole("button", { name: "Run AI verification" })).toBeDisabled();
    expect(screen.getByText("This area needs an approved photo first to continue.")).toBeInTheDocument();
  });

  it("uploads the pair through the normal upload and shows the real AI result", async () => {
    imagesApi.upload.mockResolvedValue(UPLOAD);
    analysisApi.forComparison.mockResolvedValue({ job: { status: "completed" }, result: RESULT });
    await fillAndRun();

    expect(await screen.findByText("AI analysis done")).toBeInTheDocument();
    expect(imagesApi.upload).toHaveBeenCalledWith("3",
      { stage: "brickwork", current: expect.any(File) }, expect.any(Function));   // no previous file is sent
    expect(screen.getByText("Brickwork")).toBeInTheDocument();
    expect(screen.getByText("55%")).toHaveClass("warn-text");
    expect(screen.getByText("42.5%")).toBeInTheDocument();
    expect(screen.getByText("Analysis panel 5")).toBeInTheDocument();
    expect(screen.getByText("Before/after viewer")).toBeInTheDocument();
    expect(screen.getByText("Authenticity of image 11")).toBeInTheDocument();
    expect(screen.getByText("Authenticity of image 12")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to review" })).toHaveAttribute("href", "/reviews");
  });

  it("keeps checking until the AI worker has finished", async () => {
    imagesApi.upload.mockResolvedValue(UPLOAD);
    analysisApi.forComparison
      .mockResolvedValueOnce({ job: { status: "queued" }, result: null })
      .mockResolvedValue({ job: { status: "completed" }, result: RESULT });
    await fillAndRun();
    expect(await screen.findByText("Waiting for the AI worker…")).toBeInTheDocument();
    expect(screen.queryByText("Before/after viewer")).not.toBeInTheDocument();
    expect(await screen.findByText("AI analysis done", {}, { timeout: POLL_MS + 2000 })).toBeInTheDocument();
    expect(analysisApi.forComparison).toHaveBeenCalledTimes(2);
  });

  it("explains a long wait after a minute in the queue", async () => {
    imagesApi.upload.mockResolvedValue(UPLOAD);
    analysisApi.forComparison.mockResolvedValue({ job: { status: "queued" }, result: null });
    vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ["setTimeout", "clearTimeout", "Date"] });
    await fillAndRun();
    await screen.findByText("Waiting for the AI worker…");
    expect(screen.queryByText(/If the AI worker is not running/)).not.toBeInTheDocument();
    // One poll at a time, so React can render and schedule the next check in between.
    for (let waited = 0; waited <= WORKER_HINT_AFTER_MS + POLL_MS; waited += POLL_MS) {
      await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS); });
    }
    expect(await screen.findByText(/If the AI worker is not running/)).toBeInTheDocument();
  });

  it("shows the server's message when the upload is refused", async () => {
    imagesApi.upload.mockRejectedValue({ response: { status: 409, data: { error: {
      code: "DUPLICATE_IMAGE", message: "This photo was already uploaded." } } } });
    await fillAndRun();
    expect(await screen.findByRole("alert")).toHaveTextContent("This photo was already uploaded.");
    expect(analysisApi.forComparison).not.toHaveBeenCalled();
  });

  it("explains the location rule and shows the GPS refusal", async () => {
    imagesApi.rules.mockResolvedValue({ allowed_extensions: ["jpg"], max_bytes: 10485760, min_long_side: 640,
      min_short_side: 480, gps_required: true });
    imagesApi.upload.mockRejectedValue({ response: { status: 422, data: { error: {
      code: "GPS_REQUIRED", message: "This photo has no location (GPS). Turn on location in your phone camera." } } } });
    await fillAndRun();
    expect(screen.getByText(/Every photo must have GPS in it/)).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent("This photo has no location (GPS).");
  });

  it("does not show the location note when the rule is off", async () => {
    renderPage();
    await screen.findByRole("option", { name: "Kitchen walls" });
    expect(screen.queryByText(/Every photo must have GPS in it/)).not.toBeInTheDocument();
  });

  it("starts again with an empty photo slot", async () => {
    imagesApi.upload.mockResolvedValue(UPLOAD);
    analysisApi.forComparison.mockResolvedValue({ job: { status: "completed" }, result: RESULT });
    await fillAndRun();
    fireEvent.click(await screen.findByRole("button", { name: "Verify another photo" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Run AI verification" })).toBeDisabled());
  });
});
