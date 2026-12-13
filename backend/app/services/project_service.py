"""Module 2 business logic: access control, projects, areas, stages, members, progress.

Access rules
------------
* Admin: full access to every project.
* A user's *effective* project role is the lower of their system role and the
  role they were given on that project (so a demoted user loses authority).
* manage  (edit project, areas, members, weights, verify stages): Admin, or
  effective project_manager on that project.
* update stage status: manage, or effective site_engineer on that project.
* view: Admin or any member. Non-members get 404 (existence is not revealed).

Progress (manually reported, NOT an AI estimate)
------------------------------------------------
area % = sum(stage weight * status factor); factors: not_started 0,
in_progress 0.5, completed 1, verified 1. Project % = mean of its areas' %,
or null when the project has no areas yet. Computed on read, never stored.
"""
from sqlalchemy import or_
from sqlalchemy.orm import selectinload

from ..errors import APIError, Conflict, Forbidden, NotFound
from ..extensions import db
from ..models import AreaStage, Project, ProjectMember, SiteArea, User
from ..models.project import (
    DEFAULT_STAGE_WEIGHTS,
    PROJECT_STATUSES,
    STAGE_LABELS,
    STAGE_STATUS_FACTOR,
    STAGES,
)
from ..models.user import ROLE_ADMIN, ROLE_PROJECT_MANAGER, ROLE_RANK, ROLE_SITE_ENGINEER

PROGRESS_SOURCE = "manual_stage_status"

# ---------------------------------------------------------------- access ----


def membership(user: User, project_id: int) -> ProjectMember | None:
    return ProjectMember.query.filter_by(project_id=project_id, user_id=user.id).first()


def effective_role(user: User, project: Project) -> str | None:
    if user.role == ROLE_ADMIN:
        return ROLE_ADMIN
    member = membership(user, project.id)
    if member is None:
        return None
    return min(user.role, member.project_role, key=lambda r: ROLE_RANK[r])


def permissions(user: User, project: Project) -> dict:
    role = effective_role(user, project)
    rank = ROLE_RANK.get(role, 0)
    return {
        "role": role,
        "can_view": role is not None,
        "can_manage": rank >= ROLE_RANK[ROLE_PROJECT_MANAGER],
        "can_update_stages": rank >= ROLE_RANK[ROLE_SITE_ENGINEER],
        "can_verify_stages": rank >= ROLE_RANK[ROLE_PROJECT_MANAGER],
    }


def get_project_for(user: User, project_id: int, need: str = "can_view") -> tuple[Project, dict]:
    project = db.session.get(Project, project_id)
    if project is None:
        raise NotFound("Project not found.")
    perms = permissions(user, project)
    if not perms["can_view"]:
        raise NotFound("Project not found.")
    if not perms[need]:
        raise Forbidden("You do not have permission to perform this action on this project.")
    return project, perms


def get_area_for(user: User, area_id: int, need: str = "can_view") -> tuple[SiteArea, dict]:
    area = db.session.get(SiteArea, area_id)
    if area is None:
        raise NotFound("Area not found.")
    try:
        _, perms = get_project_for(user, area.project_id, need)
    except NotFound:
        raise NotFound("Area not found.")
    return area, perms


# -------------------------------------------------------------- progress ----


def area_progress(area: SiteArea) -> float:
    total = sum(s.weight_percent * STAGE_STATUS_FACTOR[s.status] for s in area.stages)
    return round(total, 1)


def project_progress(project: Project) -> float | None:
    if not project.areas:
        return None
    return round(sum(area_progress(a) for a in project.areas) / len(project.areas), 1)


# ----------------------------------------------------------- serializers ----


def stage_to_dict(stage: AreaStage) -> dict:
    return {
        "id": stage.id,
        "stage": stage.stage,
        "label": STAGE_LABELS[stage.stage],
        "position": stage.position,
        "status": stage.status,
        "weight_percent": stage.weight_percent,
        "updated_by": stage.updated_by,
        "updated_at": stage.updated_at.isoformat() if stage.updated_at else None,
    }


def area_to_dict(area: SiteArea, include_stages: bool = True) -> dict:
    data = {
        "id": area.id,
        "project_id": area.project_id,
        "name": area.name,
        "area_type": area.area_type,
        "progress_percent": area_progress(area),
        "progress_source": PROGRESS_SOURCE,
        "created_at": area.created_at.isoformat() if area.created_at else None,
    }
    if include_stages:
        data["stages"] = [stage_to_dict(s) for s in area.stages]
    return data


