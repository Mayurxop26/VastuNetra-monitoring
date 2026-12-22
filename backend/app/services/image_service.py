"""Module 3 business logic: uploads, pairing, review status, serialisation.

Access: only project members (and Admins) can upload or view images; reuses the
Module 2 rules in project_service. Non-members get 404.
"""
import logging
import uuid

from flask import current_app
from sqlalchemy.exc import IntegrityError

from ..errors import APIError, Conflict, NotFound
from ..extensions import db
from ..models import Comparison, Project, SiteArea, SiteImage, User
from ..models.image import IMAGE_STATUSES, REVIEW_STATUSES
from ..models.project import STAGE_LABELS, STAGES
from ..utils.time import utcnow
from . import analysis_service, audit_service, authenticity_service, project_service
from .image_processing import ProcessedImage, process_upload
from .storage import get_storage

logger = logging.getLogger(__name__)

NO_BASELINE_REASON = "No approved baseline image for this area yet."
PREVIOUS_FROM_DATABASE_MESSAGE = ("Upload only the current photo. The previous photo is taken from the database: "
                                  "the latest approved photo of this area.")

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


def get_comparison_for(user: User, comparison_id: int) -> Comparison:
    comparison = db.session.get(Comparison, comparison_id)
    if comparison is None:
        raise NotFound("Comparison not found.")
    try:
        _, perms = project_service.get_project_for(user, comparison.project_id)
    except NotFound:
        raise NotFound("Comparison not found.")
    if not project_service.can_see_comparison(user, perms, comparison):
        raise NotFound("Comparison not found.")
    return comparison


# ----------------------------------------------------------- serializers ----


def image_to_dict(image: SiteImage, detail: bool = False) -> dict:
    exif = image.exif_json or {}
    data = {
        "id": image.id,
        "project_id": image.project_id,
        "area_id": image.area_id,
        "area_name": image.area.name if image.area else None,
        "stage": image.stage,
        "stage_label": STAGE_LABELS[image.stage],
        "uploaded_by": {"id": image.uploader.id, "name": image.uploader.name} if image.uploader else None,
        "original_filename": image.original_filename,
        "mime_type": image.mime_type,
        "size_bytes": image.size_bytes,
        "width": image.width,
        "height": image.height,
        "sha256": image.sha256,
        "captured_at": image.captured_at.isoformat() if image.captured_at else None,
        "uploaded_at": image.uploaded_at.isoformat() if image.uploaded_at else None,
        "status": image.status,
        "status_note": image.status_note,
        "reviewed_by": image.reviewed_by,
        "reviewed_at": image.reviewed_at.isoformat() if image.reviewed_at else None,
        "has_exif": bool(exif.get("has_exif")),
        "camera": " ".join(x for x in (exif.get("camera_make"), exif.get("camera_model")) if x) or None,
        "software": exif.get("software"),
        "gps": exif.get("gps"),
        "file_url": f"/api/images/{image.id}/file",
        "thumbnail_url": f"/api/images/{image.id}/thumbnail",
        "authenticity": authenticity_service.badge_for(image.id),
    }
    if detail:
        data["exif"] = exif
    return data


def comparison_to_dict(c: Comparison) -> dict:
    return {
        "id": c.id,
        "project_id": c.project_id,
        "area_id": c.area_id,
        "status": c.status,
        "created_by": c.created_by,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "previous_image": image_to_dict(c.previous_image),
        "current_image": image_to_dict(c.current_image),
    }


# ----------------------------------------------------------------- query ----


def latest_approved_image(area_id: int, exclude_ids: tuple[int, ...] = ()) -> SiteImage | None:
    query = SiteImage.query.filter(SiteImage.area_id == area_id, SiteImage.status == "approved")
    if exclude_ids:
        query = query.filter(SiteImage.id.not_in(exclude_ids))
    return query.order_by(SiteImage.uploaded_at.desc(), SiteImage.id.desc()).first()


