"""Module 5 - authenticity jobs, reports, review queue, permissions and audit log.

Most tests use a stand-in checker (tests only) so the queue/review logic is tested
without ML models. The last tests run the REAL forensic checks (with a stand-in only
for the AI-image detector) on deliberately edited uploads.
"""
import io
from types import SimpleNamespace

import pytest
from conftest import assert_error
from PIL import Image
from test_images import gps_exif, make_exif, make_image, site, tmp_uploads, upload  # noqa: F401 - fixtures

from app.extensions import db
from app.models import AnalysisJob, AuditLog, AuthenticityReport, ProjectMember, SiteImage
from app.services import analysis_service

PNG_1PX = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
           b"\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82")


class StubChecker:
    """Test stand-in for the authenticity checker; records the context it was given."""

    def __init__(self, verdict="authentic", fail=False):
        self.verdict, self.fail, self.contexts = verdict, fail, []

    def run(self, data, ctx):
        self.contexts.append(ctx)
        if self.fail:
            raise RuntimeError("checker exploded")
        review = self.verdict != "authentic"
        sig = {"key": "editing_software", "family": "metadata", "label": "Editing software tag",
               "status": "triggered" if review else "clear", "weight": 0.5, "strength": 1.0 if review else 0.0,
               "strong": False, "explanation": "test", "evidence": {}}
        return SimpleNamespace(
            score=0.5 if review else 1.0, verdict=self.verdict, coverage=1.0, needs_review=review,
            signals=[sig], summary={"suspicion": 0.5 if review else 0.0, "triggered": [sig["key"]] if review else [],
                                    "families_triggered": [], "decisive_signals": []},
            metadata={"software": "test"}, timings={}, ela_png=PNG_1PX, copymove_png=None, phash="0123456789abcdef",
            model_versions={"pipeline": "test", "ai_detector": {"model": "test/stub", "revision": "test"}})


def process_all(checker):
    jobs = []
    while (job := analysis_service.process_next(None, checker)) is not None:
        jobs.append(job)
    return jobs


@pytest.fixture
def pair(client, site):  # noqa: F811
    return upload(client, site, current=make_image(), previous=make_image()).get_json()


def current_id(pair):
    return pair["comparison"]["current_image"]["id"]


# ------------------------------------------------------------------ queue ----

def test_every_uploaded_image_gets_an_authenticity_job(pair):
    jobs = pair["authenticity_jobs"]
    assert len(jobs) == 2 and {j["kind"] for j in jobs} == {"authenticity"}
    assert {j["image_id"] for j in jobs} == {i["id"] for i in pair["images"]}
    assert all(i["authenticity"]["state"] == "queued" for i in pair["images"])


def test_auto_authenticity_can_be_disabled(app, client, site):  # noqa: F811
    app.config["AI_AUTO_AUTHENTICITY"] = False
    assert upload(client, site, current=make_image()).get_json()["authenticity_jobs"] == []


def test_authentic_report_needs_no_review(client, site, pair, tmp_uploads):  # noqa: F811
    jobs = process_all(StubChecker("authentic"))
    assert [j.status for j in jobs] == ["completed", "completed"]
    body = client.get(f"/api/images/{current_id(pair)}/authenticity", headers=site["h"]["eng"]).get_json()
    r = body["report"]
    assert r["verdict"] == "authentic" and r["review_status"] == "not_required" and not r["needs_review"]
    assert r["signals"][0]["key"] == "editing_software" and r["ela_url"]
    assert (tmp_uploads / AuthenticityReport.query.first().ela_path).read_bytes() == PNG_1PX
    assert db.session.get(SiteImage, current_id(pair)).phash == "0123456789abcdef"
    entry = AuditLog.query.filter_by(action="authenticity.report_created").first()
    assert entry.actor_id is None and entry.details["verdict"] == "authentic"


def test_context_has_pair_role_and_site(client, site, pair):  # noqa: F811
    client.patch(f"/api/projects/{site['pid']}", headers=site["h"]["admin"],
                 json={"latitude": 18.52, "longitude": 73.86, "site_radius_m": 300})
    checker = StubChecker()
    process_all(checker)
    prev_ctx, cur_ctx = checker.contexts
    assert prev_ctx.pair_role == "previous" and cur_ctx.pair_role == "current"
    assert cur_ctx.site_latitude == 18.52 and cur_ctx.site_radius_m == 300
    assert [r.image_id for r in cur_ctx.references] == [pair["images"][0]["id"]]   # only OLDER photos


