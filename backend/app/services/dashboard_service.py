"""Home dashboard (demo phase): one call that gathers what each role needs on its first screen.

Every figure is a count or roll-up of real rows, computed on request with the same code the other pages use
(progress_service, workflow_service.inbox, authenticity_service.review_queue_query), so the dashboard and the
project pages can never disagree. Missing data is reported as null with a reason, never as 0.
"""
from sqlalchemy import func

from ..extensions import db
from ..models import AuditLog, SiteImage, User
from ..models.project import STAGE_LABELS, STAGES
from ..models.user import ROLE_ADMIN, ROLE_PROJECT_MANAGER, ROLE_RANK, ROLE_WORKER
from . import (audit_service, authenticity_service, finance_service, progress_service, project_service,
               workflow_service)

RECENT_LIMIT = 5
ACTIVITY_LIMIT = 8
# Worker view: three plain buckets instead of the six workflow steps.
WORKER_BUCKETS = {"approved": "approved", "rejected": "rejected"}


def _worker_dashboard(user) -> dict:
    images = workflow_service.submissions_query(user).all()
    counts = {"waiting": 0, "approved": 0, "rejected": 0}
    for img in images:
        step = workflow_service.photo_step(img)["step"]
        counts[WORKER_BUCKETS.get(step, "waiting")] += 1
    payments = finance_service.my_payments(user)
    return {
        "role": user.role,
        "my_photos": {"total": len(images), **counts,
                      "recent": [workflow_service.item(img) for img in images[:RECENT_LIMIT]]},
        "my_payments": {"count": len(payments["items"]), "approved_total": payments["approved_total"],
                        "pending_total": payments["pending_total"], "currency": "INR"},
    }


def _project_card(project, perms) -> dict:
    rollup = progress_service.project_rollup(project)["project"]
    return {
        "id": project.id, "name": project.name, "status": project.status, "location": project.location,
        "area_count": len(project.areas), "role": perms["role"],
        "verified_percent": rollup["verified_percent"],
        "reported_percent": rollup["reported_percent"],
        "ai_estimate": rollup["ai_estimate"],
        "delayed_stage_count": rollup["delayed_stage_count"],
        "finance": _finance_card(project) if perms["can_manage"] else None,
    }


def _finance_card(project) -> dict:
    summary = finance_service.summary(project)
    t = summary["totals"]
    return {"budget": t["budget"], "spent": t["spent"], "pending": t["pending"], "percent_used": t["percent_used"],
            "status": t["status"], "alerts": len([a for a in summary["alerts"] if a["scope"] != "allocation"]),
            "spend_vs_progress": {k: summary["spend_vs_progress"][k] for k in ("status", "explanation")}}


def _current_stage(area) -> dict:
    """The furthest stage (in construction order) that has started; 'Not started' when none has."""
    by_stage = {st.stage: st for st in area.stages}
    started = [s for s in STAGES if s in by_stage and by_stage[s].status != "not_started"]
    if not started:
        return {"stage": None, "label": "Not started", "status": "not_started"}
    s = started[-1]
    return {"stage": s, "label": STAGE_LABELS[s], "status": by_stage[s].status}


def dashboard(user) -> dict:
    if user.role == ROLE_WORKER:
        return _worker_dashboard(user)

    projects = project_service.list_projects_query(user, None, None).all()
    perms = {p.id: project_service.permissions(user, p) for p in projects}
    cards = [_project_card(p, perms[p.id]) for p in projects]

    inbox = workflow_service.inbox(user, None, None, 1, RECENT_LIMIT)
    visible_ids = [p.id for p in projects] or [-1]
    rejected = (SiteImage.query.filter(SiteImage.project_id.in_(visible_ids), SiteImage.status == "flagged")
                .order_by(SiteImage.reviewed_at.desc().nullslast(), SiteImage.id.desc()))

    data = {
        "role": user.role,
        "projects": {
            "total": len(projects),
            "active": sum(1 for p in projects if p.status == "active"),
            "delayed_stages": sum(c["delayed_stage_count"] for c in cards),
            "items": cards,
        },
        "review_queue": {
            "total": inbox["total"],
            "counts_by_step": inbox["counts_by_step"],
            "oldest": inbox["items"],
        },
        "flagged_images": {
            "total": rejected.count(),
            "recent": [workflow_service.item(img) for img in rejected.limit(RECENT_LIMIT).all()],
        },
        "authenticity_queue": None,
        "recent_activity": None,
        "expense_approvals": None,
        "users": None,
        "my_areas": [
            {"id": a.id, "name": a.name, "project": {"id": p.id, "name": p.name}, "current_stage": _current_stage(a),
             "verified_percent": project_service.area_verified_progress(a),
             "reported_percent": project_service.area_progress(a)}
            for p in projects for a in sorted(p.areas, key=lambda a: a.name)
        ],
        "recent_uploads": [workflow_service.item(img) for img in
                           SiteImage.query.filter(SiteImage.project_id.in_(visible_ids))
                           .order_by(SiteImage.uploaded_at.desc(), SiteImage.id.desc()).limit(RECENT_LIMIT)],
    }

    if ROLE_RANK[user.role] >= ROLE_RANK[ROLE_PROJECT_MANAGER]:
        pending = authenticity_service.review_queue_query(user, None, None).all()
        by_verdict = {}
        for r in pending:
            by_verdict[r.verdict] = by_verdict.get(r.verdict, 0) + 1
        data["authenticity_queue"] = {
            "total": len(pending), "by_verdict": by_verdict,
            "oldest": [authenticity_service.queue_item(r) for r in pending[:RECENT_LIMIT]],
        }
        managed = [p.id for p in projects if perms[p.id]["can_manage"]]
        query = AuditLog.query
        if user.role != ROLE_ADMIN:
            query = query.filter(AuditLog.project_id.in_(managed or [-1]))
        entries = query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(ACTIVITY_LIMIT).all()
        names = {p.id: p.name for p in projects}
        data["recent_activity"] = [{**audit_service.to_dict(e), "project_name": names.get(e.project_id)}
                                   for e in entries]
        queue = finance_service.approval_queue_query(user, None)
        data["expense_approvals"] = {"total": queue.count(), "amount": finance_service.totals(queue)["pending"]["amount"],
                                     "currency": "INR"}
    if user.role == ROLE_ADMIN:
        rows = db.session.query(User.role, User.is_active, func.count(User.id)).group_by(User.role, User.is_active)
        by_role = {}
        for role, active, n in rows:
            entry = by_role.setdefault(role, {"active": 0, "inactive": 0})
            entry["active" if active else "inactive"] += n
        data["users"] = {"total": sum(e["active"] + e["inactive"] for e in by_role.values()), "by_role": by_role}
    return data
