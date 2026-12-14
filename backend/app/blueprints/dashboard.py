"""Home dashboard (demo phase)."""
from flask import Blueprint, jsonify
from flask_jwt_extended import current_user, jwt_required

from ..services import dashboard_service

bp = Blueprint("dashboard", __name__, url_prefix="/api")


@bp.get("/dashboard")
@jwt_required()
def dashboard():
    return jsonify(dashboard_service.dashboard(current_user))
