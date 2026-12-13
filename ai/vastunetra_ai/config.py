"""Pipeline settings. Every value can be overridden with an environment variable."""
import os
from dataclasses import dataclass, field
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
DEFAULT_MODELS_DIR = PACKAGE_DIR.parent / "models_cache"

SEGMENTATION_MODELS = {
    "mask2former": "facebook/mask2former-swin-tiny-ade-semantic",
}
CLASSIFIER_MODELS = {
    "clip": "openai/clip-vit-base-patch32",
    "siglip": "google/siglip-base-patch16-224",
}


def _f(name: str, default: float) -> float:
    return float(os.getenv(name, default))


@dataclass
class AIConfig:
    segmentation_model: str = field(default_factory=lambda: os.getenv(
        "AI_SEGMENTATION_MODEL", SEGMENTATION_MODELS["mask2former"]))
    classifier_model: str = field(default_factory=lambda: os.getenv(
        "AI_CLASSIFIER_MODEL", CLASSIFIER_MODELS["clip"]))
    models_dir: str = field(default_factory=lambda: os.getenv("AI_MODELS_DIR") or str(DEFAULT_MODELS_DIR))
    num_threads: int = field(default_factory=lambda: int(os.getenv("AI_NUM_THREADS", os.cpu_count() or 4)))

    # Below this the result is marked "Requires manual verification".
    confidence_threshold: float = field(default_factory=lambda: _f("AI_CONFIDENCE_THRESHOLD", 0.60))

    # Preprocessing
    max_side: int = 1024            # images are resized so the longest side is at most this
    segmentation_max_side: int = 512  # smaller copy fed to the segmentation model (CPU speed)

    # Alignment (ORB + RANSAC homography)
    orb_features: int = 5000
    match_ratio: float = 0.75       # Lowe ratio test
    min_good_matches: int = 12
    min_inliers: int = 15
    min_coverage: float = 0.40      # share of the current frame covered by the warped previous image

    # Change detection
    min_change_threshold: float = 0.20  # change-map values below this are never "change"
    min_region_fraction: float = 0.005  # ignore change blobs smaller than 0.5% of the image
    max_regions: int = 20

    # Stage classification: which crops are classified in addition to the full image
    min_surface_fraction: float = 0.05
    view_weights: dict = field(default_factory=lambda: {"full": 0.5, "wall": 0.3, "floor": 0.2})
