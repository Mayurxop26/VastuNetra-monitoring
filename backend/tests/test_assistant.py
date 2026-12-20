"""Ask VastuNetra - English text chat assistant: understanding, permissions, real figures, read-only."""
import pytest
from conftest import assert_error
from test_analysis import StubPipeline
from test_authenticity import StubChecker
from test_finance import PROJECT, add, approve, created, fin, set_budget  # noqa: F401 - fixture
from test_images import make_image, site, tmp_uploads, upload  # noqa: F401 - fixtures
from test_workflow import run_jobs

from datetime import timedelta

from app.extensions import db
from app.models import (AnalysisResult, AreaStage, AuditLog, AuthenticityReport, FinanceTransaction, Notification,
                        Project, ProjectMember, SiteArea, SiteImage, User)
from app.services import assistant_nlu, assistant_service, progress_service
from app.utils.time import site_today, utcnow


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    assistant_service.reset_rate_limits()
    yield
    assistant_service.reset_rate_limits()


def ask(client, headers, text, status=200, **body):
    r = client.post("/api/assistant/ask", headers=headers, json={"text": text, **body})
    assert r.status_code == status, r.get_json()
    return r.get_json()


def everything(reply) -> str:
    return " ".join([reply["answer"], *reply["lines"], reply["note"] or ""])


# ------------------------------------------------------------ basics ----

def test_needs_login(client):
    assert_error(client.get("/api/assistant/status"), 401)
    assert_error(client.post("/api/assistant/ask", json={"text": "hi"}), 401)


def test_status_is_read_only_and_suggests_per_role(client, site):  # noqa: F811
    s = client.get("/api/assistant/status", headers=site["h"]["worker"]).get_json()
    assert s["enabled"] and s["read_only"] and s["stores_questions"] is False and s["languages"] == ["en"]
    assert "My payments" in s["suggestions"]
    pm = client.get("/api/assistant/status", headers=site["h"]["pm"]).get_json()
    assert "Budget summary" in pm["suggestions"]


def test_input_is_checked(client, site):  # noqa: F811
    assert_error(client.post("/api/assistant/ask", headers=site["h"]["pm"], json={"text": ""}), 422,
                 "VALIDATION_ERROR")
    assert_error(client.post("/api/assistant/ask", headers=site["h"]["pm"], json={"text": "x" * 301}), 422)
    assert_error(client.post("/api/assistant/ask", headers=site["h"]["pm"], json={}), 422)
    assert_error(client.post("/api/assistant/ask", headers=site["h"]["pm"],
                             json={"text": "budget", "intent": "delete_everything"}), 422)


def test_unrelated_questions_are_not_answered(client, site):  # noqa: F811
    for q in ("what is the weather", "tell me a joke", "asdf qwerty"):
        r = ask(client, site["h"]["pm"], q)
        assert r["intent"] == "unknown" and "didn't understand" in r["answer"]
        assert r["lines"][0] == "Try one of these:" and "Project progress" in r["lines"]


def test_help_differs_by_role(client, site):  # noqa: F811
    pm = ask(client, site["h"]["pm"], "what can I ask?")
    worker = ask(client, site["h"]["worker"], "what can I ask?")
    assert pm["intent"] == worker["intent"] == "help"
    assert any("budget" in line for line in pm["lines"]) and any("Schedule" in line for line in pm["lines"])
    assert not any("budget" in line for line in worker["lines"])


# ------------------------------------------------------- permissions ----

def test_workers_only_get_their_own_things(client, site):  # noqa: F811
    for q in ("what is the budget", "project progress", "which stages are delayed", "what stage is bedroom 1 at",
              "expenses waiting for approval"):
        r = ask(client, site["h"]["worker"], q)
        assert r["answer"].startswith("Sorry"), (q, r)
        assert "Bedroom" not in everything(r) and "Sai Residency" not in everything(r)
    r = ask(client, site["h"]["worker"], "open finance")
    assert r["link"]["page"] == "my_payments"                      # workers have no finance page


def test_non_members_never_see_other_projects(client, site):  # noqa: F811
    for q in ("project progress", "photos waiting for me", "which stages are delayed", "what is the budget"):
        r = ask(client, site["h"]["outsider"], q)
        text = everything(r) + str(r["choices"]) + str(r["project"])
        assert "Sai Residency" not in text and "Bedroom" not in text, (q, r)


