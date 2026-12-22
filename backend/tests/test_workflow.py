"""Module 6 - photo workflow, site review, progress roll-up, timeline, stage dates/delays,
notifications, Worker visibility, comparison viewer images.

The AI pipeline and authenticity checker are the same test stand-ins used for Modules 4-5
(they only exist in tests; the real ones are tested in ai/tests).
"""
from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from conftest import assert_error
from test_analysis import PNG_1PX, StubPipeline
from test_authenticity import StubChecker
from test_images import gps_exif, make_exif, make_image, site, tmp_uploads, upload  # noqa: F401 - fixtures

from app.extensions import db
from app.models import AreaStage, AuditLog, Notification, ProjectMember, SiteImage, User
from app.services import analysis_service, notification_service, project_service
from app.utils.time import site_today


class ViewerPipeline(StubPipeline):
    """Stand-in that also returns the Module 6 viewer images."""

    def run(self, previous_bytes, current_bytes, weights):
        out = super().run(previous_bytes, current_bytes, weights)
        return SimpleNamespace(**vars(out), aligned_previous_jpg=b"\xff\xd8aligned", segmentation_png=PNG_1PX,
                               overlay_size=(800, 600))


def run_jobs(pipeline=None, checker=None):
    pipeline = pipeline or StubPipeline()
    checker = checker or StubChecker()
    while analysis_service.process_next(pipeline, checker) is not None:
        pass


def user(role):
    return User.query.filter_by(role=role).order_by(User.id).first()


@pytest.fixture
def pair(client, site):  # noqa: F811
    return upload(client, site, current=make_image(), previous=make_image()).get_json()


def cur(pair):
    return pair["comparison"]["current_image"]["id"]


def workflow(client, site, image_id, who="eng"):  # noqa: F811
    return client.get(f"/api/images/{image_id}/workflow", headers=site["h"][who]).get_json()


def review(client, site, image_id, who="eng", **body):  # noqa: F811
    return client.post(f"/api/images/{image_id}/review", headers=site["h"][who], json=body)


def stage_of(site, name):  # noqa: F811
    return AreaStage.query.filter_by(area_id=site["aid"], stage=name).one()


# --------------------------------------------------------------- workflow ----

def test_steps_follow_the_jobs(client, site, pair):  # noqa: F811
    w = workflow(client, site, cur(pair))
    assert w["workflow"]["step"] == "ai_analysis"
    assert [s["key"] for s in w["workflow"]["steps"]] == ["uploaded", "ai_analysis", "authenticity", "site_review"]
    run_jobs()
    w = workflow(client, site, cur(pair))
    assert w["workflow"]["step"] == "site_review" and w["workflow"]["can_approve"] is True
    assert w["workflow"]["ai"]["state"] == "done" and w["workflow"]["ai"]["confidence"] == 0.82
    # the "previous" photo of the uploaded pair has no comparison of its own: AI not applicable, still reviewable
    prev = workflow(client, site, pair["comparison"]["previous_image"]["id"])
    assert prev["workflow"]["ai"]["state"] == "not_applicable" and prev["workflow"]["step"] == "site_review"


def test_ai_suggestion_is_a_prefill_not_a_change(client, site, pair):  # noqa: F811
    run_jobs()
    w = workflow(client, site, cur(pair))
    s = w["ai_suggestion"]
    assert s["available"] and s["stage"] == "plastering" and s["suggested_status"] == "in_progress"
    assert s["confidence"] == 0.82 and s["matches_declared_stage"] is False   # uploader said brickwork
    assert stage_of(site, "plastering").status == "not_started"                # nothing changed by itself


def test_low_confidence_suggestion_says_manual_verification(client, site, pair):  # noqa: F811
    run_jobs(StubPipeline(confidence=0.3))
    s = workflow(client, site, cur(pair))["ai_suggestion"]
    assert s["needs_manual_review"] is True and s["message"] == "Requires manual verification"


def test_failed_ai_does_not_block_review(client, site, pair):  # noqa: F811
    run_jobs(StubPipeline(fail=True))
    w = workflow(client, site, cur(pair))
    assert w["workflow"]["ai"]["state"] == "failed" and w["workflow"]["step"] == "site_review"
    assert w["ai_suggestion"]["available"] is False


