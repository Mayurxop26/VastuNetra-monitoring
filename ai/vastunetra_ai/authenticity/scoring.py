"""Combine signals into an authenticity score and a verdict.

  suspicion          = 1 - Π (1 - weight_i x strength_i)     over triggered signals ("noisy-OR")
  authenticity_score = 1 - suspicion
  coverage           = share of the 5 signal families that could actually run

Verdicts (never from one ordinary signal alone):
  likely_manipulated  suspicion >= 0.70 AND (a "strong" signal such as AI-generator metadata or a
                      confirmed reused photo, OR >= 2 families with strength >= 0.5)
  suspicious          suspicion >= 0.35, or ANY signal fired other than "missing EXIF"
                      (missing EXIF alone is normal for WhatsApp photos)
  authentic           nothing fired except possibly missing EXIF, and coverage >= 0.8
                      ("no signs of manipulation found" - not proof)
  inconclusive        otherwise (too few checks could run)
These numbers are starting values, documented, not calibrated probabilities.
"""
from dataclasses import dataclass

from .. import LOW_CONFIDENCE_MESSAGE
from .signals import CLEAR, FAMILIES, TRIGGERED

WEAK_ALONE = {"missing_exif"}   # never enough to leave "authentic" on its own
VERDICTS = ("authentic", "suspicious", "likely_manipulated", "inconclusive")
VERDICT_LABELS = {
    "authentic": "Authentic – no signs of manipulation found",
    "suspicious": "Suspicious",
    "likely_manipulated": "Likely Manipulated",
    "inconclusive": "Inconclusive – manual verification required",
}


@dataclass
class Thresholds:
    likely: float = 0.70
    suspicious: float = 0.35
    min_coverage: float = 0.8
    family_strength: float = 0.5


def score(signals: list, t: Thresholds | None = None) -> dict:
    t = t or Thresholds()
    fired = [s for s in signals if s.status == TRIGGERED]
    keep = 1.0
    for s in fired:
        keep *= 1 - s.weight * s.strength
    suspicion = 1 - keep

    covered = {s.family for s in signals if s.status in (TRIGGERED, CLEAR)}
    coverage = len(covered & set(FAMILIES)) / len(FAMILIES)
    strong_families = sorted({s.family for s in fired if s.strength >= t.family_strength})
    hard = [s.key for s in fired if s.strong and s.strength >= 0.8]
    meaningful = [s.key for s in fired if s.key not in WEAK_ALONE]

    if suspicion >= t.likely and (hard or len(strong_families) >= 2):
        verdict = "likely_manipulated"
    elif suspicion >= t.suspicious or meaningful:
        verdict = "suspicious"
    elif coverage >= t.min_coverage:
        verdict = "authentic"
    else:
        verdict = "inconclusive"

    review = verdict != "authentic"
    return {
        "authenticity_score": round(1 - suspicion, 4),
        "suspicion": round(suspicion, 4),
        "coverage": round(coverage, 4),
        "verdict": verdict,
        "verdict_label": VERDICT_LABELS[verdict],
        "needs_review": review,
        "message": LOW_CONFIDENCE_MESSAGE if review else "No signs of manipulation found by the automatic checks.",
        "triggered": [s.key for s in sorted(fired, key=lambda s: -s.weight * s.strength)],
        "families_triggered": strong_families,
        "families_covered": sorted(covered),
        "decisive_signals": hard,
        "thresholds": t.__dict__,
    }
