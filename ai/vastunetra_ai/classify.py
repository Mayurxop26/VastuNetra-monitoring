"""Step 5 - stage classification with a zero-shot image-text model (CLIP or SigLIP).

The full image and the wall / floor crops are each scored against text descriptions of
every stage (stages.STAGE_DESCRIPTIONS); the per-view probabilities are combined with
fixed weights. No training is involved.
"""
from dataclasses import dataclass, field

import numpy as np

from .config import AIConfig
from .stages import CLASSES, prompts_for
from .surfaces import SURFACE_ID
from .utils import model_revision


@dataclass
class StageClassification:
    probabilities: dict               # class -> probability (combined over views)
    top_class: str
    top_probability: float
    margin: float                     # top minus second-best probability
    agreement: float                  # share of views whose own top class equals top_class
    views: dict = field(default_factory=dict)   # view -> {"probabilities", "top_class", "weight"}


class StageClassifier:
    """Interface: returns class probabilities (over stages.CLASSES) for one RGB image."""

    model_id: str = "none"
    revision: str | None = None

    def class_probabilities(self, rgb: np.ndarray) -> np.ndarray:  # pragma: no cover - interface
        raise NotImplementedError


def surface_crop(rgb: np.ndarray, labels: np.ndarray | None, surface: str, min_fraction: float):
    """Bounding-box crop of one surface, or None if the surface is too small."""
    if labels is None:
        return None
    mask = labels == SURFACE_ID[surface]
    if mask.mean() < min_fraction:
        return None
    ys, xs = np.where(mask)
    crop = rgb[ys.min(): ys.max() + 1, xs.min(): xs.max() + 1]
    return crop if min(crop.shape[:2]) >= 32 else None


def classify_views(classifier: StageClassifier, rgb: np.ndarray, labels: np.ndarray | None,
                   cfg: AIConfig) -> StageClassification:
    views = {"full": rgb}
    for surface in ("wall", "floor"):
        crop = surface_crop(rgb, labels, surface, cfg.min_surface_fraction)
        if crop is not None:
            views[surface] = crop

    weights = {v: cfg.view_weights[v] for v in views}
    total_w = sum(weights.values())
    combined = np.zeros(len(CLASSES))
    view_out = {}
    for name, img in views.items():
        probs = classifier.class_probabilities(img)
        combined += probs * weights[name] / total_w
        view_out[name] = {"probabilities": dict(zip(CLASSES, map(float, probs))),
                          "top_class": CLASSES[int(probs.argmax())], "weight": weights[name] / total_w}

    order = np.argsort(combined)[::-1]
    top = CLASSES[order[0]]
    agreement = sum(v["weight"] for v in view_out.values() if v["top_class"] == top)
    return StageClassification(
        probabilities=dict(zip(CLASSES, map(float, combined))),
        top_class=top,
        top_probability=float(combined[order[0]]),
        margin=float(combined[order[0]] - combined[order[1]]),
        agreement=float(agreement),
        views=view_out,
    )


class ZeroShotStageClassifier(StageClassifier):
    """CLIP (openai/clip-vit-base-patch32, MIT) or SigLIP (google/siglip-base-patch16-224, Apache-2.0).

    Text embeddings for all prompts are computed once at load time (prompt ensembling:
    the mean of each class's normalised prompt embeddings).
    """

    def __init__(self, cfg: AIConfig):
        import torch
        from transformers import AutoModel, AutoProcessor

        torch.set_num_threads(cfg.num_threads)
        self.model_id = cfg.classifier_model
        self.processor = AutoProcessor.from_pretrained(self.model_id, cache_dir=cfg.models_dir)
        self.model = AutoModel.from_pretrained(self.model_id, cache_dir=cfg.models_dir)
        self.model.eval()
        self.revision = model_revision(self.model, self.model_id, cfg.models_dir)
        self.is_siglip = self.model.config.model_type == "siglip"
        self.text_embeddings = self._encode_classes()

    @staticmethod
    def _features(output):
        # transformers may return a tensor or a model-output object depending on version.
        return output if hasattr(output, "norm") else output.pooler_output

    def _encode_classes(self):
        import torch

        rows = []
        for cls in CLASSES:
            kwargs = {"padding": "max_length"} if self.is_siglip else {"padding": True}
            inputs = self.processor(text=prompts_for(cls), return_tensors="pt", truncation=True, **kwargs)
            with torch.inference_mode():
                emb = self._features(self.model.get_text_features(**inputs))
            emb = emb / emb.norm(dim=-1, keepdim=True)
            mean = emb.mean(dim=0)
            rows.append(mean / mean.norm())
        return torch.stack(rows)

    def class_probabilities(self, rgb: np.ndarray) -> np.ndarray:
        import torch
        from PIL import Image

        inputs = self.processor(images=Image.fromarray(np.ascontiguousarray(rgb)), return_tensors="pt")
        with torch.inference_mode():
            img = self._features(self.model.get_image_features(**inputs))
            img = img / img.norm(dim=-1, keepdim=True)
            logits = (img @ self.text_embeddings.T) * self.model.logit_scale.exp()
            if self.is_siglip:
                logits = logits + self.model.logit_bias
            probs = logits.softmax(dim=-1)[0]
        return probs.cpu().numpy().astype(np.float64)
