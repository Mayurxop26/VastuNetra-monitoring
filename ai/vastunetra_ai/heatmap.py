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
