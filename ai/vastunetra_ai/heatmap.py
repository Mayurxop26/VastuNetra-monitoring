"""Change heatmap: the change map as a colour overlay on the current photo, with region boxes."""
import cv2
import numpy as np


def render_heatmap(cur_rgb: np.ndarray, cmap: np.ndarray, regions: list, alpha: float = 0.45) -> bytes:
    colour = cv2.applyColorMap((np.clip(cmap, 0, 1) * 255).astype(np.uint8), cv2.COLORMAP_JET)
    base = cv2.cvtColor(cur_rgb, cv2.COLOR_RGB2BGR)
    out = cv2.addWeighted(base, 1 - alpha, colour, alpha, 0)
    for i, region in enumerate(regions, start=1):
        b = region["bbox"]
        cv2.rectangle(out, (b["x"], b["y"]), (b["x"] + b["width"], b["y"] + b["height"]), (255, 255, 255), 2)
        cv2.putText(out, str(i), (b["x"] + 4, b["y"] + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    ok, buf = cv2.imencode(".png", out)
    if not ok:
        raise RuntimeError("Could not encode heatmap PNG.")
    return buf.tobytes()


# Fixed colour per surface group (RGB), shared with the web legend (backend returns it with the result).
SURFACE_COLOURS = {
    "other": (120, 120, 120), "wall": (230, 126, 34), "floor": (46, 204, 113), "ceiling": (52, 152, 219),
    "opening": (155, 89, 182), "ground": (139, 94, 60), "structure": (231, 76, 60), "building": (241, 196, 15),
    "sky": (135, 206, 235),
}


def render_segmentation(cur_rgb: np.ndarray, labels: np.ndarray, surfaces: tuple, alpha: float = 0.5) -> bytes:
    """Surface groups found by the segmentation model, coloured over the current photo (PNG)."""
    palette = np.array([SURFACE_COLOURS.get(name, (0, 0, 0)) for name in surfaces], dtype=np.uint8)
    lab = labels
    if lab.shape[:2] != cur_rgb.shape[:2]:
        lab = cv2.resize(lab.astype(np.uint8), (cur_rgb.shape[1], cur_rgb.shape[0]), interpolation=cv2.INTER_NEAREST)
    colour = palette[np.clip(lab, 0, len(palette) - 1)]
    out = (cur_rgb.astype(np.float32) * (1 - alpha) + colour.astype(np.float32) * alpha).astype(np.uint8)
    # thin dark outlines between surface groups make the regions readable
    edges = cv2.morphologyEx(lab.astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0
    out[edges] = (20, 20, 20)
    ok, buf = cv2.imencode(".png", cv2.cvtColor(out, cv2.COLOR_RGB2BGR))
    if not ok:
        raise RuntimeError("Could not encode segmentation PNG.")
    return buf.tobytes()


def render_aligned_previous(aligned_rgb: np.ndarray, valid_mask: np.ndarray | None) -> bytes:
    """The previous photo warped onto the current photo's frame (JPEG); areas it does not cover are grey."""
    out = aligned_rgb.copy()
    if valid_mask is not None:
        out[~valid_mask.astype(bool)] = (128, 128, 128)
    ok, buf = cv2.imencode(".jpg", cv2.cvtColor(out, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 88])
    if not ok:
        raise RuntimeError("Could not encode aligned image.")
    return buf.tobytes()
