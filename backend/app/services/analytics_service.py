"""Module 8 - analytics for the charts. Every series is rebuilt from rows that exist; nothing is interpolated.

Progress over time
------------------
Replays the audit log (`stage.status_changed`) from the day each area was created (all stages start
`not_started`), using the current stage weights, and adds the AI results by the time they were produced.
One point per site day (the state at the end of that day). The three figures stay separate, as everywhere:
reported %, verified %, AI estimate (mean of the areas that had one at that time).

If the replay does not end at today's real values (stage changes made before the audit log existed in
Module 6, or weights changed later) the series is marked `history_complete: false` with the reason, and the
last point is today's real value.
"""
from collections import defaultdict
from decimal import Decimal

from ..extensions import db
from ..models import (AnalysisResult, AreaStage, AuditLog, AuthenticityReport, Comparison, FinanceTransaction,
                      Project, SiteArea, SiteImage)
from ..models.authenticity import REVIEW_STATES, VERDICTS
from ..models.finance import CATEGORY_LABELS, FINANCE_CATEGORIES
from ..models.project import STAGE_LABELS, STAGE_STATUS_FACTOR, STAGES
from ..utils.time import as_utc, site_timezone
from . import finance_service, progress_service, project_service

STATUSES = ("not_started", "in_progress", "completed", "verified")


def _site_day(value) -> str:
    return as_utc(value).astimezone(site_timezone()).date().isoformat()


def _round(value):
    return None if value is None else round(value, 1)


def progress_history(project: Project) -> dict:
    areas = list(project.areas)
    weights = {a.id: {s.stage: s.weight_percent for s in a.stages} for a in areas}
    state = {a.id: {stage: "not_started" for stage in weights[a.id]} for a in areas}
    ai_value: dict[int, float] = {}
    alive: set[int] = set()

    events = [(as_utc(a.created_at), 0, "area", a.id, None) for a in areas]
    for e in (AuditLog.query.filter(AuditLog.project_id == project.id, AuditLog.action == "stage.status_changed")
              .order_by(AuditLog.created_at, AuditLog.id)):
        if e.area_id in state and e.details.get("stage") in state[e.area_id]:
            events.append((as_utc(e.created_at), 1, "status", e.area_id, e.details))
    ai_rows = (db.session.query(AnalysisResult, Comparison.area_id)
               .join(Comparison, Comparison.id == AnalysisResult.comparison_id)
               .join(SiteImage, SiteImage.id == Comparison.current_image_id)
               .filter(Comparison.area_id.in_([a.id for a in areas] or [-1]), SiteImage.status != "flagged")
               .all())
    for result, area_id in ai_rows:
        # a result with no recognised stage removes the area's estimate (as in the live roll-up)
        events.append((as_utc(result.created_at), 2, "ai", area_id, result.progress_estimate))
    events.sort(key=lambda e: (e[0], e[1]))

    def area_pct(area_id, verified_only):
        w = weights[area_id]
        if verified_only:
            return sum(w[s] for s, st in state[area_id].items() if st == "verified")
        return sum(w[s] * STAGE_STATUS_FACTOR[st] for s, st in state[area_id].items())

    def snapshot():
        ids = sorted(alive)
        if not ids:
            return None
        ai = [ai_value[i] for i in ids if i in ai_value]
        return {
            "reported_percent": _round(sum(area_pct(i, False) for i in ids) / len(ids)),
            "verified_percent": _round(sum(area_pct(i, True) for i in ids) / len(ids)),
            "ai_percent": _round(sum(ai) / len(ai)) if ai else None,
            "ai_areas": len(ai),
            "area_count": len(ids),
        }

    points: dict[str, dict] = {}
    for when, _, kind, area_id, payload in events:
        if kind == "area":
            alive.add(area_id)
        elif kind == "status":
            state[area_id][payload["stage"]] = payload.get("status_after", state[area_id][payload["stage"]])
        elif payload is None:
            ai_value.pop(area_id, None)
        else:
            ai_value[area_id] = payload
        snap = snapshot()
        if snap:
            points[_site_day(when)] = {"date": _site_day(when), **snap}

    # compare the replay with today's real values
    rollup = progress_service.project_rollup(project)["project"]
    live_reported = project_service.project_progress(project)
    live_verified = rollup["verified_percent"]
    replay = snapshot()
    complete = True
    reason = None
    if replay and (abs((replay["reported_percent"] or 0) - (live_reported or 0)) > 0.05
                   or abs((replay["verified_percent"] or 0) - (live_verified or 0)) > 0.05):
        complete = False
        reason = ("Some stage changes were made before the audit log existed (or stage weights changed later), "
                  "so earlier points may be incomplete. The last point shows today's real values.")
        last = max(points)
        points[last].update(reported_percent=live_reported, verified_percent=live_verified)
    series = [points[d] for d in sorted(points)]
    return {
        "series": series,
        "history_complete": complete,
        "note": reason,
        "source": "audit_log stage.status_changed + analysis_results (one point per site day, end-of-day state)",
        "empty_reason": None if series else "The project has no site areas yet.",
    }


