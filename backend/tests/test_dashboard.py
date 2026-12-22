"""Home dashboard and demo seed (demo phase)."""
import shutil
from pathlib import Path

import pytest
from conftest import assert_error
from test_authenticity import StubChecker
from test_images import make_image, site, tmp_uploads, upload  # noqa: F401 - fixtures
from test_workflow import run_jobs

from app.extensions import db
from app.models import AnalysisResult, AuditLog, AuthenticityReport, Comparison, Project, SiteImage, User
from app.services import demo_seed

DEMO_PHOTOS = Path(__file__).resolve().parents[2] / "demo_photos"


def dash(client, site, who):  # noqa: F811
    r = client.get("/api/dashboard", headers=site["h"][who])
    assert r.status_code == 200, r.get_json()
    return r.get_json()


def test_needs_login(client):
    assert_error(client.get("/api/dashboard"), 401)


def test_empty_figures_are_null_not_zero(client, site):  # noqa: F811
    d = dash(client, site, "pm")
    assert d["projects"]["total"] == 1
    assert d["projects"]["active"] == (1 if db.session.get(Project, site["pid"]).status == "active" else 0)
    card = d["projects"]["items"][0]
    assert card["ai_estimate"]["percent"] is None                     # no analysed photo: unknown, not 0
    assert card["ai_estimate"]["message"] == "Requires manual verification"
    assert card["verified_percent"] == 0.0                              # a real figure: nothing verified yet
    assert d["review_queue"]["total"] == 0 and d["flagged_images"]["total"] == 0
    assert d["authenticity_queue"]["total"] == 0


def test_figures_follow_real_rows(client, site):  # noqa: F811
    upload(client, site, current=make_image(), previous=make_image())
    run_jobs(checker=StubChecker(verdict="suspicious"))
    d = dash(client, site, "pm")
    card = d["projects"]["items"][0]
    result = AnalysisResult.query.one()
    assert card["ai_estimate"]["percent"] == pytest.approx(float(result.progress_estimate), abs=0.1)
    assert card["ai_estimate"]["areas_with_estimate"] == 1
    assert d["review_queue"]["total"] == 2
    assert d["review_queue"]["counts_by_step"] == {"authenticity_review": 2}
    assert d["authenticity_queue"]["total"] == 2
    assert d["authenticity_queue"]["by_verdict"] == {"suspicious": 2}
    assert [a["action"] for a in d["recent_activity"]][:1] == ["authenticity.report_created"]

    # a rejected photo shows up as flagged
    report = AuthenticityReport.query.order_by(AuthenticityReport.id.desc()).first()
    client.post(f"/api/authenticity/reports/{report.id}/review", headers=site["h"]["pm"],
                json={"decision": "rejected", "note": "Old photo"})
    d = dash(client, site, "pm")
    assert d["flagged_images"]["total"] == 1
    assert d["flagged_images"]["recent"][0]["image"]["id"] == report.image_id
    assert d["authenticity_queue"]["total"] == 1


def test_role_views(client, site):  # noqa: F811
    upload(client, site, current=make_image(), previous=make_image())
    eng = dash(client, site, "eng")
    assert eng["review_queue"]["total"] == 2
    assert eng["authenticity_queue"] is None and eng["recent_activity"] is None

    outsider = dash(client, site, "outsider")                            # engineer, not a member
    assert outsider["projects"]["total"] == 0
    assert outsider["review_queue"]["total"] == 0

    worker = dash(client, site, "worker")
    assert "projects" not in worker                                      # simple worker view
    assert worker["my_photos"]["total"] == 2 and worker["my_photos"]["waiting"] == 2

    admin = dash(client, site, "admin")
    assert admin["projects"]["total"] == 1 and admin["authenticity_queue"]["total"] == 0


def test_worker_sees_only_own_photos(client, site, make_user, headers_for):  # noqa: F811
    upload(client, site, current=make_image(), who="eng")
    assert dash(client, site, "worker")["my_photos"]["total"] == 0


def test_cancelled_projects_are_not_counted(client, site):  # noqa: F811
    db.session.get(Project, site["pid"]).status = "cancelled"
    db.session.commit()
    assert dash(client, site, "pm")["projects"]["total"] == 0


# ---------------------------------------------------------------- seed ----

@pytest.fixture
def photos(tmp_path):
    folder = tmp_path / "photos"
    folder.mkdir()
    for _, prev, _, cur, _ in demo_seed.PAIRS:
        for name in (prev, cur):
            (folder / name).write_bytes(make_image(size=(1024, 768)))
    return folder


