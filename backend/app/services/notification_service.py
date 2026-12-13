"""Module 6 - in-app notifications.

Events and recipients
---------------------
* upload_to_review  - a new photo was uploaded: Engineers and PMs of the project (not the uploader).
* suspicious_image  - an authenticity check ended with a verdict other than "authentic": the project's PMs.
* stage_delayed     - a stage started late or is overdue (hourly check): PMs and Engineers of the project.
* photo_rejected    - a reviewer rejected a photo: the person who uploaded it.

Admins are never project members (they see every project), so they are notified only when a
project has nobody who could act: no active PM for PM events, no reviewer for upload events.
Each event has a dedupe key; the same person is never notified twice about the same thing.
Only active users are notified.
"""
from sqlalchemy import func

from ..extensions import db
from ..models import AreaStage, Notification, Project, ProjectMember, SiteArea, SiteImage, User
from ..models.project import STAGE_LABELS
from ..models.user import ROLE_ADMIN, ROLE_PROJECT_MANAGER, ROLE_RANK, ROLE_SITE_ENGINEER
from ..utils.time import iso_utc, site_today, utcnow
from . import project_service

# ------------------------------------------------------------ recipients ----


def _members_with_rank(project_id: int, min_role: str) -> list[User]:
    rows = (db.session.query(User, ProjectMember.project_role)
            .join(ProjectMember, ProjectMember.user_id == User.id)
            .filter(ProjectMember.project_id == project_id, User.is_active.is_(True)).all())
    out = []
    for user, project_role in rows:
        effective = min(user.role, project_role, key=lambda r: ROLE_RANK[r])
        if ROLE_RANK[effective] >= ROLE_RANK[min_role]:
            out.append(user)
    return out


def _admins() -> list[User]:
    return User.query.filter(User.role == ROLE_ADMIN, User.is_active.is_(True)).all()


def project_managers(project_id: int) -> list[User]:
    """The project's PMs; Admins only when the project has no active PM."""
    return _members_with_rank(project_id, ROLE_PROJECT_MANAGER) or _admins()


def reviewers(project_id: int) -> list[User]:
    """Engineers and PMs of the project; Admins only when there is nobody who could review."""
    return _members_with_rank(project_id, ROLE_SITE_ENGINEER) or _admins()


# ----------------------------------------------------------------- create ----


def notify(users, kind: str, title: str, body: str = "", link: str | None = None, project_id: int | None = None,
           entity_type: str | None = None, entity_id: int | None = None, dedupe_key: str | None = None,
           exclude_user_id: int | None = None) -> int:
    """Add (without committing) one notification per user. Returns how many were created."""
    created = 0
    seen = set()
    for user in users:
        if user is None or not user.is_active or user.id == exclude_user_id or user.id in seen:
            continue
        seen.add(user.id)
        if dedupe_key and Notification.query.filter_by(user_id=user.id, dedupe_key=dedupe_key).first():
            continue
        db.session.add(Notification(user_id=user.id, kind=kind, title=title[:200], body=body[:1000], link=link,
                                    project_id=project_id, entity_type=entity_type, entity_id=entity_id,
                                    dedupe_key=dedupe_key))
        created += 1
    return created


def on_upload(uploader: User, image: SiteImage) -> int:
    area = image.area
    project = area.project
    return notify(
        reviewers(project.id), "upload_to_review",
        f"New photo to review: {area.name}",
        f"{uploader.name} uploaded a {STAGE_LABELS[image.stage]} photo in {project.name} – {area.name}.",
        link=f"/reviews?image={image.id}", project_id=project.id, entity_type="image", entity_id=image.id,
        dedupe_key=f"upload:{image.id}", exclude_user_id=uploader.id)


def on_authenticity_report(report) -> int:
    if report.verdict == "authentic":
        return 0
    image = report.image
    from .authenticity_service import VERDICT_LABELS

    return notify(
        project_managers(image.project_id), "suspicious_image",
        f"Photo needs an authenticity review: {VERDICT_LABELS[report.verdict]}",
        f"{image.area.project.name} – {image.area.name}: the automatic checks marked a {STAGE_LABELS[image.stage]} "
        f"photo as '{VERDICT_LABELS[report.verdict]}'. Requires manual verification.",
        link="/review", project_id=image.project_id, entity_type="authenticity_report", entity_id=report.id,
        dedupe_key=f"authenticity:{report.id}")


