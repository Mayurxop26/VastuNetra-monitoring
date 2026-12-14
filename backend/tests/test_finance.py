"""Module 7 - financial management: approval flow, role restrictions, budgets, labour, receipts, rules."""
import io
from datetime import date, timedelta
from decimal import Decimal

import pytest
from conftest import assert_error
from test_images import make_image, tmp_uploads  # noqa: F401 - autouse fixture: uploads go to a temp folder

from app.extensions import db
from app.models import (AreaStage, AuditLog, BudgetLine, FinanceTransaction, LabourPayment, Notification,
                        ProjectMember, Vendor)

PROJECT = {"name": "Sai Residency", "client_name": "Kulkarni", "location": "Pune", "start_date": "2026-01-01",
           "budget": "1000000.00"}
TODAY = date.today().isoformat()
PDF = b"%PDF-1.4\n1 0 obj << >> endobj\ntrailer << >>\n%%EOF\n"


@pytest.fixture
def fin(client, make_user, headers_for):
    users = {
        "admin": make_user(role="admin"),
        "pm": make_user(role="project_manager", name="Priya PM"),
        "pm2": make_user(role="project_manager", name="Second PM"),
        "eng": make_user(role="site_engineer", name="Esha Engineer"),
        "eng2": make_user(role="site_engineer", name="Other Engineer"),
        "worker": make_user(role="worker", name="Raju Worker"),
        "worker2": make_user(role="worker", name="Other Worker"),
        "outsider": make_user(role="project_manager", name="Not A Member"),
    }
    pid = client.post("/api/projects", headers=headers_for(users["admin"]), json=PROJECT).get_json()["project"]["id"]
    for key in ("pm", "pm2", "eng", "eng2", "worker", "worker2"):
        db.session.add(ProjectMember(project_id=pid, user_id=users[key].id, project_role=users[key].role))
    db.session.commit()
    aid = client.post(f"/api/projects/{pid}/areas", headers=headers_for(users["pm"]),
                      json={"name": "Ground floor"}).get_json()["area"]["id"]
    h = {k: headers_for(u) for k, u in users.items()}
    return {"pid": pid, "aid": aid, "h": h, "u": users}


def add(client, fin, who="eng", receipt=None, pid=None, **fields):
    data = {"txn_date": TODAY, "category": "material", "description": "Cement 50 bags", "amount": "18500.00",
            "payment_mode": "upi", **fields}
    if receipt is not None:
        data["receipt"] = receipt
    return client.post(f"/api/projects/{pid or fin['pid']}/transactions", headers=fin["h"][who], data=data,
                       content_type="multipart/form-data")


def created(client, fin, **kw) -> dict:
    r = add(client, fin, **kw)
    assert r.status_code == 201, r.get_json()
    return r.get_json()["transaction"]


def approve(client, fin, tid, who="pm", **body):
    return client.post(f"/api/finance/transactions/{tid}/approve", headers=fin["h"][who], json=body or None)


def reject(client, fin, tid, who="pm", note="Wrong bill"):
    return client.post(f"/api/finance/transactions/{tid}/reject", headers=fin["h"][who], json={"note": note})


def summary(client, fin, who="pm"):
    r = client.get(f"/api/projects/{fin['pid']}/finance/summary", headers=fin["h"][who])
    assert r.status_code == 200, r.get_json()
    return r.get_json()


def set_budget(client, fin, lines, who="pm"):
    return client.put(f"/api/projects/{fin['pid']}/budget", headers=fin["h"][who], json={"lines": lines})


# ----------------------------------------------------------- approval flow ----

