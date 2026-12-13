"""AI-generated image detection with a pretrained classifier.

Model: Community Forensics ViT-Small/384 (Park & Owens, CVPR 2025), trained on 2.7M images
from 4,803 generators; MIT licence. Hosted on Hugging Face by the community
(buildborderless/CommunityForensics-DeepfakeDet-ViT); the revision is pinned to the one whose
config was checked (ViT-Small, single sigmoid output = probability the image is AI-generated).

Limits (see docs/AI_PIPELINE.md): weaker on heavily compressed/resized photos (WhatsApp),
newer generators, partly AI-edited photos; may react to strong phone processing.
"""
import numpy as np

from .signals import clear, triggered

FAMILY = "ai_generated"
MODEL_ID = "buildborderless/CommunityForensics-DeepfakeDet-ViT"
REVISION = "ac6ee457bea904a373065754107451793b56db00"


class AIImageDetector:
    """Interface: probability (0..1) that an RGB image is AI-generated."""

    model_id = "none"
    revision = None

    def fake_probability(self, rgb: np.ndarray) -> float:  # pragma: no cover - interface
        raise NotImplementedError


class CommunityForensicsDetector(AIImageDetector):
    def __init__(self, models_dir: str, num_threads: int = 4):
        import torch
        from transformers import AutoImageProcessor, ViTForImageClassification

        torch.set_num_threads(num_threads)
        self.model_id, self.revision = MODEL_ID, REVISION
        self.processor = AutoImageProcessor.from_pretrained(MODEL_ID, revision=REVISION, cache_dir=models_dir)
        self.model = ViTForImageClassification.from_pretrained(MODEL_ID, revision=REVISION, cache_dir=models_dir)
        self.model.eval()
        if self.model.config.num_labels != 1:
            raise RuntimeError("Unexpected detector config (expected one sigmoid output).")

    def fake_probability(self, rgb: np.ndarray) -> float:
        import torch
        from PIL import Image

        inputs = self.processor(images=Image.fromarray(rgb), return_tensors="pt")
        with torch.inference_mode():
            logit = self.model(**inputs).logits[0, 0]
        return float(torch.sigmoid(logit))


def detect(detector: AIImageDetector, rgb: np.ndarray):
    key, label, w = "ai_generated", "AI-generated image detector", 0.7
    p = detector.fake_probability(rgb)
    ev = {"fake_probability": p, "model": detector.model_id, "revision": detector.revision}
    if p >= 0.5:
        return triggered(key, FAMILY, label, w, min(1.0, (p - 0.5) / 0.4),
                         f"The detector rates this image {p:.0%} likely to be AI-generated.", ev)
    return clear(key, FAMILY, label, w, f"The detector rates this image {p:.0%} likely to be AI-generated "
                 "(below 50%).", ev)
