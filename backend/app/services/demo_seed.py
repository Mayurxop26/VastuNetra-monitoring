"""Demo data for the faculty demo: users, one realistic project, four areas, two before/after photo pairs,
a budget split, vendors and expenses.

Everything goes through the normal services, so validation, EXIF, pairing, approval rules, audit log and
notifications are real. The seed never writes an AI or authenticity result: those come only from
`flask ai-worker`. The "decisions" it makes are stage statuses, planned dates, the budget split and expense
approvals, made by the demo Project Manager / Site Engineer (stage changes audited with via="demo_setup").
Vendor names are fictitious and marked "(demo)". The photos are public sample photos (see demo_photos/CREDITS.md).
"""
from datetime import date, timedelta
from pathlib import Path

from flask import current_app
from werkzeug.datastructures import FileStorage

from ..errors import APIError
from ..extensions import db
from ..models import FinanceTransaction, Project, ProjectMember, User
from ..models.user import ROLE_PROJECT_MANAGER, ROLE_SITE_ENGINEER, ROLE_WORKER
from ..utils.time import site_today
from . import finance_service, image_service, project_service
from .auth_service import create_user, normalize_email

PROJECT_NAME = "Sai Residency - Demo G+1 House"
PROJECT_LOCATION = "Pune, Maharashtra (demo project; photos are public samples from Thailand, 2011)"
DEMO_USERS = (
    ("Priya Sharma (demo PM)", "pm@demo.vastunetra.test", ROLE_PROJECT_MANAGER),
    ("Esha Patil (demo Site Engineer)", "engineer@demo.vastunetra.test", ROLE_SITE_ENGINEER),
    ("Raju Kale (demo Worker)", "worker@demo.vastunetra.test", ROLE_WORKER),
)
# (area name, previous photo, previous stage, current photo, current stage)
PAIRS = (
    ("Ground floor slab", "1-formwork_removed_2.jpg", "foundation", "2-floor_slab_rebar_mesh.jpg", "rcc_structure"),
    ("Kitchen walls", "4-wall.jpg", "brickwork", "5-kitchen.jpg", "brickwork"),
)
LIVE_PHOTO = "3-floor_slab_pour_roughened.jpg"   # left for the live upload in docs/DEMO.md
# Areas without photos: stage status only (who, stage, status).
EXTRA_AREAS = {
    "Staircase": ("staircase", (("pm", "excavation", "verified"), ("pm", "foundation", "verified"),
                                ("engineer", "rcc_structure", "in_progress"))),
    "Compound wall": ("exterior", (("engineer", "excavation", "completed"), ("engineer", "foundation", "in_progress"))),
}
# Stage statuses per area as the site team would have reported them (who, stage, status).
STATUSES = {
    "Ground floor slab": (("pm", "excavation", "verified"), ("pm", "foundation", "verified"),
                          ("engineer", "rcc_structure", "in_progress")),
    "Kitchen walls": (("pm", "excavation", "verified"), ("pm", "foundation", "verified"),
                      ("engineer", "rcc_structure", "completed"), ("engineer", "brickwork", "in_progress")),
}
# Planned dates (days from today) for the current and next stages only. Stages the seed marks as done get
# today's date as their actual end, so planning them in the past would show them as "completed late".
# Result: one overdue stage (slab RCC) and one late start (kitchen plastering); the others on track.
PLANS = {
    "Ground floor slab": {"rcc_structure": (-30, -3), "brickwork": (5, 25)},
    "Kitchen walls": {"brickwork": (-10, 10), "plastering": (-2, 20)},
}
BUDGET = "4500000.00"   # Rs 45 lakh
BUDGET_LINES = (   # total Rs 42.3 lakh of 45 (the rest unallocated); RCC stage budget Rs 2.9 lakh
    ("material", None, "1300000"), ("material", "foundation", "400000"), ("material", "rcc_structure", "80000"),
    ("labour", None, "1000000"),
    ("equipment", None, "220000"), ("equipment", "excavation", "50000"), ("equipment", "rcc_structure", "30000"),
    ("subcontractor", None, "620000"), ("subcontractor", "rcc_structure", "180000"),
    ("overheads", None, "250000"), ("other", None, "100000"),
)
VENDORS = (
    ("Shree Ganesh Cement & Steel (demo)", "+91 98220 10001", "27AAAAA0000A1Z5", "Hadapsar, Pune"),
    ("Mauli Sand & Aggregates (demo)", "+91 98220 10002", None, "Wagholi, Pune"),
    ("Deccan Equipment Hire (demo)", "+91 98220 10003", None, "Bhosari, Pune"),
    ("Pune Ready-Mix Concrete (demo)", "+91 98220 10004", "27BBBBB1111B1Z5", "Chakan, Pune"),
)
# (days ago, category, stage, description, vendor index or None, amount or (worker, days, rate), mode, ref, outcome)
# outcome: "approve", "pending" or a rejection reason. The RCC stage ends slightly over budget (105%).
EXPENSES = (
    (55, "equipment", "excavation", "JCB excavator hire, 4 days", 2, "38000", "upi", "UPI-40211", "approve"),
    (48, "material", "foundation", "Cement OPC 53 grade, 120 bags", 0, "46800", "bank_transfer", "INV-1182", "approve"),
    (47, "material", "foundation", "River sand and 20 mm aggregate", 1, "32500", "cash", "CH-778", "approve"),
    (40, "labour", "foundation", "Foundation work - helper", None, ("worker", "24", "750"), "cash", None, "approve"),
    (39, "labour", "foundation", "Mason (no app account) - foundation", None, ("Sunil Jadhav", "20", "950"), "cash",
     None, "approve"),
    (30, "material", "rcc_structure", "TMT steel Fe500, 1.2 tonnes", 0, "78000", "bank_transfer", "INV-1240",
     "approve"),
    (28, "equipment", "rcc_structure", "Shuttering plates hire, 1 month", 2, "42000", "upi", "UPI-40877", "approve"),
    (21, "subcontractor", "rcc_structure", "Ready-mix concrete M20, 32 cubic metres", 3, "185000", "cheque",
     "CHQ-004512", "approve"),
    (14, "overheads", None, "Site office electricity bill", None, "6200", "upi", "MSEB-0923", "approve"),
    (9, "other", None, "Water tanker, 4 trips", None, "3600", "cash", None,
     "Same tanker bill was already entered last week."),
    (4, "material", "brickwork", "Red bricks, 8000 nos", None, "64000", "upi", "UPI-41930", "pending"),
    (2, "labour", "brickwork", "Brickwork helper", None, ("worker", "6", "750"), "cash", None, "pending"),
)