def test_full_approval_flow(client, fin):
    t = created(client, fin, receipt=(io.BytesIO(make_image()), "bill.jpg"), reference_no="UPI-778812")
    assert t["status"] == "pending" and t["amount"] == "18500.00" and t["currency"] == "INR"
    assert t["entered_by"]["name"] == "Esha Engineer" and t["receipt"]["mime_type"] == "image/jpeg"
    assert t["can_edit"] is True and t["can_review"] is False           # engineers never review
    # the PMs are told there is something to approve (not the person who entered it)
    kinds = {(n.user_id, n.kind) for n in Notification.query.all()}
    assert (fin["u"]["pm"].id, "expense_submitted") in kinds and (fin["u"]["pm2"].id, "expense_submitted") in kinds

    r = approve(client, fin, t["id"], note="Checked against the bill")
    assert r.status_code == 200, r.get_json()
    t2 = r.get_json()["transaction"]
    assert t2["status"] == "approved" and t2["approved_by"]["name"] == "Priya PM" and t2["reviewed_at"]
    assert t2["review_note"] == "Checked against the bill"

    # locked after review
    assert_error(client.patch(f"/api/finance/transactions/{t['id']}", headers=fin["h"]["eng"],
                              json={"description": "changed"}), 409, "TRANSACTION_LOCKED")
    assert_error(client.patch(f"/api/finance/transactions/{t['id']}", headers=fin["h"]["pm"],
                              json={"amount": "1.00"}), 409, "TRANSACTION_LOCKED")
    assert_error(approve(client, fin, t["id"], who="pm2"), 409, "ALREADY_REVIEWED")
    assert_error(reject(client, fin, t["id"], who="pm2"), 409, "ALREADY_REVIEWED")
    assert_error(client.post(f"/api/finance/transactions/{t['id']}/receipt", headers=fin["h"]["eng"],
                             data={"receipt": (io.BytesIO(PDF), "new.pdf")}, content_type="multipart/form-data"),
                 409, "TRANSACTION_LOCKED")
    actions = [a.action for a in AuditLog.query.filter_by(entity_type="transaction").order_by(AuditLog.id)]
    assert actions == ["finance.created", "finance.approved"]


def test_reject_needs_a_reason_and_tells_the_engineer(client, fin):
    t = created(client, fin)
    assert_error(client.post(f"/api/finance/transactions/{t['id']}/reject", headers=fin["h"]["pm"], json={}),
                 422, "VALIDATION_ERROR")
    assert_error(reject(client, fin, t["id"], note="  "), 422)
    r = reject(client, fin, t["id"], note="Duplicate of bill 4411")
    assert r.status_code == 200
    body = r.get_json()["transaction"]
    assert body["status"] == "rejected" and body["review_note"] == "Duplicate of bill 4411"
    note = Notification.query.filter_by(kind="expense_rejected").one()
    assert note.user_id == fin["u"]["eng"].id and "Duplicate of bill 4411" in note.body
    assert AuditLog.query.filter_by(action="finance.rejected").one().details["note"] == "Duplicate of bill 4411"
    # a rejected expense stays visible and never counts as spent
    s = summary(client, fin)
    assert s["totals"]["spent"] == "0.00" and s["totals"]["pending"] == "0.00"


def test_nobody_approves_their_own_entry_except_the_admin(client, fin):
    t = created(client, fin, who="pm")
    assert t["can_review"] is False
    assert_error(approve(client, fin, t["id"], who="pm"), 403, "SELF_APPROVAL_NOT_ALLOWED")
    assert approve(client, fin, t["id"], who="pm2").status_code == 200

    own = created(client, fin, who="admin", description="Site office rent")
    assert own["can_review"] is True
    assert approve(client, fin, own["id"], who="admin").status_code == 200

    # rejecting your own pending entry is allowed: it withdraws a mistake (nothing is ever deleted)
    mistake = created(client, fin, who="pm", description="Entered twice")
    assert reject(client, fin, mistake["id"], who="pm", note="Entered twice by mistake").status_code == 200


def test_only_pm_gets_admin_notified_for_their_own_entry(client, fin):
    db.session.delete(ProjectMember.query.filter_by(user_id=fin["u"]["pm2"].id).one())
    db.session.commit()
    created(client, fin, who="pm")
    recipients = {n.user_id for n in Notification.query.filter_by(kind="expense_submitted")}
    assert recipients == {fin["u"]["admin"].id}