def test_failed_check_stores_no_report(client, site, pair):  # noqa: F811
    jobs = process_all(StubChecker(fail=True))
    assert all(j.status == "failed" and "checker exploded" in j.error for j in jobs)
    assert AuthenticityReport.query.count() == 0
    body = client.get(f"/api/images/{current_id(pair)}/authenticity", headers=site["h"]["pm"]).get_json()
    assert body["report"] is None and body["job"]["status"] == "failed"


# ----------------------------------------------------------- review queue ----

def test_suspicious_photo_goes_to_review_queue(client, site, pair):  # noqa: F811
    process_all(StubChecker("suspicious"))
    q = client.get("/api/authenticity/review-queue", headers=site["h"]["pm"]).get_json()
    assert q["total"] == 2
    item = q["items"][0]
    assert item["report"]["review_status"] == "pending" and item["image"]["thumbnail_url"]
    assert item["report"]["message"] == "Requires manual verification"
    assert client.get("/api/authenticity/review-queue?verdict=likely_manipulated",
                      headers=site["h"]["admin"]).get_json()["total"] == 0
    assert_error(client.get("/api/authenticity/review-queue", headers=site["h"]["eng"]), 403)
    assert_error(client.get("/api/authenticity/review-queue?verdict=bad", headers=site["h"]["pm"]), 422)


def test_queue_only_shows_managed_projects(client, site, pair, make_user, headers_for):  # noqa: F811
    process_all(StubChecker("suspicious"))
    other_pm = make_user(role="project_manager")
    assert client.get("/api/authenticity/review-queue", headers=headers_for(other_pm)).get_json()["total"] == 0
    assert_error(client.get(f"/api/authenticity/review-queue?project_id={site['pid']}",
                            headers=headers_for(other_pm)), 404)


def test_workers_see_verdict_only(client, site, pair):  # noqa: F811
    process_all(StubChecker("suspicious"))
    r = client.get(f"/api/images/{current_id(pair)}/authenticity", headers=site["h"]["worker"]).get_json()["report"]
    assert r["verdict"] == "suspicious" and r["details_hidden"] and "signals" not in r and "score" not in r
    assert_error(client.get(f"/api/authenticity/reports/{r['id']}/ela", headers=site["h"]["worker"]), 403)
    full = client.get(f"/api/authenticity/reports/{r['id']}", headers=site["h"]["eng"]).get_json()["report"]
    assert full["signals"] and full["score"] == 0.5
    png = client.get(full["ela_url"], headers=site["h"]["eng"])
    assert png.status_code == 200 and png.mimetype == "image/png"
    assert_error(client.get(f"/api/authenticity/reports/{r['id']}/copy-move", headers=site["h"]["eng"]), 404)


def test_approval_blocked_until_authenticity_review(client, site, pair):  # noqa: F811
    process_all(StubChecker("suspicious"))
    img = current_id(pair)
    assert_error(client.patch(f"/api/images/{img}/status", headers=site["h"]["pm"], json={"status": "approved"}),
                 409, "AUTHENTICITY_REVIEW_PENDING")
    report_id = AuthenticityReport.query.filter_by(image_id=img).one().id
    assert_error(client.post(f"/api/authenticity/reports/{report_id}/review", headers=site["h"]["eng"],
                             json={"decision": "approved"}), 403)
    res = client.post(f"/api/authenticity/reports/{report_id}/review", headers=site["h"]["pm"],
                      json={"decision": "approved", "note": "Checked on site visit."})
    assert res.status_code == 200 and res.get_json()["report"]["review_status"] == "approved"
    assert client.patch(f"/api/images/{img}/status", headers=site["h"]["pm"],
                        json={"status": "approved"}).status_code == 200
    assert_error(client.post(f"/api/authenticity/reports/{report_id}/review", headers=site["h"]["pm"],
                             json={"decision": "rejected", "note": "x"}), 409, "NOT_PENDING_REVIEW")


def test_reject_needs_note_and_flags_image(client, site, pair):  # noqa: F811
    process_all(StubChecker("likely_manipulated"))
    img = current_id(pair)
    rid = AuthenticityReport.query.filter_by(image_id=img).one().id
    assert_error(client.post(f"/api/authenticity/reports/{rid}/review", headers=site["h"]["pm"],
                             json={"decision": "rejected"}), 422)
    assert_error(client.post(f"/api/authenticity/reports/{rid}/review", headers=site["h"]["pm"],
                             json={"decision": "maybe", "note": "x"}), 422)
    client.post(f"/api/authenticity/reports/{rid}/review", headers=site["h"]["pm"],
                json={"decision": "rejected", "note": "Same photo as last month."})
    image = db.session.get(SiteImage, img)
    assert image.status == "flagged" and "Same photo as last month." in image.status_note
    entry = AuditLog.query.filter_by(action="authenticity.review_rejected").one()
    assert entry.details["image_status_after"] == "flagged" and entry.actor_id is not None


