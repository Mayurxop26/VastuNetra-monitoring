"""Module 4 - AI analysis jobs: queueing, worker processing, results.

The web process only creates and reads database rows. The heavy pipeline (PyTorch
models) runs in a separate process: `flask ai-worker`, which loads the models once
and processes queued jobs one by one.
"""
import logging

from flask import current_app

from ..errors import NotFound
from ..extensions import db
from ..models import AnalysisJob, AnalysisResult, Comparison, User
from ..models.project import STAGE_LABELS
from ..utils.time import utcnow
from . import audit_service, project_service
from .storage import get_storage

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = ("queued", "running")
LOW_CONFIDENCE_MESSAGE = "Requires manual verification"

# ---------------------------------------------------------------- access ----


def get_comparison_for(user: User, comparison_id: int, need: str = "can_view") -> Comparison:
    comparison = db.session.get(Comparison, comparison_id)
    if comparison is None:
        raise NotFound("Comparison not found.")
    try:
        _, perms = project_service.get_project_for(user, comparison.project_id, need)
    except NotFound:
        raise NotFound("Comparison not found.")
    if not project_service.can_see_comparison(user, perms, comparison):
        raise NotFound("Comparison not found.")
    return comparison


def get_job_for(user: User, job_id: int) -> AnalysisJob:
    job = db.session.get(AnalysisJob, job_id)
    if job is None:
        raise NotFound("Analysis job not found.")
    try:
        _, perms = project_service.get_project_for(user, job.comparison.project_id)
    except NotFound:
        raise NotFound("Analysis job not found.")
    if not project_service.can_see_comparison(user, perms, job.comparison):
        raise NotFound("Analysis job not found.")
    return job


def get_result_for(user: User, result_id: int) -> AnalysisResult:
    result = db.session.get(AnalysisResult, result_id)
    if result is None:
        raise NotFound("Analysis result not found.")
    try:
        _, perms = project_service.get_project_for(user, result.comparison.project_id)
    except NotFound:
        raise NotFound("Analysis result not found.")
    if not project_service.can_see_comparison(user, perms, result.comparison):
        raise NotFound("Analysis result not found.")
    return result


# ----------------------------------------------------------- serializers ----


def job_to_dict(job: AnalysisJob) -> dict:
    return {
        "id": job.id,
        "kind": job.kind,
        "comparison_id": job.comparison_id,
        "image_id": job.image_id,
        "status": job.status,
        "attempts": job.attempts,
        "error": job.error,
        "requested_by": job.requested_by,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "result_id": job.result.id if job.result else None,
        "report_id": job.authenticity_report.id if job.authenticity_report else None,
    }


def result_to_dict(result: AnalysisResult, include_raw: bool = False) -> dict:
    raw = result.raw_json or {}
    conf = raw.get("confidence", {})
    data = {
        "id": result.id,
        "comparison_id": result.comparison_id,
        "job_id": result.job_id,
        "detected_stage": result.detected_stage,
        "detected_stage_label": STAGE_LABELS.get(result.detected_stage),
        "previous_detected_stage": result.previous_detected_stage,
        "previous_detected_stage_label": STAGE_LABELS.get(result.previous_detected_stage),
        "progress_estimate": result.progress_estimate,
        "progress_delta": result.progress_delta,
        "confidence": result.confidence,
        "needs_manual_review": result.needs_manual_review,
        "message": LOW_CONFIDENCE_MESSAGE if result.needs_manual_review else "Confidence above threshold.",
        "reasons": conf.get("reasons", []),
        "confidence_components": conf.get("components", {}),
        "confidence_threshold": conf.get("threshold"),
        "progress_calculation": raw.get("progress"),
        "stage_probabilities": raw.get("classification", {}).get("current", {}).get("probabilities"),
        "change_summary": {
            "ssim_mean": raw.get("comparison", {}).get("ssim_mean"),
            "changed_fraction": raw.get("comparison", {}).get("changed_fraction"),
            "notes": raw.get("comparison", {}).get("notes", []),
            "alignment_success": raw.get("alignment", {}).get("success"),
            "alignment_reason": raw.get("alignment", {}).get("reason"),
        },
        "change_regions": result.change_regions,
        "heatmap_url": f"/api/analysis/results/{result.id}/heatmap",
        # Module 6 viewer (null for results analysed before Module 6: re-run the analysis to get them)
        "aligned_previous_url": f"/api/analysis/results/{result.id}/aligned-previous" if result.aligned_path else None,
        "segmentation_url": f"/api/analysis/results/{result.id}/segmentation" if result.segmentation_path else None,
        "segmentation_legend": raw.get("segmentation", {}).get("legend"),
        "overlay_size": raw.get("overlay_size"),
        "model_versions": result.model_versions,
        "progress_source": "ai_estimate",
        "photo_authenticity": photo_authenticity(result.comparison),
        "created_at": result.created_at.isoformat() if result.created_at else None,
    }
    data["warnings"] = [f"The {which} photo was rejected in the authenticity review - this estimate is not reliable."
                        for which, a in data["photo_authenticity"].items()
                        if a and a.get("review_status") == "rejected"]
    if include_raw:
        data["raw"] = raw
    return data