def test_editing_a_pending_expense_is_audited(client, fin):
    t = created(client, fin)
    r = client.patch(f"/api/finance/transactions/{t['id']}", headers=fin["h"]["eng"],
                     json={"amount": "19000.50", "description": "Cement 52 bags", "area_id": fin["aid"],
                           "stage": "foundation"})
    assert r.status_code == 200, r.get_json()
    body = r.get_json()["transaction"]
    assert body["amount"] == "19000.50" and body["area"]["name"] == "Ground floor" and body["stage"] == "foundation"
    entry = AuditLog.query.filter_by(action="finance.edited").one()
    assert entry.details["fields"] == ["amount", "area_id", "description", "stage"]
    # a PM can also correct a pending entry; other engineers cannot even see it
    assert client.patch(f"/api/finance/transactions/{t['id']}", headers=fin["h"]["pm"],
                        json={"payment_mode": "cash"}).status_code == 200
    assert_error(client.patch(f"/api/finance/transactions/{t['id']}", headers=fin["h"]["eng2"],
                              json={"description": "mine now"}), 404)


def test_nothing_can_be_deleted(client, fin):
    t = created(client, fin)
    assert client.delete(f"/api/finance/transactions/{t['id']}", headers=fin["h"]["admin"]).status_code == 405
    v = client.post("/api/vendors", headers=fin["h"]["pm"], json={"name": "Shree Cement Traders"}).get_json()
    assert client.delete(f"/api/vendors/{v['vendor']['id']}", headers=fin["h"]["admin"]).status_code == 405
    assert client.delete(f"/api/projects/{fin['pid']}/budget", headers=fin["h"]["admin"]).status_code == 405
    # an area with expenses cannot be deleted either
    created(client, fin, area_id=fin["aid"])
    assert_error(client.delete(f"/api/areas/{fin['aid']}", headers=fin["h"]["pm"]), 409, "AREA_HAS_TRANSACTIONS")
    assert FinanceTransaction.query.count() == 2


# -------------------------------------------------------- role restrictions ----

def test_engineers_enter_but_see_only_their_own(client, fin):
    mine = created(client, fin, who="eng")
    other = created(client, fin, who="eng2", description="Sand 2 brass")
    r = client.get("/api/finance/transactions", headers=fin["h"]["eng"])
    assert r.status_code == 200
    assert [t["id"] for t in r.get_json()["items"]] == [mine["id"]]
    assert_error(client.get(f"/api/finance/transactions/{other['id']}", headers=fin["h"]["eng"]), 404)
    assert_error(approve(client, fin, mine["id"], who="eng"), 403, "FORBIDDEN")
    assert_error(client.get(f"/api/projects/{fin['pid']}/finance/summary", headers=fin["h"]["eng"]), 403)
    assert_error(client.get(f"/api/projects/{fin['pid']}/budget", headers=fin["h"]["eng"]), 403)
    assert_error(set_budget(client, fin, [], who="eng"), 403)
    assert_error(client.get("/api/finance/approvals", headers=fin["h"]["eng"]), 403)
    # PMs and the Admin see everything
    for who in ("pm", "admin"):
        ids = {t["id"] for t in client.get("/api/finance/transactions", headers=fin["h"][who]).get_json()["items"]}
        assert ids == {mine["id"], other["id"]}


