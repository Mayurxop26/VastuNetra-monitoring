"""Small helpers shared by the pipeline steps."""
import math

import numpy as np


def clip01(x: float) -> float:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return 0.0
    return float(min(1.0, max(0.0, x)))


def r(x, nd: int = 4):
    """Round floats (and nested floats) for JSON output."""
    if isinstance(x, dict):
        return {k: r(v, nd) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [r(v, nd) for v in x]
    if isinstance(x, (np.floating, float)):
        return round(float(x), nd)
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, np.bool_):
        return bool(x)
    return x


def resize_max_side(img: np.ndarray, max_side: int) -> tuple[np.ndarray, float]:
    import cv2

    h, w = img.shape[:2]
    scale = min(1.0, max_side / max(h, w))
    if scale >= 1.0:
        return img, 1.0
    size = (max(1, round(w * scale)), max(1, round(h * scale)))
    return cv2.resize(img, size, interpolation=cv2.INTER_AREA), scale


def model_revision(model, model_id: str, cache_dir: str) -> str | None:
    """Exact commit of the loaded weights (saved with every result for reproducibility).

    Older transformers expose config._commit_hash; newer ones do not, so fall back to the
    Hugging Face cache's refs/main file. None only if neither is available.
    """
    from pathlib import Path

    rev = getattr(model.config, "_commit_hash", None)
    if rev:
        return rev
    ref = Path(cache_dir) / f"models--{model_id.replace('/', '--')}" / "refs" / "main"
    return ref.read_text().strip() if ref.is_file() else None
