"""Module 6 - progress roll-up: stage -> area -> project, three figures kept apart.

* reported %  - stage status set by people (Module 2): sum(weight x factor), factors
                not_started 0, in_progress 0.5, completed 1, verified 1.
* verified %  - only stages an Admin/PM marked `verified` count (full weight).
* AI estimate - the latest AI result of the area whose current photo was not rejected
                (Module 4 rule x planned weights), with its confidence. Areas without one are
                left out of the project mean and reported as "not estimated", never as 0.

Project figure = mean of its areas (every area counts the same, as in Module 2).
"""
from ..extensions import db
from ..models import AnalysisResult, Comparison, Project, SiteArea, SiteImage
from ..models.project import STAGE_LABELS, STAGE_STATUS_FACTOR
from ..utils.time import iso_utc
from . import project_service

LOW_CONFIDENCE_MESSAGE = "Requires manual verification"


def latest_ai_result(area: SiteArea) -> tuple[AnalysisResult | None, str | None]:
    """Latest AI result of the area, skipping results whose current photo was rejected (flagged)."""
    rows = (db.session.query(AnalysisResult)
            .join(Comparison, Comparison.id == AnalysisResult.comparison_id)
            .join(SiteImage, SiteImage.id == Comparison.current_image_id)
            .filter(Comparison.area_id == area.id, SiteImage.status != "flagged")
            .order_by(SiteImage.uploaded_at.desc(), SiteImage.id.desc(), AnalysisResult.id.desc())
            .first())
    if rows is None:
        return None, "No AI analysis of a non-rejected photo in this area yet."
    return rows, None


def area_ai_estimate(area: SiteArea, threshold: float | None = None) -> dict:
    result, reason = latest_ai_result(area)
    if result is None:
        return {"percent": None, "reason": reason}
    base = {
        "result_id": result.id,
        "comparison_id": result.comparison_id,
        "photo_id": result.comparison.current_image_id,
        "photo_uploaded_at": iso_utc(result.comparison.current_image.uploaded_at),
        "analysed_at": iso_utc(result.created_at),
        "detected_stage": result.detected_stage,
        "detected_stage_label": STAGE_LABELS.get(result.detected_stage),
        "confidence": result.confidence,
        "needs_manual_review": result.needs_manual_review,
        "message": LOW_CONFIDENCE_MESSAGE if result.needs_manual_review else "Confidence above threshold.",
    }
    if result.progress_estimate is None:
        return {**base, "percent": None,
                "reason": "The latest analysed photo shows no recognised construction stage."}
    return {**base, "percent": round(result.progress_estimate, 1), "reason": None}


def stage_rows(area: SiteArea) -> list[dict]:
    rows = []
    for s in area.stages:
        factor = STAGE_STATUS_FACTOR[s.status]
        rows.append({
            **project_service.stage_to_dict(s),
            "factor": factor,
            "reported_contribution": round(s.weight_percent * factor, 2),
            "verified_contribution": float(s.weight_percent) if s.status == "verified" else 0.0,
        })
    return rows


def area_rollup(area: SiteArea) -> dict:
    stages = stage_rows(area)
    return {
        "id": area.id,
        "name": area.name,
        "area_type": area.area_type,
        "stages": stages,
        "reported_percent": project_service.area_progress(area),
        "verified_percent": project_service.area_verified_progress(area),
        "ai_estimate": area_ai_estimate(area),
        "delayed_stages": [{"stage": s["stage"], "stage_label": s["label"], **s["delay"]}   # label = delay text
                           for s in stages if s["delay"]["delayed"]],
    }


def _mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 1) if values else None


def project_rollup(project: Project) -> dict:
    areas = [area_rollup(a) for a in project.areas]
    estimated = [a for a in areas if a["ai_estimate"]["percent"] is not None]
    lowest = min((a["ai_estimate"]["confidence"] for a in estimated), default=None)
    any_low = any(a["ai_estimate"]["needs_manual_review"] for a in estimated)
    partial = len(estimated) < len(areas)
    ai = {
        "percent": _mean([a["ai_estimate"]["percent"] for a in estimated]),
        "areas_with_estimate": len(estimated),
        "area_count": len(areas),
        "lowest_confidence": lowest,
        "needs_manual_review": any_low or partial or not estimated,
        "message": LOW_CONFIDENCE_MESSAGE if (any_low or partial or not estimated) else "Confidence above threshold.",
        "reasons": [r for r in (
            "At least one area's estimate has low confidence." if any_low else None,
            f"Only {len(estimated)} of {len(areas)} areas have an AI estimate." if partial and estimated else None,
            "No area has an AI estimate yet." if areas and not estimated else None,
        ) if r],
        "source": "ai_estimate",
    }
    return {
        "project_id": project.id,
        "areas": areas,
        "project": {
            "reported_percent": project_service.project_progress(project),
            "verified_percent": project_service.project_verified_progress(project),
            "ai_estimate": ai,
            "delayed_stage_count": sum(len(a["delayed_stages"]) for a in areas),
        },
        "formulas": {
            "reported": "area % = sum(stage weight x factor); not_started 0, in_progress 0.5, completed 1, verified 1",
            "verified": "area % = sum(weight of stages marked verified by an Admin/PM)",
            "ai_estimate": "area % = latest non-rejected AI result: stages before the detected stage 1.0, detected "
                           "0.5, later 0, x planned weights (Module 4); project % = mean of areas that have one",
            "project": "project % = mean of its areas' %",
        },
    }
