"""Demo data for the faculty demo: users, one project, two areas, two before/after photo pairs.

Everything goes through the normal services, so validation, EXIF, pairing, audit log and notifications are
real. The seed never writes an AI or authenticity result: those come only from `flask ai-worker`.
The only "decisions" it makes are stage statuses and planned dates, set by the demo Project Manager / Site
Engineer and audited with via="demo_setup".
"""
from datetime import date, timedelta
from pathlib import Path

from werkzeug.datastructures import FileStorage

from ..errors import APIError
from ..extensions import db
from ..models import Project, ProjectMember, User
from ..models.user import ROLE_PROJECT_MANAGER, ROLE_SITE_ENGINEER, ROLE_WORKER
from ..utils.time import site_today
from . import image_service, project_service
from .auth_service import create_user, normalize_email

PROJECT_NAME = "VastuNetra Demo House"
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
        "name": PROJECT_NAME, "client_name": "Demo client",
        "location": "Trat, Thailand (public sample photos, 2011)",
        "start_date": today - timedelta(days=60), "end_date": today + timedelta(days=120),
        "budget": "4500000.00", "status": "active",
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
        result = image_service.upload_images(
            users["worker"], area, {"stage": current_stage, "previous_stage": previous_stage},
            {"previous": _photo(folder, previous), "current": _photo(folder, current)})
        uploads.append({"area": area_name, "comparison_id": result["comparison"]["id"],
                        "warnings": result["warnings"]})

    return {"project_id": project.id, "users": [email for _, email, _ in DEMO_USERS], "uploads": uploads,
            "live_photo": str(folder / LIVE_PHOTO)}