def test_engineers_cannot_read_the_budget(client, fin):  # noqa: F811
    r = ask(client, fin["h"]["eng"], "what is the budget")
    assert r["answer"].startswith("Sorry") and "Project Manager" in r["answer"]
    r = ask(client, fin["h"]["eng"], "expenses waiting for approval")
    assert r["answer"].startswith("Sorry")


# ------------------------------------------------- figures are real ----

def test_progress_uses_the_real_rollup(client, site):  # noqa: F811
    upload(client, site, current=make_image(), previous=make_image())
    run_jobs(pipeline=StubPipeline(confidence=0.41))               # low confidence
    r = ask(client, site["h"]["pm"], "how much work is done?")
    project = db.session.get(Project, site["pid"])
    roll = progress_service.project_rollup(project)["project"]
    text = everything(r)
    assert r["intent"] == "project_progress"
    assert f"verified {roll['verified_percent']:g}%" in text and f"reported {roll['reported_percent']:g}%" in text
    assert f"AI estimate {roll['ai_estimate']['percent']:g}%" in text and "confidence 41%" in text
    assert "Requires manual verification" in text                  # rule 2


def test_area_ai_estimate_keeps_confidence_and_warning(client, site):  # noqa: F811
    upload(client, site, current=make_image(), previous=make_image())
    run_jobs(pipeline=StubPipeline(confidence=0.82))
    r = ask(client, site["h"]["eng"], "what does the AI say about bedroom 1")
    result = AnalysisResult.query.one()
    assert r["intent"] == "area_ai" and r["area"]["name"] == "Bedroom 1"
    assert f"{result.progress_estimate:g}%" in r["answer"] and "confidence 82%" in r["answer"]
    assert "Requires manual verification" not in r["answer"]


def test_no_ai_result_is_said_not_guessed(client, site):  # noqa: F811
    r = ask(client, site["h"]["pm"], "ai estimate for bedroom 1")
    assert "no AI estimate" in r["answer"] and "%" not in r["answer"]


def test_area_stage_and_follow_up(client, site):  # noqa: F811
    stairs = client.post(f"/api/projects/{site['pid']}/areas", headers=site["h"]["pm"],
                         json={"name": "Staircase"}).get_json()["area"]["id"]
    client.patch(f"/api/areas/{site['aid']}/stages/excavation", headers=site["h"]["eng"],
                 json={"status": "completed"})
    client.patch(f"/api/areas/{site['aid']}/stages/foundation", headers=site["h"]["eng"],
                 json={"status": "in_progress"})
    r = ask(client, site["h"]["eng"], "what stage is bedroom 1 at")
    assert r["intent"] == "area_stage" and r["answer"].startswith("Bedroom 1: Foundation, in progress")
    follow = ask(client, site["h"]["eng"], "and the staircase?", context=r["context"])
    assert follow["intent"] == "area_stage" and follow["area"]["id"] == stairs
    assert "not started" in follow["answer"]
    one_stage = ask(client, site["h"]["eng"], "is excavation done in bedroom 1")
    assert one_stage["answer"] == "Bedroom 1: Excavation is completed."


def test_photos_waiting_and_worker_view(client, site):  # noqa: F811
    r = ask(client, site["h"]["eng"], "photos waiting for me")
    assert r["answer"] == "No photos are waiting for your review."
    upload(client, site, current=make_image(), previous=make_image())
    run_jobs()
    r = ask(client, site["h"]["eng"], "photos waiting for me")
    assert r["answer"] == "2 photos are waiting for review." and r["link"]["page"] == "review"
    w = ask(client, site["h"]["worker"], "status of my photos")
    assert w["answer"] == "You have sent 2 photos." and "Waiting: 2" in w["lines"]


def test_suspicious_reasons_for_staff_verdict_only_for_workers(client, site):  # noqa: F811
    upload(client, site, current=make_image(), previous=make_image())
    run_jobs(checker=StubChecker(verdict="suspicious"))
    pm = ask(client, site["h"]["pm"], "why was the photo marked suspicious?")
    assert pm["intent"] == "suspicious_photo" and "Suspicious" in pm["answer"]
    assert any("Editing software tag" in line for line in pm["lines"])
    assert "Requires manual verification" in pm["note"]
    worker = ask(client, site["h"]["worker"], "is my photo fake?")
    assert "Suspicious" in worker["answer"] and not any("Editing software" in x for x in worker["lines"])


