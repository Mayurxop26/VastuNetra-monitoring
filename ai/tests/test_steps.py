"""Unit tests for the deterministic pipeline steps (no ML models needed)."""
import json

import cv2
import numpy as np
import pytest
from conftest import ColourRuleClassifier, HalfWallSegmenter, textured_scene, to_jpeg

from vastunetra_ai import LOW_CONFIDENCE_MESSAGE
from vastunetra_ai.align import align
from vastunetra_ai.classify import StageClassification, classify_views
from vastunetra_ai.compare import compare
from vastunetra_ai.confidence import assess, classification_score
from vastunetra_ai.pipeline import AnalysisPipeline
from vastunetra_ai.preprocess import measure_quality, normalise_lighting, prepare
from vastunetra_ai.progress import estimate, progress_between, validate_weights
from vastunetra_ai.stages import STAGES

WEIGHTS = {"excavation": 5, "foundation": 10, "rcc_structure": 20, "brickwork": 15,
           "plastering": 15, "flooring": 12, "painting": 13, "finishing": 10}


# ------------------------------------------------------------ preprocess ----

def test_prepare_resizes_and_measures_quality(cfg):
    img = textured_scene(size=(2000, 1500))
    p = prepare(to_jpeg(img), cfg)
    assert max(p.rgb.shape[:2]) == cfg.max_side and p.original_size == (2000, 1500)
    assert p.gray.shape == p.rgb.shape[:2]
    assert 0 <= p.quality["quality_score"] <= 1


def test_blurry_image_scores_lower():
    sharp = textured_scene()
    blurry = cv2.GaussianBlur(sharp, (31, 31), 0)
    assert measure_quality(blurry)["blur_score"] < measure_quality(sharp)["blur_score"]


def test_dark_image_scores_low_exposure():
    dark = np.full((480, 640, 3), 3, np.uint8)
    assert measure_quality(dark)["exposure_score"] == 0


# ------------------------------------------------------------------ align ----

def test_alignment_recovers_known_shift(cfg):
    cur = textured_scene(1)
    M = np.float32([[np.cos(0.05), -np.sin(0.05), 25], [np.sin(0.05), np.cos(0.05), -15]])
    prev = cv2.warpAffine(cur, cv2.invertAffineTransform(M), (cur.shape[1], cur.shape[0]),
                          borderMode=cv2.BORDER_REFLECT)
    res = align(prev, normalise_lighting(prev), cur, normalise_lighting(cur), cfg)
    assert res.success, res.reason
    assert res.score > 0.6 and res.metrics["inliers"] >= cfg.min_inliers
    inner = np.zeros(res.valid_mask.shape, bool)
    inner[40:-40, 40:-40] = True
    diff = np.abs(res.aligned_previous.astype(int) - cur.astype(int))[res.valid_mask & inner].mean()
    assert diff < 12


def test_alignment_fails_honestly_on_featureless_images(cfg):
    flat = np.full((480, 640, 3), 128, np.uint8)
    res = align(flat, normalise_lighting(flat), flat, normalise_lighting(flat), cfg)
    assert not res.success and res.score == 0 and res.reason
    assert res.aligned_previous.shape == flat.shape


def test_alignment_fails_for_unrelated_photos(cfg):
    a, b = textured_scene(2), textured_scene(3)
    res = align(a, normalise_lighting(a), b, normalise_lighting(b), cfg)
    assert not res.success


# ---------------------------------------------------------------- compare ----

def _labels(shape):
    return HalfWallSegmenter().segment(np.zeros((*shape[:2], 3), np.uint8)).labels


def test_identical_images_have_no_change(cfg):
    img = textured_scene(4)
    g = normalise_lighting(img)
    lab = _labels(img.shape)
    res = compare(img, img, g, g, np.ones(img.shape[:2], bool), lab, lab, cfg, True)
    assert res.ssim_mean == pytest.approx(1.0)
    assert res.changed_fraction == 0 and res.regions == []


def test_painted_rectangle_is_found_as_change_region(cfg):
    prev = textured_scene(5)
    cur = prev.copy()
    cur[50:200, 100:350] = (235, 235, 230)   # "plastered/painted" patch on the wall
    lab = _labels(prev.shape)
    res = compare(prev, cur, normalise_lighting(prev), normalise_lighting(cur), np.ones(prev.shape[:2], bool),
                  lab, lab, cfg, True)
    assert res.regions, "expected a change region"
    box = res.regions[0]["bbox"]
    assert box["x"] <= 110 and box["y"] <= 60 and box["x"] + box["width"] >= 340 and box["y"] + box["height"] >= 190
    assert res.regions[0]["dominant_surface"] == "wall"
    wall = res.surfaces["wall"]
    assert wall["feature_change"]["colour_delta_e"] > 5 and wall["mask_iou"] == pytest.approx(1.0)
    assert any("wall" in n for n in res.notes)


