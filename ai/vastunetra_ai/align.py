"""Step 2 - alignment: ORB features + RANSAC homography, previous image -> current frame.

If alignment fails (different viewpoint, too few matching features) the result says so
and pixel-level comparison is treated as unreliable. Nothing is faked.
"""
from dataclasses import dataclass, field

import cv2
import numpy as np

from .config import AIConfig
from .utils import clip01


@dataclass
class AlignmentResult:
    success: bool
    aligned_previous: np.ndarray        # previous RGB warped (or just resized) to the current frame
    valid_mask: np.ndarray              # True where aligned_previous has real pixels
    homography: list | None
    score: float                        # 0..1 alignment quality
    metrics: dict = field(default_factory=dict)
    reason: str | None = None


def _failed(prev_rgb: np.ndarray, cur_shape: tuple, reason: str, metrics: dict) -> AlignmentResult:
    h, w = cur_shape[:2]
    resized = cv2.resize(prev_rgb, (w, h), interpolation=cv2.INTER_AREA)
    return AlignmentResult(False, resized, np.ones((h, w), bool), None, 0.0, metrics, reason)


def align(prev_rgb: np.ndarray, prev_gray: np.ndarray, cur_rgb: np.ndarray, cur_gray: np.ndarray,
          cfg: AIConfig) -> AlignmentResult:
    orb = cv2.ORB_create(nfeatures=cfg.orb_features)
    kp1, des1 = orb.detectAndCompute(prev_gray, None)
    kp2, des2 = orb.detectAndCompute(cur_gray, None)
    metrics = {"keypoints_previous": len(kp1), "keypoints_current": len(kp2)}
    if des1 is None or des2 is None or len(kp1) < 2 or len(kp2) < 2:
        return _failed(prev_rgb, cur_rgb.shape, "Not enough texture/features to match.", metrics)

    matcher = cv2.BFMatcher(cv2.NORM_HAMMING)
    pairs = matcher.knnMatch(des1, des2, k=2)
    good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < cfg.match_ratio * p[1].distance]
    metrics["good_matches"] = len(good)
    if len(good) < cfg.min_good_matches:
        return _failed(prev_rgb, cur_rgb.shape, f"Only {len(good)} feature matches (need {cfg.min_good_matches}).",
                       metrics)

    src = np.float32([kp1[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    dst = np.float32([kp2[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    H, mask = cv2.findHomography(src, dst, cv2.RANSAC, 5.0)
    if H is None:
        return _failed(prev_rgb, cur_rgb.shape, "Homography could not be estimated.", metrics)

    inliers = int(mask.sum())
    inlier_ratio = inliers / len(good)
    projected = cv2.perspectiveTransform(src[mask.ravel() == 1], H)
    reproj = float(np.linalg.norm(projected - dst[mask.ravel() == 1], axis=2).mean()) if inliers else None
    det = float(np.linalg.det(H[:2, :2]))
    metrics.update({"inliers": inliers, "inlier_ratio": inlier_ratio, "reprojection_error_px": reproj,
                    "homography_determinant": det})

    if inliers < cfg.min_inliers:
        return _failed(prev_rgb, cur_rgb.shape, f"Only {inliers} consistent matches (need {cfg.min_inliers}).",
                       metrics)
    if not 0.2 < det < 5.0:
        return _failed(prev_rgb, cur_rgb.shape, "Implausible transform (extreme scale or flip).", metrics)

    h, w = cur_rgb.shape[:2]
    warped = cv2.warpPerspective(prev_rgb, H, (w, h), flags=cv2.INTER_LINEAR)
    valid = cv2.warpPerspective(np.ones(prev_rgb.shape[:2], np.uint8), H, (w, h), flags=cv2.INTER_NEAREST) > 0
    coverage = float(valid.mean())
    metrics["coverage"] = coverage
    if coverage < cfg.min_coverage:
        return _failed(prev_rgb, cur_rgb.shape, f"Photos overlap only {coverage:.0%} of the frame.", metrics)

    # Score: enough inliers, high inlier ratio, good overlap.
    score = 0.5 * clip01(inliers / 80) + 0.3 * clip01(inlier_ratio / 0.5) + 0.2 * coverage
    return AlignmentResult(True, warped, valid, H.tolist(), clip01(score), metrics)


def warp_labels(labels: np.ndarray, H: list | None, shape: tuple) -> np.ndarray:
    """Warp a segmentation label map with the same homography (nearest neighbour)."""
    h, w = shape[:2]
    if H is None:
        return cv2.resize(labels.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST)
    return cv2.warpPerspective(labels.astype(np.uint8), np.array(H), (w, h), flags=cv2.INTER_NEAREST)