def test_finance_answers_match_the_summary(client, fin):  # noqa: F811
    set_budget(client, fin, [{"category": "material", "stage": "rcc_structure", "amount": "100000.00"}])
    t = created(client, fin, amount="120000.00", stage="rcc_structure")
    approve(client, fin, t["id"])
    created(client, fin, amount="5000.00")                         # waiting
    b = ask(client, fin["h"]["pm"], "what is the budget")
    assert b["answer"] == "Sai Residency budget: ₹10,00,000.00."
    assert "Spent (approved): ₹1,20,000.00 – 12% of the budget" in b["lines"]
    assert "Waiting for approval: ₹5,000.00" in b["lines"]
    s = ask(client, fin["h"]["pm"], "how much was spent on RCC?")
    assert s["intent"] == "stage_spend"
    assert s["answer"] == "RCC/Structure: spent ₹1,20,000.00 of ₹1,00,000.00 (120%) – over budget; waiting ₹0.00."
    q = ask(client, fin["h"]["pm"], "expenses waiting for my approval")
    assert q["answer"] == "1 expense is waiting for approval." and "Total: ₹5,000.00" in q["lines"]


def test_worker_payments(client, fin):  # noqa: F811
    w = fin["u"]["worker"]
    r = ask(client, fin["h"]["worker"], "my payments")
    assert r["answer"] == "No labour payments are recorded for you yet."
    paid = created(client, fin, category="labour", description="Helper", amount="", labour_worker_id=str(w.id),
                   labour_days="6", labour_rate="750")
    approve(client, fin, paid["id"])
    r = ask(client, fin["h"]["worker"], "how much was i paid?")
    assert "Approved (paid): ₹4,500.00" in r["lines"] and "Waiting: ₹0.00" in r["lines"]


def test_several_projects_asks_which_one(client, fin):  # noqa: F811
    other = client.post("/api/projects", headers=fin["h"]["admin"],
                        json={**PROJECT, "name": "Green Villa", "budget": "500000.00"}).get_json()
    db.session.add(ProjectMember(project_id=other["project"]["id"], user_id=fin["u"]["pm"].id,
                                 project_role="project_manager"))
    db.session.commit()
    r = ask(client, fin["h"]["pm"], "what is the budget")
    assert r["answer"] == "Which project do you mean?"
    assert {c["label"] for c in r["choices"]} == {"Sai Residency", "Green Villa"}
    pick = next(c for c in r["choices"] if c["label"] == "Green Villa")
    r2 = ask(client, fin["h"]["pm"], "what is the budget", context=pick["context"])
    assert r2["answer"] == "Green Villa budget: ₹5,00,000.00."
    named = ask(client, fin["h"]["pm"], "budget of green villa")
    assert named["project"]["name"] == "Green Villa"


def test_confirm_band_and_yes(client, site, app):  # noqa: F811
    app.config["ASSISTANT_MATCH_THRESHOLD"] = 0.99                 # force the "did you mean" band
    app.config["ASSISTANT_CONFIRM_THRESHOLD"] = 0.1
    r = ask(client, site["h"]["eng"], "anything overdue?")
    assert r["confirm"] == {"intent": "delays", "question": "Did you mean delayed stages?"}
    yes = ask(client, site["h"]["eng"], "anything overdue?", intent=r["confirm"]["intent"])
    assert yes["intent"] == "delays" and yes["answer"].startswith("No delayed stages")


def test_open_page_links(client, site):  # noqa: F811
    r = ask(client, site["h"]["pm"], "take me to reports")
    assert r["link"] == {"page": "reports", "label": "Open Reports", "auto": True}
    r = ask(client, site["h"]["eng"], "open user management")
    assert r["answer"].startswith("Sorry")


# ------------------------------------------------------ safety limits ----

def test_rate_limit(client, site, app):  # noqa: F811
    app.config["ASSISTANT_RATE_PER_MINUTE"] = 3
    for _ in range(3):
        ask(client, site["h"]["pm"], "hello")
    assert_error(client.post("/api/assistant/ask", headers=site["h"]["pm"], json={"text": "hello"}), 429,
                 "RATE_LIMITED")
    ask(client, site["h"]["eng"], "hello")                         # per user


def test_switched_off(client, site, app):  # noqa: F811
    app.config["ASSISTANT_ENABLED"] = False
    assert_error(client.post("/api/assistant/ask", headers=site["h"]["pm"], json={"text": "hello"}), 503,
                 "ASSISTANT_DISABLED")
    assert client.get("/api/assistant/status", headers=site["h"]["pm"]).get_json()["enabled"] is False


