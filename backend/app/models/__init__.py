"""Import every model here so Flask-Migrate can discover them."""
from .analysis import AnalysisJob, AnalysisResult
from .authenticity import AuditLog, AuthenticityReport
from .finance import BudgetLine, FinanceTransaction, LabourPayment, Vendor
from .image import Comparison, SiteImage
from .notification import Notification
from .project import AreaStage, Project, ProjectMember, SiteArea
from .token_blocklist import TokenBlocklist
from .user import User

__all__ = ["User", "TokenBlocklist", "Project", "SiteArea", "AreaStage", "ProjectMember", "SiteImage", "Comparison",
           "AnalysisJob", "AnalysisResult", "AuthenticityReport", "AuditLog", "Notification",
           "BudgetLine", "Vendor", "FinanceTransaction", "LabourPayment"]