# --------------------------------------------------------------- progress ----

def test_progress_calculation_is_shown():
    calc = estimate("brickwork", WEIGHTS)
    assert calc["total"] == 42.5          # 5 + 10 + 20 + 15 x 0.5
    assert calc["formula"] == "5×1 + 10×1 + 20×1 + 15×0.5 = 42.5"
    statuses = [r["inferred_status"] for r in calc["rows"]]
    assert statuses == ["completed"] * 3 + ["in_progress"] + ["not_started"] * 4


def test_progress_between_and_regression():
    p = progress_between("brickwork", "plastering", WEIGHTS)
    assert p["progress_estimate"] == 57.5 and p["progress_delta"] == 15.0 and p["stages_advanced"] == 1
    assert not p["regressed"]
    back = progress_between("painting", "brickwork", WEIGHTS)
    assert back["regressed"] and back["progress_delta"] < 0
    none = progress_between(None, None, WEIGHTS)
    assert none["progress_estimate"] is None and none["progress_delta"] is None


def test_weights_must_total_100():
    with pytest.raises(ValueError):
        validate_weights({**WEIGHTS, "finishing": 11})
    with pytest.raises(ValueError):
        validate_weights({"brickwork": 100})


# ------------------------------------------------------------- confidence ----

def _cls(top="brickwork", p=0.8, margin=0.7, agreement=1.0):
    return StageClassification({}, top, p, margin, agreement)


class _Align:
    def __init__(self, ok=True, score=0.9):
        self.success, self.score, self.reason = ok, score, None if ok else "no matches"


def test_confident_result_passes_threshold():
    prog = progress_between("brickwork", "plastering", WEIGHTS)
    a = assess(current_cls=_cls("plastering"), previous_cls=_cls(), alignment=_Align(), quality_prev=0.9,
               quality_cur=0.9, progress=prog, threshold=0.6)
    assert a["confidence"] >= 0.6 and not a["needs_manual_review"]


def test_uncertain_result_requires_manual_verification():
    prog = progress_between("brickwork", "plastering", WEIGHTS)
    a = assess(current_cls=_cls("plastering", p=0.2, margin=0.02, agreement=0.5), previous_cls=_cls(),
               alignment=_Align(False, 0), quality_prev=0.9, quality_cur=0.3, progress=prog, threshold=0.6)
    assert a["needs_manual_review"] and a["message"] == LOW_CONFIDENCE_MESSAGE == "Requires manual verification"
    assert len(a["reasons"]) >= 3


def test_regression_always_needs_review():
    prog = progress_between("painting", "brickwork", WEIGHTS)
    a = assess(current_cls=_cls(), previous_cls=_cls("painting"), alignment=_Align(), quality_prev=1,
               quality_cur=1, progress=prog, threshold=0.0)
    assert a["needs_manual_review"] and a["components"]["stage_consistency"] < 1


def test_classification_score_bounds():
    assert classification_score(1 / 9, 0) == 0
    assert classification_score(0.9, 0.5) == 1


# ---------------------------------------------------------- full pipeline ----

def test_views_are_combined(cfg):
    img = textured_scene(6)
    labels = HalfWallSegmenter().segment(img).labels
    res = classify_views(ColourRuleClassifier(), img, labels, cfg)
    assert set(res.views) == {"full", "wall", "floor"}
    assert abs(sum(res.probabilities.values()) - 1) < 1e-6


def test_pipeline_end_to_end_with_test_models(cfg):
    base = textured_scene(7)
    prev = base.copy()
    prev[:, :, 0] = np.clip(prev[:, :, 0].astype(int) + 90, 0, 255)       # reddish = "brickwork" for the stub
    cur = cv2.addWeighted(base, 0.3, np.full_like(base, 200), 0.7, 0)    # grey/light = "plastering"
    out = AnalysisPipeline(HalfWallSegmenter(), ColourRuleClassifier(), cfg).run(to_jpeg(prev), to_jpeg(cur), WEIGHTS)

    assert out.previous_detected_stage == "brickwork" and out.detected_stage == "plastering"
    assert out.progress_estimate == 57.5 and out.progress_delta == 15.0
    assert 0 <= out.confidence <= 1
    assert out.needs_manual_review == (out.confidence < cfg.confidence_threshold)
    assert out.raw["progress"]["current"]["formula"].endswith("= 57.5")
    assert out.model_versions["classifier"]["model"] == "test/colour-rule"
    assert cv2.imdecode(np.frombuffer(out.heatmap_png, np.uint8), cv2.IMREAD_COLOR) is not None
    json.dumps(out.raw)
    json.dumps(out.change_regions)
    assert set(out.raw) >= {"alignment", "segmentation", "comparison", "classification", "progress", "confidence"}


