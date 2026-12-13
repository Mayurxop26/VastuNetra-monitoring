"""Step 4 - comparison: SSIM + colour difference -> change map, change regions,
segmentation-mask comparison and colour/texture features per surface.
"""
from dataclasses import dataclass, field

import cv2
import numpy as np
from skimage.feature import local_binary_pattern
from skimage.metrics import structural_similarity

from .config import AIConfig
from .surfaces import SURFACES

LBP_POINTS, LBP_RADIUS = 8, 1
LBP_BINS = LBP_POINTS + 2  # "uniform" LBP


@dataclass
class ChangeResult:
    change_map: np.ndarray            # HxW float32 0..1, 0 outside the valid (overlapping) area
    change_mask: np.ndarray           # HxW bool, thresholded change
    ssim_mean: float | None
    changed_fraction: float
    threshold: float
    regions: list = field(default_factory=list)
    surfaces: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)


# ------------------------------------------------------------- features ----

def colour_texture_features(rgb: np.ndarray, mask: np.ndarray) -> dict | None:
    """Colour (LAB/HSV) and texture (LBP, edges) statistics of the pixels in `mask`."""
    if mask.sum() < 500:
        return None
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV).astype(np.float32)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    lbp = local_binary_pattern(gray, LBP_POINTS, LBP_RADIUS, method="uniform")
    hist, _ = np.histogram(lbp[mask], bins=LBP_BINS, range=(0, LBP_BINS))
    hist = hist / max(1, hist.sum())
    edges = cv2.Canny(gray, 80, 160) > 0
    lab_px = lab[mask]
    return {
        # OpenCV 8-bit LAB: L in 0..255 -> convert to the usual 0..100 scale; a/b offset by 128.
        "lab_mean": [float(lab_px[:, 0].mean() * 100 / 255), float(lab_px[:, 1].mean() - 128),
                     float(lab_px[:, 2].mean() - 128)],
        "lightness_std": float(lab_px[:, 0].std() * 100 / 255),
        "saturation_mean": float(hsv[:, :, 1][mask].mean() / 255),
        "edge_density": float(edges[mask].mean()),
        "lbp_hist": hist.tolist(),
    }


def compare_features(prev: dict | None, cur: dict | None) -> dict | None:
    if prev is None or cur is None:
        return None
    delta_e = float(np.linalg.norm(np.array(cur["lab_mean"]) - np.array(prev["lab_mean"])))
    p, c = np.array(prev["lbp_hist"]), np.array(cur["lbp_hist"])
    chi2 = float(0.5 * np.sum((p - c) ** 2 / (p + c + 1e-9)))
    return {
        "colour_delta_e": delta_e,
        "lightness_change": cur["lab_mean"][0] - prev["lab_mean"][0],
        "saturation_change": cur["saturation_mean"] - prev["saturation_mean"],
        "edge_density_change": cur["edge_density"] - prev["edge_density"],
        "texture_chi2": chi2,
    }


def describe(surface: str, diff: dict) -> list[str]:
    """Plain-language notes derived only from the measured numbers above."""
    notes = []
    if diff["colour_delta_e"] >= 10:
        notes.append(f"{surface}: colour changed noticeably (ΔE {diff['colour_delta_e']:.1f}).")
    if diff["edge_density_change"] <= -0.03:
        notes.append(f"{surface}: surface became smoother (edge density {diff['edge_density_change']:+.3f}).")
    elif diff["edge_density_change"] >= 0.03:
        notes.append(f"{surface}: surface became more textured (edge density {diff['edge_density_change']:+.3f}).")
    if diff["lightness_change"] >= 8:
        notes.append(f"{surface}: became lighter (L {diff['lightness_change']:+.1f}).")
    elif diff["lightness_change"] <= -8:
        notes.append(f"{surface}: became darker (L {diff['lightness_change']:+.1f}).")
    return notes


# ------------------------------------------------------------ change map ----