def list_images_query(area: SiteArea, stage: str | None, status: str | None, uploaded_by: int | None = None):
    query = SiteImage.query.filter(SiteImage.area_id == area.id)
    if uploaded_by is not None:
        query = query.filter(SiteImage.uploaded_by == uploaded_by)
    if stage:
        if stage not in STAGES:
            raise APIError(f"stage must be one of {', '.join(STAGES)}.", code="VALIDATION_ERROR", status=422)
        query = query.filter(SiteImage.stage == stage)
    if status:
        if status not in IMAGE_STATUSES:
            raise APIError(f"status must be one of {', '.join(IMAGE_STATUSES)}.", code="VALIDATION_ERROR", status=422)
        query = query.filter(SiteImage.status == status)
    return query.order_by(SiteImage.uploaded_at.desc(), SiteImage.id.desc())


def list_comparisons(area: SiteArea, user: User | None = None, perms: dict | None = None) -> list[Comparison]:
    items = (Comparison.query.filter_by(area_id=area.id)
             .order_by(Comparison.created_at.desc(), Comparison.id.desc()).all())
    if user is not None and perms is not None:
        items = [c for c in items if project_service.can_see_comparison(user, perms, c)]
    return items


# ---------------------------------------------------------------- upload ----


def _validate_stage(value: str | None, field_name: str) -> str:
    if value not in STAGES:
        msg = f"Choose one of: {', '.join(STAGES)}."
        raise APIError("Invalid input data.", code="VALIDATION_ERROR", status=422, details={field_name: [msg]})
    return value


def _check_duplicate(user: User, processed: ProcessedImage, field_name: str) -> None:
    existing = SiteImage.query.filter_by(sha256=processed.sha256).first()
    if existing is None:
        return
    details = {field_name: ["This exact photo has already been uploaded."]}
    project = db.session.get(Project, existing.project_id)
    if project_service.permissions(user, project)["can_view"]:
        details["existing_image_id"] = existing.id
        details["existing_project_id"] = existing.project_id
    raise Conflict("This exact photo has already been uploaded (duplicate detected by SHA-256).",
                   code="DUPLICATE_IMAGE", details=details)


def _build_image(processed: ProcessedImage, area: SiteArea, stage: str, user: User, folder: str) -> SiteImage:
    name = uuid.uuid4().hex
    return SiteImage(
        project_id=area.project_id,
        area_id=area.id,
        stage=stage,
        uploaded_by=user.id,
        file_path=f"{folder}/{name}.{processed.ext}",
        thumb_path=f"{folder}/thumbs/{name}.jpg",
        original_filename=processed.original_filename,
        mime_type=processed.mime_type,
        size_bytes=len(processed.data),
        width=processed.width,
        height=processed.height,
        sha256=processed.sha256,
        exif_json=processed.exif,
        captured_at=processed.captured_at,
        status="pending_analysis",
    )


