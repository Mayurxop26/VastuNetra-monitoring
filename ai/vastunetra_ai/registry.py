"""Loads the models once per process and hands out the shared pipeline."""
import threading

from .config import AIConfig

_lock = threading.Lock()
_pipeline = None


def get_pipeline(cfg: AIConfig | None = None):
    """Return the process-wide AnalysisPipeline, loading the models on first use."""
    global _pipeline
    if _pipeline is None:
        with _lock:
            if _pipeline is None:
                from .classify import ZeroShotStageClassifier
                from .pipeline import AnalysisPipeline
                from .segment import Mask2FormerSegmenter

                cfg = cfg or AIConfig()
                _pipeline = AnalysisPipeline(Mask2FormerSegmenter(cfg), ZeroShotStageClassifier(cfg), cfg)
    return _pipeline


def get_classifier(cfg: AIConfig | None = None):
    """Classifier only (used by scripts/evaluate.py)."""
    from .classify import ZeroShotStageClassifier

    return ZeroShotStageClassifier(cfg or AIConfig())


def get_segmenter(cfg: AIConfig | None = None):
    from .segment import Mask2FormerSegmenter

    return Mask2FormerSegmenter(cfg or AIConfig())


_checker = None


def get_authenticity_checker(cfg: AIConfig | None = None):
    """Process-wide AuthenticityChecker. If the AI-image detector cannot load, the checker still
    runs every other signal and reports the detector as an error (never a made-up value)."""
    global _checker
    if _checker is None:
        with _lock:
            if _checker is None:
                from .authenticity import AuthenticityChecker
                from .authenticity.ai_detect import CommunityForensicsDetector

                cfg = cfg or AIConfig()
                try:
                    detector, err = CommunityForensicsDetector(cfg.models_dir, cfg.num_threads), None
                except Exception as exc:  # noqa: BLE001
                    detector, err = None, f"{type(exc).__name__}: {exc}"
                _checker = AuthenticityChecker(detector, detector_error=err)
    return _checker
