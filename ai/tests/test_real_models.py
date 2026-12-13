"""Runs the REAL pretrained models once. Skipped automatically when they are not downloaded.

Download them with:  python ai/scripts/download_models.py
These tests only check that the models load and produce well-formed, bounded output;
they do not assert any particular stage, because we have no labelled ground truth here
(accuracy is measured with scripts/evaluate.py on real site photos).
"""
import os
import time

import numpy as np
import pytest
from conftest import textured_scene, to_jpeg

from vastunetra_ai.config import AIConfig
from vastunetra_ai.stages import CLASSES, STAGES

WEIGHTS = {"excavation": 5, "foundation": 10, "rcc_structure": 20, "brickwork": 15,
           "plastering": 15, "flooring": 12, "painting": 13, "finishing": 10}


def _models_available() -> bool:
    try:
        from vastunetra_ai.registry import get_pipeline

        get_pipeline()
        return True
    except Exception:  # noqa: BLE001
        return False


pytestmark = [pytest.mark.models,
              pytest.mark.skipif(not _models_available(), reason="pretrained models not downloaded")]


def test_real_pipeline_runs_and_output_is_well_formed():
    from vastunetra_ai.registry import get_pipeline

    pipe = get_pipeline()
    t0 = time.perf_counter()
    out = pipe.run(to_jpeg(textured_scene(11)), to_jpeg(textured_scene(12)), WEIGHTS)
    elapsed = time.perf_counter() - t0
    print(f"\nreal pipeline: {elapsed:.1f}s, stage={out.detected_stage}, confidence={out.confidence}, "
          f"timings={out.raw['timings_seconds']}")

    assert 0 <= out.confidence <= 1
    assert out.detected_stage in (*STAGES, None)
    probs = out.raw["classification"]["current"]["probabilities"]
    assert set(probs) == set(CLASSES) and abs(sum(probs.values()) - 1) < 1e-3
    assert out.model_versions["segmentation"]["model"] == AIConfig().segmentation_model
    assert out.model_versions["classifier"]["revision"]
    # Synthetic shapes are not a construction photo - the pipeline must not be confident about them.
    assert out.needs_manual_review


def test_real_segmenter_labels_cover_image():
    from vastunetra_ai.registry import get_pipeline

    img = textured_scene(13)
    seg = get_pipeline().segmenter.segment(img)
    assert seg.labels.shape == img.shape[:2]
    assert abs(sum(seg.fractions.values()) - 1) < 1e-6
    assert np.issubdtype(seg.labels.dtype, np.integer)


def _detector_available() -> bool:
    try:
        from vastunetra_ai.registry import get_authenticity_checker

        return get_authenticity_checker().detector is not None
    except Exception:  # noqa: BLE001
        return False


@pytest.mark.skipif(not _detector_available(), reason="AI-image detector not downloaded")
def test_real_ai_detector_loads_pinned_revision_and_returns_probability():
    from vastunetra_ai.authenticity.ai_detect import REVISION
    from vastunetra_ai.registry import get_authenticity_checker

    checker = get_authenticity_checker()
    p = checker.detector.fake_probability(textured_scene(21))
    assert 0.0 <= p <= 1.0
    assert checker.model_versions()["ai_detector"]["revision"] == REVISION
    data = to_jpeg(textured_scene(22))
    out = checker.run(data)
    sig = next(s for s in out.signals if s["key"] == "ai_generated")
    from vastunetra_ai.authenticity.checker import decode_rgb

    assert sig["status"] in ("triggered", "clear")
    assert sig["evidence"]["fake_probability"] == pytest.approx(checker.detector.fake_probability(decode_rgb(data)),
                                                                abs=1e-4)
    print(f"\nAI detector on synthetic test images: p_fake={p:.3f}, {sig['evidence']['fake_probability']:.3f}")
