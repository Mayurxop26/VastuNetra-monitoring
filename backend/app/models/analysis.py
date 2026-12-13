"""Module 4 - AI analysis jobs (background queue) and their results."""
from ..extensions import db
from ..utils.time import utcnow
from .image import JSONType
from .project import _in

JOB_STATUSES = ("queued", "running", "completed", "failed")
JOB_KINDS = ("progress", "authenticity")


class AnalysisJob(db.Model):
    """A queued/running/finished AI job, processed by `flask ai-worker`.

    kind "progress": Module 4 analysis of a comparison (comparison_id set).
    kind "authenticity": Module 5 check of one image (image_id set).
    """

    __tablename__ = "analysis_jobs"
    __table_args__ = (
        db.CheckConstraint(_in("status", JOB_STATUSES), name="valid_status"),
        db.CheckConstraint(_in("kind", JOB_KINDS), name="valid_kind"),
        db.CheckConstraint("(kind = 'progress' AND comparison_id IS NOT NULL) OR "
                           "(kind = 'authenticity' AND image_id IS NOT NULL)", name="target_present"),
        db.Index("ix_analysis_jobs_status_created", "status", "created_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    kind = db.Column(db.String(20), nullable=False, default="progress", server_default="progress")
    comparison_id = db.Column(db.Integer, db.ForeignKey("comparisons.id"), nullable=True, index=True)
    image_id = db.Column(db.Integer, db.ForeignKey("site_images.id"), nullable=True, index=True)
    status = db.Column(db.String(20), nullable=False, default="queued")
    attempts = db.Column(db.Integer, nullable=False, default=0)
    error = db.Column(db.Text)
    requested_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    started_at = db.Column(db.DateTime(timezone=True))
    finished_at = db.Column(db.DateTime(timezone=True))

    comparison = db.relationship("Comparison")
    image = db.relationship("SiteImage")
    result = db.relationship("AnalysisResult", back_populates="job", uselist=False)
    authenticity_report = db.relationship("AuthenticityReport", back_populates="job", uselist=False)


class AnalysisResult(db.Model):
    """Output of the AI pipeline. Stored separately from the manual Module 2 stage statuses."""

    __tablename__ = "analysis_results"
    __table_args__ = (
        db.CheckConstraint("confidence >= 0 AND confidence <= 1", name="confidence_range"),
    )

    id = db.Column(db.Integer, primary_key=True)
    comparison_id = db.Column(db.Integer, db.ForeignKey("comparisons.id"), nullable=False, index=True)
    job_id = db.Column(db.Integer, db.ForeignKey("analysis_jobs.id"), nullable=False, unique=True)
    detected_stage = db.Column(db.String(20))            # null when no construction stage was recognised
    previous_detected_stage = db.Column(db.String(20))
    change_regions = db.Column(JSONType, nullable=False, default=list)
    progress_estimate = db.Column(db.Float)               # % (0..100) or null
    progress_delta = db.Column(db.Float)
    confidence = db.Column(db.Float, nullable=False)
    needs_manual_review = db.Column(db.Boolean, nullable=False)
    heatmap_path = db.Column(db.String(500), nullable=False)
    # Module 6 viewer; null for results analysed before Module 6
    aligned_path = db.Column(db.String(500), nullable=True)
    segmentation_path = db.Column(db.String(500), nullable=True)
    model_versions = db.Column(JSONType, nullable=False)
    raw_json = db.Column(JSONType, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    job = db.relationship("AnalysisJob", back_populates="result")
    comparison = db.relationship("Comparison")