def test_rejected_photo_marks_progress_result(client, site, pair):  # noqa: F811
    from test_analysis import StubPipeline

    analysis_service.process_next(StubPipeline(), None)
    process_all(StubChecker("suspicious"))
    rid = AuthenticityReport.query.filter_by(image_id=current_id(pair)).one().id
    client.post(f"/api/authenticity/reports/{rid}/review", headers=site["h"]["admin"],
                json={"decision": "rejected", "note": "Edited."})
    r = client.get(f"/api/comparisons/{pair['comparison']['id']}/analysis",
                   headers=site["h"]["pm"]).get_json()["result"]
    assert r["photo_authenticity"]["current"]["review_status"] == "rejected"
    assert r["warnings"] and "current photo was rejected" in r["warnings"][0]


def test_rerun_supersedes_pending_report(client, site, pair):  # noqa: F811
    process_all(StubChecker("suspicious"))
    img = current_id(pair)
    assert_error(client.post(f"/api/images/{img}/authenticity", headers=site["h"]["worker"]), 403)
    res = client.post(f"/api/images/{img}/authenticity", headers=site["h"]["eng"])
    assert res.status_code == 202 and res.get_json()["created"]
    assert client.post(f"/api/images/{img}/authenticity", headers=site["h"]["eng"]).get_json()["created"] is False
    process_all(StubChecker("authentic"))
    states = [r.review_status for r in AuthenticityReport.query.filter_by(image_id=img).order_by(AuthenticityReport.id)]
    assert states == ["superseded", "not_required"]
    assert client.patch(f"/api/images/{img}/status", headers=site["h"]["pm"],
                        json={"status": "approved"}).status_code == 200


def test_outsiders_get_404(client, site, pair):  # noqa: F811
    process_all(StubChecker("suspicious"))
    img = current_id(pair)
    rid = AuthenticityReport.query.filter_by(image_id=img).one().id
    h = site["h"]["outsider"]
    for res in (client.get(f"/api/images/{img}/authenticity", headers=h),
                client.post(f"/api/images/{img}/authenticity", headers=h),
                client.get(f"/api/authenticity/reports/{rid}", headers=h),
                client.get(f"/api/authenticity/reports/{rid}/ela", headers=h),
                client.post(f"/api/authenticity/reports/{rid}/review", headers=h, json={"decision": "approved"})):
        assert_error(res, 404)


# -------------------------------------------------------------- audit log ----

def test_audit_log_endpoints_and_immutability(client, site, pair):  # noqa: F811
    process_all(StubChecker("suspicious"))
    img = current_id(pair)
    client.post(f"/api/images/{img}/authenticity", headers=site["h"]["eng"])
    client.patch(f"/api/images/{pair['images'][0]['id']}/status", headers=site["h"]["pm"],
                 json={"status": "flagged", "note": "blurry"})
    log = client.get(f"/api/projects/{site['pid']}/audit-log", headers=site["h"]["pm"]).get_json()
    actions = [e["action"] for e in log["items"]]
    assert actions[:2] == ["image.flagged", "authenticity.check_requested"]
    assert actions.count("authenticity.report_created") == 2
    assert log["items"][-1]["action"] == "image.uploaded"          # Module 6: uploads are logged too
    created = [e for e in log["items"] if e["action"] == "authenticity.report_created"]
    assert all(e["actor"]["name"] == "System (AI worker)" for e in created)
    filtered = client.get(f"/api/projects/{site['pid']}/audit-log?action=image.", headers=site["h"]["pm"]).get_json()
    assert [e["action"] for e in filtered["items"]] == ["image.flagged", "image.uploaded", "image.uploaded"]
    assert_error(client.get(f"/api/projects/{site['pid']}/audit-log", headers=site["h"]["eng"]), 403)
    assert_error(client.get("/api/audit-log", headers=site["h"]["pm"]), 403)
    assert client.get("/api/audit-log", headers=site["h"]["admin"]).get_json()["total"] == len(actions)

    entry = AuditLog.query.first()
    entry.action = "tampered"
    with pytest.raises(RuntimeError, match="cannot be changed"):
        db.session.commit()
    db.session.rollback()
    with pytest.raises(RuntimeError, match="cannot be deleted"):
        db.session.delete(AuditLog.query.first())
        db.session.commit()
    db.session.rollback()


