import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api", () => ({
  imagesApi: { blob: vi.fn((url) => Promise.resolve({ url })) },
  analysisApi: { forComparison: vi.fn() },
  workflowApi: {
    forImage: vi.fn(), review: vi.fn(), progress: vi.fn(), timeline: vi.fn(), submissions: vi.fn(), setPlan: vi.fn(),
  },
  notificationsApi: { unreadCount: vi.fn(), list: vi.fn(), read: vi.fn(), readAll: vi.fn() },
}));

/* eslint-disable import/first */
import { analysisApi, notificationsApi, workflowApi } from "../api";
import ComparisonViewer, { BeforeAfterSlider } from "../components/ComparisonViewer";
import NotificationBell from "../components/NotificationBell";
import WorkflowPanel from "../components/WorkflowPanel";
import { AuthContext } from "../context/AuthContext";
import AreaTimelinePage from "../pages/images/AreaTimelinePage";
import MySubmissionsPage from "../pages/images/MySubmissionsPage";
import ProgressPanel from "../pages/projects/ProgressPanel";
import SchedulePanel from "../pages/projects/SchedulePanel";
/* eslint-enable import/first */

beforeAll(() => {
  URL.createObjectURL = vi.fn((b) => `blob:${b.url}`);   // lets tests see which API file an <img> shows
  URL.revokeObjectURL = vi.fn();
});
beforeEach(() => vi.clearAllMocks());

const img = (alt) => screen.findByAltText(alt);

// ------------------------------------------------------------------ viewer ----

describe("BeforeAfterSlider", () => {
  it("moves with the keyboard range and with dragging", async () => {
    render(<BeforeAfterSlider beforeSrc="/api/a" afterSrc="/api/b" beforeLabel="Before" afterLabel="After" />);
    const before = screen.getByTestId("ba-before");
    expect(before.style.clipPath).toBe("inset(0 50% 0 0)");
    fireEvent.change(screen.getByRole("slider"), { target: { value: "20" } });
    expect(before.style.clipPath).toBe("inset(0 80% 0 0)");

    const box = screen.getByTestId("ba-slider");
    box.getBoundingClientRect = () => ({ left: 100, width: 400, top: 0, height: 300 });
    fireEvent.pointerDown(box, { clientX: 400, pointerId: 1 });             // 75%
    expect(before.style.clipPath).toBe("inset(0 25% 0 0)");
    fireEvent.pointerMove(box, { clientX: 900, pointerId: 1 });             // clamped to 100%
    expect(before.style.clipPath).toBe("inset(0 0% 0 0)");
    fireEvent.pointerUp(box, { pointerId: 1 });
    fireEvent.pointerMove(box, { clientX: 100, pointerId: 1 });             // not dragging: no change
    expect(before.style.clipPath).toBe("inset(0 0% 0 0)");
  });
});

const comparison = {
  id: 5,
  previous_image: { id: 1, stage_label: "Brickwork", file_url: "/api/images/1/file" },
  current_image: { id: 2, stage_label: "Plastering", file_url: "/api/images/2/file", width: 800, height: 600 },
};
const result = (o = {}) => ({
  id: 9, detected_stage_label: "Plastering", confidence: 0.42, needs_manual_review: true,
  heatmap_url: "/api/analysis/results/9/heatmap", aligned_previous_url: "/api/analysis/results/9/aligned-previous",
  segmentation_url: "/api/analysis/results/9/segmentation", overlay_size: [800, 600],
  segmentation_legend: { wall: "#e67e22", floor: "#2ecc71" },
  change_summary: { alignment_success: true }, ...o,
});

