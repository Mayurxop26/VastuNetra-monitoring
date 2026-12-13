"""Module 5 - image authenticity: queueing checks, storing reports, the review queue.

The checks themselves live in ai/vastunetra_ai/authenticity and run in the AI worker
process (`flask ai-worker`); this module only prepares their input and stores output.
"""
import logging

from flask import current_app
from sqlalchemy import or_

from ..errors import APIError, Conflict, Forbidden, NotFound
from ..extensions import db
from ..models import AnalysisJob, AuthenticityReport, Comparison, Project, ProjectMember, SiteImage, User
from ..models.authenticity import REVIEW_DECISIONS
from ..models.user import ROLE_ADMIN, ROLE_PROJECT_MANAGER, ROLE_RANK, ROLE_WORKER
from ..utils.time import utcnow
from . import audit_service, project_service
from .storage import get_storage

logger = logging.getLogger(__name__)

LOW_CONFIDENCE_MESSAGE = "Requires manual verification"
VERDICT_LABELS = {
    "authentic": "Authentic – no signs of manipulation found",
    "suspicious": "Suspicious",
    "likely_manipulated": "Likely Manipulated",
    "inconclusive": "Inconclusive – manual verification required",
}
ACTIVE = ("queued", "running")


# ---------------------------------------------------------------- access ----

def get_image_for(user: User, image_id: int, need: str = "can_view") -> tuple[SiteImage, dict]:
    image = db.session.get(SiteImage, image_id)
    if image is None:
        raise NotFound("Image not found.")
    try:
        _, perms = project_service.get_project_for(user, image.project_id, need)
    except NotFound:
        raise NotFound("Image not found.")
    if not project_service.can_see_image(user, perms, image):
        raise NotFound("Image not found.")
    return image, perms


def get_report_for(user: User, report_id: int, need: str = "can_view") -> tuple[AuthenticityReport, dict]:
    report = db.session.get(AuthenticityReport, report_id)
    if report is None:
        raise NotFound("Authenticity report not found.")
    try:
        _, perms = project_service.get_project_for(user, report.project_id, need)
    except NotFound:
        raise NotFound("Authenticity report not found.")
    if not project_service.can_see_image(user, perms, report.image):
        raise NotFound("Authenticity report not found.")
    return report, perms


def can_see_details(perms: dict) -> bool:
    """Workers see the verdict only: showing which checks fired would teach how to get around them."""
    return ROLE_RANK.get(perms["role"], 0) > ROLE_RANK[ROLE_WORKER]


# ----------------------------------------------------------------- queue ----

def new_job(image: SiteImage, user_id: int | None) -> AnalysisJob:
    job = AnalysisJob(kind="authenticity", image=image, status="queued", requested_by=user_id)
    db.session.add(job)
    return job


def active_job(image_id: int) -> AnalysisJob | None:
    return (AnalysisJob.query.filter(AnalysisJob.kind == "authenticity", AnalysisJob.image_id == image_id,
                                     AnalysisJob.status.in_(ACTIVE))
            .order_by(AnalysisJob.id.desc()).first())


def enqueue(user: User, image: SiteImage) -> tuple[AnalysisJob, bool]:
    existing = active_job(image.id)
    if existing:
        return existing, False
    job = new_job(image, user.id)
    db.session.flush()
    audit_service.log(user, "authenticity.check_requested", "image", image.id, image.project_id, job_id=job.id)
    db.session.commit()
    return job, True


def latest_report(image_id: int) -> AuthenticityReport | None:
    return (AuthenticityReport.query.filter_by(image_id=image_id)
            .order_by(AuthenticityReport.id.desc()).first())


def latest_job(image_id: int) -> AnalysisJob | None:
    return (AnalysisJob.query.filter_by(kind="authenticity", image_id=image_id)
            .order_by(AnalysisJob.id.desc()).first())


def review_pending(image_id: int) -> bool:
    report = latest_report(image_id)
    return bool(report and report.review_status == "pending")


# --------------------------------------------------------------- context ----

def build_context(image: SiteImage):
    """Everything the checks need that is not inside the image file."""
    from vastunetra_ai.authenticity import AuthenticityContext, ReferencePhoto

    project = db.session.get(Project, image.project_id)
    storage = get_storage()

    role, other = None, None
    comp = Comparison.query.filter_by(current_image_id=image.id).order_by(Comparison.id.desc()).first()
    if comp:
        role, other = "current", comp.previous_image
    else:
        comp = Comparison.query.filter_by(previous_image_id=image.id).order_by(Comparison.id.desc()).first()
        if comp:
            role, other = "previous", comp.current_image

    refs = []
    older = SiteImage.query.filter(SiteImage.id < image.id).order_by(SiteImage.id).all()
    for ref in older:
        if ref.phash is None:
            ref.phash = compute_phash(storage, ref)
        refs.append(ReferencePhoto(ref.id, ref.phash, ref.project_id == image.project_id,
                                   (lambda key=ref.file_path: storage.read(key))))
    return AuthenticityContext(
        uploaded_at=image.uploaded_at,
        site_latitude=project.latitude,
        site_longitude=project.longitude,
        site_radius_m=project.site_radius_m,
        pair_role=role,
        other_captured_at=other.captured_at if other is not None else None,
        references=refs,
    )


