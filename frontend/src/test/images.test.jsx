import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, describe, expect, it, vi } from "vitest";
import DropZone from "../components/DropZone";
import { DEFAULT_RULES, checkFileBasics } from "../utils/imageCheck";

vi.mock("../api", () => ({
  imagesApi: {
    get: vi.fn(),
    review: vi.fn(),
    blob: vi.fn(() => Promise.resolve(new Blob(["x"], { type: "image/jpeg" }))),
  },
  authenticityApi: {
    forImage: vi.fn(() => Promise.resolve({ image_id: 7, job: null, report: null,
      permissions: { can_rerun: false, can_review: false, can_see_details: true } })),
  },
  workflowApi: { forImage: vi.fn(), review: vi.fn() },
}));

// eslint-disable-next-line import/first
import { imagesApi, workflowApi } from "../api";

const workflowFor = (canReview, step = "site_review") => ({
  image_id: 7,
  workflow: { step, label: "Waiting for site review", can_approve: true, authenticity: null,
              ai: { state: "not_applicable" },
              steps: [{ key: "uploaded", label: "Uploaded", state: "done" }] },
  ai_suggestion: canReview ? { available: false, reason: "No earlier photo." } : null,
  stages: canReview ? [{ stage: "brickwork", label: "Brickwork", status: "not_started" }] : null,
  history: [],
  permissions: { can_review: canReview, can_verify_stages: false },
});
// eslint-disable-next-line import/first
import { ImageModal } from "../pages/images/AreaGalleryPage";

beforeAll(() => {
  URL.createObjectURL = vi.fn(() => "blob:preview");
  URL.revokeObjectURL = vi.fn();
});

const file = (name, size = 1000, type = "image/jpeg") => new File([new Uint8Array(size)], name, { type });

describe("checkFileBasics", () => {
  it("accepts allowed types within the size limit", () => {
    expect(checkFileBasics(file("site.JPG"))).toBeNull();
    expect(checkFileBasics(file("site.webp"))).toBeNull();
  });
  it("rejects other extensions, empty and oversized files", () => {
    expect(checkFileBasics(file("anim.gif"))).toMatch(/only/i);
    expect(checkFileBasics(file("noext"))).toMatch(/only/i);
    expect(checkFileBasics(file("a.jpg", 0))).toMatch(/empty/i);
    expect(checkFileBasics(file("a.jpg", DEFAULT_RULES.max_bytes + 1))).toMatch(/limit/i);
  });
});

describe("DropZone", () => {
  const renderZone = (props = {}) => {
    const onChange = vi.fn();
    const utils = render(<DropZone label="Current photo" file={null} onChange={onChange} rules={DEFAULT_RULES} {...props} />);
    return { onChange, ...utils };
  };

  it("offers camera capture and file browsing", () => {
    const { container } = renderZone();
    expect(screen.getByRole("button", { name: "Take photo" })).toBeInTheDocument();
    expect(container.querySelector('input[capture="environment"]')).not.toBeNull();
  });

  it("rejects an invalid file chosen by the user", () => {
    const { onChange } = renderZone();
    fireEvent.change(screen.getByLabelText("Current photo file"), { target: { files: [file("clip.gif")] } });
    expect(screen.getByRole("alert")).toHaveTextContent(/only/i);
    expect(onChange).toHaveBeenCalledWith(null);
  });

  it("accepts a dropped image", () => {
    const { onChange } = renderZone();
    const good = file("wall.jpg");
    fireEvent.drop(screen.getByTestId("dropzone-Current photo"), { dataTransfer: { files: [good] } });
    expect(onChange).toHaveBeenCalledWith(good);
  });

  it("camera-only mode offers just the camera: no file browsing, drops ignored", () => {
    const { onChange, container } = renderZone({ cameraOnly: true });
    expect(screen.getByRole("button", { name: "Take photo" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Choose file" })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Current photo file")).not.toBeInTheDocument();
    expect(container.querySelector('input[capture="environment"]')).not.toBeNull();
    fireEvent.drop(screen.getByTestId("dropzone-Current photo"), { dataTransfer: { files: [file("old.jpg")] } });
    expect(onChange).not.toHaveBeenCalled();
  });

  it("does not crash when the file is cleared after a preview (e.g. after upload)", () => {
    const props = { label: "Current photo", onChange: vi.fn(), rules: DEFAULT_RULES };
    const { rerender } = render(<DropZone {...props} file={file("wall.jpg")} />);
    rerender(<DropZone {...props} file={null} />);
    expect(screen.getByRole("button", { name: "Take photo" })).toBeInTheDocument();
  });

  it("shows a preview for the selected file and the server error", () => {
    renderZone({ file: file("wall.jpg", 2048), error: "This exact photo has already been uploaded." });
    expect(screen.getByAltText("Current photo preview")).toHaveAttribute("src", "blob:preview");
    expect(screen.getByText(/wall\.jpg · 2 KB/)).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("already been uploaded");
  });
});

describe("ImageModal", () => {
  const image = {
    id: 7, stage_label: "Brickwork", status: "pending_analysis", status_note: null,
    uploaded_at: "2026-12-13T10:00:00+00:00", uploaded_by: { name: "Raju" }, captured_at: null,
    camera: null, software: null, gps: null, width: 800, height: 600, size_bytes: 5000,
    mime_type: "image/jpeg", original_filename: "a.jpg", sha256: "abc", has_exif: false,
    file_url: "/api/images/7/file", exif: {},
  };

  it("shows unknown metadata honestly and hides review for non-reviewers", async () => {
    imagesApi.get.mockResolvedValue({ image, permissions: { can_review: false } });
    workflowApi.forImage.mockResolvedValue(workflowFor(false));
    render(<ImageModal imageId={7} onClose={() => {}} />);
    expect(await screen.findByText("Unknown (no EXIF time)")).toBeInTheDocument();
    expect(screen.getByText("No EXIF metadata in this photo.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
  });

  it("lets reviewers approve through the site review", async () => {
    imagesApi.get.mockResolvedValue({ image, permissions: { can_review: true } });
    workflowApi.forImage.mockResolvedValue(workflowFor(true));
    workflowApi.review.mockResolvedValue({});
    const onChanged = vi.fn();
    render(<ImageModal imageId={7} onClose={() => {}} onChanged={onChanged} />);
    await userEvent.click(await screen.findByRole("button", { name: "Approve" }));
    expect(workflowApi.review).toHaveBeenCalledWith(7, { decision: "approved", note: "", stageUpdate: null });
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
  });

  it("lets reviewers change an earlier decision", async () => {
    imagesApi.get.mockResolvedValue({ image: { ...image, status: "approved" }, permissions: { can_review: true } });
    workflowApi.forImage.mockResolvedValue(workflowFor(true, "approved"));
    imagesApi.review.mockResolvedValue({ ...image, status: "flagged" });
    render(<ImageModal imageId={7} onClose={() => {}} />);
    await userEvent.click(await screen.findByRole("button", { name: "Flag" }));
    expect(imagesApi.review).toHaveBeenCalledWith(7, "flagged", "");
  });
});
