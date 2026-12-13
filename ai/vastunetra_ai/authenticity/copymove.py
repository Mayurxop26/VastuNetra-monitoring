"""Copy-move detection: is one part of the photo duplicated elsewhere in the same photo?

SIFT keypoints are matched against the other keypoints of the SAME image (2NN ratio
test, skipping near neighbours). Matches that agree on one geometric transform (RANSAC
affine) form a cloned region. Construction photos are full of repeating texture (bricks,
tiles, blocks), which also produces many self-matches; those spread over many different
offsets, so a result whose matches come from many repeating offsets is not reported.
"""
import cv2
import numpy as np

from .signals import clear, not_applicable, triggered

FAMILY = "copy_move"
MIN_INLIERS = 20
MIN_DISTANCE = 40


def detect(rgb: np.ndarray):
    """Returns (signal, overlay_png_bytes or None)."""
    key, label, w = "copy_move", "Copy-move (cloned region)", 0.6
    h0, w0 = rgb.shape[:2]
    scale = min(1.0, 1200 / max(h0, w0))
    img = cv2.resize(rgb, (round(w0 * scale), round(h0 * scale)), interpolation=cv2.INTER_AREA) if scale < 1 else rgb
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    sift = cv2.SIFT_create(nfeatures=6000, contrastThreshold=0.01)
    kps, des = sift.detectAndCompute(gray, None)
    if des is None or len(kps) < 30:
        return not_applicable(key, FAMILY, label, w, "Too few distinctive features to check for cloning.",
                              {"keypoints": 0 if des is None else len(kps)}), None

    pts = np.float32([k.pt for k in kps])
    matcher = cv2.BFMatcher(cv2.NORM_L2)
    knn = matcher.knnMatch(des, des, k=6)
    pairs = set()
    for i, ms in enumerate(knn):
        ms = [m for m in ms if m.trainIdx != i]
        # generalised 2NN: accept matches while the next neighbour is clearly worse
        for a, b in zip(ms, ms[1:]):
            if a.distance >= 0.5 * b.distance:
                break
            j = a.trainIdx
            if np.linalg.norm(pts[i] - pts[j]) > MIN_DISTANCE:
                pairs.add((min(i, j), max(i, j)))
    ev = {"keypoints": len(kps), "candidate_matches": len(pairs)}
    if len(pairs) < MIN_INLIERS:
        return clear(key, FAMILY, label, w, "No duplicated regions found.", ev), None

    pairs = np.array(sorted(pairs))
    src, dst = pts[pairs[:, 0]], pts[pairs[:, 1]]
    # Orient every pair the same way (left/top point first) so one clone gives one consistent transform.
    swap = (src[:, 0] > dst[:, 0]) | ((src[:, 0] == dst[:, 0]) & (src[:, 1] > dst[:, 1]))
    src[swap], dst[swap] = dst[swap].copy(), src[swap].copy()

    offsets = np.round((dst - src) / 12).astype(int)
    uniq, counts = np.unique(offsets, axis=0, return_counts=True)
    repeating_offsets = int((counts >= 6).sum())
    ev["distinct_offsets_with_6plus_matches"] = repeating_offsets

    M, inl = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=4.0, maxIters=4000)
    n_in = int(inl.sum()) if inl is not None else 0
    ev["consistent_matches"] = n_in
    if M is None or n_in < MIN_INLIERS:
        return clear(key, FAMILY, label, w, "Self-matches do not form a consistent cloned region.", ev), None

    sel = inl.ravel() == 1
    shift = float(np.linalg.norm(M[:, 2]))
    ev.update({"transform": M.round(3).tolist(), "shift_px": shift / scale,
               "source_bbox": _bbox(src[sel] / scale), "target_bbox": _bbox(dst[sel] / scale)})
    if repeating_offsets >= 4 and n_in < 0.5 * len(pairs):
        return clear(key, FAMILY, label, w,
                     "Many repeating matches at different offsets – repetitive texture (e.g. bricks or tiles), "
                     "not a cloned region.", ev), None

    overlay = img.copy()
    for (x1, y1), (x2, y2) in zip(src[sel].astype(int), dst[sel].astype(int)):
        cv2.line(overlay, (x1, y1), (x2, y2), (255, 0, 255), 1)
        cv2.circle(overlay, (x1, y1), 3, (0, 255, 0), -1)
        cv2.circle(overlay, (x2, y2), 3, (255, 0, 0), -1)
    ok, png = cv2.imencode(".png", cv2.cvtColor(overlay, cv2.COLOR_RGB2BGR))
    return (triggered(key, FAMILY, label, w, min(1.0, n_in / 60 + 0.3),
                      f"{n_in} keypoints in one area match another area of the same photo with one consistent "
                      f"shift – a region appears to be copied and pasted.", ev),
            png.tobytes() if ok else None)


def _bbox(p: np.ndarray) -> list:
    return [int(p[:, 0].min()), int(p[:, 1].min()), int(p[:, 0].max()), int(p[:, 1].max())]
