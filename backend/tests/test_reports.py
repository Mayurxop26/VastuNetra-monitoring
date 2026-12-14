"""Module 8 - analytics, role dashboards, PDF reports and transaction export."""
import csv
import io
from datetime import timedelta

import pytest
from conftest import assert_error
from openpyxl import load_workbook
from pypdf import PdfReader
from sqlalchemy import text
from test_authenticity import StubChecker
from test_images import make_image, site, tmp_uploads, upload  # noqa: F401 - fixtures
from test_workflow import run_jobs

from app.extensions import db
from app.models import AuditLog, ProjectMember
from app.utils.time import utcnow


def pdf_text(data: bytes) -> str:
    return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(data)).pages)


def set_status(client, site, stage, status, who="pm"):  # noqa: F811
    r = client.patch(f"/api/areas/{site['aid']}/stages/{stage}", headers=site["h"][who], json={"status": status})
    assert r.status_code == 200, r.get_json()


def expense(client, site, amount="10000", who="eng", **extra):  # noqa: F811
    data = {"txn_date": utcnow().date().isoformat(), "category": "material", "description": "Cement",
            "amount": amount, "payment_mode": "upi", **extra}
    data = {k: v for k, v in data.items() if v is not None}
    r = client.post(f"/api/projects/{site['pid']}/transactions", headers=site["h"][who], data=data,
                    content_type="multipart/form-data")
    assert r.status_code == 201, r.get_json()
    return r.get_json()["transaction"]["id"]


def approve(client, site, tid):  # noqa: F811
    assert client.post(f"/api/finance/transactions/{tid}/approve", headers=site["h"]["pm"]).status_code == 200


# ---------------------------------------------------------------- analytics ----

def test_analytics_roles(client, site):  # noqa: F811
    url = f"/api/projects/{site['pid']}/analytics"
    pm = client.get(url, headers=site["h"]["pm"]).get_json()
    assert pm["finance"] is not None and pm["finance_reason"] is None
    eng = client.get(url, headers=site["h"]["eng"])
    assert eng.status_code == 200
    assert eng.get_json()["finance"] is None and "PM" in eng.get_json()["finance_reason"]
    assert_error(client.get(url, headers=site["h"]["worker"]), 403)
    assert_error(client.get(url, headers=site["h"]["outsider"]), 404)
    assert_error(client.get(url), 401)


def test_progress_history_replays_the_audit_log(client, site):  # noqa: F811
    set_status(client, site, "excavation", "verified")
    set_status(client, site, "foundation", "in_progress", who="eng")
    # move the first change one day back, as if it happened yesterday (raw SQL: the ORM refuses audit edits)
    first = AuditLog.query.filter_by(action="stage.status_changed").order_by(AuditLog.id).first()
    db.session.execute(text("UPDATE audit_log SET created_at = :t WHERE id = :i"),
                       {"t": (utcnow() - timedelta(days=1)).replace(tzinfo=None).isoformat(sep=" "), "i": first.id})
    from app.models import SiteArea
    db.session.get(SiteArea, site["aid"]).created_at = utcnow() - timedelta(days=2)
    db.session.commit()
    db.session.expire_all()

    h = client.get(f"/api/projects/{site['pid']}/analytics", headers=site["h"]["pm"]).get_json()["progress_history"]
    assert h["history_complete"] is True and h["note"] is None
    series = h["series"]
    assert len(series) == 3                                              # area created, day 1, today
    assert (series[0]["verified_percent"], series[0]["reported_percent"]) == (0.0, 0.0)
    series = series[1:]
    assert (series[0]["verified_percent"], series[0]["reported_percent"]) == (5.0, 5.0)
    assert (series[1]["verified_percent"], series[1]["reported_percent"]) == (5.0, 10.0)   # foundation 10 x 0.5
    assert series[-1]["ai_percent"] is None and series[-1]["ai_areas"] == 0                 # no AI result: null


def test_progress_history_adds_ai_results_and_marks_gaps(client, site):  # noqa: F811
    upload(client, site, current=make_image(), previous=make_image())
    run_jobs()
    set_status(client, site, "excavation", "completed")
    h = client.get(f"/api/projects/{site['pid']}/analytics", headers=site["h"]["pm"]).get_json()["progress_history"]
    assert h["series"][-1]["ai_percent"] is not None and h["series"][-1]["ai_areas"] == 1

    # a stage change without an audit entry (made before Module 6) -> marked incomplete, last point = real value
    from app.models import AreaStage
    stage = AreaStage.query.filter_by(area_id=site["aid"], stage="foundation").one()
    stage.status = "completed"
    db.session.commit()
    h = client.get(f"/api/projects/{site['pid']}/analytics", headers=site["h"]["pm"]).get_json()["progress_history"]
    assert h["history_complete"] is False and "audit log" in h["note"]
    assert h["series"][-1]["reported_percent"] == 15.0


