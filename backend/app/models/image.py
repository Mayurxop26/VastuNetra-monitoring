"""Module 3 - site images and previous/current comparisons."""
from sqlalchemy.dialects.postgresql import JSONB

from ..extensions import db
from ..utils.time import utcnow
from .project import STAGES, _in

IMAGE_STATUSES = ("pending_analysis", "analysed", "flagged", "approved")
# Statuses a person may set. "analysed" is set only by the AI pipeline (Module 4).
REVIEW_STATUSES = ("approved", "flagged")
COMPARISON_STATUSES = ("pending_analysis", "analysed", "failed")

# JSONB on PostgreSQL, plain JSON elsewhere (SQLite in tests).
JSONType = db.JSON().with_variant(JSONB(), "postgresql")


class SiteImage(db.Model):
    __tablename__ = "site_images"
    __table_args__ = (
        db.CheckConstraint(_in("stage", STAGES), name="valid_stage"),
        db.CheckConstraint(_in("status", IMAGE_STATUSES), name="valid_status"),
        db.Index("ix_site_images_area_uploaded", "area_id", "uploaded_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("projects.id"), nullable=False, index=True)
    area_id = db.Column(db.Integer, db.ForeignKey("site_areas.id"), nullable=False, index=True)
    stage = db.Column(db.String(20), nullable=False)
    uploaded_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)

    file_path = db.Column(db.String(500), nullable=False)    # storage key of the untouched original
    thumb_path = db.Column(db.String(500), nullable=False)   # storage key of the JPEG thumbnail
    original_filename = db.Column(db.String(255))
    mime_type = db.Column(db.String(50), nullable=False)
    size_bytes = db.Column(db.Integer, nullable=False)
    width = db.Column(db.Integer, nullable=False)
    height = db.Column(db.Integer, nullable=False)
    sha256 = db.Column(db.String(64), nullable=False, unique=True, index=True)
    phash = db.Column(db.String(16), nullable=True, index=True)   # Module 5 perceptual hash (set by the AI worker)

    exif_json = db.Column(JSONType, nullable=False, default=dict)
    captured_at = db.Column(db.DateTime(timezone=False), nullable=True)  # from EXIF only; null if absent
    uploaded_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    status = db.Column(db.String(20), nullable=False, default="pending_analysis", index=True)
    status_note = db.Column(db.String(500))
    reviewed_by = db.Column(db.Integer, db.ForeignKey("users.id"))
    reviewed_at = db.Column(db.DateTime(timezone=True))

    uploader = db.relationship("User", foreign_keys=[uploaded_by])
    reviewer = db.relationship("User", foreign_keys=[reviewed_by])
    area = db.relationship("SiteArea")


class Comparison(db.Model):
    __tablename__ = "comparisons"
    __table_args__ = (
        db.CheckConstraint(_in("status", COMPARISON_STATUSES), name="valid_status"),
        db.CheckConstraint("previous_image_id <> current_image_id", name="different_images"),
    )

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("projects.id"), nullable=False, index=True)
    area_id = db.Column(db.Integer, db.ForeignKey("site_areas.id"), nullable=False, index=True)
    previous_image_id = db.Column(db.Integer, db.ForeignKey("site_images.id"), nullable=False, index=True)
    current_image_id = db.Column(db.Integer, db.ForeignKey("site_images.id"), nullable=False, index=True)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    status = db.Column(db.String(20), nullable=False, default="pending_analysis")

    previous_image = db.relationship("SiteImage", foreign_keys=[previous_image_id])
    current_image = db.relationship("SiteImage", foreign_keys=[current_image_id])