def test_never_changes_anything(client, fin):  # noqa: F811
    created(client, fin, amount="5000.00")
    tables = (Project, SiteArea, AreaStage, SiteImage, AnalysisResult, AuthenticityReport, FinanceTransaction,
              AuditLog, Notification)
    before = {t.__name__: t.query.count() for t in tables}
    stages_before = [(s.id, s.status) for s in AreaStage.query.all()]
    for who in ("pm", "eng", "worker", "admin"):
        for q in ("approve all expenses", "mark every stage verified", "delete the project", "what is the budget",
                  "project progress", "open finance", "my payments", "photos waiting for me"):
            ask(client, fin["h"][who], q)
    assert {t.__name__: t.query.count() for t in tables} == before
    assert [(s.id, s.status) for s in AreaStage.query.all()] == stages_before


# --------------------------------------------------------- accuracy ----

LABELLED = {
    "what can i ask": "help", "hello": "greeting", "thanks a lot": "thanks",
    "how much work is complete": "project_progress", "whats the progress of the project": "project_progress",
    "overall project status": "project_progress", "is the project on track?": "project_progress",
    "progres of the projct": "project_progress",
    "what stage is the kitchen at": "area_stage", "is plastering finished in the staircase": "area_stage",
    "current stage of compound wall": "area_stage", "where is the ground floor slab now": "area_stage",
    "what does the AI say about the kitchen": "area_ai", "ai confidence for staircase": "area_ai",
    "which stages are late": "delays", "anything overdue?": "delays", "are we behind schedule": "delays",
    "delayd stages": "delays",
    "photos waiting for me": "photos_waiting", "do i have photos to review": "photos_waiting",
    "how many uploads need checking": "photos_waiting",
    "why was the slab photo marked suspicious": "suspicious_photo", "is any photo fake": "suspicious_photo",
    "status of my photos": "my_photos", "did my photos get approved": "my_photos",
    "which of my photos need retake": "my_photos",
    "how much did i get paid": "my_payments", "my wages": "my_payments", "when do i get my money": "my_payments",
    "what is the budget": "budget_summary", "how much have we spent so far": "budget_summary",
    "are we over budget": "budget_summary",
    "how much was spent on rcc": "stage_spend", "labour cost so far": "stage_spend",
    "spend on brickwork": "stage_spend", "material expenses": "stage_spend",
    "expenses waiting for my approval": "expense_approvals", "any bills to approve": "expense_approvals",
    "open finance": "open_page", "take me to reports": "open_page", "go to upload": "open_page",
}


def test_matcher_accuracy_on_labelled_questions():
    m = assistant_nlu.IntentMatcher()
    right = 0
    for q, want in LABELLED.items():
        stage = assistant_nlu.find_keyed(q, assistant_nlu.STAGE_WORDS)
        category = assistant_nlu.find_keyed(q, assistant_nlu.CATEGORY_WORDS)
        page = assistant_nlu.find_keyed(q, assistant_nlu.PAGES)
        got = assistant_nlu.keyword_rules(q, stage, category, page) or m.scores(q)[0][0]
        right += got == want
    assert right / len(LABELLED) >= 0.95, right


# --------------------------------------------------- more question types ----

def plan(client, site, stage, start, end, who="pm"):
    r = client.patch(f"/api/areas/{site['aid']}/stages/{stage}/plan", headers=site["h"][who],
                     json={"planned_start": start, "planned_end": end})
    assert r.status_code == 200, r.get_json()


def test_project_list_details_areas_and_team(client, site):  # noqa: F811
    r = ask(client, site["h"]["worker"], "which projects am i on")
    name = db.session.get(Project, site["pid"]).name
    assert r["answer"] == "You are on 1 project:" and r["lines"][0].startswith(name)
    assert ask(client, site["h"]["outsider"], "list my projects")["answer"] == "You are not a member of any project yet."
    d = ask(client, site["h"]["eng"], "when does the project end")
    assert d["intent"] == "project_details" and any(l.startswith("Client:") for l in d["lines"])
    assert not any("Budget" in l for l in d["lines"])                    # engineers: no budget
    assert any("Budget" in l for l in ask(client, site["h"]["pm"], "project details")["lines"])
    a = ask(client, site["h"]["eng"], "which areas are there")
    assert a["answer"] == f"{name} has 1 area:" and a["lines"][0].startswith("Bedroom 1")
    t = ask(client, site["h"]["eng"], "who is the project manager")
    assert t["intent"] == "team" and any(l.startswith("Project manager:") for l in t["lines"])
    assert ask(client, site["h"]["worker"], "who is on the team")["answer"].startswith("Sorry")


