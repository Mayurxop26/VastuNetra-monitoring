import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import AssistantPanel, { linkPath } from "../components/AssistantPanel";

const status = vi.fn();
const ask = vi.fn();
vi.mock("../api", () => ({
  assistantApi: { status: (...a) => status(...a), ask: (...a) => ask(...a) },
}));

const reply = (over = {}) => ({
  answer: "", lines: [], note: null, intent: "project_progress", score: 0.9, understood: "project progress",
  project: null, area: null, sources: [], link: null, confirm: null, choices: [], context: { intent: null }, ...over,
});

function renderPanel(onClose = vi.fn()) {
  render(
    <MemoryRouter initialEntries={["/"]}>
      <Routes>
        <Route path="/" element={<AssistantPanel open onClose={onClose} />} />
        <Route path="/finance" element={<p>Finance page</p>} />
      </Routes>
    </MemoryRouter>,
  );
  return onClose;
}

afterEach(() => { status.mockReset(); ask.mockReset(); });

describe("Ask VastuNetra", () => {
  it("maps server links to website routes", () => {
    expect(linkPath({ page: "project", project_id: 4, tab: "schedule" })).toBe("/projects/4?tab=schedule");
    expect(linkPath({ page: "finance", project_id: 2, tab: "approvals" })).toBe("/finance?project=2&tab=approvals");
    expect(linkPath({ page: "my_photos" })).toBe("/my-submissions");
    expect(linkPath({ page: "photo", area_id: 7, image_id: 3 })).toBe("/areas/7/images");
    expect(linkPath(null)).toBeNull();
  });

  it("shows the role's suggestions and answers with the real lines, note and source", async () => {
    status.mockResolvedValue({ enabled: true, suggestions: ["Project progress", "Budget summary"] });
    ask.mockResolvedValue(reply({
      answer: "Sai Residency: verified 11.2%, reported 25.6%.", lines: ["AI estimate 56.8%"],
      note: "Requires manual verification – the AI figure is an estimate, not a decision.",
      sources: ["Progress roll-up"], context: { intent: "project_progress", project_id: 1 },
    }));
    renderPanel();
    await userEvent.click(await screen.findByRole("button", { name: "Project progress" }));
    expect(ask).toHaveBeenCalledWith("Project progress", { context: null, intent: null });
    expect(await screen.findByText("Sai Residency: verified 11.2%, reported 25.6%.")).toBeInTheDocument();
    expect(screen.getByText(/Requires manual verification/)).toBeInTheDocument();
    expect(screen.getByText("From: Progress roll-up")).toBeInTheDocument();
    expect(screen.getByText("Understood: project progress")).toBeInTheDocument();
  });

  it("sends the last reply's context with a follow-up question", async () => {
    status.mockResolvedValue({ enabled: true, suggestions: [] });
    ask.mockResolvedValueOnce(reply({ answer: "Kitchen: Brickwork", area: { id: 5, name: "Kitchen" },
                                      context: { intent: "area_stage", project_id: 1, area_id: 5 } }))
       .mockResolvedValueOnce(reply({ answer: "Staircase: RCC" }));
    renderPanel();
    const box = await screen.findByLabelText("Your question");
    await userEvent.type(box, "what stage is the kitchen at{enter}");
    await screen.findByText("Kitchen: Brickwork");
    await userEvent.type(box, "and the staircase?{enter}");
    await screen.findByText("Staircase: RCC");
    expect(ask).toHaveBeenLastCalledWith("and the staircase?", {
      context: { intent: "area_stage", project_id: 1, area_id: 5, reuse_area: true }, intent: null });
  });

  it("asks 'Did you mean' and answers Yes with the suggested question type", async () => {
    status.mockResolvedValue({ enabled: true, suggestions: [] });
    ask.mockResolvedValueOnce(reply({ answer: "Did you mean delayed stages?", intent: "confirm",
                                      confirm: { intent: "delays", question: "Did you mean delayed stages?" } }))
       .mockResolvedValueOnce(reply({ answer: "No delayed stages in Sai Residency." }));
    renderPanel();
    await userEvent.type(await screen.findByLabelText("Your question"), "anything overdue{enter}");
    await userEvent.click(await screen.findByRole("button", { name: "Yes" }));
    expect(ask).toHaveBeenLastCalledWith("anything overdue", { context: { intent: null, reuse_area: false }, intent: "delays" });
    expect(await screen.findByText("No delayed stages in Sai Residency.")).toBeInTheDocument();
  });

  it("opens the page from an answer's link and closes the panel", async () => {
    status.mockResolvedValue({ enabled: true, suggestions: [] });
    ask.mockResolvedValue(reply({ answer: "Opening Finance.", link: { page: "finance", label: "Open Finance", auto: true } }));
    const onClose = renderPanel();
    await userEvent.type(await screen.findByLabelText("Your question"), "open finance{enter}");
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(await screen.findByText("Finance page")).toBeInTheDocument();
  });

  it("shows the server's error, e.g. too many questions", async () => {
    status.mockResolvedValue({ enabled: true, suggestions: [] });
    ask.mockRejectedValue({ response: { data: { error: { code: "RATE_LIMITED",
      message: "Too many questions - please wait a minute (limit 30 per minute)." } } } });
    renderPanel();
    await userEvent.type(await screen.findByLabelText("Your question"), "hello{enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("Too many questions");
  });
});
