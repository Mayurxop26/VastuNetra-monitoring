"""Admin user management."""
from sqlalchemy import or_

from ..errors import APIError, Conflict, NotFound
from ..extensions import db
from ..models import User
from ..models.user import ROLES
from . import audit_service
from .auth_service import normalize_email


def get_user(user_id: int) -> User:
    user = db.session.get(User, user_id)
    if user is None:
        raise NotFound("User not found.")
    return user


def list_users_query(search: str | None = None, role: str | None = None, is_active: bool | None = None):
    query = User.query
    if search:
        like = f"%{search}%"
        query = query.filter(or_(User.name.ilike(like), User.email.ilike(like)))
    if role:
        if role not in ROLES:
            raise APIError(f"role must be one of {', '.join(ROLES)}.", code="VALIDATION_ERROR", status=422)
        query = query.filter(User.role == role)
    if is_active is not None:
        query = query.filter(User.is_active.is_(is_active))
    return query.order_by(User.created_at.desc(), User.id.desc())


def update_details(actor: User, user_id: int, data: dict) -> User:
    """Change a user's name, email and/or phone. Audited with the field names only (no personal data)."""
    if not data:
        raise APIError("Send at least one of name, email or phone.", code="VALIDATION_ERROR", status=422)
    target = get_user(user_id)
    changes = {}
    if "name" in data and data["name"] != target.name:
        changes["name"] = data["name"]
    if "email" in data:
        email = normalize_email(data["email"])
        if email != target.email:
            if User.query.filter(User.email == email, User.id != target.id).first():
                raise Conflict("An account with this email already exists.", code="EMAIL_EXISTS")
            changes["email"] = email
    if "phone" in data:
        phone = data["phone"] or None
        if phone != target.phone:
            changes["phone"] = phone
    if changes:
        for field, value in changes.items():
            setattr(target, field, value)
        audit_service.log(actor, "user.updated", "user", target.id, None, fields=sorted(changes))
        db.session.commit()
    return target


def _guard_self(actor: User, target: User, action: str) -> None:
    # Prevents an admin from locking themselves (and possibly everyone) out.
    if actor.id == target.id:
        raise APIError(f"You cannot {action} your own account.", code="SELF_MODIFICATION_NOT_ALLOWED", status=400)


def change_role(actor: User, user_id: int, role: str) -> User:
    target = get_user(user_id)
    _guard_self(actor, target, "change the role of")
    target.role = role
    db.session.commit()
    return target


def set_active(actor: User, user_id: int, is_active: bool) -> User:
    target = get_user(user_id)
    _guard_self(actor, target, "deactivate or reactivate")
    target.is_active = is_active
    db.session.commit()
    return target
