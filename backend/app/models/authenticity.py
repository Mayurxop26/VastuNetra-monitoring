"""Module 5 - image authenticity reports and the append-only audit log."""
import sqlalchemy as sa

from ..extensions import db
from ..utils.time import utcnow
from .image import JSONType
from .project import _in

VERDICTS = ("authentic", "suspicious", "likely_manipulated", "inconclusive")
REVIEW_STATES = ("not_required", "pending", "approved", "rejected", "superseded")
REVIEW_DECISIONS = ("approved", "rejected")


class AuthenticityReport(db.Model):
    """Result of the authenticity checks for one image. A newer report supersedes older ones."""

    __tablename__ = "authenticity_reports"
    __table_args__ = (
        db.CheckConstraint(_in("verdict", VERDICTS), name="valid_verdict"),
        db.CheckConstraint(_in("review_status", REVIEW_STATES), name="valid_review_status"),
        db.CheckConstraint("review_decision IS NULL OR " + _in("review_decision", REVIEW_DECISIONS),
                           name="valid_review_decision"),
        db.CheckConstraint("score >= 0 AND score <= 1", name="score_range"),
        db.Index("ix_authenticity_reports_queue", "project_id", "review_status"),
    )

    id = db.Column(db.Integer, primary_key=True)
    image_id = db.Column(db.Integer, db.ForeignKey("site_images.id"), nullable=False, index=True)
    project_id = db.Column(db.Integer, db.ForeignKey("projects.id"), nullable=False)
    job_id = db.Column(db.Integer, db.ForeignKey("analysis_jobs.id"), nullable=False, unique=True)
    score = db.Column(db.Float, nullable=False)                 # authenticity score 0..1 (1 = nothing found)
    verdict = db.Column(db.String(30), nullable=False)
    coverage = db.Column(db.Float, nullable=False)              # share of signal families that could run
    signals_json = db.Column(JSONType, nullable=False)          # every signal with status, evidence, explanation
    details_json = db.Column(JSONType, nullable=False)          # scoring breakdown, metadata summary, timings
    ela_path = db.Column(db.String(500))
    copymove_path = db.Column(db.String(500))
    model_versions = db.Column(JSONType, nullable=False)
    review_status = db.Column(db.String(20), nullable=False)
    review_decision = db.Column(db.String(20))
    review_note = db.Column(db.String(1000))
    reviewed_by = db.Column(db.Integer, db.ForeignKey("users.id"))
    reviewed_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    image = db.relationship("SiteImage")
    job = db.relationship("AnalysisJob", back_populates="authenticity_report")
    reviewer = db.relationship("User", foreign_keys=[reviewed_by])


class AuditLog(db.Model):
    """Append-only record of who did what. Rows are never updated or deleted (enforced below)."""

    __tablename__ = "audit_log"
    __table_args__ = (db.Index("ix_audit_log_project_created", "project_id", "created_at"),)

    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)   # null = the system (AI worker)
    action = db.Column(db.String(60), nullable=False, index=True)
    entity_type = db.Column(db.String(40), nullable=False)
    entity_id = db.Column(db.Integer, nullable=False)
    project_id = db.Column(db.Integer, db.ForeignKey("projects.id"), nullable=True)
    # Module 6: plain (non-FK) references so the per-photo history and area timeline can be queried
    area_id = db.Column(db.Integer, nullable=True, index=True)
    image_id = db.Column(db.Integer, nullable=True, index=True)
    details = db.Column(JSONType, nullable=False, default=dict)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    actor = db.relationship("User")


@sa.event.listens_for(AuditLog, "before_update")
def _no_update(*_):
    raise RuntimeError("Audit log entries cannot be changed.")


@sa.event.listens_for(AuditLog, "before_delete")
def _no_delete(*_):
    raise RuntimeError("Audit log entries cannot be deleted.")