def photo_authenticity(comparison: Comparison) -> dict:
    from . import authenticity_service

    return {"previous": authenticity_service.badge_for(comparison.previous_image_id),
            "current": authenticity_service.badge_for(comparison.current_image_id)}


# ----------------------------------------------------------------- queue ----


def active_job(comparison_id: int) -> AnalysisJob | None:
    return (AnalysisJob.query.filter(AnalysisJob.kind == "progress", AnalysisJob.comparison_id == comparison_id,
                                     AnalysisJob.status.in_(ACTIVE_STATUSES))
            .order_by(AnalysisJob.id.desc()).first())


def new_job(comparison: Comparison, user_id: int | None) -> AnalysisJob:
    """Add (without committing) a queued job for a comparison."""
    job = AnalysisJob(kind="progress", comparison=comparison, status="queued", requested_by=user_id)
    comparison.status = "pending_analysis"
    db.session.add(job)
    return job


def enqueue(comparison: Comparison, user_id: int | None) -> tuple[AnalysisJob, bool]:
    """Queue an analysis unless one is already queued or running. Returns (job, created)."""
    existing = active_job(comparison.id)
    if existing:
        return existing, False
    job = new_job(comparison, user_id)
    db.session.commit()
    return job, True


def latest(comparison: Comparison) -> tuple[AnalysisJob | None, AnalysisResult | None]:
    job = (AnalysisJob.query.filter_by(kind="progress", comparison_id=comparison.id)
           .order_by(AnalysisJob.id.desc()).first())
    result = (AnalysisResult.query.filter_by(comparison_id=comparison.id)
              .order_by(AnalysisResult.id.desc()).first())
    return job, result


def requeue_running() -> int:
    """Put jobs left 'running' by a crashed worker back in the queue (run at worker start)."""
    count = AnalysisJob.query.filter_by(status="running").update(
        {"status": "queued", "started_at": None}, synchronize_session=False)
    db.session.commit()
    return count


def claim_next_job(kinds: tuple = ("progress", "authenticity")) -> AnalysisJob | None:
    """Atomically move the oldest queued job (of the given kinds) to 'running'."""
    while True:
        job = (AnalysisJob.query.filter(AnalysisJob.status == "queued", AnalysisJob.kind.in_(kinds))
               .order_by(AnalysisJob.created_at, AnalysisJob.id).first())
        if job is None:
            return None
        claimed = (AnalysisJob.query.filter_by(id=job.id, status="queued")
                   .update({"status": "running", "started_at": utcnow(), "attempts": AnalysisJob.attempts + 1},
                           synchronize_session=False))
        db.session.commit()
        if claimed == 1:
            db.session.refresh(job)
            return job


# ---------------------------------------------------------------- worker ----


def default_pipeline_factory():
    from vastunetra_ai.registry import get_pipeline

    return get_pipeline()


def pipeline_factory():
    return current_app.config.get("AI_PIPELINE_FACTORY") or default_pipeline_factory


