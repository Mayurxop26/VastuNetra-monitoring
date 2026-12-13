"""Reuse detection: is this (a resized / recompressed / screenshotted copy of) an older photo?

1. Perceptual hash (pHash, 64-bit DCT) of this photo and its mirror image, compared with
   the stored hashes of the project's older photos (Hamming distance).
2. A close hash alone is NOT enough on a construction site: two genuine photos of an
   unchanged room from the same spot also look alike. So for close candidates the camera
   noise residuals are compared. Two separate captures have independent sensor noise
   (correlation near 0); a copy of the same capture shares it (high correlation).
Exact byte-identical copies are already rejected at upload by SHA-256 (Module 3).
"""
import cv2
import numpy as np

from .signals import clear, error, triggered

FAMILY = "reuse"
CLOSE_BITS = 10      # candidates for the residual check
NEAR_IDENTICAL_BITS = 4
COPY_RESIDUAL_CORR = 0.35
COMPARE_SIDE = 512


def phash(rgb: np.ndarray) -> str:
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    small = cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA)
    low = cv2.dct(small)[:8, :8].flatten()
    bits = low > np.median(low[1:])
    return f"{int(''.join('1' if b else '0' for b in bits), 2):016x}"


def hamming(a: str, b: str) -> int:
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def _residual(rgb: np.ndarray, size: tuple) -> np.ndarray:
    g = cv2.cvtColor(cv2.resize(rgb, size, interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY).astype(np.float32)
    r = g - cv2.GaussianBlur(g, (0, 0), 1.2)
    return (r - r.mean()) / (r.std() + 1e-6)


def residual_correlation(a: np.ndarray, b: np.ndarray) -> float:
    h, w = a.shape[:2]
    s = COMPARE_SIDE / max(h, w)
    size = (max(8, round(w * s)), max(8, round(h * s)))
    return float((_residual(a, size) * _residual(b, size)).mean())


def detect(rgb: np.ndarray, references: list, decode) -> tuple:
    """Returns (signal, phash_hex). `decode(bytes) -> rgb` loads a reference photo."""
    key, label, w = "reuse", "Reused photo", 0.9
    own = phash(rgb)
    mirrored = phash(rgb[:, ::-1])
    scored = []
    for ref in references:
        if not ref.phash:
            continue
        d = min(hamming(own, ref.phash), hamming(mirrored, ref.phash))
        scored.append((d, ref))
    scored.sort(key=lambda x: x[0])
    ev = {"phash": own, "references_checked": len(scored),
          "closest_distance_bits": scored[0][0] if scored else None}
    if not scored:
        return clear(key, FAMILY, label, w, "No older photos in this project to compare with.", ev), own

    for d, ref in scored:
        if d > CLOSE_BITS:
            break
        try:
            other = decode(ref.load_bytes())
            corr = max(residual_correlation(rgb, other), residual_correlation(rgb[:, ::-1], other))
        except Exception as exc:  # noqa: BLE001
            return error(key, FAMILY, label, w, exc), own
        match = {"distance_bits": d, "residual_correlation": corr, "same_project": ref.same_project}
        if ref.same_project:
            match["image_id"] = ref.image_id
        if corr >= COPY_RESIDUAL_CORR:
            ev["match"] = match
            where = f"older photo #{ref.image_id} of this project" if ref.same_project else \
                "a photo in another project"
            return triggered(key, FAMILY, label, w, min(1.0, 0.6 + corr), f"This is a copy of {where} "
                             f"(hash distance {d}/64 bits, shared camera noise {corr:.2f}).", ev,
                             strong=corr >= 0.6), own
        ev.setdefault("similar_scenes", []).append(match)
    near = [m for m in ev.get("similar_scenes", []) if m["distance_bits"] <= NEAR_IDENTICAL_BITS]
    if near:
        m = near[0]
        where = f"older photo #{m['image_id']}" if m["same_project"] else "a photo in another project"
        return triggered(key, FAMILY, label, w, 0.4,
                         f"Almost identical to {where} (hash distance {m['distance_bits']}/64 bits) but the camera "
                         "noise differs: either a new photo of an unchanged view, or a cropped/edited copy. "
                         "Check manually.", ev), own
    if ev.get("similar_scenes"):
        return clear(key, FAMILY, label, w, "Looks like an older photo of the same view, but the camera noise is "
                     "different – a new capture, not a copy.", ev), own
    return clear(key, FAMILY, label, w, "Not similar to any older photo of this project.", ev), own
