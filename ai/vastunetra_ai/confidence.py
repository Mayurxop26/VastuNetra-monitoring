"""Step 7 - confidence score.

A rule-based score (0..1), NOT a calibrated probability. It combines components with a
weighted geometric mean so a single very weak component pulls the total down:

    confidence = exp( Σ w_i · ln(max(c_i, 0.01)) ),  Σ w_i = 1

Components (each 0..1):
  classification          current photo: top probability and margin over the runner-up
  view_agreement          share (by weight) of views (full / wall / floor) agreeing with the top stage
  previous_classification same as classification, for the previous photo
  alignment               ORB/RANSAC alignment quality (0.2 floor when alignment failed)
  image_quality           worst of the two photos' blur x exposure scores
  stage_consistency       1.0 if no regression; lower if the stage appears to go backwards

The threshold is configurable (AI_CONFIDENCE_THRESHOLD, default 0.60) and should be tuned
with scripts/evaluate.py on labelled site photos.
"""
import math

from . import LOW_CONFIDENCE_MESSAGE
from .stages import CLASSES
from .utils import clip01

WEIGHTS = {
    "classification": 0.35,
    "view_agreement": 0.15,
    "previous_classification": 0.10,
    "alignment": 0.10,
    "image_quality": 0.15,
    "stage_consistency": 0.15,
}
ALIGNMENT_FLOOR = 0.2


def classification_score(top_probability: float, margin: float) -> float:
    """0 at chance level (1/K), 1 at >= 0.6 probability; margin of 0.3+ counts as fully decisive."""
    chance = 1.0 / len(CLASSES)
    prob_score = clip01((top_probability - chance) / (0.6 - chance))
    margin_score = clip01(margin / 0.3)
    return 0.6 * prob_score + 0.4 * margin_score


def consistency_score(stages_advanced: int | None) -> float:
    if stages_advanced is None or stages_advanced >= 0:
        return 1.0
    return 0.3 if stages_advanced == -1 else 0.1


def combine(components: dict) -> float:
    log_sum = sum(WEIGHTS[k] * math.log(max(components[k], 0.01)) for k in WEIGHTS)
    return clip01(math.exp(log_sum))


SINGLE_IMAGE_KEYS = ("classification", "view_agreement", "image_quality")


def single_image_confidence(cls, quality: float) -> tuple[float, dict]:
    """Confidence for ONE photo (used by scripts/evaluate.py): the same formula restricted to
    the components that exist without a previous photo, weights renormalised to sum to 1."""
    components = {
        "classification": classification_score(cls.top_probability, cls.margin),
        "view_agreement": clip01(cls.agreement),
        "image_quality": clip01(quality),
    }
    total_w = sum(WEIGHTS[k] for k in SINGLE_IMAGE_KEYS)
    log_sum = sum(WEIGHTS[k] / total_w * math.log(max(components[k], 0.01)) for k in SINGLE_IMAGE_KEYS)
    return clip01(math.exp(log_sum)), components


def assess(*, current_cls, previous_cls, alignment, quality_prev: float, quality_cur: float,
           progress: dict, threshold: float) -> dict:
    components = {
        "classification": classification_score(current_cls.top_probability, current_cls.margin),
        "view_agreement": clip01(current_cls.agreement),
        "previous_classification": (classification_score(previous_cls.top_probability, previous_cls.margin)
                                    if previous_cls else 1.0),
        "alignment": max(ALIGNMENT_FLOOR, alignment.score) if alignment else 1.0,
        "image_quality": clip01(min(quality_prev, quality_cur)),
        "stage_consistency": consistency_score(progress.get("stages_advanced")),
    }
    confidence = combine(components)

    reasons = []
    if current_cls.top_class not in CLASSES[:-1]:
        reasons.append("The current photo does not look like a construction stage.")
    if previous_cls is not None and previous_cls.top_class not in CLASSES[:-1]:
        reasons.append("The previous photo does not look like a construction stage.")
    if components["classification"] < 0.5:
        reasons.append("Stage prediction is uncertain (low probability or close runner-up).")
    if components["view_agreement"] < 0.6:
        reasons.append("Full image and wall/floor crops disagree about the stage.")
    if alignment is not None and not alignment.success:
        reasons.append(f"Photos could not be aligned: {alignment.reason}")
    if components["image_quality"] < 0.5:
        reasons.append("Low image quality (blur or poor exposure).")
    if progress.get("regressed"):
        reasons.append("Detected stage is earlier than in the previous photo (possible regression).")

    needs_review = (confidence < threshold or progress.get("progress_estimate") is None
                    or bool(progress.get("regressed")))
    return {
        "confidence": confidence,
        "components": components,
        "weights": WEIGHTS,
        "threshold": threshold,
        "needs_manual_review": needs_review,
        "message": LOW_CONFIDENCE_MESSAGE if needs_review else "Confidence above threshold.",
        "reasons": reasons,
    }
