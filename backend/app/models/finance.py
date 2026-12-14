"""Module 7 - financial management and expense tracking.

Money is always DECIMAL(14,2) in INR and is computed with Python Decimal, never float.
Nothing here is ever hard-deleted: budget lines go to 0, vendors are deactivated, and
transactions keep their status (pending / approved / rejected) for ever.
"""
from ..extensions import db
from ..utils.time import utcnow
from .project import STAGES, _in

FINANCE_CATEGORIES = ("material", "labour", "equipment", "subcontractor", "overheads", "other")
CATEGORY_LABELS = {
    "material": "Material",
    "labour": "Labour",
    "equipment": "Equipment",
    "subcontractor": "Subcontractor",
    "overheads": "Overheads",
    "other": "Other",
}
PAYMENT_MODES = ("cash", "bank_transfer", "upi", "cheque", "card", "other")
PAYMENT_MODE_LABELS = {
    "cash": "Cash",
    "bank_transfer": "Bank transfer",
    "upi": "UPI",
    "cheque": "Cheque",
    "card": "Card",
    "other": "Other",
}
TRANSACTION_STATUSES = ("pending", "approved", "rejected")
MONEY = db.Numeric(14, 2)


class BudgetLine(db.Model):
    """Part of a project's budget for one category, optionally for one stage."""

    __tablename__ = "budget_lines"
    __table_args__ = (
        db.CheckConstraint(_in("category", FINANCE_CATEGORIES), name="valid_category"),
        db.CheckConstraint(f"stage IS NULL OR {_in('stage', STAGES)}", name="valid_stage"),
        db.CheckConstraint("amount >= 0", name="amount_non_negative"),
        # one line per (project, category, stage); "no stage" counts as a value of its own
        db.Index("uq_budget_lines_key", "project_id", "category", db.text("coalesce(stage, '')"), unique=True),
    )

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("projects.id"), nullable=False, index=True)
    category = db.Column(db.String(20), nullable=False)
    stage = db.Column(db.String(20), nullable=True)
    amount = db.Column(MONEY, nullable=False, default=0)
    updated_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class Vendor(db.Model):
    """A supplier or subcontractor. Shared by all projects; deactivated, never deleted."""

    __tablename__ = "vendors"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False, index=True)
    phone = db.Column(db.String(20), nullable=True)
    gstin = db.Column(db.String(15), nullable=True)
    address = db.Column(db.String(255), nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class FinanceTransaction(db.Model):
    """One expense. Entered by an Engineer/PM as `pending`; an Admin/PM approves or rejects it."""

    __tablename__ = "finance_transactions"
    __table_args__ = (
        db.CheckConstraint(_in("category", FINANCE_CATEGORIES), name="valid_category"),
        db.CheckConstraint(f"stage IS NULL OR {_in('stage', STAGES)}", name="valid_stage"),
        db.CheckConstraint(_in("payment_mode", PAYMENT_MODES), name="valid_payment_mode"),
        db.CheckConstraint(_in("status", TRANSACTION_STATUSES), name="valid_status"),
        db.CheckConstraint("amount > 0", name="amount_positive"),
        db.Index("ix_finance_transactions_project_status", "project_id", "status"),
        db.Index("ix_finance_transactions_project_date", "project_id", "txn_date"),
    )

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("projects.id"), nullable=False)
    area_id = db.Column(db.Integer, db.ForeignKey("site_areas.id"), nullable=True, index=True)
    stage = db.Column(db.String(20), nullable=True)
    category = db.Column(db.String(20), nullable=False)
    description = db.Column(db.String(500), nullable=False)
    vendor_id = db.Column(db.Integer, db.ForeignKey("vendors.id"), nullable=True, index=True)
    amount = db.Column(MONEY, nullable=False)
    payment_mode = db.Column(db.String(20), nullable=False)
    reference_no = db.Column(db.String(100), nullable=True)
    txn_date = db.Column(db.Date, nullable=False)
    # receipt (bill) - original bytes in storage, like site photos
    receipt_key = db.Column(db.String(500), nullable=True)
    receipt_mime = db.Column(db.String(50), nullable=True)
    receipt_name = db.Column(db.String(255), nullable=True)
    receipt_size = db.Column(db.Integer, nullable=True)
    receipt_sha256 = db.Column(db.String(64), nullable=True)
    entered_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default="pending")
    # the Admin/PM who approved or rejected it, when, and why (a note is required to reject)
    approved_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    reviewed_at = db.Column(db.DateTime(timezone=True), nullable=True)
    review_note = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    project = db.relationship("Project")
    area = db.relationship("SiteArea")
    vendor = db.relationship("Vendor")
    enterer = db.relationship("User", foreign_keys=[entered_by])
    approver = db.relationship("User", foreign_keys=[approved_by])
    labour = db.relationship("LabourPayment", back_populates="transaction", uselist=False)


class LabourPayment(db.Model):
    """Labour detail of a `labour` transaction: who, how many days, at what rate (amount = days x rate)."""

    __tablename__ = "labour_payments"
    __table_args__ = (
        db.CheckConstraint("days > 0", name="days_positive"),
        db.CheckConstraint("rate > 0", name="rate_positive"),
    )

    id = db.Column(db.Integer, primary_key=True)
    transaction_id = db.Column(db.Integer, db.ForeignKey("finance_transactions.id"), nullable=False, unique=True)
    # a Worker account (then they see it under "My payments") or only a typed name
    worker_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)
    worker_name = db.Column(db.String(150), nullable=False)
    days = db.Column(db.Numeric(6, 2), nullable=False)
    rate = db.Column(db.Numeric(12, 2), nullable=False)
    amount = db.Column(MONEY, nullable=False)

    transaction = db.relationship("FinanceTransaction", back_populates="labour")
    worker = db.relationship("User")