describe("ComparisonViewer", () => {
  it("uses the aligned photo and switches the overlays", async () => {
    analysisApi.forComparison.mockResolvedValue({ job: { status: "completed" }, result: result() });
    render(<ComparisonViewer comparison={comparison} />);
    expect((await img("Previous (aligned)")).src).toContain("/api/analysis/results/9/aligned-previous");
    expect((await img("Current")).src).toContain("/api/images/2/file");
    expect(screen.getByText(/Requires manual verification/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Change heatmap" }));
    expect((await img("Current + changes")).src).toContain("/heatmap");
    await userEvent.click(screen.getByRole("button", { name: "Segmentation" }));
    expect((await img("Current + surfaces")).src).toContain("/segmentation");
    expect(screen.getByRole("list", { name: "Segmentation colours" })).toHaveTextContent("wall");

    await userEvent.click(screen.getByRole("button", { name: "Side by side" }));
    expect(await img("Previous photo")).toBeInTheDocument();
    expect(screen.queryByRole("slider")).not.toBeInTheDocument();
  });

  it("does not call the previous photo aligned when alignment failed", async () => {
    analysisApi.forComparison.mockResolvedValue({
      job: { status: "completed" },
      result: result({ change_summary: { alignment_success: false, alignment_reason: "Only 14 consistent matches" } }),
    });
    render(<ComparisonViewer comparison={comparison} />);
    expect(await img("Previous (resized, not aligned)")).toBeInTheDocument();
    expect(screen.getByText(/could not be aligned automatically/)).toBeInTheDocument();
  });

  it("explains results from before the viewer images existed", async () => {
    analysisApi.forComparison.mockResolvedValue({
      job: { status: "completed" }, result: result({ aligned_previous_url: null, segmentation_url: null }),
    });
    render(<ComparisonViewer comparison={comparison} />);
    expect(await screen.findByText(/Re-run the analysis/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Segmentation" })).toBeDisabled();
    expect((await img("Previous")).src).toContain("/api/images/1/file");
  });
});

// ---------------------------------------------------------------- workflow ----

const wf = (o = {}) => ({
  image_id: 7,
  workflow: {
    step: "site_review", label: "Waiting for site review", can_approve: true, authenticity: null,
    ai: { state: "done" },
    steps: [{ key: "uploaded", label: "Uploaded", state: "done" },
            { key: "ai_analysis", label: "AI analysis", state: "done", state_label: "Done" }],
  },
  ai_suggestion: {
    available: true, stage: "plastering", stage_label: "Plastering", suggested_status: "in_progress",
    explanation: "The AI sees Plastering work.", confidence: 0.45, needs_manual_review: true,
    message: "Requires manual verification", matches_declared_stage: false,
  },
  stages: [{ stage: "brickwork", label: "Brickwork", status: "completed" },
           { stage: "plastering", label: "Plastering", status: "not_started" }],
  history: [{ id: 1, action: "image.uploaded", actor: { name: "Raju" }, details: {}, created_at: "2026-12-13T05:00:00+00:00" }],
  permissions: { can_review: true, can_verify_stages: false },
  ...o,
});

describe("WorkflowPanel", () => {
  it("pre-fills the AI suggestion, flags low confidence and sends the stage update", async () => {
    workflowApi.forImage.mockResolvedValue(wf());
    workflowApi.review.mockResolvedValue({});
    const onChanged = vi.fn();
    render(<WorkflowPanel imageId={7} onChanged={onChanged} />);
    expect(await screen.findByText("Requires manual verification")).toBeInTheDocument();
    expect(screen.getByText(/labelled this photo as a different stage/)).toBeInTheDocument();
    expect(screen.getByLabelText("Stage to update")).toHaveValue("plastering");
    expect(screen.getByLabelText("New stage status")).toHaveValue("in_progress");
    const verified = within(screen.getByLabelText("New stage status")).getByRole("option", { name: /Verified/ });
    expect(verified).toBeDisabled();                                      // engineers cannot verify
    await userEvent.click(screen.getByRole("button", { name: "Approve and update stage" }));
    expect(workflowApi.review).toHaveBeenCalledWith(7, {
      decision: "approved", note: "", stageUpdate: { stage: "plastering", status: "in_progress" } });
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
  });

  it("needs a reason to reject and can skip the stage change", async () => {
    workflowApi.forImage.mockResolvedValue(wf());
    workflowApi.review.mockResolvedValue({});
    render(<WorkflowPanel imageId={7} />);
    await userEvent.click(await screen.findByRole("button", { name: "Reject" }));
    expect(screen.getByText(/write why/)).toBeInTheDocument();
    expect(workflowApi.review).not.toHaveBeenCalled();
    await userEvent.selectOptions(screen.getByLabelText("Stage to update"), "");
    await userEvent.type(screen.getByLabelText("Site review note"), "Wrong room");
    await userEvent.click(screen.getByRole("button", { name: "Reject" }));
    expect(workflowApi.review).toHaveBeenCalledWith(7, { decision: "rejected", note: "Wrong room", stageUpdate: null });
  });

  it("blocks approval while the authenticity review is pending", async () => {
    const data = wf();
    data.workflow = { ...data.workflow, step: "authenticity_review", can_approve: false };
    workflowApi.forImage.mockResolvedValue(data);
    render(<WorkflowPanel imageId={7} />);
    expect(await screen.findByRole("button", { name: /Approve/ })).toBeDisabled();
    expect(screen.getByText(/after the authenticity review/)).toBeInTheDocument();
  });

  it("shows no review form to people who cannot review", async () => {
    workflowApi.forImage.mockResolvedValue(wf({ ai_suggestion: null, stages: null,
                                                permissions: { can_review: false, can_verify_stages: false } }));
    render(<WorkflowPanel imageId={7} />);
    expect(await screen.findByText("Uploaded")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Approve/ })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "History (1)" }));
    expect(screen.getByText(/Raju/)).toBeInTheDocument();
  });
});

