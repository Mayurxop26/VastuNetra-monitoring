"""Ask VastuNetra - the English text chat assistant (read-only).

Honesty rule (CLAUDE.md rules 1 and 2): the assistant never writes facts or numbers itself.
1. assistant_nlu matches the question to one of a fixed list of question types.
2. The answer is built here from the SAME services and permission checks the website uses, run as the
   logged-in user (a Worker cannot read finance data; projects the user is not a member of are never named).
3. Answers are fixed sentences filled with those real values; AI figures keep their confidence and
   "Requires manual verification". When unsure, it says so or asks "Did you mean ...?".
Nothing is written to the database and the question text is not stored.
"""
from collections import deque
from datetime import date
from threading import Lock
from time import monotonic

from flask import current_app

from ..errors import APIError
from ..extensions import db
from ..models import AuthenticityReport, SiteImage
from ..models.finance import CATEGORY_LABELS
from ..models.project import STAGE_LABELS, STAGES
from ..models.user import ROLE_ADMIN, ROLE_PROJECT_MANAGER, ROLE_RANK, ROLE_WORKER
from ..utils.time import as_utc, site_timezone
from . import authenticity_service, finance_service, progress_service, project_service, workflow_service
from . import assistant_nlu as nlu

LOW_CONFIDENCE_MESSAGE = progress_service.LOW_CONFIDENCE_MESSAGE
STATUS_WORDS = {"not_started": "not started", "in_progress": "in progress", "completed": "completed",
                "verified": "verified by a PM"}
MAX_LINES = 8

WORKER_INTENTS = {"help", "greeting", "thanks", "my_photos", "my_payments", "photos_waiting", "suspicious_photo",
                  "open_page"}
WORKER_PAGES = {"dashboard", "upload", "my_photos", "my_payments"}
STAFF_PAGES = {"dashboard", "projects", "upload", "ai_verification", "review", "my_photos", "finance",
               "reports", "my_payments"}

SUGGESTIONS = {
    ROLE_WORKER: ["Status of my photos", "My payments", "Which photos need a retake?", "What can I ask?"],
    "site_engineer": ["Photos waiting for me", "Which stages are delayed?", "What stage is each area at?",
                      "Project progress", "Why was a photo marked suspicious?"],
    "manager": ["Project progress", "Photos waiting for me", "Budget summary", "Expenses waiting for approval",
                "Which stages are delayed?", "How much was spent on RCC?"],
}


# ------------------------------------------------------------------ engine ----

_matcher = None


def matcher():
    """The question matcher, built once per process. Tests may inject another via AI_ASSISTANT_FACTORY."""
    global _matcher
    factory = current_app.config.get("AI_ASSISTANT_FACTORY")
    if factory is not None:
        return factory()
    if _matcher is None:
        _matcher = nlu.IntentMatcher()
    return _matcher


def status(user) -> dict:
    enabled = current_app.config.get("ASSISTANT_ENABLED", True)
    return {"enabled": enabled, "engine": matcher().name if enabled else None, "languages": ["en"],
            "read_only": True, "stores_questions": False, "suggestions": suggestions_for(user)}


def suggestions_for(user) -> list[str]:
    if user.role == ROLE_WORKER:
        return SUGGESTIONS[ROLE_WORKER]
    if user.role == "site_engineer":
        return SUGGESTIONS["site_engineer"]
    return SUGGESTIONS["manager"]


# -------------------------------------------------------------- rate limit ----

_calls: dict[int, deque] = {}
_calls_lock = Lock()


def check_rate(user) -> None:
    limit = int(current_app.config.get("ASSISTANT_RATE_PER_MINUTE", 30))
    now = monotonic()
    with _calls_lock:
        q = _calls.setdefault(user.id, deque())
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= limit:
            raise APIError(f"Too many questions - please wait a minute (limit {limit} per minute).",
                           code="RATE_LIMITED", status=429)
        q.append(now)


def reset_rate_limits() -> None:
    with _calls_lock:
        _calls.clear()


# ------------------------------------------------------------------ helpers ----

def _pct(value) -> str:
    return "–" if value is None else f"{value:g}%"


