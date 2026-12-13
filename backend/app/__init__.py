"""VastuNetra backend - Flask application factory."""
import os

from flask import Flask

from .config import CONFIGS
from .errors import register_error_handlers, register_jwt_error_handlers
from .extensions import cors, db, jwt, migrate


def create_app(config_name: str | None = None) -> Flask:
    app = Flask(__name__)
    config_name = config_name or os.getenv("FLASK_CONFIG", "development")
    if config_name not in CONFIGS:
        raise RuntimeError(f"Unknown FLASK_CONFIG '{config_name}'.")
    app.config.from_object(CONFIGS[config_name])
    _check_required_settings(app)

    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    cors.init_app(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})

    from . import models  # noqa: F401  (registers models with SQLAlchemy / Alembic)

    _register_jwt_callbacks()
    register_error_handlers(app)
    register_jwt_error_handlers(jwt)

    from .blueprints import ALL_BLUEPRINTS

    for bp in ALL_BLUEPRINTS:
        app.register_blueprint(bp)

    from .cli import register_cli

    register_cli(app)
    return app


def _check_required_settings(app: Flask) -> None:
    missing = [k for k in ("SECRET_KEY", "JWT_SECRET_KEY", "SQLALCHEMY_DATABASE_URI") if not app.config.get(k)]
    if missing:
        raise RuntimeError(f"Missing required settings in .env: {', '.join(missing)}")


def _register_jwt_callbacks() -> None:
    from .models import User
    from .services.auth_service import is_token_revoked

    @jwt.user_lookup_loader
    def load_user(jwt_header, jwt_payload):
        user = db.session.get(User, int(jwt_payload["sub"]))
        # Deactivated users lose access immediately, even with a valid token.
        if user is None or not user.is_active:
            return None
        return user

    @jwt.token_in_blocklist_loader
    def check_revoked(jwt_header, jwt_payload):
        return is_token_revoked(jwt_payload["jti"])