def upload_images(user: User, area: SiteArea, form: dict, files: dict) -> dict:
    """Validate everything first, then store files and rows atomically."""
    project = area.project
    if project.status == "cancelled":
        raise APIError("Cannot upload photos to a cancelled project.", code="PROJECT_CANCELLED", status=422)

    stage = _validate_stage(form.get("stage"), "stage")
    previous_stage = _validate_stage(form.get("previous_stage") or stage, "previous_stage")

    current_file = files.get("current")
    if current_file is None or not current_file.filename:
        raise APIError("Invalid input data.", code="VALIDATION_ERROR", status=422,
                       details={"current": ["A current photo is required."]})
    previous_file = files.get("previous")
    if previous_file is not None and not previous_file.filename:
        previous_file = None
    if previous_file is not None and not current_app.config.get("ALLOW_UPLOADED_PREVIOUS", False):
        raise APIError(PREVIOUS_FROM_DATABASE_MESSAGE, code="PREVIOUS_NOT_ALLOWED", status=422,
                       details={"previous": [PREVIOUS_FROM_DATABASE_MESSAGE]})

    current = process_upload(current_file, "current")
    previous = process_upload(previous_file, "previous") if previous_file else None

    if previous and previous.sha256 == current.sha256:
        raise APIError("Previous and current photos are the same file.", code="SAME_IMAGE", status=422,
                       details={"previous": ["Previous and current photos are identical."]})
    if previous:
        _check_duplicate(user, previous, "previous")
    _check_duplicate(user, current, "current")

    warnings = [*(previous.warnings if previous else []), *current.warnings]
    if previous and previous.captured_at and current.captured_at and previous.captured_at > current.captured_at:
        warnings.append("The 'previous' photo was captured AFTER the 'current' photo (EXIF times). "
                        "Requires manual verification.")

    folder = f"{project.id}/{area.id}/{utcnow().date().isoformat()}"
    storage = get_storage()
    written: list[str] = []
    try:
        new_images = []
        for processed, img_stage in ((previous, previous_stage), (current, stage)):
            if processed is None:
                continue
            image = _build_image(processed, area, img_stage, user, folder)
            storage.save(image.file_path, processed.data)
            written.append(image.file_path)
            storage.save(image.thumb_path, processed.thumbnail)
            written.append(image.thumb_path)
            db.session.add(image)
            new_images.append(image)
        db.session.flush()

        current_image = new_images[-1]
        previous_image = new_images[0] if previous else latest_approved_image(area.id, (current_image.id,))
        comparison = None
        analysis_job = None
        if previous_image is not None:
            comparison = Comparison(project_id=project.id, area_id=area.id, previous_image_id=previous_image.id,
                                    current_image_id=current_image.id, created_by=user.id)
            db.session.add(comparison)
            if current_app.config.get("AI_AUTO_ANALYSE"):
                # Queued only - the AI worker process runs it, so the upload does not wait.
                analysis_job = analysis_service.new_job(comparison, user.id)
        authenticity_jobs = []
        if current_app.config.get("AI_AUTO_AUTHENTICITY"):
            authenticity_jobs = [authenticity_service.new_job(img, user.id) for img in new_images]
        db.session.flush()
        for img in new_images:
            audit_service.log(user, "image.uploaded", "image", img.id, project.id, stage=img.stage,
                              comparison_id=comparison.id if comparison and img is current_image else None,
                              role_in_upload="current" if img is current_image else "previous")
        from . import notification_service

        notification_service.on_upload(user, current_image)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        _cleanup(storage, written)
        raise Conflict("This exact photo has already been uploaded (duplicate detected by SHA-256).",
                       code="DUPLICATE_IMAGE")
    except Exception:
        db.session.rollback()
        _cleanup(storage, written)
        raise

    return {
        "images": [image_to_dict(i, detail=True) for i in new_images],
        "comparison": comparison_to_dict(comparison) if comparison else None,
        "comparison_reason": None if comparison else NO_BASELINE_REASON,
        "paired_with": "uploaded_previous" if previous else ("latest_approved" if comparison else None),
        "analysis_job": analysis_service.job_to_dict(analysis_job) if analysis_job else None,
        "authenticity_jobs": [authenticity_service.job_to_dict(j) for j in authenticity_jobs],
        "warnings": warnings,
    }


def _cleanup(storage, keys: list[str]) -> None:
    for key in keys:
        try:
            storage.delete(key)
        except Exception:  # noqa: BLE001
            logger.exception("Could not delete %s after failed upload", key)


# ---------------------------------------------------------------- review ----


def apply_review(user: User, image: SiteImage, status: str, note: str | None, **audit_details) -> SiteImage:
    """Approve or flag a photo, with its audit entry and the uploader's notification. Does not commit."""
    from . import notification_service

    if status not in REVIEW_STATUSES:
        raise APIError("Invalid input data.", code="VALIDATION_ERROR", status=422,
                       details={"status": [f"Must be one of: {', '.join(REVIEW_STATUSES)}."]})
    if status == "approved" and authenticity_service.review_pending(image.id):
        raise Conflict("This photo is waiting for an authenticity review. Approve or reject it in the review "
                       "queue first.", code="AUTHENTICITY_REVIEW_PENDING")
    before = image.status
    image.status = status
    image.status_note = note or None
    image.reviewed_by = user.id
    image.reviewed_at = utcnow()
    audit_service.log(user, f"image.{status}", "image", image.id, image.project_id, note=note or None,
                      status_before=before, **audit_details)
    if status == "flagged" and before != "flagged":
        notification_service.on_photo_rejected(user, image, note)
    return image


def set_review_status(user: User, image: SiteImage, status: str, note: str | None) -> SiteImage:
    apply_review(user, image, status, note, via="status_screen")
    db.session.commit()
    return image


def read_file(image: SiteImage, thumbnail: bool = False) -> bytes:
    key = image.thumb_path if thumbnail else image.file_path
    try:
        return get_storage().read(key)
    except FileNotFoundError:
        raise NotFound("Image file is missing from storage.", code="FILE_MISSING")