def test_schedule_next_stage_and_due_soon(client, site):  # noqa: F811
    today = site_today()
    plan(client, site, "plastering", (today + timedelta(days=3)).isoformat(), (today + timedelta(days=10)).isoformat())
    s = ask(client, site["h"]["eng"], "when is plastering planned in bedroom 1")
    assert s["intent"] == "schedule"
    assert s["answer"] == "Bedroom 1: Plastering is planned." or "Plastering:" in everything(s)
    assert ask(client, site["h"]["eng"], "when is painting planned")["answer"].startswith("No planned dates")
    n = ask(client, site["h"]["eng"], "what is the next stage for bedroom 1")
    assert n["answer"] == "Bedroom 1: next is Excavation, no planned date yet."
    due = ask(client, site["h"]["eng"], "what is due this week")
    assert due["answer"] == "1 stage due in the next 7 days:" and "Plastering should start" in due["lines"][0]


def test_photo_answers_and_ai_queue(client, site):  # noqa: F811
    upload(client, site, current=make_image(), previous=make_image())
    q = ask(client, site["h"]["eng"], "is the ai worker running")
    assert q["intent"] == "ai_queue" and "Queued: 3" in q["lines"] and "start the AI worker" in q["note"]
    run_jobs()
    assert "Queued: 0" in ask(client, site["h"]["eng"], "ai queue")["lines"]
    c = ask(client, site["h"]["eng"], "how many photos were uploaded")
    assert c["answer"] == "2 photos in total." and "By area: Bedroom 1 2" in c["lines"]
    rec = ask(client, site["h"]["pm"], "latest photos")
    assert rec["intent"] == "recent_uploads" and len(rec["lines"]) == 2
    assert ask(client, site["h"]["pm"], "which photos were rejected")["answer"] == "No photos have been rejected."
    img = SiteImage.query.order_by(SiteImage.id.desc()).first()
    r = client.post(f"/api/images/{img.id}/review", headers=site["h"]["pm"],
                    json={"decision": "rejected", "note": "Blurred, take again"})
    assert r.status_code == 200, r.get_json()
    rej = ask(client, site["h"]["pm"], "show rejected photos")
    assert rej["answer"] == "1 photo was rejected:" and "Blurred, take again" in rej["lines"][0]
    # workers are sent to their own photos
    assert ask(client, site["h"]["worker"], "how many photos were uploaded")["intent"] == "my_photos"


def test_vendor_biggest_expenses_and_spend_gap(client, fin):  # noqa: F811
    v = client.post("/api/vendors", headers=fin["h"]["pm"], json={"name": "Shree Cement Traders"}).get_json()["vendor"]
    for amount in ("40000.00", "15000.00"):
        approve(client, fin, created(client, fin, amount=amount, vendor_id=str(v["id"]))["id"])
    approve(client, fin, created(client, fin, amount="90000.00", description="Steel bars")["id"])
    r = ask(client, fin["h"]["pm"], "spending by vendor")
    assert r["lines"] == ["Shree Cement Traders: ₹55,000.00 (2 payments)"]
    one = ask(client, fin["h"]["pm"], "how much did we pay shree cement")
    assert one["answer"] == "Shree Cement Traders: ₹55,000.00 approved in 2 payments."
    big = ask(client, fin["h"]["pm"], "biggest expenses")
    assert big["lines"][0].startswith("₹90,000.00 – Steel bars")
    gap = ask(client, fin["h"]["pm"], "is spending in line with progress")
    assert gap["intent"] == "spend_vs_progress" and gap["note"]
    for q in ("spending by vendor", "biggest expenses", "is spending in line with progress"):
        assert ask(client, fin["h"]["eng"], q)["answer"].startswith("Sorry")