def test_workers_see_only_their_own_payments(client, fin):
    for path in ("/api/finance/transactions", "/api/finance/approvals", "/api/vendors"):
        assert_error(client.get(path, headers=fin["h"]["worker"]), 403)
    assert_error(add(client, fin, who="worker"), 403)
    assert_error(client.get(f"/api/projects/{fin['pid']}/finance/summary", headers=fin["h"]["worker"]), 403)
    assert_error(client.get(f"/api/projects/{fin['pid']}/finance/options", headers=fin["h"]["worker"]), 403)

    w, w2 = fin["u"]["worker"], fin["u"]["worker2"]
    paid = created(client, fin, category="labour", description="Masonry helper", amount="",
                   labour_worker_id=str(w.id), labour_days="6", labour_rate="750")
    created(client, fin, category="labour", description="Waiting", amount="", labour_worker_id=str(w.id),
            labour_days="2", labour_rate="750")
    created(client, fin, category="labour", description="Someone else", amount="",
            labour_worker_id=str(w2.id), labour_days="5", labour_rate="800")
    approve(client, fin, paid["id"])
    assert_error(client.get(f"/api/finance/transactions/{paid['id']}", headers=fin["h"]["worker"]), 404)

    r = client.get("/api/finance/my-payments", headers=fin["h"]["worker"])
    assert r.status_code == 200
    mine = r.get_json()
    assert [(p["days"], p["rate"], p["amount"], p["status"]) for p in mine["items"]] == [
        ("2", "750.00", "1500.00", "pending"), ("6", "750.00", "4500.00", "approved")]
    assert mine["approved_total"] == "4500.00" and mine["pending_total"] == "1500.00"
    assert "Someone else" not in str(mine)


def test_non_members_get_404(client, fin):
    t = created(client, fin, receipt=(io.BytesIO(PDF), "bill.pdf"))
    h = fin["h"]["outsider"]
    assert_error(client.get(f"/api/projects/{fin['pid']}/finance/summary", headers=h), 404)
    assert_error(client.get(f"/api/projects/{fin['pid']}/budget", headers=h), 404)
    assert_error(add(client, fin, who="outsider"), 404)
    for path in ("", "/receipt"):
        assert_error(client.get(f"/api/finance/transactions/{t['id']}{path}", headers=h), 404)
    assert_error(approve(client, fin, t["id"], who="outsider"), 404)
    assert client.get("/api/finance/transactions", headers=h).get_json()["items"] == []
    assert client.get("/api/finance/approvals", headers=h).get_json()["items"] == []


def test_finance_needs_login(client, fin):
    for path in ("/api/finance/transactions", "/api/finance/my-payments", "/api/vendors",
                 f"/api/projects/{fin['pid']}/finance/summary"):
        assert_error(client.get(path), 401)


def test_approval_queue(client, fin):
    a = created(client, fin)
    b = created(client, fin, who="pm", description="Shuttering hire", category="equipment", amount="9000")
    done = created(client, fin, description="Already approved")
    approve(client, fin, done["id"])
    q = client.get("/api/finance/approvals", headers=fin["h"]["pm"]).get_json()
    assert [(t["id"], t["can_review"]) for t in q["items"]] == [(a["id"], True), (b["id"], False)]
    assert q["totals"]["pending"] == {"amount": "27500.00", "count": 2}
    assert client.get("/api/finance/approvals", headers=fin["h"]["admin"]).get_json()["total"] == 2


# ------------------------------------------------------------- validation ----

def test_transaction_validation(client, fin):
    err = assert_error(add(client, fin, amount="-5"), 422)
    assert "amount" in err["details"]
    assert "amount" in assert_error(add(client, fin, amount="0"), 422)["details"]
    assert "category" in assert_error(add(client, fin, category="snacks"), 422)["details"]
    assert "payment_mode" in assert_error(add(client, fin, payment_mode="barter"), 422)["details"]
    future = (date.today() + timedelta(days=2)).isoformat()
    assert "txn_date" in assert_error(add(client, fin, txn_date=future), 422)["details"]
    assert "stage" in assert_error(add(client, fin, stage="roofing"), 422)["details"]
    assert "amount" in assert_error(add(client, fin, amount=""), 422)["details"]
    other = client.post("/api/projects", headers=fin["h"]["admin"], json={**PROJECT, "name": "Other"}).get_json()
    other_area = client.post(f"/api/projects/{other['project']['id']}/areas", headers=fin["h"]["admin"],
                             json={"name": "Lobby"}).get_json()["area"]["id"]
    assert "area_id" in assert_error(add(client, fin, area_id=str(other_area)), 422)["details"]
    assert FinanceTransaction.query.count() == 0


