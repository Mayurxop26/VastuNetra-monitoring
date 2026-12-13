"""Module 5 - image authenticity and manipulation checks.

Signals (families): metadata, pixel_forensics (ELA, noise, JPEG grid), copy_move, reuse
(perceptual hash + camera-noise check) and ai_generated (pretrained detector). They are
combined in scoring.py into an authenticity score and one of four verdicts.
"""
from .checker import AuthenticityChecker, AuthenticityOutput
from .scoring import VERDICT_LABELS, VERDICTS
from .signals import AuthenticityContext, ReferencePhoto

__all__ = ["AuthenticityChecker", "AuthenticityOutput", "AuthenticityContext", "ReferencePhoto", "VERDICTS",
           "VERDICT_LABELS"]