def _conf(value) -> str:
    return f"{round(value * 100)}%"


def _day(dt) -> str:
    return as_utc(dt).astimezone(site_timezone()).strftime("%d %b %Y") if dt else "unknown date"


def _rs(value) -> str:
    return finance_service._rupees(value)


def _current_stage(area) -> tuple[str | None, str]:
    by_stage = {st.stage: st for st in area.stages}
    started = [s for s in STAGES if s in by_stage and by_stage[s].status != "not_started"]
    if not started:
        return None, "not started yet"
    s = started[-1]
    return s, f"{STAGE_LABELS[s]}, {STATUS_WORDS[by_stage[s].status]}"


def _reply(answer: str, *, intent: str, score: float | None, lines=None, note: str | None = None,
           sources=None, link=None, project=None, area=None, extra_context=None, **more) -> dict:
    context = {"intent": intent if intent in nlu.INTENTS else None,
               "project_id": project.id if project is not None else None,
               "area_id": area.id if area is not None else None}
    context.update(extra_context or {})
    return {
        "answer": answer,
        "lines": list(lines or []),
        "note": note,
        "intent": intent,
        "score": None if score is None else round(score, 3),
        "understood": nlu.INTENT_LABELS.get(intent),
        "project": {"id": project.id, "name": project.name} if project is not None else None,
        "area": {"id": area.id, "name": area.name} if area is not None else None,
        "sources": list(sources or []),
        "link": link,
        "confirm": more.get("confirm"),
        "choices": more.get("choices", []),
        "context": context,
    }


def _cap(lines: list[str]) -> list[str]:
    if len(lines) <= MAX_LINES:
        return lines
    return lines[:MAX_LINES] + [f"… and {len(lines) - MAX_LINES} more."]


def _no_access(intent, score, what: str) -> dict:
    return _reply(f"Sorry, {what}", intent=intent, score=score,
                  note="I only answer with data your account is allowed to see.")