def test_money_is_exact_decimal(client, fin):
    for amount in ("0.10", "0.20", "1000000.05"):
        approve(client, fin, created(client, fin, amount=amount)["id"])
    s = summary(client, fin)
    assert s["totals"]["spent"] == "1000000.35"          # float would give 1000000.3499999999
    row = FinanceTransaction.query.first()
    assert isinstance(row.amount, Decimal)


# ------------------------------------------------------------------ labour ----

def test_labour_amount_is_days_times_rate(client, fin):
    w = fin["u"]["worker"]
    t = created(client, fin, category="labour", description="Bar bender", amount="",
                labour_worker_id=str(w.id), labour_days="5.5", labour_rate="820")
    assert t["amount"] == "4510.00"
    assert t["labour"] == {"worker": {"id": w.id, "name": w.name}, "worker_name": w.name, "days": "5.5",
                           "rate": "820.00", "amount": "4510.00"}
    typed = created(client, fin, category="labour", description="Daily helper", amount="4000.00",
                    labour_worker_name="Ganesh (no account)", labour_days="5", labour_rate="800")
    assert typed["labour"]["worker"] is None and typed["labour"]["worker_name"] == "Ganesh (no account)"

    err = assert_error(add(client, fin, category="labour", amount="5000", labour_worker_name="Ganesh",
                           labour_days="5", labour_rate="800"), 422)
    assert "₹4,000.00" in err["details"]["amount"][0]
    assert "labour_days" in assert_error(add(client, fin, category="labour", labour_worker_name="Ganesh",
                                             labour_rate="800"), 422)["details"]
    assert "labour_worker_name" in assert_error(add(client, fin, category="labour", labour_days="2",
                                                    labour_rate="800", amount=""), 422)["details"]
    assert "category" in assert_error(add(client, fin, labour_days="2"), 422)["details"]
    # the worker must be a Worker member of this project
    for bad in (fin["u"]["eng"].id, fin["u"]["outsider"].id):
        assert "labour_worker_id" in assert_error(add(client, fin, category="labour", amount="",
                                                      labour_worker_id=str(bad), labour_days="1",
                                                      labour_rate="500"), 422)["details"]
    assert LabourPayment.query.count() == 2

    # editing days updates the amount too
    r = client.patch(f"/api/finance/transactions/{t['id']}", headers=fin["h"]["eng"], json={"labour_days": "6"})
    assert r.status_code == 200 and r.get_json()["transaction"]["amount"] == "4920.00"
    assert_error(client.patch(f"/api/finance/transactions/{t['id']}", headers=fin["h"]["eng"],
                              json={"category": "material"}), 409, "LABOUR_CATEGORY_LOCKED")


def test_options_list_areas_and_workers(client, fin):
    r = client.get(f"/api/projects/{fin['pid']}/finance/options", headers=fin["h"]["eng"])
    assert r.status_code == 200
    body = r.get_json()
    assert body["areas"] == [{"id": fin["aid"], "name": "Ground floor"}]
    assert {w["name"] for w in body["workers"]} == {"Raju Worker", "Other Worker"}
    assert body["permissions"]["can_approve"] is False and body["permissions"]["can_enter"] is True


# ---------------------------------------------------------------- receipts ----

def test_receipts_are_checked_by_content(client, fin):
    t = created(client, fin, receipt=(io.BytesIO(PDF), "bill.pdf"))
    r = client.get(f"/api/finance/transactions/{t['id']}/receipt", headers=fin["h"]["pm"])
    assert r.status_code == 200 and r.data == PDF and r.mimetype == "application/pdf"
    assert r.headers["Cache-Control"] == "private, no-cache"

    assert assert_error(add(client, fin, receipt=(io.BytesIO(b"just text"), "bill.pdf")), 422,
                        "INVALID_RECEIPT")
    assert_error(add(client, fin, receipt=(io.BytesIO(b"MZ..."), "bill.exe")), 422, "UNSUPPORTED_FILE_TYPE")
    assert_error(add(client, fin, receipt=(io.BytesIO(make_image(fmt="PNG")), "bill.jpg")), 422,
                 "INVALID_RECEIPT")
    assert_error(add(client, fin, receipt=(io.BytesIO(b""), "bill.png")), 422, "INVALID_RECEIPT")
    assert FinanceTransaction.query.count() == 1

    no_receipt = created(client, fin)
    assert no_receipt["receipt"] is None
    assert_error(client.get(f"/api/finance/transactions/{no_receipt['id']}/receipt", headers=fin["h"]["pm"]),
                 404, "NO_RECEIPT")
    r = client.post(f"/api/finance/transactions/{no_receipt['id']}/receipt", headers=fin["h"]["eng"],
                    data={"receipt": (io.BytesIO(make_image()), "late-bill.jpg")}, content_type="multipart/form-data")
    assert r.status_code == 200 and r.get_json()["transaction"]["receipt"]["name"] == "late-bill.jpg"