def compute_phash(storage, image: SiteImage) -> str | None:
    from vastunetra_ai.authenticity.checker import decode_rgb
    from vastunetra_ai.authenticity.reuse import phash

    try:
        return phash(decode_rgb(storage.read(image.file_path)))
    except Exception:  # noqa: BLE001 - a missing old file must not stop the check of a new one
        logger.warning("Could not compute phash for image %s", image.id)
        return None


# ---------------------------------------------------------------- worker ----

def default_checker_factory():
    from vastunetra_ai.registry import get_authenticity_checker

    return get_authenticity_checker()


def checker_factory():
    return current_app.config.get("AI_AUTHENTICITY_FACTORY") or default_checker_factory


def run_job(job: AnalysisJob, checker) -> AnalysisJob:
    image = job.image
    storage = get_storage()
    saved = []
    try:
        ctx = build_context(image)
        out = checker.run(storage.read(image.file_path), ctx)
        base = f"authenticity/{image.project_id}/{image.area_id}/image-{image.id}/job-{job.id}"
        ela_key = cm_key = None
        if out.ela_png:
            ela_key = f"{base}-ela.png"
            storage.save(ela_key, out.ela_png)
            saved.append(ela_key)
        if out.copymove_png:
            cm_key = f"{base}-copymove.png"
            storage.save(cm_key, out.copymove_png)
            saved.append(cm_key)

        # A newer report replaces older ones that were still waiting for review.
        AuthenticityReport.query.filter_by(image_id=image.id, review_status="pending").update(
            {"review_status": "superseded"}, synchronize_session=False)
        report = AuthenticityReport(
            image_id=image.id, project_id=image.project_id, job_id=job.id, score=out.score, verdict=out.verdict,
            coverage=out.coverage, signals_json=out.signals,
            details_json={"summary": out.summary, "metadata": out.metadata, "timings_seconds": out.timings},
            ela_path=ela_key, copymove_path=cm_key, model_versions=out.model_versions,
            review_status="pending" if out.needs_review else "not_required",
        )
        db.session.add(report)
        image.phash = out.phash
        job.status, job.error, job.finished_at = "completed", None, utcnow()
        db.session.flush()
        audit_service.log(None, "authenticity.report_created", "image", image.id, image.project_id,
                          report_id=report.id, verdict=out.verdict, score=out.score,
                          triggered=out.summary.get("triggered", []))
        from . import notification_service

        notification_service.on_authenticity_report(report)
        db.session.commit()
    except Exception as exc:  # noqa: BLE001 - recorded, never hidden
        logger.exception("Authenticity job %s failed", job.id)
        db.session.rollback()
        for key in saved:
            try:
                storage.delete(key)
            except Exception:  # noqa: BLE001
                pass
        job = db.session.get(AnalysisJob, job.id)
        job.status, job.error, job.finished_at = "failed", f"{type(exc).__name__}: {exc}"[:2000], utcnow()
        db.session.commit()
    return job


# ---------------------------------------------------------------- review ----

def review(user: User, report: AuthenticityReport, decision: str, note: str | None) -> AuthenticityReport:
    if decision not in REVIEW_DECISIONS:
        raise APIError("Invalid input data.", code="VALIDATION_ERROR", status=422,
                       details={"decision": [f"Must be one of: {', '.join(REVIEW_DECISIONS)}."]})
    note = (note or "").strip() or None
    if decision == "rejected" and not note:
        raise APIError("Invalid input data.", code="VALIDATION_ERROR", status=422,
                       details={"note": ["A note is required when rejecting a photo."]})
    if report.review_status != "pending":
        raise Conflict("This report is not waiting for review.", code="NOT_PENDING_REVIEW",
                       details={"review_status": report.review_status})

    report.review_status = decision
    report.review_decision = decision
    report.review_note = note
    report.reviewed_by = user.id
    report.reviewed_at = utcnow()
    image = report.image
    previous_status = image.status
    if decision == "rejected":
        image.status = "flagged"
        image.status_note = f"Rejected in authenticity review: {note}"[:500]
        image.reviewed_by = user.id
        image.reviewed_at = utcnow()
    audit_service.log(user, f"authenticity.review_{decision}", "image", image.id, image.project_id,
                      report_id=report.id, verdict=report.verdict, note=note,
                      image_status_before=previous_status, image_status_after=image.status)
    if decision == "rejected" and previous_status != "flagged":
        from . import notification_service

        notification_service.on_photo_rejected(user, image, f"Authenticity review: {note}")
    db.session.commit()
    return report