def test_engineer_approves_and_updates_stage_with_audit_trail(client, site, pair):  # noqa: F811
    run_jobs()
    image_id = cur(pair)
    r = review(client, site, image_id, decision="approved", note="Looks right",
               stage_update={"stage": "plastering", "status": "in_progress"})
    assert r.status_code == 200, r.get_json()
    body = r.get_json()
    assert body["image"]["status"] == "approved" and body["workflow"]["step"] == "approved"
    assert body["stage"]["status"] == "in_progress" and body["stage"]["actual_start"] == site_today().isoformat()

    hist = workflow(client, site, image_id)["history"]
    actions = [e["action"] for e in hist]
    assert actions[0] == "image.uploaded"
    for a in ("analysis.completed", "authenticity.report_created", "image.approved", "stage.status_changed"):
        assert a in actions
    assert all(e["created_at"] for e in hist)
    change = next(e for e in hist if e["action"] == "stage.status_changed")
    assert change["actor"]["role"] == "site_engineer"
    assert change["details"]["via"] == "photo_review" and change["details"]["followed_ai_suggestion"] is True
    assert change["details"]["status_before"] == "not_started" and change["details"]["status_after"] == "in_progress"
    approved = next(e for e in hist if e["action"] == "image.approved")
    assert approved["details"]["via"] == "site_review" and approved["details"]["ai_suggestion"]["stage"] == "plastering"


def test_only_pm_or_admin_can_verify_through_review(client, site, pair):  # noqa: F811
    run_jobs()
    image_id = cur(pair)
    r = review(client, site, image_id, decision="approved", stage_update={"stage": "brickwork", "status": "verified"})
    assert_error(r, 403, "FORBIDDEN")
    db.session.expire_all()
    assert db.session.get(SiteImage, image_id).status != "approved"           # nothing half-applied
    r = review(client, site, image_id, who="pm", decision="approved",
               stage_update={"stage": "brickwork", "status": "verified"})
    assert r.status_code == 200 and r.get_json()["stage"]["status"] == "verified"


def test_reject_rules_and_uploader_notification(client, site, pair):  # noqa: F811
    run_jobs()
    image_id = cur(pair)
    assert_error(review(client, site, image_id, decision="rejected"), 422, "VALIDATION_ERROR")
    assert_error(review(client, site, image_id, decision="rejected", note="Wrong room",
                        stage_update={"stage": "plastering", "status": "in_progress"}), 422, "VALIDATION_ERROR")
    r = review(client, site, image_id, decision="rejected", note="Wrong room")
    assert r.get_json()["image"]["status"] == "flagged"
    assert_error(review(client, site, image_id, decision="approved"), 409, "ALREADY_REVIEWED")
    notes = client.get("/api/notifications", headers=site["h"]["worker"]).get_json()
    rejected = [n for n in notes["items"] if n["kind"] == "photo_rejected"]
    assert len(rejected) == 1 and "Wrong room" in rejected[0]["body"]


def test_approval_blocked_while_authenticity_review_pending(client, site, pair):  # noqa: F811
    run_jobs(checker=StubChecker(verdict="suspicious"))
    image_id = cur(pair)
    w = workflow(client, site, image_id)
    assert w["workflow"]["step"] == "authenticity_review" and w["workflow"]["can_approve"] is False
    assert_error(review(client, site, image_id, decision="approved"), 409, "AUTHENTICITY_REVIEW_PENDING")
    # a reviewer can still reject by eye
    assert review(client, site, image_id, decision="rejected", note="Edited").status_code == 200


def test_workers_cannot_review_and_outsiders_get_404(client, site, pair):  # noqa: F811
    run_jobs()
    assert_error(review(client, site, cur(pair), who="worker", decision="approved"), 403, "FORBIDDEN")
    assert_error(review(client, site, cur(pair), who="outsider", decision="approved"), 404)
    assert_error(client.get("/api/reviews/inbox", headers=site["h"]["worker"]), 403)


def test_inbox_lists_open_photos_by_step(client, site, pair):  # noqa: F811
    r = client.get("/api/reviews/inbox", headers=site["h"]["eng"]).get_json()
    assert r["total"] == 2 and r["counts_by_step"] == {"ai_analysis": 1, "authenticity_check": 1}
    run_jobs()
    r = client.get("/api/reviews/inbox?step=site_review", headers=site["h"]["eng"]).get_json()
    assert r["total"] == 2 and r["items"][0]["ai_suggestion"] is not None
    review(client, site, cur(pair), decision="approved")
    assert client.get("/api/reviews/inbox", headers=site["h"]["pm"]).get_json()["total"] == 1
    # the outsider engineer is not a member of this project
    assert client.get("/api/reviews/inbox", headers=site["h"]["outsider"]).get_json()["total"] == 0


