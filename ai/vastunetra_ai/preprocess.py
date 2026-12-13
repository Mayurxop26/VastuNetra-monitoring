"""Step 1 - preprocessing: decode, upright, resize, normalise lighting, measure quality."""
import io
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image, ImageOps

from .config import AIConfig
from .utils import clip01, resize_max_side


@dataclass
class PreparedImage:
    rgb: np.ndarray          # HxWx3 uint8, resized, upright
    gray: np.ndarray         # HxW uint8, lighting-normalised (CLAHE) - used for matching / SSIM
    original_size: tuple     # (width, height) before resizing
    scale: float             # resized / original
    quality: dict            # blur, exposure and combined quality score (0..1)


def decode(data: bytes) -> np.ndarray:
    """Bytes -> upright RGB array (EXIF orientation applied, alpha flattened on white)."""
    with Image.open(io.BytesIO(data)) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGBA")
            bg = Image.new("RGB", img.size, (255, 255, 255))
            bg.paste(img, mask=img.split()[-1])
            img = bg
        else:
            img = img.convert("RGB")
        return np.asarray(img).copy()


def measure_quality(rgb: np.ndarray) -> dict:
    """Simple, explainable image-quality measures.

    * blur: variance of the Laplacian (low = blurry). Score = var / 150, capped at 1.
    * exposure: share of nearly black (<10) or nearly white (>245) pixels. Score = 1 - 2 x share.
    * quality_score = blur_score x exposure_score.
    """
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    under = float((gray < 10).mean())
    over = float((gray > 245).mean())
    blur_score = clip01(lap_var / 150.0)
    exposure_score = clip01(1.0 - 2.0 * (under + over))
    return {
        "laplacian_variance": lap_var,
        "brightness_mean": float(gray.mean()),
        "underexposed_fraction": under,
        "overexposed_fraction": over,
        "blur_score": blur_score,
        "exposure_score": exposure_score,
        "quality_score": blur_score * exposure_score,
    }


def normalise_lighting(rgb: np.ndarray) -> np.ndarray:
    """CLAHE on the L channel reduces the effect of different lighting between visits."""
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    return clahe.apply(lab[:, :, 0])


def prepare(data: bytes, cfg: AIConfig) -> PreparedImage:
    rgb = decode(data)
    h, w = rgb.shape[:2]
    resized, scale = resize_max_side(rgb, cfg.max_side)
    return PreparedImage(
        rgb=resized,
        gray=normalise_lighting(resized),
        original_size=(w, h),
        scale=scale,
        quality=measure_quality(resized),
    )