def project_to_dict(project: Project, perms: dict | None = None, detail: bool = False) -> dict:
    stages = [s for a in project.areas for s in a.stages]
    data = {
        "id": project.id,
        "name": project.name,
        "client_name": project.client_name,
        "location": project.location,
        "start_date": project.start_date.isoformat(),
        "end_date": project.end_date.isoformat() if project.end_date else None,
        "budget": str(project.budget),
        "status": project.status,
        "latitude": project.latitude,
        "longitude": project.longitude,
        "site_radius_m": project.site_radius_m,
        "created_by": project.created_by,
        "created_at": project.created_at.isoformat() if project.created_at else None,
        "updated_at": project.updated_at.isoformat() if project.updated_at else None,
        "area_count": len(project.areas),
        "member_count": len(project.members),
        "stage_summary": {
            status: sum(1 for s in stages if s.status == status)
            for status in ("not_started", "in_progress", "completed", "verified")
        },
        "progress_percent": project_progress(project),
        "progress_source": PROGRESS_SOURCE,
    }
    if perms is not None:
        data["my_role"] = perms["role"]
        data["permissions"] = {k: v for k, v in perms.items() if k != "role"}
    if detail:
        data["areas"] = [area_to_dict(a) for a in project.areas]
    return data


def member_to_dict(member: ProjectMember) -> dict:
    return {
        "user_id": member.user_id,
        "project_id": member.project_id,
        "project_role": member.project_role,
        "assigned_at": member.assigned_at.isoformat() if member.assigned_at else None,
        "user": {
            "id": member.user.id,
            "name": member.user.name,
            "email": member.user.email,
            "role": member.user.role,
            "is_active": member.user.is_active,
        },
    }


# -------------------------------------------------------------- projects ----


def list_projects_query(user: User, search: str | None, status: str | None):
    query = Project.query.options(
        selectinload(Project.areas).selectinload(SiteArea.stages), selectinload(Project.members)
    )
    if user.role != ROLE_ADMIN:
        query = query.join(ProjectMember, ProjectMember.project_id == Project.id).filter(
            ProjectMember.user_id == user.id
        )
    if search:
        like = f"%{search}%"
        query = query.filter(
            or_(Project.name.ilike(like), Project.client_name.ilike(like), Project.location.ilike(like))
        )
    if status:
        if status not in PROJECT_STATUSES:
            raise APIError(f"status must be one of {', '.join(PROJECT_STATUSES)}.", code="VALIDATION_ERROR",
                           status=422)
        query = query.filter(Project.status == status)
    else:
        # "Deleted" (cancelled) projects are hidden unless asked for explicitly.
        query = query.filter(Project.status != "cancelled")
    return query.order_by(Project.created_at.desc(), Project.id.desc())


def create_project(user: User, data: dict) -> Project:
    project = Project(created_by=user.id, **data)
    db.session.add(project)
    db.session.flush()
    if user.role == ROLE_PROJECT_MANAGER:
        db.session.add(
            ProjectMember(project_id=project.id, user_id=user.id, project_role=ROLE_PROJECT_MANAGER,
                          assigned_by=user.id)
        )
    db.session.commit()
    return project


def update_project(project: Project, data: dict) -> Project:
    start = data.get("start_date", project.start_date)
    end = data["end_date"] if "end_date" in data else project.end_date
    if end and start and end < start:
        raise APIError("Invalid input data.", code="VALIDATION_ERROR", status=422,
                       details={"end_date": ["End date cannot be before start date."]})
    for key, value in data.items():
        setattr(project, key, value)
    db.session.commit()
    return project


def cancel_project(project: Project) -> Project:
    """Soft delete: keeps photos/finance history for later modules."""
    project.status = "cancelled"
    db.session.commit()
    return project


# ----------------------------------------------------------------- areas ----


