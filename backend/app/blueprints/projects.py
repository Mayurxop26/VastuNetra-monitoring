"""Module 2 - projects, site areas, stages and members."""
from flask import Blueprint, jsonify, request
from flask_jwt_extended import current_user, jwt_required

from ..models.project import AREA_TYPES, DEFAULT_STAGE_WEIGHTS, PROJECT_STATUSES, STAGE_LABELS, STAGE_STATUSES, STAGES
from ..models.user import ROLE_ADMIN, ROLE_PROJECT_MANAGER
from ..schemas.project import (
    AreaSchema,
    AreaUpdateSchema,
    MemberSchema,
    ProjectSchema,
    StageStatusSchema,
    StageWeightsSchema,
)
from ..services import project_service as svc
from ..utils.request import load_json, paginate, pagination_args, search_term
from ..utils.security import role_required

bp = Blueprint("projects", __name__, url_prefix="/api")


@bp.get("/projects/meta")
@jwt_required()
def project_meta():
    """Option lists for forms (statuses, area types, stages, default weights)."""
    return jsonify({
        "project_statuses": list(PROJECT_STATUSES),
        "area_types": list(AREA_TYPES),
        "stage_statuses": list(STAGE_STATUSES),
        "stages": [{"stage": s, "label": STAGE_LABELS[s], "default_weight": DEFAULT_STAGE_WEIGHTS[s]} for s in STAGES],
    })


# -------------------------------------------------------------- projects ----

@bp.get("/projects")
@jwt_required()
def list_projects():
    page, per_page = pagination_args()
    query = svc.list_projects_query(current_user, search_term(), request.args.get("status") or None)
    return jsonify(paginate(query, page, per_page,
                            lambda p: svc.project_to_dict(p, svc.permissions(current_user, p))))


@bp.post("/projects")
@role_required(ROLE_ADMIN, ROLE_PROJECT_MANAGER)
def create_project():
    data = load_json(ProjectSchema())
    project = svc.create_project(current_user, data)
    return jsonify({"project": svc.project_to_dict(project, svc.permissions(current_user, project), detail=True)}), 201


@bp.get("/projects/<int:project_id>")
@jwt_required()
def get_project(project_id: int):
    project, perms = svc.get_project_for(current_user, project_id)
    return jsonify({"project": svc.project_to_dict(project, perms, detail=True)})


@bp.patch("/projects/<int:project_id>")
@jwt_required()
def update_project(project_id: int):
    project, perms = svc.get_project_for(current_user, project_id, "can_manage")
    data = load_json(ProjectSchema(), partial=True)
    project = svc.update_project(project, data)
    return jsonify({"project": svc.project_to_dict(project, perms, detail=True)})


@bp.delete("/projects/<int:project_id>")
@jwt_required()
def delete_project(project_id: int):
    project, perms = svc.get_project_for(current_user, project_id, "can_manage")
    project = svc.cancel_project(project)
    return jsonify({"project": svc.project_to_dict(project, perms), "message": "Project cancelled (soft delete)."})


# ----------------------------------------------------------------- areas ----

@bp.get("/projects/<int:project_id>/areas")
@jwt_required()
def list_areas(project_id: int):
    project, _ = svc.get_project_for(current_user, project_id)
    return jsonify({"items": [svc.area_to_dict(a) for a in project.areas]})


@bp.post("/projects/<int:project_id>/areas")
@jwt_required()
def create_area(project_id: int):
    project, _ = svc.get_project_for(current_user, project_id, "can_manage")
    data = load_json(AreaSchema())
    area = svc.create_area(project, data)
    return jsonify({"area": svc.area_to_dict(area)}), 201


@bp.get("/areas/<int:area_id>")
@jwt_required()
def get_area(area_id: int):
    area, _ = svc.get_area_for(current_user, area_id)
    return jsonify({"area": svc.area_to_dict(area)})


@bp.patch("/areas/<int:area_id>")
@jwt_required()
def update_area(area_id: int):
    area, _ = svc.get_area_for(current_user, area_id, "can_manage")
    data = load_json(AreaUpdateSchema())
    return jsonify({"area": svc.area_to_dict(svc.update_area(area, data))})


@bp.delete("/areas/<int:area_id>")
@jwt_required()
def delete_area(area_id: int):
    area, _ = svc.get_area_for(current_user, area_id, "can_manage")
    svc.delete_area(area)
    return jsonify({"message": "Area deleted."})


# ---------------------------------------------------------------- stages ----

@bp.get("/areas/<int:area_id>/stages")
@jwt_required()
def list_stages(area_id: int):
    area, _ = svc.get_area_for(current_user, area_id)
    return jsonify({"items": [svc.stage_to_dict(s) for s in area.stages],
                    "progress_percent": svc.area_progress(area), "progress_source": svc.PROGRESS_SOURCE})


@bp.patch("/areas/<int:area_id>/stages/<stage>")
@jwt_required()
def update_stage(area_id: int, stage: str):
    area, perms = svc.get_area_for(current_user, area_id, "can_update_stages")
    data = load_json(StageStatusSchema())
    updated = svc.update_stage_status(current_user, area, perms, stage, data["status"])
    return jsonify({"stage": svc.stage_to_dict(updated), "area_progress_percent": svc.area_progress(area)})


@bp.put("/areas/<int:area_id>/stage-weights")
@jwt_required()
def set_weights(area_id: int):
    area, _ = svc.get_area_for(current_user, area_id, "can_manage")
    data = load_json(StageWeightsSchema())
    return jsonify({"area": svc.area_to_dict(svc.set_stage_weights(area, data["weights"]))})


# --------------------------------------------------------------- members ----

@bp.get("/projects/<int:project_id>/members")
@jwt_required()
def list_members(project_id: int):
    project, _ = svc.get_project_for(current_user, project_id)
    return jsonify({"items": [svc.member_to_dict(m) for m in svc.list_members(project)]})


@bp.post("/projects/<int:project_id>/members")
@jwt_required()
def add_member(project_id: int):
    project, _ = svc.get_project_for(current_user, project_id, "can_manage")
    data = load_json(MemberSchema())
    member = svc.add_member(current_user, project, data["user_id"], data.get("project_role"))
    return jsonify({"member": svc.member_to_dict(member)}), 201


@bp.delete("/projects/<int:project_id>/members/<int:user_id>")
@jwt_required()
def remove_member(project_id: int, user_id: int):
    project, _ = svc.get_project_for(current_user, project_id, "can_manage")
    svc.remove_member(current_user, project, user_id)
    return jsonify({"message": "Member removed."})


@bp.get("/projects/<int:project_id>/assignable-users")
@jwt_required()
def assignable_users(project_id: int):
    project, _ = svc.get_project_for(current_user, project_id, "can_manage")
    users = svc.assignable_users(project, search_term())
    return jsonify({"items": [{"id": u.id, "name": u.name, "email": u.email, "role": u.role} for u in users]})
