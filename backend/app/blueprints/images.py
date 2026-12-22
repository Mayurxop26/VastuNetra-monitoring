"""Module 3 - site image upload, history, files, review and comparisons."""

from flask import Blueprint, jsonify, request
from flask_jwt_extended import current_user, jwt_required
from marshmallow import fields, validate

from ..models.image import REVIEW_STATUSES
from ..schemas import BaseSchema
from ..services import image_service as svc
from ..services import project_service
from ..services.image_processing import ALLOWED_EXTENSIONS
from ..utils.files import send_private_image
from ..utils.request import load_json, paginate, pagination_args

bp = Blueprint("images", __name__, url_prefix="/api")


class ReviewSchema(BaseSchema):
    status = fields.String(required=True, validate=validate.OneOf(REVIEW_STATUSES))
    note = fields.String(load_default=None, allow_none=True, validate=validate.Length(max=500))


@bp.get("/images/rules")
@jwt_required()
def upload_rules():
    """Upload limits, so the frontend can pre-check files before sending them."""
    from flask import current_app

    cfg = current_app.config
    return jsonify({
        "allowed_extensions": sorted(ALLOWED_EXTENSIONS),
        "max_bytes": cfg["MAX_IMAGE_BYTES"],
        "min_long_side": cfg["MIN_IMAGE_LONG_SIDE"],
        "min_short_side": cfg["MIN_IMAGE_SHORT_SIDE"],
        "gps_required": bool(cfg.get("REQUIRE_PHOTO_GPS", True)),
        # False: send only the current photo; the previous one is the area's latest approved photo.
        "previous_upload_allowed": bool(cfg.get("ALLOW_UPLOADED_PREVIOUS", False)),
    })


@bp.post("/areas/<int:area_id>/images")
@jwt_required()
def upload(area_id: int):
    area, _ = project_service.get_area_for(current_user, area_id)
    result = svc.upload_images(current_user, area, request.form, request.files)
    return jsonify(result), 201


@bp.get("/areas/<int:area_id>/images")
@jwt_required()
def list_images(area_id: int):
    area, perms = project_service.get_area_for(current_user, area_id)
    page, per_page = pagination_args()
    # Module 6: Workers see only the photos they uploaded
    mine = current_user.id if project_service.is_worker(perms) else None
    query = svc.list_images_query(area, request.args.get("stage") or None, request.args.get("status") or None, mine)
    return jsonify(paginate(query, page, per_page, svc.image_to_dict))


@bp.get("/areas/<int:area_id>/baseline")
@jwt_required()
def baseline(area_id: int):
    """The image a single new photo would be compared with (latest approved), or null."""
    area, perms = project_service.get_area_for(current_user, area_id)
    image = svc.latest_approved_image(area.id)
    if image is not None and not project_service.can_see_image(current_user, perms, image):
        # Workers learn that a baseline exists (and its stage/date), not someone else's photo
        return jsonify({"image": {"id": None, "stage": image.stage, "stage_label": svc.STAGE_LABELS[image.stage],
                                  "uploaded_at": image.uploaded_at.isoformat(), "thumbnail_url": None,
                                  "hidden": True}, "reason": None})
    return jsonify({"image": svc.image_to_dict(image) if image else None,
                    "reason": None if image else svc.NO_BASELINE_REASON})


@bp.get("/images/<int:image_id>")
@jwt_required()
def get_image(image_id: int):
    image, perms = svc.get_image_for(current_user, image_id)
    return jsonify({"image": svc.image_to_dict(image, detail=True),
                    "permissions": {"can_review": perms["can_update_stages"]}})


def _send(image, thumbnail: bool):
    data = svc.read_file(image, thumbnail)
    mimetype = "image/jpeg" if thumbnail else image.mime_type
    return send_private_image(data, mimetype)


@bp.get("/images/<int:image_id>/file")
@jwt_required()
def image_file(image_id: int):
    image, _ = svc.get_image_for(current_user, image_id)
    return _send(image, thumbnail=False)


@bp.get("/images/<int:image_id>/thumbnail")
@jwt_required()
def image_thumbnail(image_id: int):
    image, _ = svc.get_image_for(current_user, image_id)
    return _send(image, thumbnail=True)


@bp.patch("/images/<int:image_id>/status")
@jwt_required()
def review_image(image_id: int):
    image, _ = svc.get_image_for(current_user, image_id, "can_update_stages")   # Module 6: Engineers review too
    data = load_json(ReviewSchema())
    image = svc.set_review_status(current_user, image, data["status"], data.get("note"))
    return jsonify({"image": svc.image_to_dict(image, detail=True)})


@bp.get("/areas/<int:area_id>/comparisons")
@jwt_required()
def list_comparisons(area_id: int):
    area, perms = project_service.get_area_for(current_user, area_id)
    return jsonify({"items": [svc.comparison_to_dict(c) for c in svc.list_comparisons(area, current_user, perms)]})


@bp.get("/comparisons/<int:comparison_id>")
@jwt_required()
def get_comparison(comparison_id: int):
    return jsonify({"comparison": svc.comparison_to_dict(svc.get_comparison_for(current_user, comparison_id))})
