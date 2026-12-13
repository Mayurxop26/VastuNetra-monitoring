"""Authentication business logic: registration, login, token revocation."""
from datetime import datetime, timezone

from flask_jwt_extended import create_access_token, create_refresh_token, decode_token
from jwt.exceptions import PyJWTError

from ..errors import APIError, Conflict, Forbidden, Unauthorized
from ..extensions import db
from ..models import TokenBlocklist, User
from ..models.user import ROLE_WORKER


def normalize_email(email: str) -> str:
    return email.strip().lower()


def create_user(name: str, email: str, password: str, role: str = ROLE_WORKER, phone: str | None = None) -> User:
    email = normalize_email(email)
    if User.query.filter_by(email=email).first():
        raise Conflict("An account with this email already exists.", code="EMAIL_EXISTS")
    user = User(name=name, email=email, phone=phone or None, role=role, is_active=True)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return user


def register(data: dict) -> User:
    """Public self-registration. Always creates a Worker; an Admin can upgrade the role."""
    return create_user(data["name"], data["email"], data["password"], ROLE_WORKER, data.get("phone"))


def issue_tokens(user: User) -> dict:
    identity = str(user.id)
    claims = {"role": user.role}
    return {
        "access_token": create_access_token(identity=identity, additional_claims=claims),
        "refresh_token": create_refresh_token(identity=identity),
        "token_type": "Bearer",
    }


def login(email: str, password: str) -> tuple[User, dict]:
    user = User.query.filter_by(email=normalize_email(email)).first()
    # Same message for unknown email and wrong password (no account enumeration).
    if user is None or not user.check_password(password):
        raise Unauthorized("Invalid email or password.", code="INVALID_CREDENTIALS")
    if not user.is_active:
        raise Forbidden("This account has been deactivated. Contact an administrator.", code="ACCOUNT_INACTIVE")
    return user, issue_tokens(user)


def revoke_token_payload(payload: dict) -> None:
    jti = payload["jti"]
    if TokenBlocklist.query.filter_by(jti=jti).first():
        return
    exp = payload.get("exp")
    db.session.add(
        TokenBlocklist(
            jti=jti,
            token_type=payload.get("type", "access"),
            user_id=int(payload["sub"]),
            expires_at=datetime.fromtimestamp(exp, tz=timezone.utc) if exp else None,
        )
    )


def logout(access_payload: dict, refresh_token: str | None) -> None:
    """Revoke the current access token and, if given, the refresh token."""
    revoke_token_payload(access_payload)
    if refresh_token:
        try:
            refresh_payload = decode_token(refresh_token, allow_expired=True)
        except PyJWTError:
            raise APIError("Invalid refresh token.", code="INVALID_TOKEN", status=400)
        if refresh_payload.get("type") != "refresh" or refresh_payload.get("sub") != access_payload.get("sub"):
            raise APIError("Refresh token does not belong to this session.", code="INVALID_TOKEN", status=400)
        revoke_token_payload(refresh_payload)
    db.session.commit()


def is_token_revoked(jti: str) -> bool:
    return db.session.query(TokenBlocklist.id).filter_by(jti=jti).first() is not None
