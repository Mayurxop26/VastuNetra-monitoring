"""Module 2 - Construction project management models."""
from ..extensions import db
from ..utils.time import utcnow

PROJECT_STATUSES = ("planning", "active", "on_hold", "completed", "cancelled")
AREA_TYPES = ("room", "bathroom", "kitchen", "staircase", "exterior", "common", "other")

# Construction stages in their natural order.
STAGES = (
    "excavation",
    "foundation",
    "rcc_structure",
    "brickwork",
    "plastering",
    "flooring",
    "painting",
    "finishing",
)
STAGE_LABELS = {
    "excavation": "Excavation",
    "foundation": "Foundation",
    "rcc_structure": "RCC/Structure",
    "brickwork": "Brickwork",
    "plastering": "Plastering",
    "flooring": "Flooring",
    "painting": "Painting",
    "finishing": "Finishing",
}
# Planned weight (%) of each stage toward an area's progress. Must total 100.
DEFAULT_STAGE_WEIGHTS = {
    "excavation": 5,
    "foundation": 10,
    "rcc_structure": 20,
    "brickwork": 15,
    "plastering": 15,
    "flooring": 12,
    "painting": 13,
    "finishing": 10,
}
assert sum(DEFAULT_STAGE_WEIGHTS.values()) == 100

STAGE_STATUSES = ("not_started", "in_progress", "completed", "verified")
# Documented, manually reported convention (not an AI estimate):
# an in-progress stage counts as half of its weight.
STAGE_STATUS_FACTOR = {"not_started": 0.0, "in_progress": 0.5, "completed": 1.0, "verified": 1.0}

MEMBER_ROLES = ("project_manager", "site_engineer", "worker")


def _in(column: str, values: tuple) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Project(db.Model):
    __tablename__ = "projects"
    __table_args__ = (
        db.CheckConstraint(_in("status", PROJECT_STATUSES), name="valid_status"),
        db.CheckConstraint("budget >= 0", name="budget_non_negative"),
        db.CheckConstraint("end_date IS NULL OR end_date >= start_date", name="end_after_start"),
        db.CheckConstraint("latitude IS NULL OR (latitude >= -90 AND latitude <= 90)", name="valid_latitude"),
        db.CheckConstraint("longitude IS NULL OR (longitude >= -180 AND longitude <= 180)", name="valid_longitude"),
    )

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False, index=True)
    client_name = db.Column(db.String(200), nullable=False)
    location = db.Column(db.String(255), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=True)
    budget = db.Column(db.Numeric(14, 2), nullable=False, default=0)
    status = db.Column(db.String(20), nullable=False, default="planning", index=True)
    # Module 5: optional site position (entered by the PM, no geocoding service) for the GPS check.
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    site_radius_m = db.Column(db.Integer, nullable=False, default=500, server_default="500")
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    creator = db.relationship("User", foreign_keys=[created_by])
    areas = db.relationship(
        "SiteArea", back_populates="project", cascade="all, delete-orphan", order_by="SiteArea.id"
    )
    members = db.relationship("ProjectMember", back_populates="project", cascade="all, delete-orphan")


class SiteArea(db.Model):
    __tablename__ = "site_areas"
    __table_args__ = (
        db.UniqueConstraint("project_id", "name", name="uq_site_areas_project_name"),
        db.CheckConstraint(_in("area_type", AREA_TYPES), name="valid_area_type"),
    )

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(150), nullable=False)
    area_type = db.Column(db.String(20), nullable=False, default="room")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    project = db.relationship("Project", back_populates="areas")
    stages = db.relationship(
        "AreaStage", back_populates="area", cascade="all, delete-orphan", order_by="AreaStage.position"
    )


class AreaStage(db.Model):
    __tablename__ = "area_stages"
    __table_args__ = (
        db.UniqueConstraint("area_id", "stage", name="uq_area_stages_area_stage"),
        db.CheckConstraint(_in("stage", STAGES), name="valid_stage"),
        db.CheckConstraint(_in("status", STAGE_STATUSES), name="valid_stage_status"),
        db.CheckConstraint("weight_percent >= 0 AND weight_percent <= 100", name="weight_range"),
        db.CheckConstraint("planned_end IS NULL OR planned_start IS NULL OR planned_end >= planned_start",
                           name="planned_end_after_start"),
    )

    id = db.Column(db.Integer, primary_key=True)
    area_id = db.Column(db.Integer, db.ForeignKey("site_areas.id", ondelete="CASCADE"), nullable=False, index=True)
    stage = db.Column(db.String(20), nullable=False)
    position = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="not_started")
    weight_percent = db.Column(db.Integer, nullable=False)
    updated_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
    # Module 6 - planned dates are entered by a PM; actual dates are recorded from status changes (site local date).
    planned_start = db.Column(db.Date, nullable=True)
    planned_end = db.Column(db.Date, nullable=True)
    actual_start = db.Column(db.Date, nullable=True)
    actual_end = db.Column(db.Date, nullable=True)

    area = db.relationship("SiteArea", back_populates="stages")


class ProjectMember(db.Model):
    __tablename__ = "project_members"
    __table_args__ = (
        db.UniqueConstraint("project_id", "user_id", name="uq_project_members_project_user"),
        db.CheckConstraint(_in("project_role", MEMBER_ROLES), name="valid_project_role"),
    )

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    project_role = db.Column(db.String(30), nullable=False)
    assigned_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    assigned_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    project = db.relationship("Project", back_populates="members")
    user = db.relationship("User", foreign_keys=[user_id])
