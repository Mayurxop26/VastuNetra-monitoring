"""Import every model here so Flask-Migrate can discover them."""
from .image import Comparison, SiteImage
from .project import AreaStage, Project, ProjectMember, SiteArea
from .token_blocklist import TokenBlocklist
from .user import User

__all__ = ["User", "TokenBlocklist", "Project", "SiteArea", "AreaStage", "ProjectMember", "SiteImage", "Comparison"]
