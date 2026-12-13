"""Module 6 - the photo workflow: upload -> AI analysis -> authenticity check -> site review -> stage update.

The step a photo is at is worked out from existing rows (jobs, results, reports, image status),
never stored, so it can never disagree with them. Every step is written to the audit log by the
service that performs it; `history()` reads those entries back.

Site review (effective Site Engineer, PM or Admin)
--------------------------------------------------
* approve or reject (reject needs a reason; it flags the photo and notifies the uploader)
* approving is blocked while the photo's authenticity review (Admin/PM) is pending
* on approval the reviewer may update one stage's status. The AI suggestion is only a pre-fill:
  the AI never changes a stage by itself. Engineers can set up to `completed`; `verified` is
  Admin/PM only (Module 2 rule).
"""
from datetime import datetime

from flask import current_app

from ..errors import APIError, Conflict, Forbidden
from ..extensions import db
from ..models import AnalysisJob, AnalysisResult, AuditLog, Comparison, Project, ProjectMember, SiteArea, SiteImage, User
from ..models.project import STAGE_LABELS, STAGE_STATUSES, STAGES
from ..models.user import ROLE_ADMIN, ROLE_RANK, ROLE_SITE_ENGINEER
from ..utils.time import as_utc, iso_utc, site_timezone
from . import audit_service, authenticity_service, image_service, project_service

LOW_CONFIDENCE_MESSAGE = "Requires manual verification"
REVIEW_DECISIONS = ("approved", "rejected")

STEP_LABELS = {
    "ai_analysis": "Waiting for AI analysis",
    "authenticity_check": "Waiting for the authenticity check",
    "authenticity_review": "Waiting for authenticity review (Admin/PM)",
    "site_review": "Waiting for site review",
    "approved": "Approved",
    "rejected": "Rejected",
}

# ------------------------------------------------------------ AI state -----


def comparison_for(image: SiteImage) -> Comparison | None:
    """The comparison in which this photo is the *current* photo (latest one)."""
    return (Comparison.query.filter_by(current_image_id=image.id)
            .order_by(Comparison.created_at.desc(), Comparison.id.desc()).first())


def latest_result(comparison: Comparison | None) -> AnalysisResult | None:
    if comparison is None:
        return None
    return (AnalysisResult.query.filter_by(comparison_id=comparison.id)
            .order_by(AnalysisResult.id.desc()).first())


def ai_state(image: SiteImage) -> dict:
    comparison = comparison_for(image)
    if comparison is None:
        return {"state": "not_applicable", "comparison_id": None,
                "reason": "No earlier approved photo of this area to compare with."}
    job = (AnalysisJob.query.filter_by(kind="progress", comparison_id=comparison.id)
           .order_by(AnalysisJob.id.desc()).first())
    result = latest_result(comparison)
    out = {"comparison_id": comparison.id}
    if job is not None and job.status in ("queued", "running"):
        return {**out, "state": job.status}
    if result is not None:
        return {**out, "state": "done", "result_id": result.id, "detected_stage": result.detected_stage,
                "detected_stage_label": STAGE_LABELS.get(result.detected_stage),
                "confidence": result.confidence, "needs_manual_review": result.needs_manual_review,
                "message": LOW_CONFIDENCE_MESSAGE if result.needs_manual_review else "Confidence above threshold.",
                "progress_estimate": result.progress_estimate}
    if job is not None and job.status == "failed":
        return {**out, "state": "failed", "error": job.error}
    return {**out, "state": "not_run", "reason": "The analysis has not been started."}


def authenticity_state(image: SiteImage) -> dict:
    badge = authenticity_service.badge_for(image.id) or {}
    if badge.get("verdict") is None:
        state = badge.get("state", "not_checked")
        return {"state": state if state in ("queued", "running", "failed") else "not_checked", "badge": badge}
    if badge.get("review_status") == "pending":
        return {"state": "review_pending", "badge": badge}
    if badge.get("review_status") == "rejected":
        return {"state": "rejected", "badge": badge}
    return {"state": "done", "badge": badge}


def photo_step(image: SiteImage, ai: dict | None = None, auth: dict | None = None) -> dict:
    ai = ai or ai_state(image)
    auth = auth or authenticity_state(image)
    if image.status == "approved":
        step = "approved"
    elif image.status == "flagged":
        step = "rejected"
    elif auth["state"] == "review_pending":
        step = "authenticity_review"
    elif ai["state"] in ("queued", "running"):
        step = "ai_analysis"
    elif auth["state"] in ("queued", "running"):
        step = "authenticity_check"
    else:
        step = "site_review"   # failed or not-run checks do not block a person from reviewing by eye
    ai_label = {"done": "Done", "queued": "Queued", "running": "Running", "failed": "Failed",
                "not_applicable": "Not applicable (no earlier photo)", "not_run": "Not run"}[ai["state"]]
    auth_label = {"done": "Done", "queued": "Queued", "running": "Running", "failed": "Failed",
                  "not_checked": "Not checked", "review_pending": "Waiting for Admin/PM review",
                  "rejected": "Rejected"}[auth["state"]]
    review_label = {"approved": "Approved", "rejected": "Rejected"}.get(step, "Waiting")
    return {
        "step": step,
        "label": STEP_LABELS[step],
        "steps": [
            {"key": "uploaded", "label": "Uploaded", "state": "done"},
            {"key": "ai_analysis", "label": "AI analysis", "state": ai["state"], "state_label": ai_label},
            {"key": "authenticity", "label": "Authenticity check", "state": auth["state"], "state_label": auth_label},
            {"key": "site_review", "label": "Site review", "state": step if step in ("approved", "rejected")
             else "waiting", "state_label": review_label},
        ],
        "ai": ai,
        "authenticity": auth["badge"],
        "can_approve": auth["state"] != "review_pending",
    }


