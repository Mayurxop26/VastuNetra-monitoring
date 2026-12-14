"""Module 6 - in-app notifications."""
from ..extensions import db
from ..utils.time import utcnow
from .project import _in

NOTIFICATION_KINDS = ("upload_to_review", "suspicious_image", "stage_delayed", "photo_rejected",
                      # Module 7 - finance
                      "expense_submitted", "expense_rejected", "over_budget")


class Notification(db.Model):
    __tablename__ = "notifications"
    __table_args__ = (
        db.CheckConstraint(_in("kind", NOTIFICATION_KINDS), name="valid_notification_kind"),
        # the same event never notifies the same person twice (NULL keys are always allowed)
        db.UniqueConstraint("user_id", "dedupe_key", name="uq_notifications_user_dedupe"),
        db.Index("ix_notifications_user_read", "user_id", "read_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    kind = db.Column(db.String(30), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    body = db.Column(db.String(1000), nullable=False, default="")
    link = db.Column(db.String(300), nullable=True)          # frontend path, e.g. /areas/3/timeline?image=12
    project_id = db.Column(db.Integer, db.ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True)
    entity_type = db.Column(db.String(40), nullable=True)
    entity_id = db.Column(db.Integer, nullable=True)
    dedupe_key = db.Column(db.String(120), nullable=True)
    read_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
