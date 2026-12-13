"""Pixel-forensics signals: Error Level Analysis, noise inconsistency, JPEG grid.

All three look for one region of the image that "behaves differently" from the rest,
which is what a pasted or retouched area tends to do. They are weak on their own
(textures, shadows and phone processing also vary) and are weighted accordingly.
"""
import io

import cv2
import numpy as np
from PIL import Image

from .signals import clear, not_applicable, triggered

FAMILY = "pixel_forensics"
ELA_QUALITY = 90
BLOCK = 16


def _robust_z(values: np.ndarray, floor: float = 1e-6) -> np.ndarray:
    """Outlier score: (value - median) / MAD. `floor` stops tiny spreads from inflating scores."""
    med = np.median(values)
    mad = max(np.median(np.abs(values - med)) * 1.4826, floor)
    return (values - med) / mad


def _block_means(arr: np.ndarray, block: int) -> np.ndarray:
    h, w = (arr.shape[0] // block) * block, (arr.shape[1] // block) * block
    a = arr[:h, :w]
    return a.reshape(h // block, block, w // block, block).mean(axis=(1, 3))


def _outlier_region(z: np.ndarray, z_min: float, min_frac: float, max_frac: float):
    """Largest connected group of outlier blocks; returns (fraction of blocks, mean z, bbox in blocks)."""
    mask = (z > z_min).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    best = None
    for i in range(1, n):
        frac = stats[i, cv2.CC_STAT_AREA] / z.size
        if min_frac <= frac <= max_frac and (best is None or frac > best[0]):
            x, y, w, h = stats[i, :4]
            best = (frac, float(z[labels == i].mean()), [int(x), int(y), int(w), int(h)])
    return best


def _max_side(rgb: np.ndarray, side: int = 1600) -> np.ndarray:
    h, w = rgb.shape[:2]
    s = min(1.0, side / max(h, w))
    return cv2.resize(rgb, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA) if s < 1 else rgb


# --------------------------------------------------------------------- ELA ----

def ela(data: bytes, rgb: np.ndarray, fmt: str):
    """Re-save at JPEG quality 90 and measure how much each area changes.

    Areas that were compressed fewer times (e.g. pasted in) change more. The difference
    is normalised by local detail (edges always change more) before looking for outliers.
    Returns (signal, ela_png_bytes or None).
    """
    key, label, w = "ela", "Error level analysis (ELA)", 0.3
    if fmt != "JPEG":
        return not_applicable(key, FAMILY, label, w, "ELA is only meaningful for JPEG photos."), None
    img = _max_side(rgb)
    buf = io.BytesIO()
    Image.fromarray(img).save(buf, "JPEG", quality=ELA_QUALITY)
    resaved = np.asarray(Image.open(io.BytesIO(buf.getvalue())).convert("RGB"))
    # Luminance only: colour channels are subsampled by JPEG, which makes saturated flat areas
    # look like "high error" in every photo.
    y = lambda a: cv2.cvtColor(a, cv2.COLOR_RGB2YCrCb)[:, :, 0].astype(np.float32)  # noqa: E731
    diff = np.abs(y(img) - y(resaved))

    vis = np.clip(diff * (255.0 / max(1.0, np.percentile(diff, 99.5))), 0, 255).astype(np.uint8)
    ok, png = cv2.imencode(".png", cv2.applyColorMap(vis, cv2.COLORMAP_INFERNO))

    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32)
    detail = np.abs(cv2.Laplacian(gray, cv2.CV_32F))
    ratio = _block_means(diff, BLOCK) / (_block_means(detail, BLOCK) + 4.0)
    z = _robust_z(ratio, floor=0.05 * float(np.median(ratio)) + 1e-3)
    ev = {"resave_quality": ELA_QUALITY, "mean_error_level": float(diff.mean()), "blocks": int(z.size)}
    best = None
    for sign, name in ((1, "higher"), (-1, "lower")):
        reg = _outlier_region(sign * z, 4.0, 0.01, 0.4)
        if reg and (best is None or reg[0] > best[0][0]):
            best = (reg, name)
    if best:
        (frac, mz, bbox), name = best
        ev.update({"region_fraction": frac, "region_mean_z": mz, "direction": name,
                   "region_bbox": [v * BLOCK for v in bbox]})
        strength = min(1.0, (mz - 4) / 6 + frac * 2)
        return (triggered(key, FAMILY, label, w, strength,
                          f"One area ({frac:.0%} of the image) has a clearly {name} error level than the rest – "
                          "it went through different compression (e.g. pasted in from another picture).", ev),
                png.tobytes() if ok else None)
    return clear(key, FAMILY, label, w, "Error level is consistent across the image.", ev), (png.tobytes() if ok else None)


# ------------------------------------------------------------------- noise ----

def noise_inconsistency(rgb: np.ndarray):
    """Camera sensor noise is roughly uniform; a pasted or smoothed area often has a different level."""
    key, label, w = "noise_inconsistency", "Noise inconsistency", 0.35
    img = _max_side(rgb)
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32)
    # Immerkaer (1996) noise estimator: sigma = sqrt(pi/2) / 6 * mean |I * M| per block.
    kernel = np.array([[1, -2, 1], [-2, 4, -2], [1, -2, 1]], np.float32)
    response = np.abs(cv2.filter2D(gray, cv2.CV_32F, kernel))
    b = 32
    h, wd = (gray.shape[0] // b) * b, (gray.shape[1] // b) * b
    sigma = response[:h, :wd].reshape(h // b, b, wd // b, b).mean(axis=(1, 3)) * np.sqrt(np.pi / 2) / 6
    edges = (cv2.Canny(gray.astype(np.uint8), 60, 140) > 0)[:h, :wd].reshape(h // b, b, wd // b, b).mean(axis=(1, 3))
    flat = edges < 0.08                                           # texture inflates noise estimates
    ev = {"blocks": int(sigma.size), "flat_blocks": int(flat.sum())}
    if flat.sum() < 12:
        return not_applicable(key, FAMILY, label, w, "Too few smooth areas to estimate camera noise.", ev)
    vals = np.log(sigma + 0.5)
    z = np.zeros_like(vals)
    z[flat] = _robust_z(vals[flat], floor=0.08)
    best = None
    for sign, name in ((1, "noisier"), (-1, "smoother")):
        reg = _outlier_region(np.where(flat, sign * z, 0), 3.5, 0.02, 0.4)
        if reg and (best is None or reg[0] > best[0][0]):
            best = (reg, name)
    ev["median_noise_sigma"] = float(np.median(sigma[flat]))
    if best:
        (frac, mz, bbox), name = best
        ev.update({"region_fraction": frac, "region_mean_z": mz, "region_bbox": [v * b for v in bbox],
                   "direction": name})
        return triggered(key, FAMILY, label, w, min(1.0, (mz - 3.5) / 5 + frac * 2),
                         f"One area ({frac:.0%} of the image) is clearly {name} than the rest of the photo – "
                         "typical of pasted or retouched regions (also caused by strong shadows or blur).", ev)
    return clear(key, FAMILY, label, w, "Noise level is consistent across smooth areas.", ev)


# --------------------------------------------------------------- JPEG grid ----

def _jpeg_quality(img: Image.Image) -> int | None:
    """Estimate JPEG quality from the luminance quantisation table (IJG scaling)."""
    q = getattr(img, "quantization", None)
    if not q or 0 not in q:
        return None
    std = np.array([16, 11, 10, 16, 24, 40, 51, 61, 12, 12, 14, 19, 26, 58, 60, 55, 14, 13, 16, 24, 40, 57, 69, 56,
                    14, 17, 22, 29, 51, 87, 80, 62, 18, 22, 37, 56, 68, 109, 103, 77, 24, 35, 55, 64, 81, 104, 113, 92,
                    49, 64, 78, 87, 103, 121, 120, 101, 72, 92, 95, 98, 112, 100, 103, 99], np.float64)
    table = np.array(sorted(q[0]) if len(q[0]) != 64 else q[0], np.float64)
    scale = float(np.mean(table / std)) * 100
    quality = (200 - scale) / 2 if scale <= 100 else 5000 / scale
    return int(round(min(100, max(1, quality))))


def jpeg_grid(data: bytes, rgb: np.ndarray, fmt: str):
    """Blocking artefacts should line up with the 8x8 grid at (0,0). A strong second grid at
    another offset means the picture was cropped/shifted after an earlier JPEG compression,
    or contains a pasted JPEG piece."""
    key, label, w = "jpeg_grid", "JPEG compression grid", 0.3
    if fmt != "JPEG":
        return not_applicable(key, FAMILY, label, w, "Only applies to JPEG photos.")
    with Image.open(io.BytesIO(data)) as im:
        quality = _jpeg_quality(im)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    dx = np.abs(np.diff(gray, axis=1)).mean(axis=0)
    dy = np.abs(np.diff(gray, axis=0)).mean(axis=1)
    col = np.array([dx[i::8].mean() for i in range(8)])
    row = np.array([dy[i::8].mean() for i in range(8)])
    # boundary between pixel 7 and 8 of each block is diff index 7 (mod 8)
    col_peak = col / np.median(col)
    row_peak = row / np.median(row)
    aligned = (col_peak[7] + row_peak[7]) / 2
    others = [(col_peak[i] + row_peak[j]) / 2 for i in range(8) for j in range(8) if (i, j) != (7, 7)]
    shifted_x, shifted_y = int(np.argmax(col_peak)), int(np.argmax(row_peak))
    ev = {"estimated_quality": quality, "grid_strength_aligned": float(aligned),
          "strongest_column_phase": shifted_x, "strongest_row_phase": shifted_y}
    if (shifted_x != 7 or shifted_y != 7) and max(col_peak.max(), row_peak.max()) > 1.15 and max(others) > aligned:
        return triggered(key, FAMILY, label, w, min(1.0, (max(col_peak.max(), row_peak.max()) - 1.15) * 3 + 0.3),
                         "Compression blocks do not line up with the image grid – the photo was cropped or "
                         "shifted after an earlier compression (can be harmless cropping, or editing).", ev)
    return clear(key, FAMILY, label, w, "Compression grid is aligned with the image"
                 + (f" (estimated JPEG quality {quality})." if quality else "."), ev)