def on_photo_rejected(reviewer: User, image: SiteImage, note: str | None) -> int:
    return notify(
        [image.uploader], "photo_rejected",
        f"Your photo was rejected: {image.area.name}",
        f"{reviewer.name} rejected your {STAGE_LABELS[image.stage]} photo. Reason: {note or 'not given'}",
        link=f"/my-submissions?image={image.id}", project_id=image.project_id, entity_type="image",
        entity_id=image.id, dedupe_key=f"rejected:{image.id}:{int(utcnow().timestamp())}",
        exclude_user_id=reviewer.id)


# ----------------------------------------------------------------- delays ----

NOTIFY_DELAY_STATES = ("late_start", "overdue")   # completed_late is history, nothing to act on


def check_delays(today=None) -> dict:
    """Notify about stages that started late or are overdue. Safe to run as often as wanted.

    One notification per stage, delay type and planned date: changing the plan re-arms it.
    """
    today = today or site_today()
    stages = (AreaStage.query.join(SiteArea, SiteArea.id == AreaStage.area_id)
              .join(Project, Project.id == SiteArea.project_id)
              .filter(Project.status.in_(("planning", "active", "on_hold")))
              .filter((AreaStage.planned_start.isnot(None)) | (AreaStage.planned_end.isnot(None))).all())
    delayed = created = 0
    for stage in stages:
        delay = project_service.stage_delay(stage, today)
        if delay["state"] not in NOTIFY_DELAY_STATES:
            continue
        delayed += 1
        area = stage.area
        project = area.project
        planned = stage.planned_end if delay["state"] == "overdue" else stage.planned_start
        created += notify(
            reviewers(project.id), "stage_delayed",
            f"Stage delayed: {STAGE_LABELS[stage.stage]} – {area.name}",
            f"{project.name} – {area.name}: {STAGE_LABELS[stage.stage]} – {delay['label']} "
            f"(planned {'end' if delay['state'] == 'overdue' else 'start'} {planned.isoformat()}).",
            link=f"/projects/{project.id}?tab=schedule", project_id=project.id, entity_type="area_stage",
            entity_id=stage.id, dedupe_key=f"delay:{stage.id}:{delay['state']}:{planned.isoformat()}")
    db.session.commit()
    return {"checked": len(stages), "delayed": delayed, "notifications_created": created, "date": today.isoformat()}


# ------------------------------------------------------------------- read ----


def list_query(user: User, unread_only: bool = False):
    query = Notification.query.filter_by(user_id=user.id)
    if unread_only:
        query = query.filter(Notification.read_at.is_(None))
    return query.order_by(Notification.created_at.desc(), Notification.id.desc())


def unread_count(user: User) -> int:
    return (db.session.query(func.count(Notification.id))
            .filter(Notification.user_id == user.id, Notification.read_at.is_(None)).scalar())


def get_for(user: User, notification_id: int) -> Notification:
    from ..errors import NotFound

    n = db.session.get(Notification, notification_id)
    if n is None or n.user_id != user.id:
        raise NotFound("Notification not found.")
    return n


def mark_read(n: Notification) -> Notification:
    if n.read_at is None:
        n.read_at = utcnow()
        db.session.commit()
    return n


def mark_all_read(user: User) -> int:
    count = (Notification.query.filter(Notification.user_id == user.id, Notification.read_at.is_(None))
             .update({"read_at": utcnow()}, synchronize_session=False))
    db.session.commit()
    return count


def to_dict(n: Notification) -> dict:
    return {"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "link": n.link,
            "project_id": n.project_id, "entity_type": n.entity_type, "entity_id": n.entity_id,
            "read": n.read_at is not None, "read_at": iso_utc(n.read_at), "created_at": iso_utc(n.created_at)}