def stage_completion(project: Project) -> list[dict]:
    counts = {s: {status: 0 for status in STATUSES} for s in STAGES}
    rows = (db.session.query(AreaStage.stage, AreaStage.status)
            .join(SiteArea, SiteArea.id == AreaStage.area_id).filter(SiteArea.project_id == project.id))
    for stage, status in rows:
        counts[stage][status] += 1
    return [{"stage": s, "label": STAGE_LABELS[s], **counts[s], "areas": sum(counts[s].values())} for s in STAGES]


def authenticity_counts(project: Project) -> dict:
    """Latest report per photo: verdict counts and review status; plus photos rejected by a person."""
    latest = {}
    for r in (AuthenticityReport.query.filter_by(project_id=project.id)
              .order_by(AuthenticityReport.created_at, AuthenticityReport.id)):
        latest[r.image_id] = r
    verdicts = {v: 0 for v in VERDICTS}
    review = {state: 0 for state in REVIEW_STATES}
    for r in latest.values():
        verdicts[r.verdict] = verdicts.get(r.verdict, 0) + 1
        review[r.review_status] = review.get(r.review_status, 0) + 1
    photos = SiteImage.query.filter_by(project_id=project.id).count()
    flagged = SiteImage.query.filter_by(project_id=project.id, status="flagged").count()
    return {"photos": photos, "checked": len(latest), "not_checked": photos - len(latest),
            "verdicts": [{"verdict": v, "count": n} for v, n in verdicts.items()],
            "review": review, "rejected_photos": flagged}


def finance_breakdown(project: Project) -> dict:
    summary = finance_service.summary(project)
    by_month = defaultdict(lambda: Decimal("0.00"))
    by_category = {c: Decimal("0.00") for c in FINANCE_CATEGORIES}
    rows = db.session.query(FinanceTransaction.txn_date, FinanceTransaction.category, FinanceTransaction.amount).filter(
        FinanceTransaction.project_id == project.id, FinanceTransaction.status == "approved")
    for txn_date, category, amount in rows:
        by_month[txn_date.strftime("%Y-%m")] += Decimal(amount)
        by_category[category] += Decimal(amount)
    return {
        "currency": "INR",
        "budget_vs_actual": {
            "categories": [{"key": r["key"], "label": r["label"], "budget": r["budget"], "spent": r["spent"],
                            "pending": r["pending"], "status": r["status"]} for r in summary["categories"]],
            "stages": [{"key": r["key"], "label": r["label"], "budget": r["budget"], "spent": r["spent"],
                        "pending": r["pending"], "status": r["status"]} for r in summary["stages"]],
        },
        "expense_by_category": [{"key": c, "label": CATEGORY_LABELS[c], "spent": finance_service.money(v)}
                                for c, v in by_category.items() if v > 0],
        "expense_by_month": [{"month": m, "spent": finance_service.money(by_month[m])} for m in sorted(by_month)],
        "totals": summary["totals"],
        "spend_vs_progress": summary["spend_vs_progress"],
        "note": "Spent = approved expenses only.",
    }


def project_analytics(user, project_id: int) -> dict:
    from ..errors import Forbidden

    project, perms = project_service.get_project_for(user, project_id)
    if not perms["can_update_stages"]:
        raise Forbidden("Charts are for Site Engineers, Project Managers and Admins.")
    return {
        "project": {"id": project.id, "name": project.name},
        "progress_history": progress_history(project),
        "stage_completion": stage_completion(project),
        "authenticity": authenticity_counts(project),
        "finance": finance_breakdown(project) if perms["can_manage"] else None,
        "finance_reason": None if perms["can_manage"] else "Finance charts are for the Admin and the project's PM.",
    }