def test_receipt_size_limit(app, client, fin):
    app.config["MAX_RECEIPT_BYTES"] = 1000
    assert_error(add(client, fin, receipt=(io.BytesIO(PDF + b"x" * 2000 + b"%%EOF"), "big.pdf")), 413,
                 "FILE_TOO_LARGE")


# ----------------------------------------------------------------- budget ----

def test_budget_split_and_budget_vs_actual(client, fin):
    r = set_budget(client, fin, [
        {"category": "material", "amount": "400000"},
        {"category": "material", "stage": "foundation", "amount": "100000"},
        {"category": "labour", "amount": "200000.50"},
    ])
    assert r.status_code == 200, r.get_json()
    assert len(r.get_json()["lines"]) == 3
    assert r.get_json()["summary"]["allocation"] == {"project_budget": "1000000.00", "allocated": "700000.50",
                                                    "unallocated": "299999.50", "over_allocated": False}

    t1 = created(client, fin, amount="95000", stage="foundation")        # 95 % of the foundation line
    t2 = created(client, fin, amount="5000")                              # pending only
    approve(client, fin, t1["id"])
    s = summary(client, fin)
    material = next(c for c in s["categories"] if c["key"] == "material")
    assert material == {"key": "material", "label": "Material", "budget": "500000.00", "spent": "95000.00",
                        "pending": "5000.00", "remaining": "405000.00", "percent_used": 19.0, "status": "ok"}
    foundation = next(st for st in s["stages"] if st["key"] == "foundation")
    assert foundation["status"] == "near" and foundation["percent_used"] == 95.0
    assert any(a["scope"] == "stage" and a["status"] == "near" for a in s["alerts"])
    assert s["totals"]["spent"] == "95000.00" and s["totals"]["pending"] == "5000.00"
    assert next(st for st in s["stages"] if st["key"] is None)["budget"] == "600000.50"
    assert t2["status"] == "pending"


def test_over_budget_alert_notifies_pms_once(client, fin):
    set_budget(client, fin, [{"category": "equipment", "amount": "10000"}])
    approve(client, fin, created(client, fin, category="equipment", amount="12000")["id"])
    s = summary(client, fin)
    equipment = next(c for c in s["categories"] if c["key"] == "equipment")
    assert equipment["status"] == "over" and equipment["remaining"] == "-2000.00"
    alert = next(a for a in s["alerts"] if a["key"] == "equipment")
    assert "₹12,000.00 spent of ₹10,000.00" in alert["message"]
    notes = Notification.query.filter_by(kind="over_budget").all()
    assert {n.user_id for n in notes} == {fin["u"]["pm"].id, fin["u"]["pm2"].id}
    # the "not linked to a stage" row holds the same line, so it is over too
    assert next(a for a in s["alerts"] if a["scope"] == "stage" and a["key"] is None)["status"] == "over"
    count = len(notes)
    approve(client, fin, created(client, fin, category="equipment", amount="1000")["id"])
    assert Notification.query.filter_by(kind="over_budget").count() == count            # not again
    # spending on a category with no budget at all is an alert as well
    approve(client, fin, created(client, fin, category="overheads", amount="500")["id"])
    s = summary(client, fin)
    overheads = next(a for a in s["alerts"] if a["key"] == "overheads")
    assert overheads["status"] == "no_budget" and "with no budget set" in overheads["message"]
    assert Notification.query.filter_by(kind="over_budget").count() == count + 2


