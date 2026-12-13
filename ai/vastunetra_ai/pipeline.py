"""The full analysis pipeline for one previous/current photo pair.

    preprocess -> align -> segment -> compare -> classify stage -> estimate progress -> confidence

Each step is a separate module with a small interface. The two model-based steps
(Segmenter, StageClassifier) are passed in, so they are loaded once and can be swapped.
"""
import time
from dataclasses import dataclass, field

from . import __version__
from .align import align, warp_labels
from .classify import StageClassifier, classify_views
from .compare import compare
from .confidence import assess
from .config import AIConfig
from .heatmap import SURFACE_COLOURS, render_aligned_previous, render_heatmap, render_segmentation
from .preprocess import prepare
from .progress import progress_between
from .segment import Segmenter
from .stages import STAGES
from .surfaces import SURFACES
from .utils import r


@dataclass
class AnalysisOutput:
    detected_stage: str | None
    previous_detected_stage: str | None
    progress_estimate: float | None
    progress_delta: float | None
    confidence: float
    needs_manual_review: bool
    message: str
    change_regions: list
    heatmap_png: bytes
    model_versions: dict
    aligned_previous_jpg: bytes | None = None   # previous photo warped onto the current frame (slider view)
    segmentation_png: bytes | None = None       # surface groups of the current photo (overlay)
    overlay_size: tuple | None = None           # (width, height) of both images above
    raw: dict = field(default_factory=dict)   # every intermediate number, JSON-safe


class AnalysisPipeline:
    def __init__(self, segmenter: Segmenter, classifier: StageClassifier, cfg: AIConfig | None = None):
        self.cfg = cfg or AIConfig()
        self.segmenter = segmenter
        self.classifier = classifier

    def model_versions(self) -> dict:
        return {
            "pipeline": __version__,
            "segmentation": {"model": self.segmenter.model_id, "revision": self.segmenter.revision},
            "classifier": {"model": self.classifier.model_id, "revision": self.classifier.revision},
        }

    def run(self, previous_bytes: bytes, current_bytes: bytes, stage_weights: dict) -> AnalysisOutput:
        cfg = self.cfg
        timings = {}

        def timed(name, fn, *args, **kwargs):
            t0 = time.perf_counter()
            out = fn(*args, **kwargs)
            timings[name] = timings.get(name, 0.0) + time.perf_counter() - t0
            return out

        prev = timed("preprocess", prepare, previous_bytes, cfg)
        cur = timed("preprocess", prepare, current_bytes, cfg)
        alignment = timed("align", align, prev.rgb, prev.gray, cur.rgb, cur.gray, cfg)

        prev_seg = timed("segment", self.segmenter.segment, prev.rgb)
        cur_seg = timed("segment", self.segmenter.segment, cur.rgb)
        prev_labels_aligned = warp_labels(prev_seg.labels, alignment.homography, cur.rgb.shape)

        aligned_gray = timed("align", _gray_for, alignment.aligned_previous)
        change = timed("compare", compare, alignment.aligned_previous, cur.rgb, aligned_gray, cur.gray,
                       alignment.valid_mask, prev_labels_aligned, cur_seg.labels, cfg, alignment.success)

        prev_cls = timed("classify", classify_views, self.classifier, prev.rgb, prev_seg.labels, cfg)
        cur_cls = timed("classify", classify_views, self.classifier, cur.rgb, cur_seg.labels, cfg)
        prev_stage = prev_cls.top_class if prev_cls.top_class in STAGES else None
        cur_stage = cur_cls.top_class if cur_cls.top_class in STAGES else None

        progress = timed("progress", progress_between, prev_stage, cur_stage, stage_weights)
        conf = assess(current_cls=cur_cls, previous_cls=prev_cls, alignment=alignment,
                      quality_prev=prev.quality["quality_score"], quality_cur=cur.quality["quality_score"],
                      progress=progress, threshold=cfg.confidence_threshold)
        heatmap = timed("heatmap", render_heatmap, cur.rgb, change.change_map, change.regions)
        aligned_jpg = timed("heatmap", render_aligned_previous, alignment.aligned_previous, alignment.valid_mask)
        seg_png = timed("heatmap", render_segmentation, cur.rgb, cur_seg.labels, SURFACES)

        raw = {
            "images": {
                "previous": {"original_size": prev.original_size, "analysed_size": prev.rgb.shape[1::-1],
                             "quality": prev.quality},
                "current": {"original_size": cur.original_size, "analysed_size": cur.rgb.shape[1::-1],
                            "quality": cur.quality},
            },
            "alignment": {"success": alignment.success, "score": alignment.score, "reason": alignment.reason,
                          "homography": alignment.homography, **alignment.metrics},
            "segmentation": {"previous": prev_seg.fractions, "current": cur_seg.fractions,
                             "legend": {name: "#%02x%02x%02x" % SURFACE_COLOURS[name] for name in SURFACES}},
            "comparison": {"ssim_mean": change.ssim_mean, "changed_fraction": change.changed_fraction,
                           "threshold": change.threshold, "surfaces": change.surfaces, "notes": change.notes},
            "classification": {
                "previous": _cls_dict(prev_cls),
                "current": _cls_dict(cur_cls),
            },
            "progress": progress,
            "confidence": conf,
            "timings_seconds": timings,
        }
        return AnalysisOutput(
            detected_stage=cur_stage,
            previous_detected_stage=prev_stage,
            progress_estimate=progress["progress_estimate"],
            progress_delta=progress["progress_delta"],
            confidence=round(conf["confidence"], 4),
            needs_manual_review=conf["needs_manual_review"],
            message=conf["message"],
            change_regions=r(change.regions),
            heatmap_png=heatmap,
            aligned_previous_jpg=aligned_jpg,
            segmentation_png=seg_png,
            overlay_size=(int(cur.rgb.shape[1]), int(cur.rgb.shape[0])),
            model_versions=self.model_versions(),
            raw=r(raw),
        )


def _gray_for(rgb):
    from .preprocess import normalise_lighting

    return normalise_lighting(rgb)


def _cls_dict(c) -> dict:
    return {"top_class": c.top_class, "top_probability": c.top_probability, "margin": c.margin,
            "agreement": c.agreement, "probabilities": c.probabilities, "views": c.views}