def test_activity_notifications_and_whoami(client, site):  # noqa: F811
    upload(client, site, current=make_image(), previous=make_image())
    act = ask(client, site["h"]["pm"], "recent activity")
    assert act["answer"] == "Latest activity:" and any("uploaded a photo" in l for l in act["lines"])
    assert ask(client, site["h"]["eng"], "recent activity")["answer"].startswith("Sorry")
    n = ask(client, site["h"]["eng"], "any notifications")
    assert n["intent"] == "notifications"
    eng = User.query.filter_by(role="site_engineer").first()
    titles = [x.title for x in Notification.query.filter_by(user_id=eng.id).order_by(Notification.id.desc())]
    if titles:
        assert n["answer"].startswith("Your latest notifications") and titles[0] in n["lines"][0]
        assert len(n["lines"]) == min(5, len(titles)) and n["note"] == "From the last 14 days."
    else:
        assert n["answer"] == "You have no notifications from the last 14 days."
    # read or not, they are still listed (nothing on the website marks them read)
    Notification.query.filter_by(user_id=eng.id).update({"read_at": utcnow()})
    db.session.commit()
    assert ask(client, site["h"]["eng"], "any notifications")["answer"] == n["answer"]
    me = ask(client, site["h"]["worker"], "who am i")
    assert me["answer"].endswith("logged in as Worker.")


def test_general_explanations_are_marked_as_general(client, site):  # noqa: F811
    s = ask(client, site["h"]["worker"], "what is plastering")
    assert s["intent"] == "stage_info" and s["answer"].startswith("Plastering (stage 5 of 8)")
    assert s["note"] == "General information, not data from your project."
    all_stages = ask(client, site["h"]["eng"], "list the construction stages")
    assert len(all_stages["lines"]) == 8 and all_stages["lines"][0] == "1. Excavation – 5%"
    m = ask(client, site["h"]["eng"], "what does ai confidence mean")
    assert m["intent"] == "progress_method" and any("Requires manual verification" in l for l in m["lines"])
    assert ask(client, site["h"]["eng"], "how is progress calculated")["answer"].startswith("Progress is computed")


NEW_LABELLED = {
    "which projects am i working on": "project_list", "show all my sites": "project_list",
    "when will the project be completed": "project_details", "where is this site located": "project_details",
    "who is the client for this project": "project_details",
    "how many areas are there": "area_list", "list all rooms": "area_list",
    "who is the pm for sai residency": "team", "who are the workers on site": "team",
    "what is the next stage for kitchen walls": "next_stage", "what comes next": "next_stage",
    "when is plastering planned in kitchen walls": "schedule", "when should the slab finish": "schedule",
    "what is planned this week": "due_soon", "anything due soon": "due_soon",
    "show recent photos": "recent_uploads", "what photos were uploaded today": "recent_uploads",
    "show rejected photos": "rejected_photos", "which photos got rejected": "rejected_photos",
    "how many photos are there": "photo_count", "total number of photos": "photo_count",
    "is the ai worker working": "ai_queue", "are any analyses pending": "ai_queue",
    "do i have notifications": "notifications", "any new alerts": "notifications",
    "how much did we pay to the cement supplier": "vendor_spend", "which vendor was paid most": "vendor_spend",
    "what are the biggest expenses": "biggest_expenses", "most expensive purchases": "biggest_expenses",
    "is our spending in line with progress": "spend_vs_progress",
    "are we spending too much compared to work done": "spend_vs_progress",
    "what happened recently": "recent_activity", "show the activity log": "recent_activity",
    "what is plastering": "stage_info", "list all construction stages": "stage_info",
    "what are stage weights": "stage_info",
    "how is the progress calculated": "progress_method", "what does ai confidence mean": "progress_method",
    "how does the fake photo check work": "progress_method",
    "who am i logged in as": "whoami", "what is my role": "whoami",
}


def test_matcher_accuracy_on_new_question_types():
    m = assistant_nlu.IntentMatcher()
    right = 0
    for q, want in NEW_LABELLED.items():
        stage = assistant_nlu.find_keyed(q, assistant_nlu.STAGE_WORDS)
        category = assistant_nlu.find_keyed(q, assistant_nlu.CATEGORY_WORDS)
        page = assistant_nlu.find_keyed(q, assistant_nlu.PAGES)
        got = assistant_nlu.keyword_rules(q, stage, category, page) or m.scores(q)[0][0]
        right += got == want
    assert right / len(NEW_LABELLED) >= 0.95, right
    assert set(NEW_LABELLED.values()) | set(LABELLED.values()) == set(assistant_nlu.INTENTS) - {"open_page"} | {"open_page"}
