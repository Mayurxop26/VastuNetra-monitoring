from .auth import bp as auth_bp
from .health import bp as health_bp
from .images import bp as images_bp
from .projects import bp as projects_bp
from .users import bp as users_bp

ALL_BLUEPRINTS = (health_bp, auth_bp, users_bp, projects_bp, images_bp)
