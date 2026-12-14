"""Admin-only user management."""
from flask import Blueprint, jsonify, request
from flask_jwt_extended import current_user

from ..models.user import ROLE_ADMIN
from ..schemas.auth import RoleUpdateSchema, StatusUpdateSchema, UserCreateSchema, UserUpdateSchema
from ..services import auth_service, user_service
from ..utils.request import bool_arg, load_json, paginate, pagination_args, search_term
from ..utils.security import role_required

bp = Blueprint("users", __name__, url_prefix="/api/users")


@bp.get("")
@role_required(ROLE_ADMIN)
def list_users():
    page, per_page = pagination_args()
    query = user_service.list_users_query(
        search=search_term(), role=request.args.get("role") or None, is_active=bool_arg("is_active")
    )
    return jsonify(paginate(query, page, per_page, lambda u: u.to_dict()))


@bp.post("")
@role_required(ROLE_ADMIN)
def create_user():
    data = load_json(UserCreateSchema())
    user = auth_service.create_user(data["name"], data["email"], data["password"], data["role"], data.get("phone"))
    return jsonify({"user": user.to_dict()}), 201


@bp.get("/<int:user_id>")
@role_required(ROLE_ADMIN)
def get_user(user_id: int):
    return jsonify({"user": user_service.get_user(user_id).to_dict()})


@bp.patch("/<int:user_id>")
@role_required(ROLE_ADMIN)
def update_user(user_id: int):
    data = load_json(UserUpdateSchema())
    user = user_service.update_details(current_user, user_id, data)
    return jsonify({"user": user.to_dict()})


@bp.patch("/<int:user_id>/role")
@role_required(ROLE_ADMIN)
def change_role(user_id: int):
    data = load_json(RoleUpdateSchema())
    user = user_service.change_role(current_user, user_id, data["role"])
    return jsonify({"user": user.to_dict()})


@bp.patch("/<int:user_id>/status")
@role_required(ROLE_ADMIN)
def change_status(user_id: int):
    data = load_json(StatusUpdateSchema())
    user = user_service.set_active(current_user, user_id, data["is_active"])
    return jsonify({"user": user.to_dict()})