# ---------------------------------------------------------- worker views ----

def test_workers_see_only_their_own_photos(client, site, make_user, headers_for):  # noqa: F811
    other = make_user(role="worker")
    db.session.add(ProjectMember(project_id=site["pid"], user_id=other.id, project_role="worker"))
    db.session.commit()
    mine = upload(client, site, current=make_image()).get_json()["images"][0]["id"]
    site["h"]["other"] = headers_for(other)
    theirs = upload(client, site, who="other", current=make_image(), previous=make_image()).get_json()
    their_id = theirs["comparison"]["current_image"]["id"]

    listed = client.get(f"/api/areas/{site['aid']}/images", headers=site["h"]["worker"]).get_json()
    assert [i["id"] for i in listed["items"]] == [mine]
    assert_error(client.get(f"/api/images/{their_id}", headers=site["h"]["worker"]), 404)
    assert_error(client.get(f"/api/images/{their_id}/file", headers=site["h"]["worker"]), 404)
    assert_error(client.get(f"/api/images/{their_id}/authenticity", headers=site["h"]["worker"]), 404)
    assert_error(client.get(f"/api/comparisons/{theirs['comparison']['id']}/analysis",
                            headers=site["h"]["worker"]), 404)
    assert client.get(f"/api/areas/{site['aid']}/comparisons", headers=site["h"]["worker"]).get_json()["items"] == []
    tl = client.get(f"/api/areas/{site['aid']}/timeline", headers=site["h"]["worker"]).get_json()
    assert [e["image"]["id"] for e in tl["items"] if e["type"] == "photo"] == [mine]
    subs = client.get("/api/me/submissions", headers=site["h"]["worker"]).get_json()
    assert [s["image"]["id"] for s in subs["items"]] == [mine]
    # engineers still see everything
    assert client.get(f"/api/areas/{site['aid']}/images", headers=site["h"]["eng"]).get_json()["total"] == 3


def test_worker_history_hides_which_checks_fired(client, site):  # noqa: F811
    image_id = upload(client, site, current=make_image()).get_json()["images"][0]["id"]
    run_jobs(checker=StubChecker(verdict="suspicious"))
    hist = workflow(client, site, image_id, who="worker")["history"]
    created = next(e for e in hist if e["action"] == "authenticity.report_created")
    assert "triggered" not in created["details"] and "score" not in created["details"]
    assert created["details"]["verdict"] == "suspicious"
    full = workflow(client, site, image_id, who="pm")["history"]
    assert "triggered" in next(e for e in full if e["action"] == "authenticity.report_created")["details"]
    assert workflow(client, site, image_id, who="worker")["ai_suggestion"] is None


def test_worker_baseline_does_not_reveal_other_photo(client, site, pair, make_user, headers_for):  # noqa: F811
    run_jobs()
    review(client, site, cur(pair), who="pm", decision="approved")
    other = client.get(f"/api/areas/{site['aid']}/baseline", headers=site["h"]["eng"]).get_json()
    assert other["image"]["id"] == cur(pair)
    # a different worker learns only that a baseline exists (stage and date), not whose photo or what it shows
    w2 = make_user(role="worker")
    db.session.add(ProjectMember(project_id=site["pid"], user_id=w2.id, project_role="worker"))
    db.session.commit()
    hidden = client.get(f"/api/areas/{site['aid']}/baseline", headers=headers_for(w2)).get_json()
    assert hidden["image"]["hidden"] is True and hidden["image"]["thumbnail_url"] is None
    assert hidden["image"]["id"] is None


# -------------------------------------------------------------- progress ----

def test_rollup_keeps_three_figures_apart(client, site):  # noqa: F811
    pm = site["h"]["pm"]
    aid2 = client.post(f"/api/projects/{site['pid']}/areas", headers=pm, json={"name": "Kitchen"}).get_json()["area"]["id"]
    for stage, status in (("excavation", "verified"), ("foundation", "completed"), ("rcc_structure", "in_progress")):
        client.patch(f"/api/areas/{site['aid']}/stages/{stage}", headers=pm, json={"status": status})
    r = client.get(f"/api/projects/{site['pid']}/progress", headers=site["h"]["worker"]).get_json()
    a1 = next(a for a in r["areas"] if a["id"] == site["aid"])
    assert a1["reported_percent"] == 25.0          # 5 + 10 + 20*0.5
    assert a1["verified_percent"] == 5.0           # only the verified excavation
    assert a1["ai_estimate"]["percent"] is None and a1["ai_estimate"]["reason"]
    assert r["project"]["reported_percent"] == 12.5 and r["project"]["verified_percent"] == 2.5
    ai = r["project"]["ai_estimate"]
    assert ai["percent"] is None and ai["areas_with_estimate"] == 0 and ai["message"] == "Requires manual verification"
    assert next(s for s in a1["stages"] if s["stage"] == "rcc_structure")["reported_contribution"] == 10.0
    assert aid2