def _photo(folder: Path, name: str) -> FileStorage:
    path = folder / name
    if not path.is_file():
        raise APIError(f"Demo photo missing: {path}", code="DEMO_PHOTO_MISSING", status=422)
    return FileStorage(stream=open(path, "rb"), filename=name, content_type="image/jpeg")


def seed_demo(photos_dir: str | Path, password: str, today: date | None = None) -> dict:
    folder = Path(photos_dir)
    today = today or site_today()
    if Project.query.filter_by(name=PROJECT_NAME).first():
        raise APIError(f'The demo project "{PROJECT_NAME}" already exists. To seed again, start from an empty '
                       "database (see README).", code="DEMO_EXISTS", status=409)
    for _, previous, _, current, _ in PAIRS:          # fail before creating anything
        for name in (previous, current):
            if not (folder / name).is_file():
                raise APIError(f"Demo photo missing: {folder / name}", code="DEMO_PHOTO_MISSING", status=422)

    users = {}
    for (name, email, role), key in zip(DEMO_USERS, ("pm", "engineer", "worker")):
        user = User.query.filter_by(email=normalize_email(email)).first() or create_user(name, email, password, role)
        users[key] = user

    project = project_service.create_project(users["pm"], {
        "name": PROJECT_NAME, "client_name": "Kulkarni family (demo)",
        "location": PROJECT_LOCATION,
        "start_date": today - timedelta(days=60), "end_date": today + timedelta(days=240),
        "budget": BUDGET, "status": "active",
    })
    for key, role in (("engineer", ROLE_SITE_ENGINEER), ("worker", ROLE_WORKER)):
        db.session.add(ProjectMember(project_id=project.id, user_id=users[key].id, project_role=role,
                                     assigned_by=users["pm"].id))
    db.session.commit()

    uploads = []
    for area_name, previous, previous_stage, current, current_stage in PAIRS:
        area = project_service.create_area(project, {"name": area_name, "area_type": "room"})
        for stage, (start, end) in PLANS[area_name].items():
            project_service.set_stage_plan(users["pm"], area, stage, today + timedelta(days=start),
                                           today + timedelta(days=end))
        for who, stage, status in STATUSES[area_name]:
            perms = project_service.permissions(users[who], project)
            project_service.apply_stage_status(users[who], area, perms, stage, status, via="demo_setup")
        db.session.commit()
        # The public demo photos have no GPS. They are loaded with the GPS rule off for this upload only
        # (never with invented coordinates); the CLI says so. Live uploads keep the rule.
        gps_rule = current_app.config.get("REQUIRE_PHOTO_GPS", True)
        pairs_rule = current_app.config.get("ALLOW_UPLOADED_PREVIOUS", False)
        current_app.config["REQUIRE_PHOTO_GPS"] = False
        # The demo needs ready-made photo pairs, so the seed (only) may upload a previous photo.
        current_app.config["ALLOW_UPLOADED_PREVIOUS"] = True
        try:
            result = image_service.upload_images(
                users["worker"], area, {"stage": current_stage, "previous_stage": previous_stage},
                {"previous": _photo(folder, previous), "current": _photo(folder, current)})
        finally:
            current_app.config["REQUIRE_PHOTO_GPS"] = gps_rule
            current_app.config["ALLOW_UPLOADED_PREVIOUS"] = pairs_rule
        uploads.append({"area": area_name, "comparison_id": result["comparison"]["id"],
                        "warnings": result["warnings"]})

    for area_name, (area_type, statuses) in EXTRA_AREAS.items():
        area = project_service.create_area(project, {"name": area_name, "area_type": area_type})
        for who, stage, status in statuses:
            perms = project_service.permissions(users[who], project)
            project_service.apply_stage_status(users[who], area, perms, stage, status, via="demo_setup")
        db.session.commit()

    finance = _seed_finance(project, users, today)
    return {"project_id": project.id, "users": [email for _, email, _ in DEMO_USERS], "uploads": uploads,
            "live_photo": str(folder / LIVE_PHOTO), "finance": finance}