def test_budget_lines_are_never_deleted(client, fin):
    set_budget(client, fin, [{"category": "material", "amount": "1000"},
                             {"category": "labour", "stage": "brickwork", "amount": "500"}])
    set_budget(client, fin, [{"category": "material", "amount": "1500"}])             # labour line left out
    lines = {(line.category, line.stage): line.amount for line in BudgetLine.query.all()}
    assert lines == {("material", None): Decimal("1500.00"), ("labour", "brickwork"): Decimal("0.00")}
    changes = [(e.details["category"], e.details["old_amount"], e.details["new_amount"])
               for e in AuditLog.query.filter_by(action="budget.changed").order_by(AuditLog.id)]
    assert changes == [("material", None, "1000.00"), ("labour", None, "500.00"),
                       ("material", "1000.00", "1500.00"), ("labour", "500.00", "0.00")]


def test_budget_validation_and_over_allocation(client, fin):
    assert_error(set_budget(client, fin, [{"category": "material", "amount": "-1"}]), 422)
    assert_error(set_budget(client, fin, [{"category": "gold", "amount": "1"}]), 422)
    assert_error(set_budget(client, fin, [{"category": "material", "amount": "1"},
                                          {"category": "material", "amount": "2"}]), 422)
    r = set_budget(client, fin, [{"category": "material", "amount": "900000"},
                                 {"category": "subcontractor", "amount": "200000"}])
    assert r.status_code == 200                                                    # a warning, not an error
    s = r.get_json()["summary"]
    assert s["allocation"]["over_allocated"] is True and s["alerts"][0]["scope"] == "allocation"


# ------------------------------------------------------- spend vs progress ----

def test_spend_vs_progress_rule(client, fin):
    s = summary(client, fin)["spend_vs_progress"]
    assert s["status"] == "ok" and s["spent_percent"] == 0.0 and s["flagged"] is False
    assert "never the AI estimate" in s["rule"] and s["progress_source"] == "verified_stages"

    approve(client, fin, created(client, fin, amount="50000")["id"])                 # 5 %: below the 10 % start
    s = summary(client, fin)["spend_vs_progress"]
    assert s["flagged"] is False and "check starts at 10%" in s["explanation"]

    approve(client, fin, created(client, fin, amount="250000")["id"])                # 30 % spent, 0 % verified
    s = summary(client, fin)["spend_vs_progress"]
    assert s["flagged"] is True and s["status"] == "flagged"
    assert (s["spent_percent"], s["verified_percent"], s["gap_points"]) == (30.0, 0.0, 30.0)
    assert "30% of the budget is spent but only 0% of the work is verified" in s["explanation"]

    # verify stages worth 35 % (excavation 5 + foundation 10 + rcc 20) -> gap -5: fine
    for stage in AreaStage.query.filter(AreaStage.stage.in_(["excavation", "foundation", "rcc_structure"])):
        stage.status = "verified"
    db.session.commit()
    s = summary(client, fin)["spend_vs_progress"]
    assert s["flagged"] is False and s["verified_percent"] == 35.0 and s["gap_points"] == -5.0


def test_spend_vs_progress_cannot_check(client, fin):
    empty = client.post("/api/projects", headers=fin["h"]["admin"], json={**PROJECT, "name": "No areas"}).get_json()
    pid = empty["project"]["id"]
    s = client.get(f"/api/projects/{pid}/finance/summary", headers=fin["h"]["admin"]).get_json()["spend_vs_progress"]
    assert s["status"] == "cannot_check" and "no site areas" in s["explanation"] and s["verified_percent"] is None
    zero = client.post("/api/projects", headers=fin["h"]["admin"],
                       json={**PROJECT, "name": "Zero", "budget": "0"}).get_json()["project"]["id"]
    s = client.get(f"/api/projects/{zero}/finance/summary", headers=fin["h"]["admin"]).get_json()["spend_vs_progress"]
    assert s["status"] == "cannot_check" and "budget is ₹0" in s["explanation"]


