from flask import Blueprint, jsonify, request
from flask_jwt_extended import create_access_token, current_user, get_jwt, jwt_required

from ..extensions import db
from ..schemas.auth import LoginSchema, LogoutSchema, PreferencesSchema, RegisterSchema
from ..services import auth_service
from ..utils.request import load_json

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@bp.post("/register")
def register():
    data = load_json(RegisterSchema())
    user = auth_service.register(data)
    return jsonify({"user": user.to_dict(), "message": "Registration successful. You can now log in."}), 201


@bp.post("/login")
def login():
    data = load_json(LoginSchema())
    user, tokens = auth_service.login(data["email"], data["password"])
    return jsonify({"user": user.to_dict(), **tokens})


@bp.post("/refresh")
@jwt_required(refresh=True)
def refresh():
    access = create_access_token(identity=str(current_user.id), additional_claims={"role": current_user.role})
    return jsonify({"access_token": access, "token_type": "Bearer"})


@bp.post("/logout")
@jwt_required()
def logout():
    # Body is optional: {"refresh_token": "..."} also revokes the refresh token.
    data = LogoutSchema().load(request.get_json(silent=True) or {})
    auth_service.logout(get_jwt(), data.get("refresh_token"))
    return jsonify({"message": "Logged out."})


@bp.get("/me")
@jwt_required()
def me():
    return jsonify({"user": current_user.to_dict()})


@bp.patch("/me/preferences")
@jwt_required()
def update_preferences():
    """Own display settings only (colour theme), so the website and the app look the same."""
    data = load_json(PreferencesSchema())
    current_user.theme = data["theme"]
    db.session.commit()
    return jsonify({"user": current_user.to_dict()})