def test_seed_creates_demo_without_ai_results(app, photos):
    summary = demo_seed.seed_demo(photos, "Demo-pass-123")
    project = db.session.get(Project, summary["project_id"])
    assert project.name == demo_seed.PROJECT_NAME and len(project.areas) == 4
    assert {u.email for u in User.query.filter(User.email.like("%@demo.vastunetra.test"))} == set(summary["users"])
    assert SiteImage.query.count() == 4 and Comparison.query.count() == 2
    assert AnalysisResult.query.count() == 0 and AuthenticityReport.query.count() == 0   # AI only via the worker
    assert all(img.status == "pending_analysis" for img in SiteImage.query)
    setups = AuditLog.query.filter_by(action="stage.status_changed").all()
    assert setups and all(e.details["via"] == "demo_setup" for e in setups)
    from app.services import project_service
    delays = [project_service.stage_delay(s)["state"] for a in project.areas for s in a.stages]
    assert sorted(d for d in delays if d not in ("no_plan", "on_track")) == ["late_start", "overdue"]
    # finance goes through the normal rules: entered by the Engineer, reviewed by the PM
    from app.models import FinanceTransaction, Vendor
    assert summary["finance"] == {"approved": 9, "pending": 2, "rejected": 1}
    assert {t.enterer.email for t in FinanceTransaction.query} == {"engineer@demo.vastunetra.test"}
    assert {t.approver.email for t in FinanceTransaction.query if t.approver} == {"pm@demo.vastunetra.test"}
    assert all(v.name.endswith("(demo)") for v in Vendor.query)
    from app.services import finance_service
    s = finance_service.summary(project)
    assert s["totals"]["spent"] == "465500.00" and [a["key"] for a in s["alerts"]] == ["rcc_structure"]


def test_seed_runs_only_once_and_needs_photos(app, photos, tmp_path):
    demo_seed.seed_demo(photos, "Demo-pass-123")
    with pytest.raises(Exception, match="already exists"):
        demo_seed.seed_demo(photos, "Demo-pass-123")


def test_seed_missing_photo_creates_nothing(app, photos):
    (photos / demo_seed.PAIRS[1][3]).unlink()
    with pytest.raises(Exception, match="Demo photo missing"):
        demo_seed.seed_demo(photos, "Demo-pass-123")
    assert Project.query.count() == 0 and User.query.count() == 0


def test_seed_cli(app, photos, monkeypatch):
    monkeypatch.setenv("DEMO_PASSWORD", "Demo-pass-123")
    out = app.test_cli_runner().invoke(args=["seed-demo", "--photos", str(photos)])
    assert out.exit_code == 0, out.output
    assert "Demo project created" in out.output and "flask ai-worker --once" in out.output
    assert "GPS rule off for the seed only" in out.output
    monkeypatch.delenv("DEMO_PASSWORD")
    assert app.test_cli_runner().invoke(args=["seed-demo", "--photos", str(photos)]).exit_code != 0


@pytest.mark.skipif(not (DEMO_PHOTOS / "CREDITS.md").exists(), reason="demo_photos not present")
def test_real_demo_photos_pass_upload_validation(app, tmp_path):
    folder = tmp_path / "real"
    shutil.copytree(DEMO_PHOTOS, folder)
    assert app.config["REQUIRE_PHOTO_GPS"] is True
    app.config["ALLOW_UPLOADED_PREVIOUS"] = False                       # the real setting
    summary = demo_seed.seed_demo(folder, "Demo-pass-123")             # the real demo photos have no GPS
    assert len(summary["uploads"]) == 2
    assert all(img.captured_at is not None and img.exif_json for img in SiteImage.query)
    assert app.config["REQUIRE_PHOTO_GPS"] is True                      # rule back on after the seed
    assert app.config["ALLOW_UPLOADED_PREVIOUS"] is False               # pairs only during the seed


def test_photo_files_revalidate_with_etag(client, site):  # noqa: F811
    img = upload(client, site, current=make_image()).get_json()["images"][0]
    r = client.get(f"/api/images/{img['id']}/thumbnail", headers=site["h"]["pm"])
    assert r.status_code == 200 and r.headers["Cache-Control"] == "private, no-cache" and r.headers["ETag"]
    again = client.get(f"/api/images/{img['id']}/thumbnail",
                       headers={**site["h"]["pm"], "If-None-Match": r.headers["ETag"]})
    assert again.status_code == 304