# ---------------------------------------------------------- suggestion -----


def ai_suggestion(image: SiteImage, ai: dict | None = None) -> dict:
    """What the AI suggests for the stage update. A pre-fill only; a person confirms it."""
    ai = ai or ai_state(image)
    if ai["state"] != "done":
        return {"available": False, "reason": {
            "not_applicable": "No AI analysis: there was no earlier approved photo to compare with.",
            "failed": "The AI analysis failed.",
        }.get(ai["state"], "The AI analysis is not finished.")}
    if not ai.get("detected_stage"):
        return {"available": False, "reason": "The AI did not recognise a construction stage in this photo.",
                "confidence": ai.get("confidence")}
    stage = next(s for s in image.area.stages if s.stage == ai["detected_stage"])
    suggested = "in_progress" if stage.status == "not_started" else None
    return {
        "available": True,
        "stage": stage.stage,
        "stage_label": STAGE_LABELS[stage.stage],
        "current_status": stage.status,
        "suggested_status": suggested,
        "explanation": (f"The AI sees {STAGE_LABELS[stage.stage]} work; that stage is not started yet, so it "
                        f"suggests 'in progress'." if suggested else
                        f"The AI sees {STAGE_LABELS[stage.stage]} work; the stage is already '{stage.status}', "
                        f"so it suggests no change."),
        "confidence": ai["confidence"],
        "needs_manual_review": ai["needs_manual_review"],
        "message": ai["message"],
        "declared_stage": image.stage,
        "matches_declared_stage": image.stage == stage.stage,
        "result_id": ai["result_id"],
    }


# --------------------------------------------------------------- review -----


def review_photo(user: User, image: SiteImage, perms: dict, decision: str, note: str | None,
                 stage_update: dict | None) -> dict:
    if not perms["can_update_stages"]:
        raise Forbidden("Only a Site Engineer, Project Manager or Admin can review photos.")
    if decision not in REVIEW_DECISIONS:
        raise APIError("Invalid input data.", code="VALIDATION_ERROR", status=422,
                       details={"decision": [f"Must be one of: {', '.join(REVIEW_DECISIONS)}."]})
    note = (note or "").strip() or None
    if decision == "rejected" and not note:
        raise APIError("Invalid input data.", code="VALIDATION_ERROR", status=422,
                       details={"note": ["Please give the reason for rejecting the photo."]})
    if image.status in ("approved", "flagged"):
        raise Conflict(f"This photo was already {'approved' if image.status == 'approved' else 'rejected'}.",
                       code="ALREADY_REVIEWED", details={"status": image.status})
    if decision == "rejected" and stage_update:
        raise APIError("Invalid input data.", code="VALIDATION_ERROR", status=422,
                       details={"stage_update": ["A rejected photo cannot update a stage."]})
    if stage_update:
        if stage_update.get("stage") not in STAGES or stage_update.get("status") not in STAGE_STATUSES:
            raise APIError("Invalid input data.", code="VALIDATION_ERROR", status=422,
                           details={"stage_update": [f"stage must be one of {', '.join(STAGES)}; status one of "
                                                     f"{', '.join(STAGE_STATUSES)}."]})

    ai = ai_state(image)
    suggestion = ai_suggestion(image, ai)
    image_service.apply_review(user, image, "approved" if decision == "approved" else "flagged", note,
                               via="site_review", ai_suggestion=_suggestion_summary(suggestion))
    stage = None
    if stage_update:
        stage = project_service.apply_stage_status(
            user, image.area, perms, stage_update["stage"], stage_update["status"], via="photo_review",
            image_id=image.id, followed_ai_suggestion=bool(
                suggestion.get("available") and suggestion["stage"] == stage_update["stage"]
                and suggestion["suggested_status"] == stage_update["status"]),
            ai_suggestion=_suggestion_summary(suggestion))
    db.session.commit()
    return {"image": image_service.image_to_dict(image, detail=True),
            "stage": project_service.stage_to_dict(stage) if stage else None,
            "workflow": photo_step(image)}


def _suggestion_summary(s: dict) -> dict | None:
    if not s.get("available"):
        return None
    return {"stage": s["stage"], "suggested_status": s["suggested_status"], "confidence": s["confidence"],
            "needs_manual_review": s["needs_manual_review"]}


# --------------------------------------------------------- lists / views -----


