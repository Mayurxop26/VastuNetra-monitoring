"""Module 7 - financial management and expense tracking.

Rules (see docs/FINANCE.md)
---------------------------
* Who: Admin everything; a project's PM (effective role) sees all its finances, sets budgets and approves;
  a Site Engineer enters expenses and sees only the ones they entered; a Worker sees only their own labour
  payments. Non-members get 404, like everywhere else.
* Flow: entered -> `pending` -> an Admin/PM approves or rejects (reject needs a reason). Approved/rejected
  transactions are locked. Nobody approves their own entry except the Admin (there is one). Nothing is
  hard-deleted.
* Money: DECIMAL(14,2) INR, summed with Decimal in Python (never float), returned as strings "1234.50".
* "Spent" = approved transactions only; pending ones are shown separately.
* Spend vs progress uses VERIFIED progress only (PM-signed stages), never the AI estimate.
"""
import hashlib
import io
import uuid
from decimal import ROUND_HALF_UP, Decimal
from pathlib import PurePath

from flask import current_app
from PIL import Image, UnidentifiedImageError
from sqlalchemy import and_, or_
from sqlalchemy.orm import joinedload
from werkzeug.utils import secure_filename

from ..errors import APIError, Conflict, Forbidden, NotFound
from ..extensions import db
from ..models import (BudgetLine, FinanceTransaction, LabourPayment, Project, ProjectMember, SiteArea, User,
                      Vendor)
from ..models.finance import CATEGORY_LABELS, FINANCE_CATEGORIES, PAYMENT_MODE_LABELS
from ..models.project import STAGE_LABELS, STAGES
from ..models.user import ROLE_ADMIN, ROLE_PROJECT_MANAGER, ROLE_RANK, ROLE_SITE_ENGINEER, ROLE_WORKER
from ..utils.time import iso_utc, site_today, utcnow
from . import audit_service, notification_service, project_service
from .storage import get_storage

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
RECEIPT_TYPES = {
    "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp", "pdf": "application/pdf",
}
IMAGE_FORMATS = {"JPEG": ("jpg", "jpeg"), "PNG": ("png",), "WEBP": ("webp",)}


def money(value) -> str:
    return str(Decimal(value or 0).quantize(CENT, rounding=ROUND_HALF_UP))


def _d(value) -> Decimal:
    return Decimal(value or 0).quantize(CENT, rounding=ROUND_HALF_UP)


def _rupees(value: Decimal) -> str:
    """Indian digit grouping for messages: 1234567.5 -> 12,34,567.50."""
    q = _d(value)
    sign = "-" if q < 0 else ""
    whole, frac = f"{abs(q):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return f"{sign}₹{whole}.{frac}"


def _fail(field: str, message: str, code: str = "VALIDATION_ERROR", status: int = 422):
    raise APIError("Invalid input data.", code=code, status=status, details={field: [message]})


def _person(user: User | None) -> dict | None:
    return {"id": user.id, "name": user.name} if user else None


# ------------------------------------------------------------ permissions ----


def finance_permissions(user: User, project: Project) -> dict:
    p = project_service.permissions(user, project)
    return {
        "role": p["role"],
        "can_view": p["can_view"],
        "view_all": p["can_manage"],        # Admin / PM: every transaction and the budget
        "can_enter": p["can_update_stages"],  # Engineer and above enter expenses
        "can_approve": p["can_manage"],      # Admin / PM approve or reject
        "can_manage_budget": p["can_manage"],
    }


def get_project_finance(user: User, project_id: int, need: str) -> tuple[Project, dict]:
    project, _ = project_service.get_project_for(user, project_id)     # non-members: 404
    perms = finance_permissions(user, project)
    if not perms[need]:
        raise Forbidden("You do not have permission to see or change this project's finances.")
    return project, perms


def _effective_roles(user: User) -> dict[int, str]:
    """project_id -> effective role, for a non-admin user."""
    rows = db.session.query(ProjectMember.project_id, ProjectMember.project_role).filter(
        ProjectMember.user_id == user.id).all()
    return {pid: min(user.role, role, key=lambda r: ROLE_RANK[r]) for pid, role in rows}


def visible_filter(user: User):
    """SQL condition for the transactions this user may see (raises 403 for Workers)."""
    if user.role == ROLE_ADMIN:
        return None
    if user.role == ROLE_WORKER:
        raise Forbidden("Workers can see only their own payments (My payments).")
    roles = _effective_roles(user)
    managed = [pid for pid, r in roles.items() if ROLE_RANK[r] >= ROLE_RANK[ROLE_PROJECT_MANAGER]]
    entering = [pid for pid, r in roles.items() if ROLE_RANK[r] == ROLE_RANK[ROLE_SITE_ENGINEER]]
    return or_(FinanceTransaction.project_id.in_(managed or [-1]),
               and_(FinanceTransaction.project_id.in_(entering or [-1]), FinanceTransaction.entered_by == user.id))


