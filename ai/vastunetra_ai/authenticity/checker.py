"""Runs every authenticity signal for one photo and combines them."""
import io
import time
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageOps

from .. import __version__
from . import ai_detect, copymove, pixel, reuse
from .metadata import metadata_signals
from .scoring import Thresholds, score
from .signals import AuthenticityContext, error


@dataclass
class AuthenticityOutput:
    score: float
    verdict: str
    verdict_label: str
    coverage: float
    needs_review: bool
    message: str
    signals: list                 # list of signal dicts, triggered first
    summary: dict                 # scoring details
    metadata: dict
    phash: str | None
    ela_png: bytes | None
    copymove_png: bytes | None
    model_versions: dict
    timings: dict = field(default_factory=dict)


def decode_rgb(data: bytes) -> np.ndarray:
    with Image.open(io.BytesIO(data)) as img:
        img = ImageOps.exif_transpose(img)
        return np.asarray(img.convert("RGB")).copy()


def _format(data: bytes) -> str:
    with Image.open(io.BytesIO(data)) as img:
        return img.format


class AuthenticityChecker:
    def __init__(self, detector: ai_detect.AIImageDetector | None, thresholds: Thresholds | None = None,
                 detector_error: str | None = None):
        self.detector = detector
        self.detector_error = detector_error
        self.thresholds = thresholds or Thresholds()

    def model_versions(self) -> dict:
        d = self.detector
        return {"pipeline": __version__,
                "ai_detector": {"model": d.model_id, "revision": d.revision} if d else None}

    def run(self, data: bytes, ctx: AuthenticityContext | None = None) -> AuthenticityOutput:
        ctx = ctx or AuthenticityContext()
        timings, signals = {}, []

        def timed(name, fn, *a):
            t0 = time.perf_counter()
            try:
                return fn(*a)
            finally:
                timings[name] = round(time.perf_counter() - t0, 3)

        rgb = decode_rgb(data)
        fmt = _format(data)
        md_signals, md_summary = timed("metadata", metadata_signals, data, ctx)
        signals += md_signals

        ela_png = cm_png = phash = None
        try:
            sig, ela_png = timed("ela", pixel.ela, data, rgb, fmt)
        except Exception as exc:  # noqa: BLE001
            sig = error("ela", pixel.FAMILY, "Error level analysis (ELA)", 0.3, exc)
        signals.append(sig)
        for name, fn, args, label, w in (
            ("noise", pixel.noise_inconsistency, (rgb,), "Noise inconsistency", 0.35),
            ("jpeg_grid", pixel.jpeg_grid, (data, rgb, fmt), "JPEG compression grid", 0.3),
        ):
            try:
                signals.append(timed(name, fn, *args))
            except Exception as exc:  # noqa: BLE001
                signals.append(error(name, pixel.FAMILY, label, w, exc))
        try:
            sig, cm_png = timed("copy_move", copymove.detect, rgb)
        except Exception as exc:  # noqa: BLE001
            sig = error("copy_move", copymove.FAMILY, "Copy-move (cloned region)", 0.6, exc)
        signals.append(sig)
        try:
            sig, phash = timed("reuse", reuse.detect, rgb, ctx.references, decode_rgb)
        except Exception as exc:  # noqa: BLE001
            sig = error("reuse", reuse.FAMILY, "Reused photo", 0.9, exc)
        signals.append(sig)
        if self.detector is None:
            signals.append(error("ai_generated", ai_detect.FAMILY, "AI-generated image detector", 0.7,
                                 RuntimeError(self.detector_error or "detector not loaded")))
        else:
            try:
                signals.append(timed("ai_detector", ai_detect.detect, self.detector, rgb))
            except Exception as exc:  # noqa: BLE001
                signals.append(error("ai_generated", ai_detect.FAMILY, "AI-generated image detector", 0.7, exc))

        if phash is None:
            phash = reuse.phash(rgb)
        summary = score(signals, self.thresholds)
        order = {"triggered": 0, "error": 1, "clear": 2, "not_applicable": 3}
        signals.sort(key=lambda s: (order[s.status], -s.weight * s.strength))
        return AuthenticityOutput(
            score=summary["authenticity_score"], verdict=summary["verdict"], verdict_label=summary["verdict_label"],
            coverage=summary["coverage"], needs_review=summary["needs_review"], message=summary["message"],
            signals=[_jsonable(s.to_dict()) for s in signals], summary=summary, metadata=_jsonable(md_summary),
            phash=phash, ela_png=ela_png, copymove_png=cm_png if any(
                s.key == "copy_move" and s.status == "triggered" for s in signals) else None,
            model_versions=self.model_versions(), timings=timings)


def _jsonable(x):
    if isinstance(x, dict):
        return {str(k): _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_jsonable(v) for v in x]
    if isinstance(x, (np.floating, float)):
        return round(float(x), 4)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, np.bool_):
        return bool(x)
    if isinstance(x, (str, int, bool)) or x is None:
        return x
    return str(x)