def test_stage_completion_and_authenticity_counts(client, site):  # noqa: F811
    set_status(client, site, "excavation", "verified")
    upload(client, site, current=make_image(), previous=make_image())
    run_jobs(checker=StubChecker(verdict="suspicious"))
    a = client.get(f"/api/projects/{site['pid']}/analytics", headers=site["h"]["eng"]).get_json()
    exc = next(s for s in a["stage_completion"] if s["stage"] == "excavation")
    assert exc["verified"] == 1 and exc["areas"] == 1
    auth = a["authenticity"]
    assert auth["photos"] == 2 and auth["checked"] == 2
    assert {v["verdict"]: v["count"] for v in auth["verdicts"]}["suspicious"] == 2
    assert auth["review"]["pending"] == 2


def test_finance_breakdown(client, site):  # noqa: F811
    approve(client, site, expense(client, site, "12000.50"))
    approve(client, site, expense(client, site, "3000", category="equipment"))
    expense(client, site, "999")                                     # pending: not in "spent"
    f = client.get(f"/api/projects/{site['pid']}/analytics", headers=site["h"]["pm"]).get_json()["finance"]
    assert {c["key"]: c["spent"] for c in f["expense_by_category"]} == {"material": "12000.50", "equipment": "3000.00"}
    assert [m["spent"] for m in f["expense_by_month"]] == ["15000.50"]
    assert f["totals"]["pending"] == "999.00"


# --------------------------------------------------------------- dashboards ----

def test_role_dashboards(client, site):  # noqa: F811
    approve(client, site, expense(client, site, "5000"))
    expense(client, site, "700")
    w = site["worker"]
    expense(client, site, None, category="labour", labour_worker_id=str(w.id), labour_days="2", labour_rate="600")

    admin = client.get("/api/dashboard", headers=site["h"]["admin"]).get_json()
    assert admin["users"]["total"] == 5 and admin["users"]["by_role"]["admin"]["active"] == 1
    assert admin["projects"]["items"][0]["finance"]["spent"] == "5000.00"
    assert admin["expense_approvals"]["total"] == 2

    pm = client.get("/api/dashboard", headers=site["h"]["pm"]).get_json()
    assert pm["users"] is None and pm["expense_approvals"] == {"total": 2, "amount": "1900.00", "currency": "INR"}
    assert pm["projects"]["items"][0]["finance"]["pending"] == "1900.00"

    eng = client.get("/api/dashboard", headers=site["h"]["eng"]).get_json()
    assert eng["projects"]["items"][0]["finance"] is None and eng["expense_approvals"] is None
    assert eng["my_areas"][0]["name"] == "Bedroom 1" and eng["my_areas"][0]["current_stage"]["label"] == "Not started"

    worker = client.get("/api/dashboard", headers=site["h"]["worker"]).get_json()
    assert worker["my_payments"] == {"count": 1, "approved_total": "0.00", "pending_total": "1200.00",
                                     "currency": "INR"}
    assert "projects" not in worker


def test_engineer_sees_recent_uploads_and_current_stage(client, site):  # noqa: F811
    set_status(client, site, "excavation", "completed", who="eng")
    upload(client, site, current=make_image())
    eng = client.get("/api/dashboard", headers=site["h"]["eng"]).get_json()
    assert eng["my_areas"][0]["current_stage"] == {"stage": "excavation", "label": "Excavation", "status": "completed"}
    assert len(eng["recent_uploads"]) == 1


# ------------------------------------------------------------------ reports ----

def test_progress_report_pdf(client, site):  # noqa: F811
    set_status(client, site, "excavation", "verified")
    upload(client, site, current=make_image(), previous=make_image())
    run_jobs(checker=StubChecker(verdict="suspicious"))
    r = client.get(f"/api/projects/{site['pid']}/reports/progress.pdf", headers=site["h"]["eng"])
    assert r.status_code == 200 and r.mimetype == "application/pdf"
    assert r.headers["Content-Disposition"].startswith('attachment; filename="vastunetra-progress-')
    assert r.headers["Cache-Control"] == "private, no-store"
    text = pdf_text(r.data)
    for expected in ("Project progress report", "Verified progress", "Reported progress", "AI-estimated progress",
                     "Bedroom 1", "Photo evidence", "Change heatmap", "confidence", "Authenticity: Suspicious",
                     "waiting for review"):
        assert expected in " ".join(text.split()), expected
    assert len(PdfReader(io.BytesIO(r.data)).pages) >= 2


def test_low_confidence_is_written_in_the_report(client, site):  # noqa: F811
    from test_analysis import StubPipeline
    upload(client, site, current=make_image(), previous=make_image())
    run_jobs(pipeline=StubPipeline(confidence=0.3))
    text = pdf_text(client.get(f"/api/projects/{site['pid']}/reports/progress.pdf", headers=site["h"]["pm"]).data)
    assert "Requires manual verification" in text