def test_rollup_ai_estimate_uses_latest_non_rejected_photo(client, site, pair):  # noqa: F811
    pm = site["h"]["pm"]
    client.post(f"/api/projects/{site['pid']}/areas", headers=pm, json={"name": "Kitchen"})
    run_jobs()
    r = client.get(f"/api/projects/{site['pid']}/progress", headers=pm).get_json()
    a1 = next(a for a in r["areas"] if a["id"] == site["aid"])
    assert a1["ai_estimate"]["percent"] == 57.5 and a1["ai_estimate"]["confidence"] == 0.82
    ai = r["project"]["ai_estimate"]
    assert ai["percent"] == 57.5 and ai["areas_with_estimate"] == 1 and ai["area_count"] == 2
    assert ai["message"] == "Requires manual verification"            # one area has no estimate
    review(client, site, cur(pair), decision="rejected", note="Wrong room")
    r = client.get(f"/api/projects/{site['pid']}/progress", headers=pm).get_json()
    a1 = next(a for a in r["areas"] if a["id"] == site["aid"])
    assert a1["ai_estimate"]["percent"] is None                        # rejected photo no longer counts


def test_project_and_area_dicts_have_verified_percent(client, site):  # noqa: F811
    client.patch(f"/api/areas/{site['aid']}/stages/foundation", headers=site["h"]["pm"], json={"status": "verified"})
    p = client.get(f"/api/projects/{site['pid']}", headers=site["h"]["pm"]).get_json()["project"]
    assert p["verified_progress_percent"] == 10.0 and p["areas"][0]["verified_progress_percent"] == 10.0


# ----------------------------------------------------------- stage dates ----

def test_actual_dates_follow_status(client, site):  # noqa: F811
    url = f"/api/areas/{site['aid']}/stages/brickwork"
    today = site_today().isoformat()
    s = client.patch(url, headers=site["h"]["eng"], json={"status": "in_progress"}).get_json()["stage"]
    assert s["actual_start"] == today and s["actual_end"] is None
    s = client.patch(url, headers=site["h"]["eng"], json={"status": "completed"}).get_json()["stage"]
    assert s["actual_end"] == today
    s = client.patch(url, headers=site["h"]["eng"], json={"status": "in_progress"}).get_json()["stage"]
    assert s["actual_start"] == today and s["actual_end"] is None
    s = client.patch(url, headers=site["h"]["eng"], json={"status": "not_started"}).get_json()["stage"]
    assert s["actual_start"] is None
    log = AuditLog.query.filter_by(action="stage.status_changed").all()
    assert len(log) == 4 and log[0].area_id == site["aid"] and log[0].details["via"] == "stage_screen"


def test_stage_plan_rules(client, site):  # noqa: F811
    url = f"/api/areas/{site['aid']}/stages/brickwork/plan"
    assert_error(client.patch(url, headers=site["h"]["eng"], json={"planned_start": "2026-02-01"}), 403)
    assert_error(client.patch(url, headers=site["h"]["pm"],
                              json={"planned_start": "2026-03-01", "planned_end": "2026-02-01"}), 422)
    s = client.patch(url, headers=site["h"]["pm"],
                     json={"planned_start": "2026-02-01", "planned_end": "2026-02-20"}).get_json()["stage"]
    assert s["planned_start"] == "2026-02-01" and s["planned_end"] == "2026-02-20"
    assert AuditLog.query.filter_by(action="stage.plan_changed").count() == 1


