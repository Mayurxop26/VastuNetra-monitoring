"""Module 5 - authenticity reports, review queue and audit log."""
import io

from flask import Blueprint, jsonify, request, send_file
from flask_jwt_extended import current_user, jwt_required

from ..errors import APIError
from ..models import AuditLog
from ..models.authenticity import REVIEW_STATES, VERDICTS
from ..services import audit_service, project_service
from ..services import authenticity_service as svc
from ..utils.request import paginate, pagination_args
from ..utils.security import role_required

bp = Blueprint("authenticity", __name__, url_prefix="/api")


@bp.get("/images/<int:image_id>/authenticity")
@jwt_required()
def image_authenticity(image_id: int):
    image, perms = svc.get_image_for(current_user, image_id)
    report = svc.latest_report(image.id)
    return jsonify({
        "image_id": image.id,
        "job": svc.job_to_dict(svc.latest_job(image.id)),
        "report": svc.report_to_dict(report, perms) if report else None,
        "permissions": {"can_rerun": perms["can_update_stages"], "can_review": perms["can_manage"],
                        "can_see_details": svc.can_see_details(perms)},
    })


@bp.post("/images/<int:image_id>/authenticity")
@jwt_required()
def rerun_authenticity(image_id: int):
    image, _ = svc.get_image_for(current_user, image_id, "can_update_stages")
    job, created = svc.enqueue(current_user, image)
    return jsonify({"job": svc.job_to_dict(job), "created": created}), 202 if created else 200


@bp.get("/authenticity/reports/<int:report_id>")
@jwt_required()
def get_report(report_id: int):
    report, perms = svc.get_report_for(current_user, report_id)
    return jsonify({"report": svc.report_to_dict(report, perms)})


@bp.get("/authenticity/reports/<int:report_id>/ela")
@jwt_required()
def report_ela(report_id: int):
    return _report_png(report_id, "ela")


@bp.get("/authenticity/reports/<int:report_id>/copy-move")
@jwt_required()
def report_copymove(report_id: int):
    return _report_png(report_id, "copymove")


def _report_png(report_id: int, which: str):
    report, perms = svc.get_report_for(current_user, report_id)
    svc.require_details(perms)
    response = send_file(io.BytesIO(svc.read_file(report, which)), mimetype="image/png", max_age=0)
    response.headers["Cache-Control"] = "private, max-age=3600"
    return response


@bp.post("/authenticity/reports/<int:report_id>/review")
@jwt_required()
def review_report(report_id: int):
    report, perms = svc.get_report_for(current_user, report_id, "can_manage")
    body = request.get_json(silent=True) or {}
    report = svc.review(current_user, report, body.get("decision"), body.get("note"))
    return jsonify({"report": svc.report_to_dict(report, perms)})


@bp.get("/authenticity/review-queue")
@jwt_required()
@role_required("admin", "project_manager")
def review_queue():
    page, per_page = pagination_args()
    project_id = request.args.get("project_id", type=int)
    verdict = request.args.get("verdict") or None
    status = request.args.get("status") or "pending"
    if verdict and verdict not in VERDICTS:
        raise APIError(f"verdict must be one of {', '.join(VERDICTS)}.", code="VALIDATION_ERROR", status=422)
    if status not in REVIEW_STATES:
        raise APIError(f"status must be one of {', '.join(REVIEW_STATES)}.", code="VALIDATION_ERROR", status=422)
    if project_id:
        project_service.get_project_for(current_user, project_id, "can_manage")
    query = svc.review_queue_query(current_user, project_id, verdict, status)
    return jsonify(paginate(query, page, per_page, svc.queue_item))


@bp.get("/projects/<int:project_id>/audit-log")
@jwt_required()
def project_audit_log(project_id: int):
    project_service.get_project_for(current_user, project_id, "can_manage")
    page, per_page = pagination_args()
    query = AuditLog.query.filter_by(project_id=project_id)
    action = request.args.get("action")
    if action:
        query = query.filter(AuditLog.action.like(f"{action}%"))
    query = query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    return jsonify(paginate(query, page, per_page, audit_service.to_dict))


@bp.get("/audit-log")
@jwt_required()
@role_required("admin")
def audit_log():
    page, per_page = pagination_args()
    query = AuditLog.query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    return jsonify(paginate(query, page, per_page, audit_service.to_dict))