def run_job(job: AnalysisJob, pipeline) -> AnalysisJob:
    """Run the pipeline for one claimed job and store the result (or the failure)."""
    comparison = job.comparison
    storage = get_storage()
    heatmap_key = None
    saved: list[str] = []
    try:
        previous = comparison.previous_image
        current = comparison.current_image
        weights = {s.stage: s.weight_percent for s in current.area.stages}
        out = pipeline.run(storage.read(previous.file_path), storage.read(current.file_path), weights)

        base = f"analysis/{comparison.project_id}/{comparison.area_id}/comparison-{comparison.id}/job-{job.id}"
        heatmap_key = f"{base}.png"
        storage.save(heatmap_key, out.heatmap_png)
        saved.append(heatmap_key)
        aligned_key = seg_key = None
        if getattr(out, "aligned_previous_jpg", None):
            aligned_key = f"{base}-aligned.jpg"
            storage.save(aligned_key, out.aligned_previous_jpg)
            saved.append(aligned_key)
        if getattr(out, "segmentation_png", None):
            seg_key = f"{base}-segmentation.png"
            storage.save(seg_key, out.segmentation_png)
            saved.append(seg_key)
        raw = dict(out.raw)
        if getattr(out, "overlay_size", None):
            raw["overlay_size"] = list(out.overlay_size)
        db.session.add(AnalysisResult(
            comparison_id=comparison.id,
            job_id=job.id,
            detected_stage=out.detected_stage,
            previous_detected_stage=out.previous_detected_stage,
            change_regions=out.change_regions,
            progress_estimate=out.progress_estimate,
            progress_delta=out.progress_delta,
            confidence=out.confidence,
            needs_manual_review=out.needs_manual_review,
            heatmap_path=heatmap_key,
            aligned_path=aligned_key,
            segmentation_path=seg_key,
            model_versions=out.model_versions,
            raw_json=raw,
        ))
        job.status = "completed"
        job.error = None
        job.finished_at = utcnow()
        comparison.status = "analysed"
        if current.status == "pending_analysis":   # never override a human approve/flag decision
            current.status = "analysed"
        audit_service.log(None, "analysis.completed", "comparison", comparison.id, comparison.project_id,
                          image_id=current.id, job_id=job.id, detected_stage=out.detected_stage,
                          confidence=out.confidence, needs_manual_review=out.needs_manual_review)
        db.session.commit()
    except Exception as exc:  # noqa: BLE001 - any failure must be recorded, never hidden
        logger.exception("Analysis job %s failed", job.id)
        db.session.rollback()
        for key in saved:
            try:
                storage.delete(key)
            except Exception:  # noqa: BLE001
                pass
        job = db.session.get(AnalysisJob, job.id)
        job.status = "failed"
        job.error = f"{type(exc).__name__}: {exc}"[:2000]
        job.finished_at = utcnow()
        job.comparison.status = "failed"
        audit_service.log(None, "analysis.failed", "comparison", job.comparison.id, job.comparison.project_id,
                          image_id=job.comparison.current_image_id, job_id=job.id, error=job.error[:300])
        db.session.commit()
    return job


def process_next(pipeline=None, checker=None) -> AnalysisJob | None:
    """Process the oldest queued job that one of the given engines can handle."""
    from . import authenticity_service

    kinds = tuple(k for k, engine in (("progress", pipeline), ("authenticity", checker)) if engine is not None)
    if not kinds:
        return None
    job = claim_next_job(kinds)
    if job is None:
        return None
    if job.kind == "authenticity":
        return authenticity_service.run_job(job, checker)
    return run_job(job, pipeline)


def read_heatmap(result: AnalysisResult) -> bytes:
    try:
        return get_storage().read(result.heatmap_path)
    except FileNotFoundError:
        raise NotFound("Heatmap file is missing from storage.", code="FILE_MISSING")


def read_viewer_image(result: AnalysisResult, which: str) -> bytes:
    key = result.aligned_path if which == "aligned" else result.segmentation_path
    if not key:
        raise NotFound("This result was analysed before the viewer images existed. Re-run the analysis.",
                       code="NOT_AVAILABLE")
    try:
        return get_storage().read(key)
    except FileNotFoundError:
        raise NotFound("Image file is missing from storage.", code="FILE_MISSING")