@pytest.mark.parametrize("status,plan,actual_end,expected,days", [
    ("not_started", (None, None), None, "no_plan", None),
    ("not_started", (date(2026, 3, 10), date(2026, 3, 20)), None, "on_track", None),
    ("not_started", (date(2026, 3, 1), date(2026, 3, 20)), None, "late_start", 4),
    ("in_progress", (date(2026, 2, 1), date(2026, 3, 1)), None, "overdue", 4),
    ("in_progress", (date(2026, 3, 1), date(2026, 3, 20)), None, "on_track", None),
    ("completed", (date(2026, 2, 1), date(2026, 2, 20)), date(2026, 2, 23), "completed_late", 3),
    ("verified", (date(2026, 2, 1), date(2026, 2, 20)), date(2026, 2, 20), "completed_on_time", None),
    ("not_started", (None, date(2026, 3, 1)), None, "overdue", 4),
])
def test_delay_rules(status, plan, actual_end, expected, days):
    stage = AreaStage(stage="brickwork", status=status, planned_start=plan[0], planned_end=plan[1],
                      actual_end=actual_end)
    d = project_service.stage_delay(stage, today=date(2026, 3, 5))
    assert d["state"] == expected and d["days"] == days
    assert d["delayed"] == (expected in ("late_start", "overdue", "completed_late"))


# ---------------------------------------------------------- notifications ----

def test_upload_notifies_reviewers_not_the_uploader(client, site):  # noqa: F811
    upload(client, site, current=make_image())
    kinds = {r: [n["kind"] for n in client.get("/api/notifications", headers=site["h"][r]).get_json()["items"]]
             for r in ("worker", "eng", "pm", "admin", "outsider")}
    assert kinds["eng"] == ["upload_to_review"] and kinds["pm"] == ["upload_to_review"]
    assert kinds["worker"] == [] and kinds["admin"] == [] and kinds["outsider"] == []


def test_suspicious_verdict_notifies_pm_only(client, site):  # noqa: F811
    upload(client, site, current=make_image())
    run_jobs(checker=StubChecker(verdict="likely_manipulated"))
    pm = [n["kind"] for n in client.get("/api/notifications", headers=site["h"]["pm"]).get_json()["items"]]
    eng = [n["kind"] for n in client.get("/api/notifications", headers=site["h"]["eng"]).get_json()["items"]]
    assert "suspicious_image" in pm and "suspicious_image" not in eng


def test_admins_are_fallback_when_project_has_no_pm(client, site):  # noqa: F811
    ProjectMember.query.filter_by(project_id=site["pid"], project_role="project_manager").delete()
    db.session.commit()
    upload(client, site, current=make_image())
    run_jobs(checker=StubChecker(verdict="suspicious"))
    admin = [n["kind"] for n in client.get("/api/notifications", headers=site["h"]["admin"]).get_json()["items"]]
    assert admin == ["suspicious_image"]          # uploads still go to the engineer, not the admin


def test_delay_notifications_are_sent_once_and_rearm_on_plan_change(client, site):  # noqa: F811
    today = site_today()
    url = f"/api/areas/{site['aid']}/stages/foundation/plan"
    client.patch(url, headers=site["h"]["pm"], json={"planned_start": (today - timedelta(days=10)).isoformat(),
                                                     "planned_end": (today - timedelta(days=2)).isoformat()})
    first = notification_service.check_delays()
    assert first["delayed"] == 1 and first["notifications_created"] == 2      # PM + engineer
    assert notification_service.check_delays()["notifications_created"] == 0
    eng = client.get("/api/notifications", headers=site["h"]["eng"]).get_json()["items"]
    assert eng[0]["kind"] == "stage_delayed" and "Overdue by 2 days" in eng[0]["body"]
    client.patch(url, headers=site["h"]["pm"], json={"planned_start": (today - timedelta(days=10)).isoformat(),
                                                     "planned_end": (today - timedelta(days=1)).isoformat()})
    assert notification_service.check_delays()["notifications_created"] == 2
    # finishing the stage stops further notifications
    client.patch(f"/api/areas/{site['aid']}/stages/foundation", headers=site["h"]["eng"], json={"status": "completed"})
    client.patch(url, headers=site["h"]["pm"], json={"planned_start": None, "planned_end": (today - timedelta(days=3)).isoformat()})
    assert notification_service.check_delays()["notifications_created"] == 0
    delays = client.get(f"/api/projects/{site['pid']}/delays", headers=site["h"]["pm"]).get_json()
    assert delays["items"][0]["delay"]["state"] == "completed_late"


def test_check_delays_cli(app, client, site):  # noqa: F811
    today = site_today()
    client.patch(f"/api/areas/{site['aid']}/stages/excavation/plan", headers=site["h"]["pm"],
                 json={"planned_start": (today - timedelta(days=3)).isoformat()})
    out = app.test_cli_runner().invoke(args=["check-delays"])
    assert out.exit_code == 0 and "1 delayed" in out.output and "2 new notification(s)" in out.output


