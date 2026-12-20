from .analysis import bp as analysis_bp
from .assistant import bp as assistant_bp
from .auth import bp as auth_bp
from .authenticity import bp as authenticity_bp
from .dashboard import bp as dashboard_bp
from .finance import bp as finance_bp
from .health import bp as health_bp
from .images import bp as images_bp
from .projects import bp as projects_bp
from .reports import bp as reports_bp
from .users import bp as users_bp
from .workflow import bp as workflow_bp

ALL_BLUEPRINTS = (health_bp, auth_bp, users_bp, projects_bp, images_bp, analysis_bp, authenticity_bp, workflow_bp,
                 dashboard_bp, finance_bp, reports_bp, assistant_bp)
