"""Module 6 - progress monitoring: photo workflow and review, timelines, progress roll-up,
stage plans and delays, notifications."""
from flask import Blueprint, jsonify, request
from flask_jwt_extended import current_user, jwt_required
from marshmallow import ValidationError, fields, validate, validates_schema

from ..models.project import STAGE_STATUSES, STAGES
from ..models.user import ROLE_ADMIN, ROLE_PROJECT_MANAGER, ROLE_SITE_ENGINEER
from ..schemas import BaseSchema
from ..services import image_service, notification_service, progress_service, project_service
from ..services import workflow_service as svc
from ..utils.request import bool_arg, load_json, paginate, pagination_args
from ..utils.security import role_required

bp = Blueprint("workflow", __name__, url_prefix="/api")


class StageUpdateSchema(BaseSchema):
    stage = fields.String(required=True, validate=validate.OneOf(STAGES))
    status = fields.String(required=True, validate=validate.OneOf(STAGE_STATUSES))


class PhotoReviewSchema(BaseSchema):
    decision = fields.String(required=True, validate=validate.OneOf(svc.REVIEW_DECISIONS))
    note = fields.String(load_default=None, allow_none=True, validate=validate.Length(max=500))
    stage_update = fields.Nested(StageUpdateSchema, load_default=None, allow_none=True)


class StagePlanSchema(BaseSchema):
    planned_start = fields.Date(load_default=None, allow_none=True)
    planned_end = fields.Date(load_default=None, allow_none=True)

    @validates_schema
    def check_order(self, data, **kwargs):
        start, end = data.get("planned_start"), data.get("planned_end")
        if start and end and end < start:
            raise ValidationError("Must be on or after the planned start.", field_name="planned_end")


# ------------------------------------------------------- photo workflow ----

@bp.get("/reviews/inbox")
@role_required(ROLE_ADMIN, ROLE_PROJECT_MANAGER, ROLE_SITE_ENGINEER)
def review_inbox():
    page, per_page = pagination_args()
    project_id = request.args.get("project_id", type=int)
    if project_id:
        project_service.get_project_for(current_user, project_id, "can_update_stages")
    step = request.args.get("step") or None
    if step and step not in svc.STEP_LABELS:
        from ..errors import ValidationFailed

        raise ValidationFailed(f"step must be one of {', '.join(svc.STEP_LABELS)}.")
    return jsonify(svc.inbox(current_user, project_id, step, page, per_page))


@bp.get("/images/<int:image_id>/workflow")
@jwt_required()
def image_workflow(image_id: int):
    image, perms = image_service.get_image_for(current_user, image_id)
    can_review = perms["can_update_stages"]
    ai = svc.ai_state(image)
    return jsonify({
        "image_id": image.id,
        "workflow": svc.photo_step(image, ai=ai),
        "ai_suggestion": svc.ai_suggestion(image, ai) if can_review else None,
        "stages": [project_service.stage_to_dict(s) for s in image.area.stages] if can_review else None,
        "history": svc.history(image, perms),
        "permissions": {"can_review": can_review, "can_verify_stages": perms["can_verify_stages"]},
    })


@bp.post("/images/<int:image_id>/review")
@jwt_required()
def review_photo(image_id: int):
    image, perms = image_service.get_image_for(current_user, image_id, "can_update_stages")
    data = load_json(PhotoReviewSchema())
    return jsonify(svc.review_photo(current_user, image, perms, data["decision"], data.get("note"),
                                    data.get("stage_update")))


@bp.get("/me/submissions")
@jwt_required()
def my_submissions():
    page, per_page = pagination_args()
    return jsonify(paginate(svc.submissions_query(current_user), page, per_page, svc.item))


@bp.get("/areas/<int:area_id>/timeline")
@jwt_required()
def area_timeline(area_id: int):
    area, perms = project_service.get_area_for(current_user, area_id)
    return jsonify(svc.timeline(current_user, area, perms, newest_first=request.args.get("order") == "desc"))


# ---------------------------------------------------- progress & schedule ----

@bp.get("/projects/<int:project_id>/progress")
@jwt_required()
def project_progress(project_id: int):
    project, _ = project_service.get_project_for(current_user, project_id)
    return jsonify(progress_service.project_rollup(project))


@bp.get("/projects/<int:project_id>/delays")
@jwt_required()
def project_delays(project_id: int):
    project, _ = project_service.get_project_for(current_user, project_id)
    items = [{"area_id": a.id, "area_name": a.name, "stage": s.stage, **project_service.stage_to_dict(s)}
             for a in project.areas for s in a.stages if project_service.stage_delay(s)["delayed"]]
    return jsonify({"items": items, "total": len(items)})


@bp.patch("/areas/<int:area_id>/stages/<stage>/plan")
@jwt_required()
def set_stage_plan(area_id: int, stage: str):
    area, _ = project_service.get_area_for(current_user, area_id, "can_manage")
    data = load_json(StagePlanSchema())
    updated = project_service.set_stage_plan(current_user, area, stage, data.get("planned_start"),
                                             data.get("planned_end"))
    return jsonify({"stage": project_service.stage_to_dict(updated)})


# ------------------------------------------------------------ notifications ----

@bp.get("/notifications")
@jwt_required()
def list_notifications():
    page, per_page = pagination_args()
    query = notification_service.list_query(current_user, unread_only=bool(bool_arg("unread")))
    data = paginate(query, page, per_page, notification_service.to_dict)
    data["unread_count"] = notification_service.unread_count(current_user)
    return jsonify(data)


@bp.get("/notifications/unread-count")
@jwt_required()
def unread_count():
    return jsonify({"unread_count": notification_service.unread_count(current_user)})


@bp.post("/notifications/<int:notification_id>/read")
@jwt_required()
def mark_read(notification_id: int):
    n = notification_service.mark_read(notification_service.get_for(current_user, notification_id))
    return jsonify({"notification": notification_service.to_dict(n)})


@bp.post("/notifications/read-all")
@jwt_required()
def mark_all_read():
    return jsonify({"marked": notification_service.mark_all_read(current_user)})
