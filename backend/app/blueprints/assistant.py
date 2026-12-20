"""Ask VastuNetra - English text chat assistant (read-only)."""
from flask import Blueprint, jsonify
from flask_jwt_extended import current_user, jwt_required

from ..schemas.assistant import AskSchema
from ..services import assistant_service
from ..utils.request import load_json

bp = Blueprint("assistant", __name__, url_prefix="/api/assistant")


@bp.get("/status")
@jwt_required()
def status():
    return jsonify(assistant_service.status(current_user))


@bp.post("/ask")
@jwt_required()
def ask():
    data = load_json(AskSchema())
    return jsonify(assistant_service.ask(current_user, data["text"], data["context"], data["intent"]))