// ----------------------------------------------------------- notifications ----

describe("NotificationBell", () => {
  it("shows the unread count, marks a notification read and follows its link", async () => {
    notificationsApi.unreadCount.mockResolvedValue(2);
    notificationsApi.list.mockResolvedValue({ unread_count: 2, items: [
      { id: 4, kind: "upload_to_review", title: "New photo to review: Bedroom 1", body: "Raju uploaded…",
        link: "/reviews?image=12", read: false, created_at: "2026-12-13T05:00:00+00:00" },
    ] });
    notificationsApi.read.mockResolvedValue({});
    render(
      <MemoryRouter initialEntries={["/"]}>
        <Routes>
          <Route path="/" element={<NotificationBell />} />
          <Route path="/reviews" element={<p>Inbox page</p>} />
        </Routes>
      </MemoryRouter>,
    );
    const bell = await screen.findByRole("button", { name: "Notifications, 2 unread" });
    await userEvent.click(bell);
    await userEvent.click(await screen.findByText("New photo to review: Bedroom 1"));
    expect(notificationsApi.read).toHaveBeenCalledWith(4);
    expect(await screen.findByText("Inbox page")).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------- progress ----

describe("ProgressPanel", () => {
  it("keeps verified, reported and AI figures apart and says when the AI estimate is partial", async () => {
    workflowApi.progress.mockResolvedValue({
      project: { verified_percent: 5, reported_percent: 25, delayed_stage_count: 1,
        ai_estimate: { percent: 57.5, areas_with_estimate: 1, area_count: 2, lowest_confidence: 0.82,
          needs_manual_review: true, message: "Requires manual verification",
          reasons: ["Only 1 of 2 areas have an AI estimate."] } },
      areas: [
        { id: 1, name: "Bedroom 1", verified_percent: 5, reported_percent: 25,
          ai_estimate: { percent: 57.5, detected_stage_label: "Plastering", confidence: 0.82, needs_manual_review: false },
          delayed_stages: [{ stage: "foundation", stage_label: "Foundation", label: "Overdue by 2 days" }] },
        { id: 2, name: "Kitchen", verified_percent: 0, reported_percent: 0,
          ai_estimate: { percent: null, reason: "No AI analysis of a non-rejected photo in this area yet." },
          delayed_stages: [] },
      ],
      formulas: { reported: "…" },
    });
    render(<MemoryRouter><ProgressPanel projectId={1} /></MemoryRouter>);
    expect(await screen.findByText("Verified %")).toBeInTheDocument();
    expect(screen.getByText("AI-estimated %")).toBeInTheDocument();
    expect(screen.getByText("Only 1 of 2 areas have an AI estimate.")).toBeInTheDocument();
    expect(screen.getByText(/Not estimated – No AI analysis/)).toBeInTheDocument();
    expect(screen.getByText("Foundation: Overdue by 2 days")).toBeInTheDocument();
  });
});

describe("SchedulePanel", () => {
  const stage = (o) => ({ stage: "foundation", label: "Foundation", status: "in_progress", planned_start: "2026-11-01",
    planned_end: "2026-11-20", actual_start: "2026-11-02", actual_end: null,
    delay: { state: "overdue", delayed: true, label: "Overdue by 23 days" }, ...o });
  const project = (canManage) => ({ delayed_stage_count: 1, permissions: { can_manage: canManage },
    areas: [{ id: 3, name: "Bedroom 1", stages: [stage(), stage({ stage: "flooring", label: "Flooring",
      status: "not_started", planned_start: null, planned_end: null, actual_start: null,
      delay: { state: "no_plan", delayed: false, label: "No planned dates" } })] }] });

  it("flags delayed stages and lets a PM edit the plan", async () => {
    workflowApi.setPlan.mockResolvedValue({});
    const onChanged = vi.fn();
    render(<SchedulePanel project={project(true)} onChanged={onChanged} />);
    expect(screen.getByText("1 delayed stage.")).toBeInTheDocument();
    expect(screen.getByText(/Overdue by 23 days/).closest("tr")).toHaveClass("row-delayed");
    expect(screen.queryByRole("button", { name: "Edit plan for Flooring" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Show all 2 stages/ }));
    await userEvent.click(screen.getByRole("button", { name: "Edit plan for Flooring" }));
    fireEvent.change(screen.getByLabelText("Flooring planned end"), { target: { value: "2026-12-30" } });
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(workflowApi.setPlan).toHaveBeenCalledWith(3, "flooring", { planned_start: null, planned_end: "2026-12-30" });
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
  });

  it("is read-only for people who do not manage the project", () => {
    render(<SchedulePanel project={project(false)} onChanged={() => {}} />);
    expect(screen.queryByRole("button", { name: /Edit plan/ })).not.toBeInTheDocument();
  });
});

// --------------------------------------------------------- timeline / mine ----

describe("AreaTimelinePage", () => {
  it("lists photos and stage changes with times as given (site time)", async () => {
    workflowApi.timeline.mockResolvedValue({
      area: { id: 3, name: "Bedroom 1", project_id: 1 }, times: "Photo times are…",
      items: [
        { type: "photo", when: "2026-02-01T09:00", when_source: "captured",
          image: { id: 7, stage_label: "Brickwork", thumbnail_url: "/api/images/7/thumbnail", uploaded_by: { name: "Raju" } },
          workflow: { step: "approved", label: "Approved", authenticity: { verdict: "authentic", review_status: "not_required" },
            ai: { state: "done", detected_stage_label: "Brickwork", confidence: 0.4, needs_manual_review: true },
            steps: [{}, { state_label: "Done" }] } },
        { type: "stage_change", when: "2026-02-02T10:30", stage: "brickwork", stage_label: "Brickwork",
          status_before: "not_started", status_after: "in_progress", actor: "Priya", via: "photo_review" },
      ],
    });
    render(
      <MemoryRouter initialEntries={["/areas/3/timeline"]}>
        <Routes><Route path="/areas/:areaId/timeline" element={<AreaTimelinePage />} /></Routes>
      </MemoryRouter>,
    );
    expect(await screen.findByText("2026-02-01 09:00")).toBeInTheDocument();
    expect(screen.getByText(/confidence 40%/)).toBeInTheDocument();
    expect(screen.getByText(/Requires manual verification/)).toBeInTheDocument();
    expect(screen.getByText(/Not started → In progress/)).toBeInTheDocument();
    expect(screen.getByText(/Priya \(photo review\)/)).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Order"), "desc");
    expect(workflowApi.timeline).toHaveBeenLastCalledWith("3", "desc");
  });
});

describe("MySubmissionsPage", () => {
  it("shows a Worker the status of their photos and why one was rejected", async () => {
    workflowApi.submissions.mockResolvedValue({ page: 1, pages: 1, total: 2, items: [
      { image: { id: 1, stage_label: "Brickwork", area_name: "Bedroom 1", uploaded_at: "2026-12-13T05:00:00+00:00",
                 thumbnail_url: "/api/images/1/thumbnail", status_note: "Wrong room" },
        workflow: { step: "rejected" }, project: { name: "Lake View" } },
      { image: { id: 2, stage_label: "Plastering", area_name: "Kitchen", uploaded_at: "2026-12-13T06:00:00+00:00",
                 thumbnail_url: "/api/images/2/thumbnail" },
        workflow: { step: "ai_analysis", label: "Waiting for AI analysis" }, project: { name: "Lake View" } },
    ] });
    render(
      <AuthContext.Provider value={{ user: { role: "worker", name: "Raju" } }}>
        <MemoryRouter><MySubmissionsPage /></MemoryRouter>
      </AuthContext.Provider>,
    );
    expect(await screen.findByText("Rejected")).toBeInTheDocument();
    expect(screen.getByText("Reason: Wrong room")).toBeInTheDocument();
    expect(screen.getByText("Waiting for review")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Upload photo" })).toHaveClass("btn-big");
  });
});