def change_map(prev_rgb: np.ndarray, cur_rgb: np.ndarray, prev_gray: np.ndarray, cur_gray: np.ndarray,
               valid: np.ndarray) -> tuple[np.ndarray, float | None]:
    """0..1 per-pixel change = mean of structural dissimilarity (SSIM) and LAB colour difference."""
    ssim_value, ssim_map = structural_similarity(prev_gray, cur_gray, full=True, data_range=255)
    dissim = np.clip((1.0 - ssim_map) / 2.0, 0, 1)
    lab_p = cv2.cvtColor(prev_rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    lab_c = cv2.cvtColor(cur_rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    colour = np.clip(np.linalg.norm(lab_c - lab_p, axis=2) / 100.0, 0, 1)
    cmap = cv2.GaussianBlur((0.5 * dissim + 0.5 * colour).astype(np.float32), (0, 0), 3)
    cmap[~valid] = 0
    ssim_valid = float(ssim_map[valid].mean()) if valid.any() else None
    return cmap, ssim_valid


def find_regions(cmap: np.ndarray, valid: np.ndarray, cur_labels: np.ndarray | None,
                 cfg: AIConfig) -> tuple[np.ndarray, float, list]:
    """Threshold (Otsu, never below cfg.min_change_threshold) and extract connected change regions."""
    u8 = (cmap * 255).astype(np.uint8)
    otsu, _ = cv2.threshold(u8[valid] if valid.any() else u8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    threshold = max(cfg.min_change_threshold, float(otsu) / 255.0)
    mask = (cmap >= threshold) & valid
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    mask = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel).astype(bool)

    h, w = cmap.shape
    total = h * w
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    regions = []
    for i in range(1, n):
        x, y, bw, bh, area = stats[i]
        if area / total < cfg.min_region_fraction:
            mask[labels == i] = False
            continue
        region_px = labels == i
        surface_share = {}
        if cur_labels is not None:
            ids, counts = np.unique(cur_labels[region_px], return_counts=True)
            surface_share = {SURFACES[k]: float(c / area) for k, c in zip(ids, counts)}
        regions.append({
            "bbox": {"x": int(x), "y": int(y), "width": int(bw), "height": int(bh)},
            "bbox_relative": {"x": x / w, "y": y / h, "width": bw / w, "height": bh / h},
            "area_fraction": area / total,
            "mean_change": float(cmap[region_px].mean()),
            "dominant_surface": max(surface_share, key=surface_share.get) if surface_share else None,
            "surface_share": surface_share,
        })
    regions.sort(key=lambda r: r["area_fraction"], reverse=True)
    return mask, threshold, regions[: cfg.max_regions]


def compare(prev_rgb, cur_rgb, prev_gray, cur_gray, valid, prev_labels, cur_labels, cfg: AIConfig,
            pixel_reliable: bool) -> ChangeResult:
    cmap, ssim_mean = change_map(prev_rgb, cur_rgb, prev_gray, cur_gray, valid)
    mask, threshold, regions = find_regions(cmap, valid, cur_labels, cfg)
    changed_fraction = float(mask[valid].mean()) if valid.any() else 0.0

    surfaces, notes = {}, []
    if cur_labels is not None:
        for sid, name in enumerate(SURFACES):
            if name in ("other", "sky"):
                continue
            cur_m = cur_labels == sid
            prev_m = prev_labels == sid if prev_labels is not None else None
            cur_frac = float(cur_m.mean())
            prev_frac = float(prev_m.mean()) if prev_m is not None else None
            if cur_frac < 0.01 and (prev_frac or 0) < 0.01:
                continue
            entry = {"previous_fraction": prev_frac, "current_fraction": cur_frac}
            if prev_m is not None and pixel_reliable:
                union = (prev_m | cur_m) & valid
                entry["mask_iou"] = float(((prev_m & cur_m) & valid).sum() / union.sum()) if union.any() else None
                in_surface = cur_m & valid
                entry["changed_fraction"] = float(mask[in_surface].mean()) if in_surface.any() else None
            p_feat = colour_texture_features(prev_rgb, prev_m & valid) if prev_m is not None else None
            c_feat = colour_texture_features(cur_rgb, cur_m)
            diff = compare_features(p_feat, c_feat)
            entry["features_previous"] = p_feat
            entry["features_current"] = c_feat
            entry["feature_change"] = diff
            if diff:
                notes.extend(describe(name, diff))
            surfaces[name] = entry

    if not pixel_reliable:
        notes.insert(0, "Photos could not be aligned; pixel-level change is approximate.")
    return ChangeResult(cmap, mask, ssim_mean, changed_fraction, threshold, regions, surfaces, notes)