def test_finance_report_pdf(client, site):  # noqa: F811
    client.put(f"/api/projects/{site['pid']}/budget", headers=site["h"]["pm"],
               json={"lines": [{"category": "material", "amount": "10"}]})
    approve(client, site, expense(client, site, "1234567.50"))
    r = client.get(f"/api/projects/{site['pid']}/reports/finance.pdf", headers=site["h"]["pm"])
    assert r.status_code == 200
    text = pdf_text(r.data)
    for expected in ("Finance report", "Rs 12,34,567.50", "Spend vs verified progress", "OVER BUDGET",
                     "Transactions (1)", "Cement"):
        assert expected in text, expected
    assert_error(client.get(f"/api/projects/{site['pid']}/reports/finance.pdf", headers=site["h"]["eng"]), 403)


def test_verification_report_pdf(client, site):  # noqa: F811
    set_status(client, site, "excavation", "verified")
    approve(client, site, expense(client, site, "500"))
    pm_text = pdf_text(client.get(f"/api/projects/{site['pid']}/reports/verification.pdf",
                                  headers=site["h"]["pm"]).data)
    assert "Stage verifications (1)" in pm_text and "Excavation" in pm_text and "Expense approved" in pm_text
    eng_text = pdf_text(client.get(f"/api/projects/{site['pid']}/reports/verification.pdf",
                                   headers=site["h"]["eng"]).data)
    assert "Expense approved" not in eng_text and "Finance entries are left out" in eng_text


def test_report_access(client, site):  # noqa: F811
    for kind in ("progress", "finance", "verification"):
        url = f"/api/projects/{site['pid']}/reports/{kind}.pdf"
        assert_error(client.get(url, headers=site["h"]["worker"]), 403)
        assert_error(client.get(url, headers=site["h"]["outsider"]), 404)
        assert_error(client.get(url), 401)
        assert client.get(url, headers=site["h"]["admin"]).status_code == 200
    assert_error(client.get(f"/api/projects/{site['pid']}/reports/salary.pdf", headers=site["h"]["pm"]), 404)


def test_empty_project_reports_say_so(client, site):  # noqa: F811
    text = pdf_text(client.get(f"/api/projects/{site['pid']}/reports/progress.pdf", headers=site["h"]["pm"]).data)
    assert "No AI analysis of a non-rejected photo in this area yet." in text
    text = pdf_text(client.get(f"/api/projects/{site['pid']}/reports/verification.pdf",
                               headers=site["h"]["pm"]).data)
    assert "No stage has been verified yet." in text


# ------------------------------------------------------------------- export ----

def test_csv_export_respects_filters_and_visibility(client, site, make_user, headers_for):  # noqa: F811
    approve(client, site, expense(client, site, "1000.10", description="Sand"))
    expense(client, site, "20", description="Nails")
    other = make_user(role="site_engineer")
    db.session.add(ProjectMember(project_id=site["pid"], user_id=other.id, project_role="site_engineer"))
    db.session.commit()
    h_other = headers_for(other)
    expense(client, {**site, "h": {**site["h"], "other": h_other}}, "30", who="other", description="Other's")

    r = client.get(f"/api/finance/transactions/export?format=csv&project_id={site['pid']}&status=approved",
                   headers=site["h"]["pm"])
    assert r.status_code == 200 and r.mimetype == "text/csv"
    assert r.headers["Content-Disposition"].startswith('attachment; filename="vastunetra-transactions-')
    rows = list(csv.reader(io.StringIO(r.data.decode("utf-8-sig"))))
    assert rows[0][:3] == ["ID", "Date", "Project"] and len(rows) == 2
    assert rows[1][6] == "Sand" and rows[1][11] == "1000.10" and rows[1][14] == "approved"

    # an engineer exports only their own entries
    rows = list(csv.reader(io.StringIO(client.get("/api/finance/transactions/export?format=csv",
                                                  headers=h_other).data.decode("utf-8-sig"))))
    assert [row[6] for row in rows[1:]] == ["Other's"]
    assert_error(client.get("/api/finance/transactions/export", headers=site["h"]["worker"]), 403)
    assert_error(client.get("/api/finance/transactions/export?format=pdf", headers=site["h"]["pm"]), 422)


def test_xlsx_export_keeps_exact_money(client, site):  # noqa: F811
    approve(client, site, expense(client, site, "1234567.89"))
    w = site["worker"]
    expense(client, site, None, category="labour", labour_worker_id=str(w.id), labour_days="2.5", labour_rate="700")
    r = client.get("/api/finance/transactions/export?format=xlsx", headers=site["h"]["pm"])
    assert r.status_code == 200 and "spreadsheetml" in r.mimetype
    ws = load_workbook(io.BytesIO(r.data))["Transactions"]
    values = list(ws.iter_rows(min_row=2, values_only=True))
    amounts = sorted(float(v[11]) for v in values)
    assert amounts == [1750.0, pytest.approx(1234567.89)]
    labour = next(v for v in values if v[5] == "Labour")
    assert (float(labour[9]), float(labour[10])) == (2.5, 700.0) and labour[8] == w.name
    assert ws["L2"].number_format.startswith('"₹"')