class Ask:
    """One question, answered for one user."""

    def __init__(self, user, text: str, context: dict | None):
        self.user = user
        self.text = text
        self.context = context or {}
        self.is_worker = user.role == ROLE_WORKER
        self.projects = [] if self.is_worker else project_service.list_projects_query(user, None, None).all()
        self.perms = {p.id: project_service.permissions(user, p) for p in self.projects}

    # ----- names in the question
    def resolve(self):
        project = nlu.find_named(self.text, self.projects)
        areas = [a for p in ([project] if project else self.projects) for a in p.areas]
        area = nlu.find_named(self.text, areas)
        if area is not None and project is None:
            project = next(p for p in self.projects if p.id == area.project_id)
        if project is None:
            ctx = self.context.get("project_id")
            project = next((p for p in self.projects if p.id == ctx), None)
        if project is None and len(self.projects) == 1:
            project = self.projects[0]
        if area is None and self.context.get("area_id") and self.context.get("reuse_area"):
            area = next((a for p in self.projects for a in p.areas if a.id == self.context["area_id"]), None)
        self.project, self.area = project, area
        self.stage = nlu.find_keyed(self.text, nlu.STAGE_WORDS)
        self.category = nlu.find_keyed(self.text, nlu.CATEGORY_WORDS)
        self.page = nlu.find_keyed(self.text, nlu.PAGES)

    def projects_in_scope(self):
        return [self.project] if self.project is not None else self.projects

    def pick_project(self, intent, score) -> dict:
        choices = [{"label": p.name, "context": {"project_id": p.id}} for p in self.projects[:8]]
        return _reply("Which project do you mean?", intent=intent, score=score, choices=choices,
                      extra_context={"intent": intent})

    # ----- main entry
    def run(self, forced_intent: str | None = None) -> dict:
        self.resolve()
        if forced_intent:
            return self.answer(forced_intent, 1.0)
        rule = nlu.keyword_rules(self.text, self.stage, self.category, self.page)
        ranked = matcher().scores(self.text)
        best, score = ranked[0] if ranked else (None, 0.0)
        if rule:
            return self.answer(rule, max(score, 0.9))
        threshold = float(current_app.config.get("ASSISTANT_MATCH_THRESHOLD", 0.35))
        confirm_at = float(current_app.config.get("ASSISTANT_CONFIRM_THRESHOLD", 0.22))
        # Follow-up such as "and the staircase?" after an area question: keep the last question type.
        last = self.context.get("intent")
        if score < threshold and last in {"area_stage", "area_ai", "stage_spend", "project_progress", "delays",
                                          "budget_summary"} and (self.area or self.stage or self.category
                                                                 or nlu.find_named(self.text, self.projects)):
            return self.answer(last, score)
        if best is not None and score >= threshold:
            return self.answer(best, score)
        if best is not None and score >= confirm_at:
            return _reply(f"Did you mean {nlu.INTENT_LABELS[best]}?", intent="confirm", score=score,
                          confirm={"intent": best, "question": f"Did you mean {nlu.INTENT_LABELS[best]}?"},
                          extra_context={"intent": None})
        return self.not_understood(score)

    def not_understood(self, score) -> dict:
        return _reply("Sorry, I didn't understand that. I can only answer questions about your VastuNetra data.",
                      intent="unknown", score=score, lines=["Try one of these:"] + suggestions_for(self.user))

    def answer(self, intent: str, score: float) -> dict:
        if intent not in nlu.INTENTS:
            return self.not_understood(score)
        if self.is_worker and intent not in WORKER_INTENTS:
            return _no_access(intent, score, "that information is not available to workers. You can ask about "
                                             "your photos and your payments.")
        return getattr(self, "a_" + intent)(intent, score)

    # ------------------------------------------------------------ answers ----
    def a_help(self, intent, score):
        if self.is_worker:
            lines = ["the status of your photos (approved, waiting, retake)", "your payments",
                     "opening Upload, My photos or My payments"]
        else:
            lines = ["project progress (verified, reported and AI estimate)", "the stage of each area",
                     "the AI estimate of an area, with its confidence", "delayed stages",
                     "photos waiting for your review", "why a photo was marked suspicious"]
            if any(p["can_manage"] for p in self.perms.values()):
                lines += ["budget, spending on a stage or category", "expenses waiting for your approval"]
        return _reply("I answer questions using the live data of your projects. You can ask about:", intent=intent,
                      score=score, lines=lines, note="I can read data but I never change anything.")

    def a_greeting(self, intent, score):
        first = (self.user.name or "").split(" ")[0] or "there"
        return _reply(f"Hello {first}! Ask me about your projects – for example: "
                      f"{suggestions_for(self.user)[0].lower()}.", intent=intent, score=score)

    def a_thanks(self, intent, score):
        return _reply("You're welcome!", intent=intent, score=score)

    def a_project_progress(self, intent, score):
        if not self.projects:
            return _reply("You are not a member of any project yet.", intent=intent, score=score)
        lines, note = [], None
        for p in self.projects_in_scope():
            if project_service.is_worker(self.perms[p.id]):
                continue
            r = progress_service.project_rollup(p)["project"]
            if r["reported_percent"] is None:
                lines.append(f"{p.name}: no areas yet, so there is no progress figure.")
                continue
            ai = r["ai_estimate"]
            if ai["percent"] is None:
                ai_text = "no AI estimate yet"
            else:
                ai_text = (f"AI estimate {_pct(ai['percent'])} from {ai['areas_with_estimate']} of "
                           f"{ai['area_count']} areas (lowest confidence {_conf(ai['lowest_confidence'])})")
                if ai["needs_manual_review"]:
                    note = LOW_CONFIDENCE_MESSAGE + " – the AI figure is an estimate, not a decision."
            lines.append(f"{p.name}: verified {_pct(r['verified_percent'])}, reported {_pct(r['reported_percent'])}, "
                         f"{ai_text}.")
        one = self.project if self.project is not None else None
        return _reply("Progress:" if len(lines) != 1 else lines.pop(0), intent=intent, score=score,
                      lines=_cap(lines), note=note, project=one,
                      sources=["Progress roll-up (verified = signed off by a PM, reported = stage status)"],
                      link={"page": "project", "project_id": one.id, "label": f"Open {one.name}"} if one else
                      {"page": "projects", "label": "Open Projects"})

    def _need_project(self, intent, score):
        if not self.projects:
            return _reply("You are not a member of any project yet.", intent=intent, score=score)
        if self.project is None:
            return self.pick_project(intent, score)
        if project_service.is_worker(self.perms[self.project.id]):
            return _no_access(intent, score, "that information is not available to workers.")
        return None

    def a_area_stage(self, intent, score):
        stop = self._need_project(intent, score)
        if stop:
            return stop
        p = self.project
        areas = [self.area] if self.area is not None else list(p.areas)
        if not areas:
            return _reply(f"{p.name} has no areas yet.", intent=intent, score=score, project=p)
        lines = []
        for a in areas:
            if self.stage:
                st = next((s for s in a.stages if s.stage == self.stage), None)
                if st is None:
                    continue
                delay = project_service.stage_delay(st)
                extra = f" – {delay['label'].lower()}" if delay["delayed"] else ""
                lines.append(f"{a.name}: {STAGE_LABELS[self.stage]} is {STATUS_WORDS[st.status]}{extra}.")
            else:
                _, text = _current_stage(a)
                lines.append(f"{a.name}: {text} (reported {_pct(project_service.area_progress(a))}, "
                             f"verified {_pct(project_service.area_verified_progress(a))}).")
        head = lines.pop(0) if len(lines) == 1 else f"{p.name} – {'stage' if not self.stage else STAGE_LABELS[self.stage]} by area:"
        return _reply(head, intent=intent, score=score, lines=_cap(lines), project=p, area=self.area,
                      sources=[f"Stage status set by the site team · {p.name}"],
                      link={"page": "project", "project_id": p.id, "label": f"Open {p.name}"})

    def a_area_ai(self, intent, score):
        stop = self._need_project(intent, score)
        if stop:
            return stop
        p = self.project
        areas = [self.area] if self.area is not None else list(p.areas)
        lines, low = [], False
        for a in areas:
            est = progress_service.area_ai_estimate(a)
            if est.get("confidence") is None:
                lines.append(f"{a.name}: no AI estimate – {est['reason'].rstrip('.').lower()}.")
                continue
            low = low or est["needs_manual_review"]
            stage = est.get("detected_stage_label") or "no recognised stage"
            pct = _pct(est["percent"]) if est["percent"] is not None else "no figure"
            lines.append(f"{a.name}: {pct}, detected stage {stage}, confidence {_conf(est['confidence'])}"
                         f"{' – ' + LOW_CONFIDENCE_MESSAGE if est['needs_manual_review'] else ''}.")
        if not lines:
            return _reply(f"{p.name} has no areas yet.", intent=intent, score=score, project=p)
        head = lines.pop(0) if len(lines) == 1 else f"AI estimates in {p.name} (from the latest analysed photo):"
        return _reply(head, intent=intent, score=score, lines=_cap(lines), project=p, area=self.area,
                      note=("The AI estimate is kept apart from the verified and reported progress. "
                            + (LOW_CONFIDENCE_MESSAGE + " where marked." if low else "")).strip(),
                      sources=["AI analysis results (Module 4)"],
                      link={"page": "project", "project_id": p.id, "label": f"Open {p.name}"})

    def a_delays(self, intent, score):
        if not self.projects:
            return _reply("You are not a member of any project yet.", intent=intent, score=score)
        lines = []
        for p in self.projects_in_scope():
            if project_service.is_worker(self.perms[p.id]):
                continue
            for a in p.areas:
                if self.area is not None and a.id != self.area.id:
                    continue
                for st in a.stages:
                    d = project_service.stage_delay(st)
                    if d["delayed"]:
                        prefix = f"{p.name} · " if len(self.projects_in_scope()) > 1 else ""
                        lines.append(f"{prefix}{a.name} – {STAGE_LABELS[st.stage]}: {d['label']}.")
        where = self.project.name if self.project else "your projects"
        if not lines:
            return _reply(f"No delayed stages in {where}.", intent=intent, score=score, project=self.project,
                          note="Stages without planned dates are never counted as delayed.",
                          sources=["Planned vs actual stage dates"])
        n = len(lines)
        return _reply(f"{n} delayed stage{'s' if n != 1 else ''} in {where}:", intent=intent, score=score,
                      lines=_cap(lines), project=self.project, sources=["Planned vs actual stage dates"],
                      link={"page": "project", "project_id": self.project.id, "label": "Open the schedule",
                            "tab": "schedule"} if self.project else None)

    def a_photos_waiting(self, intent, score):
        if self.is_worker:
            return self.a_my_photos("my_photos", score)
        data = workflow_service.inbox(self.user, self.project.id if self.project else None, None, 1, 3)
        if data["total"] == 0:
            return _reply("No photos are waiting for your review.", intent=intent, score=score, project=self.project,
                          sources=["Review inbox"], link={"page": "review", "label": "Open To review"})
        lines = [f"{workflow_service.STEP_LABELS[step]}: {n}" for step, n in data["counts_by_step"].items()]
        oldest = data["items"][0]
        img = oldest["image"]
        lines.append(f"Oldest: {img['area_name']} ({oldest['project']['name']}), {img['stage_label']}, uploaded "
                     f"{_day(db.session.get(SiteImage, img['id']).uploaded_at)}.")
        n = data["total"]
        return _reply(f"{n} photo{'s are' if n != 1 else ' is'} waiting for review.", intent=intent, score=score,
                      lines=lines, project=self.project, sources=["Review inbox"],
                      link={"page": "review", "label": "Open To review"})

    def a_suspicious_photo(self, intent, score):
        if self.is_worker:
            images = SiteImage.query.filter(SiteImage.uploaded_by == self.user.id)
        else:
            ids = [p.id for p in self.projects_in_scope()] or [-1]
            images = SiteImage.query.filter(SiteImage.project_id.in_(ids))
        if self.area is not None:
            images = images.filter(SiteImage.area_id == self.area.id)
        image_ids = [i.id for i in images.all()]
        reports = []
        for iid in image_ids:
            r = authenticity_service.latest_report(iid)
            if r is not None and r.verdict != "authentic":
                img = r.image
                if not self.is_worker and project_service.is_worker(self.perms[img.project_id]) \
                        and img.uploaded_by != self.user.id:
                    continue
                reports.append(r)
        if not reports:
            return _reply("No photos are marked suspicious" + (" for you." if self.is_worker else "."),
                          intent=intent, score=score, project=self.project,
                          sources=["Automatic authenticity checks"])
        reports.sort(key=lambda r: (as_utc(r.created_at), r.id), reverse=True)
        r = reports[0]
        img = r.image
        verdict = authenticity_service.VERDICT_LABELS[r.verdict]
        review = {"pending": "waiting for a PM/Admin decision", "approved": "cleared by a PM/Admin",
                  "rejected": "rejected by a PM/Admin", "not_required": "no review needed",
                  "superseded": "replaced by a newer check"}.get(r.review_status, r.review_status)
        head = (f"Latest: {img.area.name} ({img.area.project.name}), {STAGE_LABELS[img.stage]} photo uploaded "
                f"{_day(img.uploaded_at)} – {verdict} ({review}).")
        lines = []
        if self.is_worker or project_service.is_worker(self.perms.get(img.project_id, {"role": ROLE_WORKER})):
            note = "A PM or Admin checks suspicious photos. If asked, take a new photo on site."
        else:
            fired = [s for s in (r.signals_json or []) if s.get("status") == "triggered"]
            fired.sort(key=lambda s: -(s.get("weight", 0) * s.get("strength", 0)))
            lines = [f"{s.get('label')}: {s.get('explanation')}" for s in fired[:4]]
            lines.insert(0, f"Authenticity score {round(r.score * 100)}%. Reasons found by the checks:")
            note = LOW_CONFIDENCE_MESSAGE + " – the checks point at problems, a person decides."
        others = len(reports) - 1
        if others:
            lines.append(f"{others} other photo{'s are' if others != 1 else ' is'} also marked.")
        return _reply(head, intent=intent, score=score, lines=lines, note=note, project=self.project,
                      sources=["Automatic authenticity checks (Module 5)"],
                      link={"page": "photo", "project_id": img.project_id, "area_id": img.area_id,
                            "image_id": img.id, "label": "Open the photo"})

    def a_my_photos(self, intent, score):
        images = workflow_service.submissions_query(self.user).all()
        if not images:
            return _reply("You have not sent any photos yet.", intent=intent, score=score,
                          link={"page": "upload", "label": "Take a photo"})
        counts = {"approved": 0, "waiting": 0, "rejected": 0}
        latest_rejected = None
        for img in images:
            step = workflow_service.photo_step(img)["step"]
            key = step if step in ("approved", "rejected") else "waiting"
            counts[key] += 1
            if key == "rejected" and latest_rejected is None:
                latest_rejected = img
        lines = [f"Approved: {counts['approved']}", f"Waiting: {counts['waiting']}",
                 f"Need a retake: {counts['rejected']}"]
        if latest_rejected is not None:
            reason = latest_rejected.status_note or "no reason given"
            lines.append(f"Latest retake: {latest_rejected.area.name} – {reason}")
        n = len(images)
        return _reply(f"You have sent {n} photo{'s' if n != 1 else ''}.", intent=intent, score=score, lines=lines,
                      sources=["Your uploads"], link={"page": "my_photos", "label": "Open My photos"})

    def a_my_payments(self, intent, score):
        data = finance_service.my_payments(self.user)
        if not data["items"]:
            return _reply("No labour payments are recorded for you yet.", intent=intent, score=score,
                          sources=["Labour payments"])
        last = data["items"][0]
        status = {"approved": "approved", "pending": "waiting for approval", "rejected": "rejected"}[last["status"]]
        lines = [f"Approved (paid): {_rs(data['approved_total'])}", f"Waiting: {_rs(data['pending_total'])}",
                 f"Latest: {last['days']} days × {_rs(last['rate'])} = {_rs(last['amount'])} on "
                 f"{date.fromisoformat(last['date']).strftime('%d %b %Y')} "
                 f"({status})."]
        return _reply("Your payments:", intent=intent, score=score, lines=lines, sources=["Labour payments"],
                      link={"page": "my_payments", "label": "Open My payments"})

    def _managed_project(self, intent, score):
        stop = self._need_project(intent, score)
        if stop:
            return stop
        if not self.perms[self.project.id]["can_manage"]:
            return _no_access(intent, score, "only a Project Manager or Admin can see the project budget. "
                                             "Your own expenses are on the Finance page.")
        return None

    def a_budget_summary(self, intent, score):
        stop = self._managed_project(intent, score)
        if stop:
            return stop
        p = self.project
        s = finance_service.summary(p)
        t = s["totals"]
        lines = [f"Spent (approved): {_rs(t['spent'])}" + (f" – {t['percent_used']:g}% of the budget"
                                                            if t["percent_used"] is not None else ""),
                 f"Waiting for approval: {_rs(t['pending'])}", f"Remaining: {_rs(t['remaining'])}"]
        alerts = [a["message"] for a in s["alerts"] if a["scope"] != "allocation"][:3]
        lines += [f"Alert: {m}" for m in alerts]
        return _reply(f"{p.name} budget: {_rs(t['budget'])}.", intent=intent, score=score, lines=lines,
                      project=p, note=s["spend_vs_progress"].get("explanation"),
                      sources=["Finance summary (spent = approved expenses only)"],
                      link={"page": "finance", "project_id": p.id, "label": "Open Finance"})

    def a_stage_spend(self, intent, score):
        stop = self._managed_project(intent, score)
        if stop:
            return stop
        p = self.project
        s = finance_service.summary(p)
        rows = (s["stages"] if not self.category else []) + (s["categories"] if not self.stage else [])
        if self.stage:
            rows = [r for r in rows if r["key"] == self.stage]
        elif self.category:
            rows = [r for r in rows if r["key"] == self.category]
        else:
            rows = sorted([r for r in s["stages"] if float(r["spent"]) > 0 or float(r["pending"]) > 0
                           or r["status"] in ("over", "near")], key=lambda r: -float(r["spent"]))
        status_words = {"ok": "within budget", "near": "close to the budget", "over": "over budget",
                        "no_budget": "spent without a budget"}

        def line(r):
            used = f" ({r['percent_used']:g}%)" if r["percent_used"] is not None else ""
            return (f"{r['label']}: spent {_rs(r['spent'])} of {_rs(r['budget'])}{used} – "
                    f"{status_words.get(r['status'], r['status'])}; waiting {_rs(r['pending'])}.")

        if not rows:
            return _reply(f"Nothing has been spent on stages in {p.name} yet.", intent=intent, score=score,
                          project=p, sources=["Finance budget vs actual"])
        if self.stage or self.category:
            return _reply(line(rows[0]), intent=intent, score=score, project=p,
                          sources=["Finance budget vs actual (spent = approved only)"],
                          link={"page": "finance", "project_id": p.id, "label": "Open Finance"})
        return _reply(f"Spending by stage in {p.name}:", intent=intent, score=score, lines=_cap([line(r) for r in rows]),
                      project=p, sources=["Finance budget vs actual (spent = approved only)"],
                      link={"page": "finance", "project_id": p.id, "label": "Open Finance"})

    def a_expense_approvals(self, intent, score):
        if ROLE_RANK.get(self.user.role, 0) < ROLE_RANK[ROLE_PROJECT_MANAGER] and \
                not any(pr["can_manage"] for pr in self.perms.values()):
            return _no_access(intent, score, "only a Project Manager or Admin approves expenses.")
        try:
            rows = finance_service.approval_queue_query(self.user, self.project.id if self.project else None).all()
        except APIError:
            return _no_access(intent, score, "only a Project Manager or Admin approves expenses.")
        if not rows:
            return _reply("No expenses are waiting for approval.", intent=intent, score=score, project=self.project,
                          sources=["Finance approval queue"], link={"page": "finance", "label": "Open Finance"})
        total = sum((finance_service._d(r.amount) for r in rows), finance_service._d(0))
        oldest = rows[0]
        n = len(rows)
        lines = [f"Total: {_rs(total)}",
                 f"Oldest: {oldest.description} – {_rs(oldest.amount)} on {oldest.txn_date.strftime('%d %b %Y')}"
                 f" ({oldest.project.name})."]
        if self.user.role != ROLE_ADMIN and any(r.entered_by == self.user.id for r in rows):
            lines.append("Entries you made yourself must be approved by another PM or an Admin.")
        return _reply(f"{n} expense{'s are' if n != 1 else ' is'} waiting for approval.", intent=intent, score=score,
                      lines=lines, project=self.project, sources=["Finance approval queue"],
                      link={"page": "finance", "label": "Open Finance", "tab": "approvals"})

    def a_open_page(self, intent, score):
        page = self.page
        allowed = WORKER_PAGES if self.is_worker else STAFF_PAGES | ({"authenticity", "users"}
                                                                     if self.user.role == ROLE_ADMIN else
                                                                     {"authenticity"} if self.user.role ==
                                                                     ROLE_PROJECT_MANAGER else set())
        if page is None:
            return _reply("Which page should I open?", intent=intent, score=score,
                          choices=[{"label": nlu.PAGE_LABELS[k], "text": f"open {nlu.PAGE_LABELS[k].lower()}"}
                                   for k in nlu.PAGES if k in allowed])
        if page == "finance" and self.is_worker:
            page = "my_payments"
        if page not in allowed:
            return _no_access(intent, score, f"the {nlu.PAGE_LABELS[page]} page is not available to your role.")
        return _reply(f"Opening {nlu.PAGE_LABELS[page]}.", intent=intent, score=score,
                      link={"page": page, "label": f"Open {nlu.PAGE_LABELS[page]}", "auto": True})


def ask(user, text: str, context: dict | None = None, intent: str | None = None) -> dict:
    if not current_app.config.get("ASSISTANT_ENABLED", True):
        raise APIError("The assistant is switched off by the Admin.", code="ASSISTANT_DISABLED", status=503)
    check_rate(user)
    if intent is not None and intent not in nlu.INTENTS:
        raise APIError("Unknown question type.", code="VALIDATION_ERROR", status=422,
                       details={"intent": ["Unknown question type."]})
    return Ask(user, text, context).run(forced_intent=intent)