def create_area(project: Project, data: dict) -> SiteArea:
    name = data["name"]
    if SiteArea.query.filter(SiteArea.project_id == project.id, db.func.lower(SiteArea.name) == name.lower()).first():
        raise Conflict("An area with this name already exists in the project.", code="AREA_EXISTS")
    weights = data.get("weights") or DEFAULT_STAGE_WEIGHTS
    area = SiteArea(project_id=project.id, name=name, area_type=data.get("area_type", "room"))
    area.stages = [
        AreaStage(stage=stage, position=i, status="not_started", weight_percent=weights[stage])
        for i, stage in enumerate(STAGES)
    ]
    db.session.add(area)
    db.session.commit()
    return area


def update_area(area: SiteArea, data: dict) -> SiteArea:
    new_name = data.get("name")
    if new_name and new_name.lower() != area.name.lower():
        clash = SiteArea.query.filter(
            SiteArea.project_id == area.project_id,
            db.func.lower(SiteArea.name) == new_name.lower(),
            SiteArea.id != area.id,
        ).first()
        if clash:
            raise Conflict("An area with this name already exists in the project.", code="AREA_EXISTS")
    for key, value in data.items():
        setattr(area, key, value)
    db.session.commit()
    return area


def delete_area(area: SiteArea) -> None:
    from ..models import SiteImage

    if db.session.query(SiteImage.id).filter_by(area_id=area.id).first():
        raise Conflict("This area has photos and cannot be deleted.", code="AREA_HAS_IMAGES")
    db.session.delete(area)
    db.session.commit()


def set_stage_weights(area: SiteArea, weights: dict) -> SiteArea:
    for stage in area.stages:
        stage.weight_percent = weights[stage.stage]
    db.session.commit()
    return area


def update_stage_status(user: User, area: SiteArea, perms: dict, stage_name: str, status: str) -> AreaStage:
    stage = next((s for s in area.stages if s.stage == stage_name), None)
    if stage is None:
        raise NotFound(f"Stage '{stage_name}' not found. Valid stages: {', '.join(STAGES)}.")
    touches_verified = status == "verified" or stage.status == "verified"
    if touches_verified and not perms["can_verify_stages"]:
        raise Forbidden("Only an Admin or the project's Project Manager can verify or un-verify a stage.")
    stage.status = status
    stage.updated_by = user.id
    db.session.commit()
    return stage


# --------------------------------------------------------------- members ----


def list_members(project: Project) -> list[ProjectMember]:
    return (
        ProjectMember.query.filter_by(project_id=project.id)
        .join(User, User.id == ProjectMember.user_id)
        .order_by(User.name)
        .all()
    )


def add_member(actor: User, project: Project, user_id: int, project_role: str | None) -> ProjectMember:
    user = db.session.get(User, user_id)
    if user is None:
        raise NotFound("User not found.")
    if user.role == ROLE_ADMIN:
        raise APIError("Admins already have access to every project.", code="VALIDATION_ERROR", status=422)
    if not user.is_active:
        raise APIError("Cannot assign a deactivated user.", code="VALIDATION_ERROR", status=422)
    if membership(user, project.id):
        raise Conflict("User is already a member of this project.", code="ALREADY_MEMBER")
    project_role = project_role or user.role
    if ROLE_RANK[project_role] > ROLE_RANK[user.role]:
        raise APIError(
            f"A user with system role '{user.role}' cannot be given project role '{project_role}'.",
            code="VALIDATION_ERROR", status=422,
        )
    member = ProjectMember(project_id=project.id, user_id=user.id, project_role=project_role, assigned_by=actor.id)
    db.session.add(member)
    db.session.commit()
    return member


def remove_member(actor: User, project: Project, user_id: int) -> None:
    if actor.id == user_id:
        raise APIError("You cannot remove yourself from a project.", code="SELF_MODIFICATION_NOT_ALLOWED", status=400)
    member = ProjectMember.query.filter_by(project_id=project.id, user_id=user_id).first()
    if member is None:
        raise NotFound("Member not found.")
    db.session.delete(member)
    db.session.commit()


def assignable_users(project: Project, search: str | None, limit: int = 20) -> list[User]:
    member_ids = db.session.query(ProjectMember.user_id).filter(ProjectMember.project_id == project.id)
    query = User.query.filter(User.is_active.is_(True), User.role != ROLE_ADMIN, User.id.not_in(member_ids))
    if search:
        like = f"%{search}%"
        query = query.filter(or_(User.name.ilike(like), User.email.ilike(like)))
    return query.order_by(User.name).limit(limit).all()