def can_see_transaction(user: User, perms: dict, txn: FinanceTransaction) -> bool:
    return perms["view_all"] or (perms["can_enter"] and txn.entered_by == user.id)


def get_transaction_for(user: User, txn_id: int) -> tuple[FinanceTransaction, dict]:
    txn = db.session.get(FinanceTransaction, txn_id)
    if txn is None:
        raise NotFound("Transaction not found.")
    try:
        _, perms = get_project_finance(user, txn.project_id, "can_view")
    except NotFound:
        raise NotFound("Transaction not found.")
    if not can_see_transaction(user, perms, txn):
        raise NotFound("Transaction not found.")
    return txn, perms


def _can_edit(user: User, perms: dict, txn: FinanceTransaction) -> bool:
    return txn.status == "pending" and (perms["can_approve"] or (perms["can_enter"] and txn.entered_by == user.id))


def _can_review(user: User, perms: dict, txn: FinanceTransaction) -> bool:
    """Approve: an Admin/PM, but not the person who entered it (the Admin is the only exception)."""
    if txn.status != "pending" or not perms["can_approve"]:
        return False
    return txn.entered_by != user.id or user.role == ROLE_ADMIN


# -------------------------------------------------------------- serialise ----


def _days(value) -> str:
    """6.00 -> "6", 2.50 -> "2.5"."""
    return f"{_d(value).normalize():f}"


def labour_to_dict(lp: LabourPayment | None) -> dict | None:
    if lp is None:
        return None
    return {"worker": _person(lp.worker), "worker_name": lp.worker_name, "days": _days(lp.days),
            "rate": money(lp.rate), "amount": money(lp.amount)}


def transaction_to_dict(txn: FinanceTransaction, user: User | None = None, perms: dict | None = None) -> dict:
    out = {
        "id": txn.id,
        "project": {"id": txn.project.id, "name": txn.project.name},
        "area": {"id": txn.area.id, "name": txn.area.name} if txn.area else None,
        "stage": txn.stage,
        "stage_label": STAGE_LABELS.get(txn.stage) if txn.stage else None,
        "category": txn.category,
        "category_label": CATEGORY_LABELS[txn.category],
        "description": txn.description,
        "vendor": {"id": txn.vendor.id, "name": txn.vendor.name} if txn.vendor else None,
        "amount": money(txn.amount),
        "currency": "INR",
        "payment_mode": txn.payment_mode,
        "payment_mode_label": PAYMENT_MODE_LABELS[txn.payment_mode],
        "reference_no": txn.reference_no,
        "txn_date": txn.txn_date.isoformat(),
        "receipt": ({"name": txn.receipt_name, "mime_type": txn.receipt_mime, "size": txn.receipt_size,
                     "url": f"/api/finance/transactions/{txn.id}/receipt"} if txn.receipt_key else None),
        "entered_by": _person(txn.enterer),
        "status": txn.status,
        "approved_by": _person(txn.approver),
        "reviewed_at": iso_utc(txn.reviewed_at),
        "review_note": txn.review_note,
        "labour": labour_to_dict(txn.labour),
        "created_at": iso_utc(txn.created_at),
        "updated_at": iso_utc(txn.updated_at),
    }
    if user is not None and perms is not None:
        out["can_edit"] = _can_edit(user, perms, txn)
        out["can_review"] = _can_review(user, perms, txn)
    return out


def vendor_to_dict(v: Vendor, full: bool = True) -> dict:
    if not full:
        return {"id": v.id, "name": v.name, "is_active": v.is_active}
    return {"id": v.id, "name": v.name, "phone": v.phone, "gstin": v.gstin, "address": v.address,
            "is_active": v.is_active, "created_at": iso_utc(v.created_at)}


# ---------------------------------------------------------------- receipts ----


