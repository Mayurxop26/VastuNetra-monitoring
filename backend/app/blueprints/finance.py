"""Module 7 - financial management and expense tracking (rules in services/finance_service.py)."""
from flask import Blueprint, jsonify, request
from flask_jwt_extended import current_user, jwt_required

from ..schemas.finance import BudgetSchema, RejectSchema, ReviewSchema, VendorSchema
from ..services import finance_service as svc
from ..utils.files import send_private_image
from ..utils.request import bool_arg, load_json, paginate, pagination_args, search_term

bp = Blueprint("finance", __name__, url_prefix="/api")


def _int_arg(name):
    value = request.args.get(name)
    return int(value) if value and value.isdigit() else None


# ------------------------------------------------------------ per project ----

@bp.get("/projects/<int:project_id>/finance/summary")
@jwt_required()
def finance_summary(project_id: int):
    project, _ = svc.get_project_finance(current_user, project_id, "view_all")
    return jsonify(svc.summary(project))


@bp.get("/projects/<int:project_id>/budget")
@jwt_required()
def get_budget(project_id: int):
    project, _ = svc.get_project_finance(current_user, project_id, "view_all")
    return jsonify(svc.budget_to_dict(project))


@bp.put("/projects/<int:project_id>/budget")
@jwt_required()
def put_budget(project_id: int):
    project, _ = svc.get_project_finance(current_user, project_id, "can_manage_budget")
    data = load_json(BudgetSchema())
    svc.set_budget(current_user, project, data["lines"])
    return jsonify({**svc.budget_to_dict(project), "summary": svc.summary(project)})


@bp.get("/projects/<int:project_id>/finance/options")
@jwt_required()
def finance_options(project_id: int):
    """What the add-expense form needs: areas, workers (for labour) and the viewer's finance rights."""
    project, perms = svc.get_project_finance(current_user, project_id, "can_enter")
    return jsonify({
        "project": {"id": project.id, "name": project.name},
        "areas": [{"id": a.id, "name": a.name} for a in sorted(project.areas, key=lambda a: a.name)],
        "workers": svc.project_workers(project),
        "permissions": perms,
    })


@bp.post("/projects/<int:project_id>/transactions")
@jwt_required()
def create_transaction(project_id: int):
    txn = svc.create_transaction(current_user, project_id, request.form, request.files)
    _, perms = svc.get_transaction_for(current_user, txn.id)
    return jsonify({"transaction": svc.transaction_to_dict(txn, current_user, perms)}), 201


# ------------------------------------------------------------ transactions ----

@bp.get("/finance/transactions")
@jwt_required()
def list_transactions():
    page, per_page = pagination_args()
    query = svc.list_query(current_user, request.args)
    perms_for = svc.perms_cache(current_user)
    data = paginate(query, page, per_page,
                    lambda t: svc.transaction_to_dict(t, current_user, perms_for(t.project)))
    data["totals"] = svc.totals(query)
    data["currency"] = "INR"
    return jsonify(data)


@bp.get("/finance/transactions/<int:txn_id>")
@jwt_required()
def get_transaction(txn_id: int):
    txn, perms = svc.get_transaction_for(current_user, txn_id)
    return jsonify({"transaction": svc.transaction_to_dict(txn, current_user, perms)})


@bp.patch("/finance/transactions/<int:txn_id>")
@jwt_required()
def update_transaction(txn_id: int):
    txn, perms = svc.get_transaction_for(current_user, txn_id)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        from ..errors import APIError
        raise APIError("Request body must be a JSON object.", code="INVALID_JSON", status=400)
    txn = svc.update_transaction(current_user, txn, perms, payload)
    return jsonify({"transaction": svc.transaction_to_dict(txn, current_user, perms)})


@bp.post("/finance/transactions/<int:txn_id>/receipt")
@jwt_required()
def upload_receipt(txn_id: int):
    txn, perms = svc.get_transaction_for(current_user, txn_id)
    txn = svc.replace_receipt(current_user, txn, perms, request.files)
    return jsonify({"transaction": svc.transaction_to_dict(txn, current_user, perms)})


@bp.get("/finance/transactions/<int:txn_id>/receipt")
@jwt_required()
def get_receipt(txn_id: int):
    txn, _ = svc.get_transaction_for(current_user, txn_id)
    data, mime = svc.read_receipt(txn)
    return send_private_image(data, mime)


@bp.post("/finance/transactions/<int:txn_id>/approve")
@jwt_required()
def approve_transaction(txn_id: int):
    txn, perms = svc.get_transaction_for(current_user, txn_id)
    data = load_json(ReviewSchema()) if request.get_data() else {}
    txn = svc.approve(current_user, txn, perms, data.get("note"))
    return jsonify({"transaction": svc.transaction_to_dict(txn, current_user, perms)})


@bp.post("/finance/transactions/<int:txn_id>/reject")
@jwt_required()
def reject_transaction(txn_id: int):
    txn, perms = svc.get_transaction_for(current_user, txn_id)
    data = load_json(RejectSchema())
    txn = svc.reject(current_user, txn, perms, data["note"])
    return jsonify({"transaction": svc.transaction_to_dict(txn, current_user, perms)})


@bp.get("/finance/approvals")
@jwt_required()
def approval_queue():
    page, per_page = pagination_args()
    query = svc.approval_queue_query(current_user, _int_arg("project_id"))
    perms_for = svc.perms_cache(current_user)
    data = paginate(query, page, per_page,
                    lambda t: svc.transaction_to_dict(t, current_user, perms_for(t.project)))
    data["totals"] = svc.totals(query)
    return jsonify(data)


@bp.get("/finance/my-payments")
@jwt_required()
def my_payments():
    return jsonify(svc.my_payments(current_user))


# ----------------------------------------------------------------- vendors ----

@bp.get("/vendors")
@jwt_required()
def list_vendors():
    page, per_page = pagination_args()
    query = svc.list_vendors(current_user, search_term(), bool_arg("active"))
    full = svc.can_manage_vendors(current_user)
    return jsonify(paginate(query, page, per_page, lambda v: svc.vendor_to_dict(v, full=full)))


@bp.post("/vendors")
@jwt_required()
def create_vendor():
    if not svc.can_manage_vendors(current_user):
        from ..errors import Forbidden
        raise Forbidden("Only an Admin or a PM can add vendors.")
    vendor = svc.create_vendor(current_user, load_json(VendorSchema()))
    return jsonify({"vendor": svc.vendor_to_dict(vendor)}), 201


@bp.patch("/vendors/<int:vendor_id>")
@jwt_required()
def update_vendor(vendor_id: int):
    data = load_json(VendorSchema(), partial=True)
    vendor = svc.update_vendor(current_user, vendor_id, data)
    return jsonify({"vendor": svc.vendor_to_dict(vendor)})
