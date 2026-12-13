"""Test helpers. The stand-in models here exist ONLY for tests: they make the
pipeline's deterministic parts testable without downloading the real models."""
import io
import os

os.environ.setdefault("HF_HUB_OFFLINE", "1")  # tests never download models

import cv2
import numpy as np
import pytest
from PIL import Image

from vastunetra_ai.classify import StageClassifier
from vastunetra_ai.config import AIConfig
from vastunetra_ai.segment import Segmenter, SegmentationResult, fractions_of
from vastunetra_ai.stages import CLASSES
from vastunetra_ai.surfaces import SURFACE_ID


def textured_scene(seed: int = 0, size=(640, 480)) -> np.ndarray:
    """A feature-rich synthetic 'site photo': random rectangles and circles on noise."""
    rng = np.random.default_rng(seed)
    w, h = size
    img = (rng.integers(90, 160, (h, w, 3))).astype(np.uint8)
    img = cv2.GaussianBlur(img, (5, 5), 0)
    for _ in range(80):
        x, y = int(rng.integers(0, w - 40)), int(rng.integers(0, h - 40))
        color = tuple(int(c) for c in rng.integers(0, 255, 3))
        if rng.random() < 0.5:
            cv2.rectangle(img, (x, y), (x + int(rng.integers(10, 60)), y + int(rng.integers(10, 60))), color, -1)
        else:
            cv2.circle(img, (x, y), int(rng.integers(5, 25)), color, -1)
    return img


def to_jpeg(rgb: np.ndarray, quality: int = 95) -> bytes:
    out = io.BytesIO()
    Image.fromarray(rgb).save(out, format="JPEG", quality=quality)
    return out.getvalue()


class HalfWallSegmenter(Segmenter):
    """Test stand-in: top 60% = wall, bottom 40% = floor."""

    model_id = "test/half-wall"
    revision = "test"

    def segment(self, rgb):
        h, w = rgb.shape[:2]
        labels = np.full((h, w), SURFACE_ID["wall"], np.uint8)
        labels[int(h * 0.6):] = SURFACE_ID["floor"]
        return SegmentationResult(labels, fractions_of(labels))


class ColourRuleClassifier(StageClassifier):
    """Test stand-in: reddish images -> brickwork, otherwise grey/light -> plastering.

    Deterministic function of the pixels, so tests can predict the pipeline's output.
    """

    model_id = "test/colour-rule"
    revision = "test"

    def class_probabilities(self, rgb):
        r, g, b = (float(rgb[:, :, i].mean()) for i in range(3))
        probs = np.full(len(CLASSES), 0.02)
        target = "brickwork" if r > g + 20 and r > b + 20 else "plastering"
        probs[CLASSES.index(target)] = 0.8
        return probs / probs.sum()


@pytest.fixture
def cfg():
    return AIConfig(models_dir="unused", num_threads=1)
