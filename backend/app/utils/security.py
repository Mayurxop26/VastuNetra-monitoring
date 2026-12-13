"""Role-based access control helpers."""
from functools import wraps

from flask_jwt_extended import current_user, jwt_required

from ..errors import Forbidden


def role_required(*roles: str):
    """Require a valid access token AND one of the given roles.

    Usage:
        @bp.get("/users")
        @role_required("admin")
        def list_users(): ...
    """

    def decorator(fn):
        @wraps(fn)
        @jwt_required()
        def wrapper(*args, **kwargs):
            if current_user.role not in roles:
                raise Forbidden("You do not have permission to perform this action.")
            return fn(*args, **kwargs)

        return wrapper

    return decorator