def _seed_finance(project, users, today: date) -> dict:
    """Budget split, vendors and expenses entered by the Engineer and reviewed by the PM (normal rules)."""
    pm, engineer = users["pm"], users["engineer"]
    finance_service.set_budget(pm, project, [{"category": c, "stage": s, "amount": a} for c, s, a in BUDGET_LINES])
    vendors = []
    for name, phone, gstin, address in VENDORS:
        existing = finance_service.Vendor.query.filter_by(name=name).first()
        vendors.append(existing or finance_service.create_vendor(
            pm, {"name": name, "phone": phone, "gstin": gstin, "address": address}))
    pm_perms = finance_service.finance_permissions(pm, project)
    counts = {"approved": 0, "pending": 0, "rejected": 0}
    for days_ago, category, stage, description, vendor, amount, mode, ref, outcome in EXPENSES:
        form = {"txn_date": (today - timedelta(days=days_ago)).isoformat(), "category": category,
                "description": description, "payment_mode": mode, "stage": stage, "reference_no": ref,
                "vendor_id": vendors[vendor].id if vendor is not None else None}
        if isinstance(amount, tuple):
            worker, days, rate = amount
            if worker == "worker":
                form["labour_worker_id"] = users["worker"].id
            else:
                form["labour_worker_name"] = worker
            form.update(labour_days=days, labour_rate=rate)
        else:
            form["amount"] = amount
        form = {k: v for k, v in form.items() if v is not None}
        txn = finance_service.create_transaction(engineer, project.id, form, None)
        txn = db.session.get(FinanceTransaction, txn.id)
        if outcome == "approve":
            finance_service.approve(pm, txn, pm_perms, "Checked against the bill (demo).")
            counts["approved"] += 1
        elif outcome == "pending":
            counts["pending"] += 1
        else:
            finance_service.reject(pm, txn, pm_perms, outcome)
            counts["rejected"] += 1
    return counts
