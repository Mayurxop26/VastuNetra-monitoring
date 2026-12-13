"""Module 4 - start AI analysis, check job status, read results and heatmaps."""
import io

from flask import Blueprint, jsonify, send_file
from flask_jwt_extended import current_user, jwt_required

from ..services import analysis_service as svc

bp = Blueprint("analysis", __name__, url_prefix="/api")


@bp.post("/comparisons/<int:comparison_id>/analysis")
@jwt_required()
def start_analysis(comparison_id: int):
    comparison = svc.get_comparison_for(current_user, comparison_id, "can_update_stages")
    job, created = svc.enqueue(comparison, current_user.id)
    return jsonify({"job": svc.job_to_dict(job), "created": created}), 202 if created else 200


@bp.get("/comparisons/<int:comparison_id>/analysis")
@jwt_required()
def comparison_analysis(comparison_id: int):
    comparison = svc.get_comparison_for(current_user, comparison_id)
    job, result = svc.latest(comparison)
    return jsonify({
        "comparison_id": comparison.id,
        "comparison_status": comparison.status,
        "job": svc.job_to_dict(job) if job else None,
        "result": svc.result_to_dict(result) if result else None,
    })


@bp.get("/analysis/jobs/<int:job_id>")
@jwt_required()
def job_status(job_id: int):
    return jsonify({"job": svc.job_to_dict(svc.get_job_for(current_user, job_id))})


@bp.get("/analysis/results/<int:result_id>")
@jwt_required()
def get_result(result_id: int):
    result = svc.get_result_for(current_user, result_id)
    return jsonify({"result": svc.result_to_dict(result, include_raw=True)})


@bp.get("/analysis/results/<int:result_id>/heatmap")
@jwt_required()
def heatmap(result_id: int):
    result = svc.get_result_for(current_user, result_id)
    response = send_file(io.BytesIO(svc.read_heatmap(result)), mimetype="image/png", max_age=0)
    response.headers["Cache-Control"] = "private, max-age=3600"
    return response


@bp.get("/analysis/results/<int:result_id>/aligned-previous")
@jwt_required()
def aligned_previous(result_id: int):
    """Module 6: the previous photo warped onto the current photo's frame (before/after slider)."""
    result = svc.get_result_for(current_user, result_id)
    response = send_file(io.BytesIO(svc.read_viewer_image(result, "aligned")), mimetype="image/jpeg", max_age=0)
    response.headers["Cache-Control"] = "private, max-age=3600"
    return response


@bp.get("/analysis/results/<int:result_id>/segmentation")
@jwt_required()
def segmentation(result_id: int):
    """Module 6: surface groups of the current photo as a colour overlay."""
    result = svc.get_result_for(current_user, result_id)
    response = send_file(io.BytesIO(svc.read_viewer_image(result, "segmentation")), mimetype="image/png", max_age=0)
    response.headers["Cache-Control"] = "private, max-age=3600"
    return response