def _process_receipt(file_storage) -> dict:
    filename = file_storage.filename or ""
    ext = PurePath(filename).suffix.lower().lstrip(".")
    if ext not in RECEIPT_TYPES:
        _fail("receipt", "Receipts must be JPG, PNG, WEBP or PDF files.", code="UNSUPPORTED_FILE_TYPE")
    max_bytes = current_app.config["MAX_RECEIPT_BYTES"]
    data = file_storage.stream.read(max_bytes + 1)
    if len(data) > max_bytes:
        _fail("receipt", f"Receipt is larger than the {max_bytes // (1024 * 1024)} MB limit.",
              code="FILE_TOO_LARGE", status=413)
    if not data:
        _fail("receipt", "The receipt file is empty.", code="INVALID_RECEIPT")
    if ext == "pdf":
        # checked by content, not by name: a real PDF starts with %PDF- and ends with %%EOF
        if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-2048:]:
            _fail("receipt", "The file is not a valid PDF.", code="INVALID_RECEIPT")
    else:
        try:
            with Image.open(io.BytesIO(data)) as img:
                img.verify()
            with Image.open(io.BytesIO(data)) as img:
                img.load()
                fmt = img.format
        except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
            _fail("receipt", "The receipt is not a valid or complete image.", code="INVALID_RECEIPT")
        if ext not in IMAGE_FORMATS.get(fmt or "", ()):
            _fail("receipt", f"File extension .{ext} does not match its real format ({fmt}).",
                  code="INVALID_RECEIPT")
    ext = "jpg" if ext == "jpeg" else ext
    return {"data": data, "ext": ext, "mime": RECEIPT_TYPES[ext], "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(), "name": (secure_filename(filename)[:255] or None)}


def _store_receipt(project_id: int, receipt: dict) -> str:
    key = f"finance/{project_id}/{site_today().isoformat()}/{uuid.uuid4().hex}.{receipt['ext']}"
    get_storage().save(key, receipt["data"])
    return key


def _attach_receipt(txn: FinanceTransaction, receipt: dict, key: str) -> None:
    txn.receipt_key, txn.receipt_mime, txn.receipt_size = key, receipt["mime"], receipt["size"]
    txn.receipt_sha256, txn.receipt_name = receipt["sha256"], receipt["name"]


def read_receipt(txn: FinanceTransaction) -> tuple[bytes, str]:
    if not txn.receipt_key:
        raise NotFound("This transaction has no receipt.", code="NO_RECEIPT")
    try:
        return get_storage().read(txn.receipt_key), txn.receipt_mime
    except FileNotFoundError:
        raise NotFound("The receipt file is missing from storage.", code="FILE_MISSING")


# ------------------------------------------------------------ transactions ----


def _resolve_refs(project: Project, data: dict, current: FinanceTransaction | None = None) -> None:
    """Check area, vendor and labour details; fills data['_labour'] for labour transactions."""
    if data.get("area_id") is not None:
        area = db.session.get(SiteArea, data["area_id"])
        if area is None or area.project_id != project.id:
            _fail("area_id", "This area does not belong to the project.")
    if data.get("vendor_id") is not None:
        vendor = db.session.get(Vendor, data["vendor_id"])
        if vendor is None:
            _fail("vendor_id", "Vendor not found.")
        if not vendor.is_active and (current is None or current.vendor_id != vendor.id):
            _fail("vendor_id", "This vendor is deactivated.")

    labour_keys = ("labour_worker_id", "labour_worker_name", "labour_days", "labour_rate")
    category = data.get("category", current.category if current else None)
    given = {k: data.get(k) for k in labour_keys if data.get(k) is not None}
    if category != "labour":
        if given:
            _fail("category", "Worker, days and rate are only for the Labour category.")
        data["_labour"] = None
        return

    old = current.labour if current else None
    days = data.get("labour_days", old.days if old else None)
    rate = data.get("labour_rate", old.rate if old else None)
    worker_id = data["labour_worker_id"] if "labour_worker_id" in data else (old.worker_id if old else None)
    worker_name = data["labour_worker_name"] if "labour_worker_name" in data else (old.worker_name if old else None)
    if days is None:
        _fail("labour_days", "Days worked is required for a labour payment.")
    if rate is None:
        _fail("labour_rate", "Daily rate is required for a labour payment.")
    worker = None
    if worker_id is not None:
        member = ProjectMember.query.filter_by(project_id=project.id, user_id=worker_id).first()
        worker = db.session.get(User, worker_id)
        if member is None or worker is None or worker.role != ROLE_WORKER:
            _fail("labour_worker_id", "Choose a Worker who is a member of this project.")
        worker_name = worker.name
    if not worker_name:
        _fail("labour_worker_name", "Choose a worker or type the labourer's name.")
    computed = _d(Decimal(days) * Decimal(rate))
    amount = data.get("amount")
    if amount is not None and _d(amount) != computed:
        _fail("amount", f"Amount must equal days × rate ({_rupees(computed)}).")
    if computed <= 0:
        _fail("amount", "Amount must be more than zero.")
    data["amount"] = computed
    data["_labour"] = {"worker": worker, "worker_name": worker_name, "days": _d(days), "rate": _d(rate),
                       "amount": computed}


def create_transaction(user: User, project_id: int, form, files) -> FinanceTransaction:
    from ..schemas.finance import TransactionSchema

    project, perms = get_project_finance(user, project_id, "can_enter")
    data = TransactionSchema().load(form.to_dict() if hasattr(form, "to_dict") else dict(form))
    _resolve_refs(project, data)
    if data.get("amount") is None:
        _fail("amount", "Amount is required.")

    receipt = _process_receipt(files["receipt"]) if files and files.get("receipt") and files["receipt"].filename \
        else None
    txn = FinanceTransaction(
        project_id=project.id, area_id=data.get("area_id"), stage=data.get("stage"), category=data["category"],
        description=data["description"], vendor_id=data.get("vendor_id"), amount=_d(data["amount"]),
        payment_mode=data["payment_mode"], reference_no=data.get("reference_no"), txn_date=data["txn_date"],
        entered_by=user.id, status="pending")
    key = None
    try:
        if receipt:
            key = _store_receipt(project.id, receipt)
            _attach_receipt(txn, receipt, key)
        db.session.add(txn)
        db.session.flush()
        if data["_labour"]:
            lab = data["_labour"]
            db.session.add(LabourPayment(transaction_id=txn.id, worker_id=lab["worker"].id if lab["worker"] else None,
                                         worker_name=lab["worker_name"], days=lab["days"], rate=lab["rate"],
                                         amount=lab["amount"]))
        audit_service.log(user, "finance.created", "transaction", txn.id, project.id, area_id=txn.area_id,
                          amount=money(txn.amount), category=txn.category, has_receipt=bool(receipt))
        approvers = [u for u in notification_service.project_managers(project.id) if u.id != user.id]
        if not approvers and user.role != ROLE_ADMIN:
            # the person who entered it is the only PM: only the Admin can approve it
            approvers = User.query.filter(User.role == ROLE_ADMIN, User.is_active.is_(True)).all()
        notification_service.notify(
            approvers, "expense_submitted",
            f"Expense to approve: {_rupees(txn.amount)}",
            f"{user.name} entered {CATEGORY_LABELS[txn.category].lower()} – {txn.description} ({project.name}).",
            link=f"/finance?tab=approvals&project={project.id}", project_id=project.id,
            entity_type="transaction", entity_id=txn.id, dedupe_key=f"expense_submitted:{txn.id}",
            exclude_user_id=user.id)
        db.session.commit()
    except Exception:
        db.session.rollback()
        if key:
            get_storage().delete(key)
        raise
    return txn


EDITABLE = ("txn_date", "category", "description", "amount", "payment_mode", "reference_no", "vendor_id",
            "area_id", "stage")


def update_transaction(user: User, txn: FinanceTransaction, perms: dict, payload: dict) -> FinanceTransaction:
    from ..schemas.finance import TransactionSchema

    if txn.status != "pending":
        raise Conflict("Approved or rejected transactions are locked and cannot be changed.",
                       code="TRANSACTION_LOCKED")
    if not _can_edit(user, perms, txn):
        raise Forbidden("Only the person who entered it, or a PM/Admin, can edit a pending transaction.")
    data = TransactionSchema(partial=True).load(payload)
    if not data:
        _fail("description", "Nothing to change.")
    project = txn.project
    _resolve_refs(project, data, current=txn)
    changed = []
    for field in EDITABLE:
        if field in data and getattr(txn, field) != (data[field] if field != "amount" else _d(data[field])):
            setattr(txn, field, _d(data[field]) if field == "amount" else data[field])
            changed.append(field)
    lab = data["_labour"]
    if lab is None and txn.labour is not None:
        raise Conflict("A labour payment cannot be changed to another category; reject it and enter a new one.",
                       code="LABOUR_CATEGORY_LOCKED")
    if lab is not None:
        if txn.labour is None:
            txn.labour = LabourPayment(worker_name=lab["worker_name"], days=lab["days"], rate=lab["rate"],
                                       amount=lab["amount"])
            changed.append("labour")
        old = (txn.labour.worker_id, txn.labour.worker_name, _d(txn.labour.days), _d(txn.labour.rate))
        txn.labour.worker_id = lab["worker"].id if lab["worker"] else None
        txn.labour.worker_name, txn.labour.days = lab["worker_name"], lab["days"]
        txn.labour.rate, txn.labour.amount = lab["rate"], lab["amount"]
        if old != (txn.labour.worker_id, txn.labour.worker_name, lab["days"], lab["rate"]) and "labour" not in changed:
            changed.append("labour")
        if _d(txn.amount) != lab["amount"]:
            txn.amount = lab["amount"]
            changed.append("amount")
    if changed:
        audit_service.log(user, "finance.edited", "transaction", txn.id, project.id, area_id=txn.area_id,
                          fields=sorted(set(changed)), amount=money(txn.amount))
        db.session.commit()
    return txn


def replace_receipt(user: User, txn: FinanceTransaction, perms: dict, files) -> FinanceTransaction:
    if txn.status != "pending":
        raise Conflict("Approved or rejected transactions are locked and cannot be changed.",
                       code="TRANSACTION_LOCKED")
    if not _can_edit(user, perms, txn):
        raise Forbidden("Only the person who entered it, or a PM/Admin, can change the receipt.")
    if not files or not files.get("receipt") or not files["receipt"].filename:
        _fail("receipt", "Choose a receipt file.")
    receipt = _process_receipt(files["receipt"])
    key = _store_receipt(txn.project_id, receipt)
    try:
        # the old file is kept in storage (no hard deletes); only the reference moves to the new one
        previous = txn.receipt_key
        _attach_receipt(txn, receipt, key)
        audit_service.log(user, "finance.receipt_replaced" if previous else "finance.receipt_added", "transaction",
                          txn.id, txn.project_id, area_id=txn.area_id)
        db.session.commit()
    except Exception:
        db.session.rollback()
        get_storage().delete(key)
        raise
    return txn


def approve(user: User, txn: FinanceTransaction, perms: dict, note: str | None) -> FinanceTransaction:
    _check_reviewable(user, txn, perms, approving=True)
    txn.status, txn.approved_by, txn.reviewed_at, txn.review_note = "approved", user.id, utcnow(), note or None
    audit_service.log(user, "finance.approved", "transaction", txn.id, txn.project_id, area_id=txn.area_id,
                      amount=money(txn.amount), category=txn.category)
    db.session.flush()
    _notify_over_budget(txn.project)
    db.session.commit()
    return txn


def reject(user: User, txn: FinanceTransaction, perms: dict, note: str) -> FinanceTransaction:
    _check_reviewable(user, txn, perms, approving=False)
    txn.status, txn.approved_by, txn.reviewed_at, txn.review_note = "rejected", user.id, utcnow(), note
    audit_service.log(user, "finance.rejected", "transaction", txn.id, txn.project_id, area_id=txn.area_id,
                      amount=money(txn.amount), note=note)
    notification_service.notify(
        [txn.enterer], "expense_rejected", f"Expense rejected: {_rupees(txn.amount)}",
        f"{txn.description} ({txn.project.name}) was rejected by {user.name}: {note}",
        link=f"/finance?tab=transactions&project={txn.project_id}", project_id=txn.project_id,
        entity_type="transaction", entity_id=txn.id, dedupe_key=f"expense_rejected:{txn.id}",
        exclude_user_id=user.id)
    db.session.commit()
    return txn


def _check_reviewable(user: User, txn: FinanceTransaction, perms: dict, approving: bool) -> None:
    if not perms["can_approve"]:
        raise Forbidden("Only an Admin or the project's PM can approve or reject expenses.")
    if txn.status != "pending":
        raise Conflict(f"This transaction is already {txn.status}.", code="ALREADY_REVIEWED")
    # Rejecting your own entry is allowed (it withdraws a mistake); approving it is not, except for the Admin.
    if approving and txn.entered_by == user.id and user.role != ROLE_ADMIN:
        raise Forbidden("You cannot approve an expense you entered yourself; another PM or the Admin must approve it.",
                        code="SELF_APPROVAL_NOT_ALLOWED")


def list_query(user: User, args) -> tuple:
    """Filtered, visible transactions. Returns (query, project_ids_filter)."""
    query = FinanceTransaction.query.options(
        joinedload(FinanceTransaction.project), joinedload(FinanceTransaction.area),
        joinedload(FinanceTransaction.vendor), joinedload(FinanceTransaction.enterer),
        joinedload(FinanceTransaction.approver), joinedload(FinanceTransaction.labour))
    condition = visible_filter(user)
    if condition is not None:
        query = query.filter(condition)

    def arg_int(name):
        value = args.get(name)
        if value in (None, ""):
            return None
        try:
            return int(value)
        except ValueError:
            raise APIError(f"{name} must be a number.", code="VALIDATION_ERROR", status=422)

    def arg_choice(name, choices):
        value = args.get(name) or None
        if value is not None and value not in choices:
            raise APIError(f"{name} must be one of {', '.join(choices)}.", code="VALIDATION_ERROR", status=422)
        return value

    def arg_date(name):
        from datetime import date
        value = args.get(name) or None
        if value is None:
            return None
        try:
            return date.fromisoformat(value)
        except ValueError:
            raise APIError(f"{name} must be a date (YYYY-MM-DD).", code="VALIDATION_ERROR", status=422)

    filters = {
        "project_id": arg_int("project_id"), "area_id": arg_int("area_id"), "vendor_id": arg_int("vendor_id"),
        "status": arg_choice("status", ("pending", "approved", "rejected")),
        "category": arg_choice("category", FINANCE_CATEGORIES), "stage": arg_choice("stage", STAGES),
    }
    for column, value in filters.items():
        if value is not None:
            query = query.filter(getattr(FinanceTransaction, column) == value)
    date_from, date_to = arg_date("date_from"), arg_date("date_to")
    if date_from:
        query = query.filter(FinanceTransaction.txn_date >= date_from)
    if date_to:
        query = query.filter(FinanceTransaction.txn_date <= date_to)
    if (args.get("mine") or "").lower() in ("1", "true", "yes"):
        query = query.filter(FinanceTransaction.entered_by == user.id)
    search = (args.get("search") or "").strip()[:100]
    if search:
        like = f"%{search}%"
        query = query.outerjoin(Vendor, Vendor.id == FinanceTransaction.vendor_id).filter(or_(
            FinanceTransaction.description.ilike(like), FinanceTransaction.reference_no.ilike(like),
            Vendor.name.ilike(like)))
    return query.order_by(FinanceTransaction.txn_date.desc(), FinanceTransaction.id.desc())


def totals(query) -> dict:
    """Exact Decimal totals per status of a (filtered) transaction query."""
    sums = {"pending": ZERO, "approved": ZERO, "rejected": ZERO}
    counts = {"pending": 0, "approved": 0, "rejected": 0}
    for status, amount in query.with_entities(FinanceTransaction.status, FinanceTransaction.amount).order_by(None):
        sums[status] += _d(amount)
        counts[status] += 1
    return {s: {"amount": money(sums[s]), "count": counts[s]} for s in sums}


def approval_queue_query(user: User, project_id: int | None):
    query = FinanceTransaction.query.filter(FinanceTransaction.status == "pending")
    if user.role != ROLE_ADMIN:
        roles = _effective_roles(user)
        managed = [pid for pid, r in roles.items() if ROLE_RANK[r] >= ROLE_RANK[ROLE_PROJECT_MANAGER]]
        if not managed and user.role != ROLE_PROJECT_MANAGER:
            raise Forbidden("Only an Admin or a PM has an approval queue.")
        query = query.filter(FinanceTransaction.project_id.in_(managed or [-1]))
    if project_id is not None:
        query = query.filter(FinanceTransaction.project_id == project_id)
    return query.order_by(FinanceTransaction.txn_date.asc(), FinanceTransaction.id.asc())


def perms_cache(user: User):
    cache = {}

    def get(project: Project) -> dict:
        if project.id not in cache:
            cache[project.id] = finance_permissions(user, project)
        return cache[project.id]

    return get


# ------------------------------------------------------------------ budget ----


def _line_key(line: BudgetLine) -> tuple:
    return (line.category, line.stage)


def get_budget_lines(project: Project) -> list[BudgetLine]:
    return BudgetLine.query.filter_by(project_id=project.id).order_by(BudgetLine.category, BudgetLine.stage).all()


def set_budget(user: User, project: Project, lines: list[dict]) -> None:
    """The body is the full budget split. Lines missing from it go to 0 (never deleted). Every change is audited."""
    existing = {_line_key(line): line for line in get_budget_lines(project)}
    wanted = {(line["category"], line.get("stage")): _d(line["amount"]) for line in lines}
    for key, line in existing.items():
        wanted.setdefault(key, ZERO)
    for (category, stage), amount in wanted.items():
        line = existing.get((category, stage))
        old = _d(line.amount) if line else None
        if line is None:
            if amount == 0:
                continue
            line = BudgetLine(project_id=project.id, category=category, stage=stage, amount=amount,
                              updated_by=user.id)
            db.session.add(line)
            db.session.flush()
        elif old == amount:
            continue
        else:
            line.amount, line.updated_by = amount, user.id
        audit_service.log(user, "budget.changed", "budget_line", line.id, project.id, category=category,
                          stage=stage, old_amount=money(old) if old is not None else None, new_amount=money(amount))
    db.session.flush()
    _notify_over_budget(project)
    db.session.commit()


def _status(budget: Decimal, spent: Decimal) -> tuple[str, float | None]:
    near = current_app.config["FINANCE_NEAR_LIMIT_PERCENT"]
    if budget <= 0:
        return ("no_budget" if spent > 0 else "none"), None
    percent = float((spent / budget * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
    if spent > budget:
        return "over", percent
    if percent >= near:
        return "near", percent
    return "ok", percent


def _row(key, label, budget: Decimal, spent: Decimal, pending: Decimal) -> dict:
    status, percent = _status(budget, spent)
    return {"key": key, "label": label, "budget": money(budget), "spent": money(spent), "pending": money(pending),
            "remaining": money(budget - spent), "percent_used": percent, "status": status}


def spend_vs_progress(project: Project, spent: Decimal) -> dict:
    """The explainable rule: flag when spent % is at least GAP points ahead of verified %, once MIN % is spent."""
    gap_limit = current_app.config["FINANCE_SPEND_GAP_POINTS"]
    min_spend = current_app.config["FINANCE_MIN_SPEND_PERCENT"]
    budget = _d(project.budget)
    verified = project_service.project_verified_progress(project)
    rule = (f"Flag when % of budget spent is at least {gap_limit:g} points ahead of % verified progress, "
            f"once at least {min_spend:g}% of the budget is spent. Uses verified progress only (stages signed "
            f"off by a PM), never the AI estimate.")
    base = {"rule": rule, "gap_limit_points": gap_limit, "min_spend_percent": min_spend,
            "progress_source": "verified_stages"}
    if budget <= 0:
        return {**base, "status": "cannot_check", "flagged": False, "spent_percent": None,
                "verified_percent": verified, "gap_points": None,
                "explanation": "Cannot check: the project budget is ₹0."}
    spent_pct = float((spent / budget * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
    if verified is None:
        return {**base, "status": "cannot_check", "flagged": False, "spent_percent": spent_pct,
                "verified_percent": None, "gap_points": None,
                "explanation": "Cannot check: the project has no site areas, so there is no verified progress."}
    gap = round(spent_pct - verified, 1)
    flagged = spent_pct >= min_spend and gap >= gap_limit
    if flagged:
        text = (f"{spent_pct:g}% of the budget is spent but only {verified:g}% of the work is verified "
                f"(gap {gap:g} points, limit {gap_limit:g}). Check where the money went.")
    elif spent_pct < min_spend:
        text = f"Only {spent_pct:g}% of the budget is spent (the check starts at {min_spend:g}%)."
    else:
        text = (f"{spent_pct:g}% spent and {verified:g}% verified (gap {gap:g} points, limit {gap_limit:g}). "
                "Spending is in line with verified progress.")
    return {**base, "status": "flagged" if flagged else "ok", "flagged": flagged, "spent_percent": spent_pct,
            "verified_percent": verified, "gap_points": gap, "explanation": text}


def summary(project: Project) -> dict:
    lines = get_budget_lines(project)
    rows = db.session.query(FinanceTransaction.category, FinanceTransaction.stage, FinanceTransaction.status,
                            FinanceTransaction.amount).filter(FinanceTransaction.project_id == project.id).all()

    def bucket():
        return {"budget": ZERO, "spent": ZERO, "pending": ZERO}

    by_cat = {c: bucket() for c in FINANCE_CATEGORIES}
    by_stage = {s: bucket() for s in STAGES}
    by_stage[None] = bucket()
    for line in lines:
        by_cat[line.category]["budget"] += _d(line.amount)
        by_stage[line.stage]["budget"] += _d(line.amount)
    spent_total = pending_total = ZERO
    for category, stage, status, amount in rows:
        key = {"approved": "spent", "pending": "pending"}.get(status)
        if key is None:
            continue
        by_cat[category][key] += _d(amount)
        by_stage[stage][key] += _d(amount)
        if key == "spent":
            spent_total += _d(amount)
        else:
            pending_total += _d(amount)

    budget = _d(project.budget)
    allocated = sum((b["budget"] for b in by_cat.values()), ZERO)
    categories = [_row(c, CATEGORY_LABELS[c], **by_cat[c]) for c in FINANCE_CATEGORIES]
    stages = [_row(s, STAGE_LABELS[s], **by_stage[s]) for s in STAGES]
    if any(by_stage[None][k] for k in ("budget", "spent", "pending")):
        stages.append(_row(None, "Not linked to a stage", **by_stage[None]))
    total = _row("total", "Whole project", budget, spent_total, pending_total)

    alerts = []
    if total["status"] in ("over", "near"):
        alerts.append({"scope": "project", "key": "total", "label": "Whole project", "status": total["status"],
                       "message": _alert_text("The project", total)})
    for scope, items in (("category", categories), ("stage", stages)):
        for r in items:
            if r["status"] in ("over", "near", "no_budget"):
                alerts.append({"scope": scope, "key": r["key"], "label": r["label"], "status": r["status"],
                               "message": _alert_text(r["label"], r)})
    allocation = {"project_budget": money(budget), "allocated": money(allocated),
                  "unallocated": money(budget - allocated), "over_allocated": allocated > budget}
    if allocated > budget:
        alerts.insert(0, {"scope": "allocation", "key": "allocation", "label": "Budget split", "status": "warning",
                          "message": f"The budget split ({_rupees(allocated)}) is more than the project budget "
                                     f"({_rupees(budget)})."})
    return {
        "project": {"id": project.id, "name": project.name},
        "currency": "INR",
        "totals": total,
        "allocation": allocation,
        "categories": categories,
        "stages": stages,
        "alerts": alerts,
        "spend_vs_progress": spend_vs_progress(project, spent_total),
        "near_limit_percent": current_app.config["FINANCE_NEAR_LIMIT_PERCENT"],
    }


def _alert_text(label: str, row: dict) -> str:
    if row["status"] == "no_budget":
        return f"{label}: {_rupees(Decimal(row['spent']))} spent with no budget set."
    if row["status"] == "over":
        return (f"{label} is over budget: {_rupees(Decimal(row['spent']))} spent of {_rupees(Decimal(row['budget']))} "
                f"({row['percent_used']:g}%).")
    return f"{label} is near its limit: {row['percent_used']:g}% of {_rupees(Decimal(row['budget']))} used."


def _notify_over_budget(project: Project) -> int:
    """Tell the PMs once per over-budget line (dedupe key per project/scope/line)."""
    data = summary(project)
    created = 0
    for alert in data["alerts"]:
        if alert["status"] not in ("over", "no_budget"):
            continue
        created += notification_service.notify(
            notification_service.project_managers(project.id), "over_budget",
            f"Over budget: {alert['label']} ({project.name})", alert["message"],
            link=f"/finance?tab=summary&project={project.id}", project_id=project.id, entity_type="project",
            entity_id=project.id, dedupe_key=f"over_budget:{project.id}:{alert['scope']}:{alert['key']}")
    return created


def budget_to_dict(project: Project) -> dict:
    lines = get_budget_lines(project)
    return {
        "project": {"id": project.id, "name": project.name, "budget": money(project.budget)},
        "currency": "INR",
        "lines": [{"id": line.id, "category": line.category, "category_label": CATEGORY_LABELS[line.category],
                   "stage": line.stage, "stage_label": STAGE_LABELS.get(line.stage) if line.stage else None,
                   "amount": money(line.amount), "updated_at": iso_utc(line.updated_at)} for line in lines],
    }


# ---------------------------------------------------------- labour / workers ----


def project_workers(project: Project) -> list[dict]:
    rows = (db.session.query(User).join(ProjectMember, ProjectMember.user_id == User.id)
            .filter(ProjectMember.project_id == project.id, User.role == ROLE_WORKER, User.is_active.is_(True))
            .order_by(User.name).all())
    return [{"id": u.id, "name": u.name} for u in rows]


def my_payments(user: User) -> dict:
    rows = (LabourPayment.query.join(FinanceTransaction, FinanceTransaction.id == LabourPayment.transaction_id)
            .filter(LabourPayment.worker_id == user.id)
            .order_by(FinanceTransaction.txn_date.desc(), FinanceTransaction.id.desc()).all())
    items, paid, waiting = [], ZERO, ZERO
    for lp in rows:
        txn = lp.transaction
        if txn.status == "approved":
            paid += _d(lp.amount)
        elif txn.status == "pending":
            waiting += _d(lp.amount)
        items.append({"id": txn.id, "date": txn.txn_date.isoformat(), "project": {"id": txn.project.id,
                      "name": txn.project.name}, "days": _days(lp.days), "rate": money(lp.rate),
                      "amount": money(lp.amount), "status": txn.status, "payment_mode": txn.payment_mode,
                      "payment_mode_label": PAYMENT_MODE_LABELS[txn.payment_mode]})
    return {"currency": "INR", "items": items, "approved_total": money(paid), "pending_total": money(waiting)}


# ----------------------------------------------------------------- vendors ----


def can_manage_vendors(user: User) -> bool:
    return user.role in (ROLE_ADMIN, ROLE_PROJECT_MANAGER)


def list_vendors(user: User, search: str | None, active: bool | None):
    if user.role == ROLE_WORKER:
        raise Forbidden("Workers cannot see vendors.")
    query = Vendor.query
    if search:
        query = query.filter(Vendor.name.ilike(f"%{search}%"))
    if active is not None:
        query = query.filter(Vendor.is_active.is_(active))
    return query.order_by(Vendor.name)


def _unique_name(name: str, exclude_id: int | None = None) -> None:
    from sqlalchemy import func

    query = Vendor.query.filter(func.lower(Vendor.name) == name.lower())
    if exclude_id is not None:
        query = query.filter(Vendor.id != exclude_id)
    if query.first():
        raise Conflict("A vendor with this name already exists.", code="VENDOR_EXISTS")


def create_vendor(user: User, data: dict) -> Vendor:
    if not can_manage_vendors(user):
        raise Forbidden("Only an Admin or a PM can add vendors.")
    _unique_name(data["name"])
    vendor = Vendor(name=data["name"], phone=data.get("phone"), gstin=data.get("gstin"),
                    address=data.get("address"), is_active=data.get("is_active", True), created_by=user.id)
    db.session.add(vendor)
    db.session.flush()
    audit_service.log(user, "vendor.created", "vendor", vendor.id, None, name=vendor.name)
    db.session.commit()
    return vendor


def update_vendor(user: User, vendor_id: int, data: dict) -> Vendor:
    if not can_manage_vendors(user):
        raise Forbidden("Only an Admin or a PM can change vendors.")
    vendor = db.session.get(Vendor, vendor_id)
    if vendor is None:
        raise NotFound("Vendor not found.")
    if "name" in data:
        _unique_name(data["name"], exclude_id=vendor.id)
    changed = [f for f in ("name", "phone", "gstin", "address", "is_active")
               if f in data and getattr(vendor, f) != data[f]]
    for f in changed:
        setattr(vendor, f, data[f])
    if changed:
        audit_service.log(user, "vendor.updated", "vendor", vendor.id, None, fields=changed)
        db.session.commit()
    return vendor
