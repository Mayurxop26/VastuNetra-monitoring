"""Step 3 - semantic segmentation (wall / floor / ceiling / ...) with a pretrained ADE20K model."""
from dataclasses import dataclass

import numpy as np

from .config import AIConfig
from .surfaces import SURFACE_ID, SURFACES, surface_for_label
from .utils import model_revision, resize_max_side


@dataclass
class SegmentationResult:
    labels: np.ndarray        # HxW uint8 surface-group ids (see surfaces.SURFACES)
    fractions: dict           # surface -> share of the image


class Segmenter:
    """Interface: any segmenter returns surface-group labels for an RGB image."""

    model_id: str = "none"
    revision: str | None = None

    def segment(self, rgb: np.ndarray) -> SegmentationResult:  # pragma: no cover - interface
        raise NotImplementedError


def fractions_of(labels: np.ndarray) -> dict:
    total = labels.size
    ids, counts = np.unique(labels, return_counts=True)
    return {SURFACES[i]: float(c / total) for i, c in zip(ids, counts)}


class Mask2FormerSegmenter(Segmenter):
    """facebook/mask2former-swin-tiny-ade-semantic (MIT). Loaded once, CPU inference."""

    def __init__(self, cfg: AIConfig):
        import torch
        from transformers import AutoImageProcessor, Mask2FormerForUniversalSegmentation

        torch.set_num_threads(cfg.num_threads)
        self.cfg = cfg
        self.model_id = cfg.segmentation_model
        self.processor = AutoImageProcessor.from_pretrained(self.model_id, cache_dir=cfg.models_dir)
        self.model = Mask2FormerForUniversalSegmentation.from_pretrained(self.model_id, cache_dir=cfg.models_dir)
        self.model.eval()
        self.revision = model_revision(self.model, self.model_id, cfg.models_dir)
        id2label = self.model.config.id2label
        # ADE20K class id -> our surface-group id
        self.lookup = np.zeros(max(int(k) for k in id2label) + 1, np.uint8)
        for k, name in id2label.items():
            self.lookup[int(k)] = SURFACE_ID[surface_for_label(name)]

    def segment(self, rgb: np.ndarray) -> SegmentationResult:
        import torch
        from PIL import Image

        h, w = rgb.shape[:2]
        small, _ = resize_max_side(rgb, self.cfg.segmentation_max_side)
        inputs = self.processor(images=Image.fromarray(small), return_tensors="pt")
        with torch.inference_mode():
            outputs = self.model(**inputs)
        ade = self.processor.post_process_semantic_segmentation(outputs, target_sizes=[(h, w)])[0]
        labels = self.lookup[ade.cpu().numpy().astype(np.int64)]
        return SegmentationResult(labels, fractions_of(labels))