def test_read_unread_and_privacy(client, site):  # noqa: F811
    upload(client, site, current=make_image())
    upload(client, site, current=make_image())
    h = site["h"]["eng"]
    assert client.get("/api/notifications/unread-count", headers=h).get_json()["unread_count"] == 2
    first = client.get("/api/notifications", headers=h).get_json()["items"][0]
    assert client.post(f"/api/notifications/{first['id']}/read", headers=h).get_json()["notification"]["read"]
    assert client.get("/api/notifications?unread=true", headers=h).get_json()["total"] == 1
    assert_error(client.post(f"/api/notifications/{first['id']}/read", headers=site["h"]["pm"]), 404)
    assert client.post("/api/notifications/read-all", headers=h).get_json()["marked"] == 1
    assert client.get("/api/notifications/unread-count", headers=h).get_json()["unread_count"] == 0


def test_inactive_users_are_not_notified(client, site):  # noqa: F811
    eng = user("site_engineer")
    eng.is_active = False
    db.session.commit()
    upload(client, site, current=make_image())
    assert Notification.query.filter_by(user_id=eng.id).count() == 0


# ------------------------------------------------------- timeline / viewer ----

def test_timeline_orders_by_capture_time_and_includes_stage_changes(client, site):  # noqa: F811
    late = upload(client, site, current=make_image(exif=make_exif(when="2026:04:10 09:00:00"))).get_json()
    early = upload(client, site, current=make_image(exif=make_exif(when="2026:02:01 09:00:00")),
                   stage="excavation").get_json()
    no_exif = upload(client, site, current=make_image(exif=gps_exif())).get_json()
    client.patch(f"/api/areas/{site['aid']}/stages/excavation", headers=site["h"]["eng"], json={"status": "completed"})
    tl = client.get(f"/api/areas/{site['aid']}/timeline", headers=site["h"]["pm"]).get_json()
    photos = [e for e in tl["items"] if e["type"] == "photo"]
    assert [p["image"]["id"] for p in photos] == [early["images"][0]["id"], late["images"][0]["id"],
                                                 no_exif["images"][0]["id"]]
    assert photos[0]["when"] == "2026-02-01T09:00" and photos[0]["when_source"] == "captured"
    assert photos[2]["when_source"] == "uploaded"
    change = tl["items"][-1]
    assert change["type"] == "stage_change" and change["status_after"] == "completed" and change["actor"]
    for p in photos:
        assert {"workflow", "image"} <= set(p) and "authenticity" in p["workflow"]
    desc = client.get(f"/api/areas/{site['aid']}/timeline?order=desc", headers=site["h"]["pm"]).get_json()
    assert desc["items"][0]["type"] == "stage_change"


def test_viewer_images_are_saved_and_served(client, site, pair):  # noqa: F811
    run_jobs(ViewerPipeline())
    res = client.get(f"/api/comparisons/{pair['comparison']['id']}/analysis", headers=site["h"]["eng"]).get_json()
    result = res["result"]
    assert result["aligned_previous_url"] and result["segmentation_url"] and result["overlay_size"] == [800, 600]
    r = client.get(result["aligned_previous_url"], headers=site["h"]["eng"])
    assert r.status_code == 200 and r.mimetype == "image/jpeg" and r.data == b"\xff\xd8aligned"
    assert client.get(result["segmentation_url"], headers=site["h"]["eng"]).data == PNG_1PX


def test_results_without_viewer_images_say_so(client, site, pair):  # noqa: F811
    run_jobs(StubPipeline())                       # like a result analysed before Module 6
    result = client.get(f"/api/comparisons/{pair['comparison']['id']}/analysis",
                        headers=site["h"]["eng"]).get_json()["result"]
    assert result["aligned_previous_url"] is None and result["segmentation_url"] is None
    assert_error(client.get(f"/api/analysis/results/{result['id']}/segmentation", headers=site["h"]["eng"]),
                 404, "NOT_AVAILABLE")


def test_failed_analysis_leaves_no_viewer_files(client, site, pair, tmp_uploads):  # noqa: F811
    class Broken(ViewerPipeline):
        def run(self, *a):
            raise RuntimeError("boom")

    run_jobs(Broken())
    assert not list(tmp_uploads.rglob("*-aligned.jpg"))
    assert AuditLog.query.filter_by(action="analysis.failed").count() == 1