def _compact_image(image: SiteImage) -> dict:
    return {
        "id": image.id, "project_id": image.project_id, "area_id": image.area_id,
        "area_name": image.area.name, "stage": image.stage, "stage_label": STAGE_LABELS[image.stage],
        "status": image.status, "status_note": image.status_note,
        "uploaded_by": {"id": image.uploader.id, "name": image.uploader.name} if image.uploader else None,
        "uploaded_at": iso_utc(image.uploaded_at),
        "captured_at": image.captured_at.isoformat() if image.captured_at else None,
        "thumbnail_url": f"/api/images/{image.id}/thumbnail", "file_url": f"/api/images/{image.id}/file",
    }


def item(image: SiteImage, with_suggestion: bool = False) -> dict:
    ai = ai_state(image)
    data = {"image": _compact_image(image), "workflow": photo_step(image, ai=ai),
            "project": {"id": image.project_id, "name": image.area.project.name}}
    if with_suggestion:
        data["ai_suggestion"] = ai_suggestion(image, ai)
    return data


def reviewable_project_ids(user: User) -> list[int] | None:
    """Projects where the user can review photos (effective Site Engineer+). None = all (Admin)."""
    if user.role == ROLE_ADMIN:
        return None
    rows = ProjectMember.query.filter_by(user_id=user.id).all()
    return [m.project_id for m in rows
            if ROLE_RANK[min(user.role, m.project_role, key=lambda r: ROLE_RANK[r])] >= ROLE_RANK[ROLE_SITE_ENGINEER]]


def inbox(user: User, project_id: int | None, step: str | None, page: int, per_page: int) -> dict:
    """Photos not yet approved or rejected, in projects the user reviews. Oldest first."""
    query = (SiteImage.query.join(Project, Project.id == SiteImage.project_id)
             .filter(SiteImage.status.in_(("pending_analysis", "analysed")), Project.status != "cancelled"))
    ids = reviewable_project_ids(user)
    if ids is not None:
        query = query.filter(SiteImage.project_id.in_(ids or [-1]))
    if project_id:
        query = query.filter(SiteImage.project_id == project_id)
    images = query.order_by(SiteImage.uploaded_at.asc(), SiteImage.id.asc()).all()
    items = [item(img, with_suggestion=True) for img in images]
    counts = {}
    for it in items:
        counts[it["workflow"]["step"]] = counts.get(it["workflow"]["step"], 0) + 1
    if step:
        items = [it for it in items if it["workflow"]["step"] == step]
    total = len(items)
    start = (page - 1) * per_page
    return {"items": items[start:start + per_page], "page": page, "per_page": per_page, "total": total,
            "pages": max(1, -(-total // per_page)), "counts_by_step": counts}


def submissions_query(user: User):
    return (SiteImage.query.join(Project, Project.id == SiteImage.project_id)
            .filter(SiteImage.uploaded_by == user.id)
            .order_by(SiteImage.uploaded_at.desc(), SiteImage.id.desc()))


def _local_naive(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return as_utc(dt).astimezone(site_timezone()).replace(tzinfo=None)


def timeline(user: User, area: SiteArea, perms: dict, newest_first: bool = False) -> dict:
    """Photos of the area in date order (capture time from EXIF, else upload time) with stage changes."""
    query = SiteImage.query.filter_by(area_id=area.id)
    if project_service.is_worker(perms):
        query = query.filter(SiteImage.uploaded_by == user.id)
    entries = []
    for img in query.all():
        when = img.captured_at or _local_naive(img.uploaded_at)
        it = item(img)
        it.update({"type": "photo", "when": when.isoformat(timespec="minutes"),
                   "when_source": "captured" if img.captured_at else "uploaded"})
        entries.append(it)
    for e in (AuditLog.query.filter(AuditLog.area_id == area.id, AuditLog.action == "stage.status_changed")
              .order_by(AuditLog.id).all()):
        d = e.details or {}
        entries.append({
            "type": "stage_change", "when": _local_naive(e.created_at).isoformat(timespec="minutes"),
            "when_source": "event", "stage": d.get("stage"), "stage_label": STAGE_LABELS.get(d.get("stage")),
            "status_before": d.get("status_before"), "status_after": d.get("status_after"),
            "via": d.get("via"), "image_id": e.image_id,
            "actor": e.actor.name if e.actor else "System",
        })
    entries.sort(key=lambda x: (x["when"], 0 if x["type"] == "photo" else 1), reverse=newest_first)
    return {"area": {"id": area.id, "name": area.name, "project_id": area.project_id},
            "times": "Photo times are the camera's capture time (EXIF) when present, otherwise the upload time "
                     f"in site time (UTC{current_app.config.get('SITE_UTC_OFFSET', '+05:30')}).",
            "items": entries}


HIDDEN_FOR_WORKERS = ("triggered", "score")


def history(image: SiteImage, perms: dict) -> list[dict]:
    entries = AuditLog.query.filter(AuditLog.image_id == image.id).order_by(AuditLog.created_at, AuditLog.id).all()
    out = [audit_service.to_dict(e) for e in entries]
    if project_service.is_worker(perms):
        for e in out:
            e["details"] = {k: v for k, v in (e["details"] or {}).items() if k not in HIDDEN_FOR_WORKERS}
    return out