def test_threshold_comes_from_config(app, client, fin):
    app.config["FINANCE_SPEND_GAP_POINTS"] = 40
    approve(client, fin, created(client, fin, amount="300000")["id"])
    s = summary(client, fin)["spend_vs_progress"]
    assert s["flagged"] is False and s["gap_limit_points"] == 40


# ----------------------------------------------------------------- vendors ----

def test_vendors(client, fin):
    r = client.post("/api/vendors", headers=fin["h"]["pm"],
                    json={"name": "Shree Cement Traders", "phone": "+91 98220 11223", "gstin": "27abcde1234f1z5"})
    assert r.status_code == 201, r.get_json()
    v = r.get_json()["vendor"]
    assert v["gstin"] == "27ABCDE1234F1Z5"
    assert_error(client.post("/api/vendors", headers=fin["h"]["pm"], json={"name": "shree cement traders"}),
                 409, "VENDOR_EXISTS")
    assert "gstin" in assert_error(client.post("/api/vendors", headers=fin["h"]["pm"],
                                               json={"name": "Bad", "gstin": "123"}), 422)["details"]
    assert_error(client.post("/api/vendors", headers=fin["h"]["eng"], json={"name": "Nope"}), 403)

    # engineers see names only (for the picker); workers see nothing
    listed = client.get("/api/vendors", headers=fin["h"]["eng"]).get_json()["items"]
    assert listed == [{"id": v["id"], "name": "Shree Cement Traders", "is_active": True}]

    t = created(client, fin, vendor_id=str(v["id"]))
    assert t["vendor"]["name"] == "Shree Cement Traders"
    found = client.get("/api/finance/transactions?search=shree", headers=fin["h"]["pm"]).get_json()
    assert [x["id"] for x in found["items"]] == [t["id"]]

    assert client.patch(f"/api/vendors/{v['id']}", headers=fin["h"]["pm"],
                        json={"is_active": False}).get_json()["vendor"]["is_active"] is False
    assert "vendor_id" in assert_error(add(client, fin, vendor_id=str(v["id"])), 422)["details"]
    assert AuditLog.query.filter(AuditLog.action.like("vendor.%")).count() == 2
    assert Vendor.query.count() == 1


# ----------------------------------------------------------------- filters ----

def test_list_filters_and_totals(client, fin):
    a = created(client, fin, amount="1000", category="material", txn_date="2026-03-01")
    b = created(client, fin, amount="2000", category="equipment", txn_date="2026-03-15", stage="foundation")
    c = created(client, fin, amount="4000", category="material", txn_date="2026-04-01", area_id=fin["aid"])
    approve(client, fin, a["id"])
    reject(client, fin, b["id"])

    def ids(query):
        r = client.get(f"/api/finance/transactions?{query}", headers=fin["h"]["pm"])
        assert r.status_code == 200, r.get_json()
        return [t["id"] for t in r.get_json()["items"]], r.get_json()["totals"]

    assert ids("")[0] == [c["id"], b["id"], a["id"]]                           # newest first
    assert ids("status=approved")[0] == [a["id"]]
    assert ids("category=material")[0] == [c["id"], a["id"]]
    assert ids("stage=foundation")[0] == [b["id"]]
    assert ids(f"area_id={fin['aid']}")[0] == [c["id"]]
    assert ids("date_from=2026-03-10&date_to=2026-03-31")[0] == [b["id"]]
    assert ids(f"project_id={fin['pid']}&mine=true")[0] == []                 # the PM entered none
    _, totals = ids("")
    assert totals == {"pending": {"amount": "4000.00", "count": 1}, "approved": {"amount": "1000.00", "count": 1},
                      "rejected": {"amount": "2000.00", "count": 1}}
    assert_error(client.get("/api/finance/transactions?status=paid", headers=fin["h"]["pm"]), 422)
    assert_error(client.get("/api/finance/transactions?date_from=yesterday", headers=fin["h"]["pm"]), 422)