def test_pipeline_is_deterministic(cfg):
    a, b = to_jpeg(textured_scene(8)), to_jpeg(textured_scene(9))
    pipe = AnalysisPipeline(HalfWallSegmenter(), ColourRuleClassifier(), cfg)
    o1, o2 = pipe.run(a, b, WEIGHTS), pipe.run(a, b, WEIGHTS)
    assert o1.confidence == o2.confidence and o1.change_regions == o2.change_regions


def test_stage_list_order():
    assert STAGES[0] == "excavation" and STAGES[-1] == "finishing" and len(STAGES) == 8


# ------------------------------------------------------------ evaluate.py ----

def test_evaluate_metrics_and_thresholds():
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "evaluate", Path(__file__).resolve().parents[1] / "scripts" / "evaluate.py")
    ev = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ev)
    rows = [{"true": "brickwork", "pred": "brickwork", "confidence": 0.9},
            {"true": "brickwork", "pred": "plastering", "confidence": 0.3},
            {"true": "plastering", "pred": "plastering", "confidence": 0.7},
            {"true": "painting", "pred": "plastering", "confidence": 0.5}]
    m = ev.metrics(rows)
    assert m["accuracy"] == 0.5
    assert m["per_class"]["brickwork"]["recall"] == 0.5 and m["per_class"]["plastering"]["precision"] == pytest.approx(1 / 3)
    t = {r["threshold"]: r for r in ev.threshold_table(rows)}
    assert t[0.6]["coverage"] == 0.5 and t[0.6]["accuracy_above"] == 1.0 and t[0.6]["accuracy_below"] == 0.0
    true_labels, pred_labels, matrix = ev.confusion(rows)
    assert true_labels == ["brickwork", "plastering", "painting"]
    assert matrix[0][pred_labels.index("plastering")] == 1 and sum(map(sum, matrix)) == 4


def test_single_image_confidence_bounds():
    from vastunetra_ai.confidence import single_image_confidence

    high, _ = single_image_confidence(_cls(p=0.9, margin=0.8), 1.0)
    low, comps = single_image_confidence(_cls(p=0.15, margin=0.01, agreement=0.3), 0.2)
    assert high > 0.9 and low < 0.3 and set(comps) == {"classification", "view_agreement", "image_quality"}


def test_pipeline_saves_slider_and_segmentation_images(cfg):
    """Module 6 viewer: aligned previous photo + segmentation overlay, both in the current photo's frame."""
    from vastunetra_ai.heatmap import SURFACE_COLOURS

    base = textured_scene(8)
    shifted = np.roll(base, 12, axis=1)                                   # camera moved a little
    out = AnalysisPipeline(HalfWallSegmenter(), ColourRuleClassifier(), cfg).run(to_jpeg(base), to_jpeg(shifted),
                                                                                  WEIGHTS)
    w, h = out.overlay_size
    aligned = cv2.imdecode(np.frombuffer(out.aligned_previous_jpg, np.uint8), cv2.IMREAD_COLOR)
    seg = cv2.cvtColor(cv2.imdecode(np.frombuffer(out.segmentation_png, np.uint8), cv2.IMREAD_COLOR),
                       cv2.COLOR_BGR2RGB)
    assert aligned.shape[:2] == (h, w) and seg.shape[:2] == (h, w)
    legend = out.raw["segmentation"]["legend"]
    assert legend["wall"] == "#%02x%02x%02x" % SURFACE_COLOURS["wall"]
    # the stub labels the top half "wall": its overlay must lean to the wall colour, the bottom half must not
    wall = np.array(SURFACE_COLOURS["wall"], float)
    top = np.abs(seg[: h // 2 - 5].reshape(-1, 3).mean(0) - wall).sum()
    bottom = np.abs(seg[h // 2 + 5:].reshape(-1, 3).mean(0) - wall).sum()
    assert top < bottom
    # alignment undoes the shift: the aligned previous matches the current photo better than the raw previous
    cur_small = cv2.resize(shifted, (w, h))
    raw_small = cv2.resize(base, (w, h))
    aligned_rgb = cv2.cvtColor(aligned, cv2.COLOR_BGR2RGB)
    inner = (slice(20, h - 20), slice(40, w - 40))
    err_aligned = np.abs(aligned_rgb[inner].astype(int) - cur_small[inner]).mean()
    err_raw = np.abs(raw_small[inner].astype(int) - cur_small[inner]).mean()
    assert err_aligned < err_raw