def review_queue_query(user: User, project_id: int | None, verdict: str | None, status: str = "pending"):
    q = AuthenticityReport.query.filter(AuthenticityReport.review_status == status)
    if user.role != ROLE_ADMIN:
        if ROLE_RANK[user.role] < ROLE_RANK[ROLE_PROJECT_MANAGER]:
            return q.filter(db.false())
        managed = (db.session.query(ProjectMember.project_id)
                   .filter(ProjectMember.user_id == user.id, ProjectMember.project_role.in_(
                       (ROLE_PROJECT_MANAGER, ROLE_ADMIN))))
        q = q.filter(AuthenticityReport.project_id.in_(managed))
    if project_id:
        q = q.filter(AuthenticityReport.project_id == project_id)
    if verdict:
        q = q.filter(AuthenticityReport.verdict == verdict)
    q = q.join(Project, Project.id == AuthenticityReport.project_id).filter(
        or_(Project.status != "cancelled", AuthenticityReport.project_id == project_id))
    return q.order_by(AuthenticityReport.created_at.asc(), AuthenticityReport.id.asc())


def read_file(report: AuthenticityReport, which: str) -> bytes:
    key = report.ela_path if which == "ela" else report.copymove_path
    if not key:
        raise NotFound("This report has no such image.", code="NOT_AVAILABLE")
    try:
        return get_storage().read(key)
    except FileNotFoundError:
        raise NotFound("Report image is missing from storage.", code="FILE_MISSING")


def require_details(perms: dict) -> None:
    if not can_see_details(perms):
        raise Forbidden("Workers can see the verdict only.")


# ----------------------------------------------------------- serializers ----

def report_to_dict(report: AuthenticityReport, perms: dict) -> dict:
    data = {
        "id": report.id,
        "image_id": report.image_id,
        "project_id": report.project_id,
        "verdict": report.verdict,
        "verdict_label": VERDICT_LABELS[report.verdict],
        "needs_review": report.verdict != "authentic",
        "message": LOW_CONFIDENCE_MESSAGE if report.verdict != "authentic"
        else "No signs of manipulation found by the automatic checks.",
        "review_status": report.review_status,
        "created_at": report.created_at.isoformat() if report.created_at else None,
    }
    if not can_see_details(perms):
        data["details_hidden"] = True
        return data
    summary = (report.details_json or {}).get("summary", {})
    data.update({
        "score": report.score,
        "coverage": report.coverage,
        "suspicion": summary.get("suspicion"),
        "triggered": summary.get("triggered", []),
        "families_triggered": summary.get("families_triggered", []),
        "decisive_signals": summary.get("decisive_signals", []),
        "thresholds": summary.get("thresholds"),
        "signals": report.signals_json,
        "metadata": (report.details_json or {}).get("metadata"),
        "timings_seconds": (report.details_json or {}).get("timings_seconds"),
        "ela_url": f"/api/authenticity/reports/{report.id}/ela" if report.ela_path else None,
        "copymove_url": f"/api/authenticity/reports/{report.id}/copy-move" if report.copymove_path else None,
        "model_versions": report.model_versions,
        "review_decision": report.review_decision,
        "review_note": report.review_note,
        "reviewed_by": ({"id": report.reviewer.id, "name": report.reviewer.name} if report.reviewer else None),
        "reviewed_at": report.reviewed_at.isoformat() if report.reviewed_at else None,
    })
    return data


def job_to_dict(job: AnalysisJob | None) -> dict | None:
    if job is None:
        return None
    return {"id": job.id, "kind": job.kind, "image_id": job.image_id, "status": job.status, "error": job.error,
            "created_at": job.created_at.isoformat() if job.created_at else None,
            "finished_at": job.finished_at.isoformat() if job.finished_at else None}


def badge_for(image_id: int) -> dict | None:
    """Short authenticity summary shown next to photos (verdict + review state only)."""
    report = latest_report(image_id)
    if report is None:
        job = latest_job(image_id)
        return {"verdict": None, "state": job.status if job else "not_checked"}
    return {"verdict": report.verdict, "verdict_label": VERDICT_LABELS[report.verdict],
            "review_status": report.review_status, "report_id": report.id, "state": "checked"}


def queue_item(report: AuthenticityReport) -> dict:
    image = report.image
    return {
        "report": report_to_dict(report, {"role": ROLE_ADMIN}),
        "image": {"id": image.id, "stage": image.stage, "area_id": image.area_id, "area_name": image.area.name,
                  "status": image.status, "thumbnail_url": f"/api/images/{image.id}/thumbnail",
                  "uploaded_at": image.uploaded_at.isoformat() if image.uploaded_at else None,
                  "uploaded_by": {"id": image.uploader.id, "name": image.uploader.name} if image.uploader else None},
        "project": {"id": report.project_id, "name": db.session.get(Project, report.project_id).name},
    }