# ---------------------------------------------------------- project coords ----

def test_project_coordinates_validation(client, site):  # noqa: F811
    url, h = f"/api/projects/{site['pid']}", site["h"]["admin"]
    assert_error(client.patch(url, headers=h, json={"latitude": 18.5}), 422)
    assert_error(client.patch(url, headers=h, json={"latitude": 95, "longitude": 73}), 422)
    assert_error(client.patch(url, headers=h, json={"site_radius_m": 10}), 422)
    p = client.patch(url, headers=h, json={"latitude": 18.5204, "longitude": 73.8567}).get_json()["project"]
    assert p["latitude"] == 18.5204 and p["site_radius_m"] == 500
    p = client.patch(url, headers=h, json={"latitude": None, "longitude": None}).get_json()["project"]
    assert p["latitude"] is None


# ------------------------------------------- real checks on edited uploads ----

def fresh_exif():
    """EXIF captured a moment ago (the shared make_exif() date is months old, which is itself a signal)."""
    from datetime import datetime, timezone

    return make_exif(when=datetime.now(timezone.utc).strftime("%Y:%m:%d %H:%M:%S"))


def _photo(seed, exif=None, size=(1024, 768)) -> bytes:
    np = pytest.importorskip("numpy")
    rng = np.random.default_rng(seed)
    base = rng.integers(60, 200, (size[1] // 16, size[0] // 16, 3)).astype(np.uint8)
    img = np.asarray(Image.fromarray(base).resize(size, Image.BICUBIC), np.float32)
    img = np.clip(img + rng.normal(0, 4, img.shape), 0, 255).astype(np.uint8)
    out = io.BytesIO()
    if exif is None:
        exif = gps_exif()                      # site photos must carry GPS
    Image.fromarray(img).save(out, "JPEG", quality=92, **({"exif": exif} if exif is not False else {}))
    return out.getvalue()


@pytest.fixture
def real_checker():
    pytest.importorskip("vastunetra_ai.authenticity")
    from vastunetra_ai.authenticity import AuthenticityChecker
    from vastunetra_ai.authenticity.ai_detect import AIImageDetector

    class LowDetector(AIImageDetector):   # stand-in ONLY for the neural detector
        model_id, revision = "test/stub-detector", "test"

        def fake_probability(self, rgb):
            return 0.05

    return AuthenticityChecker(LowDetector())


def test_real_checks_catch_a_resaved_copy_of_an_older_photo(client, site, real_checker):  # noqa: F811
    original = _photo(1, exif=fresh_exif())
    upload(client, site, current=original)
    process_all(real_checker)
    first = AuthenticityReport.query.one()
    assert first.verdict == "authentic", [s["key"] for s in first.signals_json if s["status"] == "triggered"]

    copy = io.BytesIO()
    Image.open(io.BytesIO(original)).resize((900, 675)).save(copy, "JPEG", quality=80, exif=fresh_exif())
    res = upload(client, site, current=copy.getvalue())
    assert res.status_code == 201                    # different bytes, so SHA-256 does not catch it
    process_all(real_checker)
    report = AuthenticityReport.query.order_by(AuthenticityReport.id.desc()).first()
    reuse = next(s for s in report.signals_json if s["key"] == "reuse")
    assert reuse["status"] == "triggered" and reuse["evidence"]["match"]["image_id"] == first.image_id
    assert report.verdict == "likely_manipulated" and report.review_status == "pending"


def test_real_checks_flag_gps_far_from_site(client, site, real_checker):  # noqa: F811
    client.patch(f"/api/projects/{site['pid']}", headers=site["h"]["admin"],
                 json={"latitude": 19.076, "longitude": 72.8777})       # site in Mumbai; photo GPS is in Pune (~120 km)
    upload(client, site, current=_photo(2, exif=fresh_exif()))
    process_all(real_checker)
    report = AuthenticityReport.query.one()
    gps = next(s for s in report.signals_json if s["key"] == "gps_far_from_site")
    assert gps["status"] == "triggered" and gps["evidence"]["distance_m"] > 50_000
    assert report.verdict == "suspicious"


def test_member_roles_unchanged(client, site):  # noqa: F811
    assert ProjectMember.query.count() == 3 and AnalysisJob.query.count() == 0
