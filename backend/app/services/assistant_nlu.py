"""Ask VastuNetra - understanding a typed English question (no AI writes any answer).

A question is matched to one of a fixed list of question types (intents). Matching is a small, fully local,
explainable text-similarity model: TF-IDF over words, word pairs and letter groups (so small typos still match),
compared by cosine similarity with written example questions. A few clear keyword rules sit on top.

Names in the question (project, area, stage, finance category, page) are found by comparing the words with the
user's own projects and areas and fixed word lists. Nothing here reads data - see assistant_service.
"""
import math
import re
from collections import Counter
from difflib import SequenceMatcher

from ..models.finance import CATEGORY_LABELS, FINANCE_CATEGORIES
from ..models.project import STAGE_LABELS, STAGES

# ------------------------------------------------------------- intents ----

# Example questions per question type. They are the "training data" of the matcher - add more to improve it.
INTENT_EXAMPLES: dict[str, list[str]] = {
    "help": [
        "help", "what can you do", "what can I ask", "what can i ask you", "how do I use this", "show me options",
        "what questions can you answer", "how does this work", "menu",
    ],
    "greeting": ["hi", "hello", "hey", "good morning", "good evening", "namaste", "hello there", "hi vastunetra"],
    "thanks": ["thanks", "thank you", "thank you very much", "great thanks", "ok thanks", "nice thank you", "cool"],
    "project_progress": [
        "what is the progress", "how much work is done", "project progress", "overall progress of the project",
        "how far along is the project", "what percent is complete", "how much is completed", "progress status",
        "show progress", "is the project on track", "completion percentage", "how is the site going",
        "verified progress", "reported progress",
    ],
    "area_stage": [
        "what stage is the kitchen at", "which stage is the area in", "current stage of the area",
        "what is happening in the bedroom", "stage of each area", "where are we in the staircase",
        "status of the ground floor", "is plastering done", "has brickwork started", "which work is going on",
        "what is the current stage", "area status", "stages of all areas", "is the slab finished",
    ],
    "area_ai": [
        "what does the ai say", "ai estimate", "ai progress", "ai estimated progress of the kitchen",
        "what did the ai detect", "ai detected stage", "how confident is the ai", "ai confidence",
        "what stage did the ai find", "ai result for the area", "photo analysis result",
    ],
    "delays": [
        "which stages are delayed", "any delays", "what is late", "overdue stages", "is anything behind schedule",
        "delayed work", "show delays", "which work is overdue", "are we late", "schedule problems",
        "late start", "what is behind", "delayed stages", "late stages",
    ],
    "photos_waiting": [
        "which photos are waiting for me", "photos to review", "pending photos", "review queue",
        "how many photos need review", "anything to approve", "photos waiting for review", "my review inbox",
        "what do i need to check", "new uploads", "unreviewed photos", "images waiting",
    ],
    "suspicious_photo": [
        "why was the photo marked suspicious", "why is this photo suspicious", "suspicious photos",
        "flagged photos", "fake photo", "is the photo genuine", "authenticity result", "manipulated photo",
        "which photos are suspicious", "why was it flagged", "photo authenticity", "edited photo",
    ],
    "my_photos": [
        "my photos", "status of my photos", "were my photos approved", "how many photos did i send",
        "my uploads", "did my photo get approved", "which photos need retake", "my rejected photos",
        "photos i uploaded", "my photo status",
    ],
    "my_payments": [
        "my payments", "how much was i paid", "my salary", "my wages", "when will i get paid",
        "how much money did i get", "payment status", "my money", "pending payment", "my labour payment",
    ],
    "budget_summary": [
        "what is the budget", "how much has been spent", "budget status", "total spent", "remaining budget",
        "how much money is left", "are we over budget", "budget summary", "project cost so far",
        "finance summary", "total expenses", "spending so far", "how much have we spent",
    ],
    "stage_spend": [
        "how much was spent on rcc", "spend on brickwork", "cost of plastering", "how much did foundation cost",
        "material spending", "labour cost", "expenses for painting", "budget of rcc", "spent on equipment",
        "spending by stage", "spending by category", "which stage is over budget",
    ],
    "expense_approvals": [
        "expenses waiting for approval", "which bills need approval", "pending expenses", "approval queue",
        "anything to approve in finance", "expenses to approve", "pending bills", "how many expenses are pending",
        "unapproved expenses",
    ],
    "project_list": [
        "which projects am i on", "list my projects", "show my projects", "how many projects do i have",
        "what projects are there", "my sites", "which sites do i work on", "all projects",
    ],
    "project_details": [
        "when does the project end", "project end date", "when did the project start", "where is the site",
        "project location", "who is the client", "project details", "project deadline", "how many days are left",
                "project information", "client name", "is the project active", "when will the project be completed",
        "completion date", "when will the house be ready",
    ],
    "area_list": [
        "which areas are there", "list the areas", "how many areas does the project have", "show all areas",
        "what rooms are in the project", "areas of the site", "name the areas",
    ],
    "team": [
        "who is on the team", "who is the project manager", "who is the site engineer", "team members",
        "who works on this project", "list the workers", "project members", "who is my manager", "members of the site",
    ],
    "next_stage": [
        "what is the next stage", "what comes next in the kitchen", "next work for the staircase",
        "what should we do next", "what is next after brickwork", "upcoming stage", "next step for the area",
    ],
    "schedule": [
        "when is plastering planned", "planned dates", "schedule of the kitchen", "when will painting start",
        "when should brickwork finish", "planned start date", "planned end date", "timeline of the area",
        "show the schedule", "when is the slab due",
    ],
    "due_soon": [
        "what is due this week", "what starts this week", "upcoming work", "what is planned for next week",
        "what has to finish soon", "deadlines this week", "work due soon", "what is coming up",
    ],
    "recent_uploads": [
        "latest photos", "recent uploads", "what was uploaded today", "newest photos", "last photo uploaded",
        "who uploaded photos recently", "new photos from site", "recent site photos",
        "what photos were uploaded today", "photos uploaded this week",
    ],
    "rejected_photos": [
        "which photos were rejected", "rejected photos", "photos sent back", "flagged images list",
        "photos that need retake on site", "why was the photo rejected", "how many photos were rejected",
    ],
    "photo_count": [
        "how many photos were uploaded", "total photos", "photo count", "number of photos",
        "how many images do we have", "photos per area", "photo statistics", "how many approved photos",
    ],
    "ai_queue": [
        "is the ai worker running", "photos waiting for ai", "ai analysis pending", "is analysis stuck",
        "how many analyses are queued", "ai queue", "has the ai finished", "pending ai jobs",
    ],
    "notifications": [
        "any notifications", "my notifications", "unread notifications", "what alerts do i have",
        "do i have new messages", "show my alerts", "anything new for me",
    ],
    "vendor_spend": [
        "how much did we pay the vendor", "spending by vendor", "vendor payments", "which vendor got the most money",
        "list the vendors", "top vendors", "how much was paid to the supplier", "supplier payments",
    ],
    "biggest_expenses": [
        "biggest expenses", "largest bills", "top expenses", "most expensive item", "highest payments",
        "where is most money going", "costliest purchases",
    ],
    "spend_vs_progress": [
        "is spending in line with progress", "spending vs progress", "are we spending too fast",
        "money spent compared to work done", "is the cost matching the progress", "spend gap",
    ],
    "recent_activity": [
        "what happened today", "recent activity", "latest changes", "what changed recently", "activity log",
        "who did what today", "audit trail", "recent actions on the project",
    ],
    "stage_info": [
        "what are the eight stages", "list the construction stages", "stage weights", "what is the order of stages",
        "how much is each stage worth", "explain the stages", "what stages does vastunetra track",
    ],
    "progress_method": [
        "how is progress calculated", "what is verified progress", "what is reported progress",
        "how does the ai estimate work", "what does confidence mean", "how does the authenticity check work",
        "difference between verified and reported", "why requires manual verification", "how does the ai work",
    ],
    "whoami": [
        "who am i", "who am i logged in as", "logged in as", "what is my role", "which account is this", "am i a manager", "my role", "what is my name",
    ],
    "open_page": [
        "open finance", "go to reports", "take me to upload", "open upload page", "show the finance page",
        "open my payments", "go to review", "open projects", "open ai verification", "go to dashboard",
    ],
}

INTENT_LABELS = {
    "help": "what I can answer",
    "greeting": "a greeting",
    "thanks": "thanks",
    "project_progress": "project progress",
    "area_stage": "the stage of an area",
    "area_ai": "the AI estimate of an area",
    "delays": "delayed stages",
    "photos_waiting": "photos waiting for review",
    "suspicious_photo": "suspicious photos",
    "my_photos": "your photos",
    "my_payments": "your payments",
    "budget_summary": "the project budget",
    "stage_spend": "spending on a stage or category",
    "expense_approvals": "expenses waiting for approval",
    "open_page": "opening a page",
    "project_list": "your projects",
    "project_details": "project details",
    "area_list": "the areas of a project",
    "team": "the project team",
    "next_stage": "the next stage of an area",
    "schedule": "planned stage dates",
    "due_soon": "work due soon",
    "recent_uploads": "recent photos",
    "rejected_photos": "rejected photos",
    "photo_count": "photo counts",
    "ai_queue": "the AI analysis queue",
    "notifications": "your notifications",
    "vendor_spend": "spending by vendor",
    "biggest_expenses": "the biggest expenses",
    "spend_vs_progress": "spending vs progress",
    "recent_activity": "recent activity",
    "stage_info": "the construction stages",
    "progress_method": "how figures are calculated",
    "whoami": "your account",
}
INTENTS = tuple(INTENT_EXAMPLES)

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "am", "do", "does", "did", "of", "in", "on", "at",
    "to", "for", "and", "or", "it", "this", "that", "these", "those", "me", "my", "i", "we", "our", "you", "your",
    "please", "pls", "plz", "can", "could", "would", "will", "tell", "show", "give", "about", "with", "so", "far",
    "now", "today", "there", "any", "all", "has", "have", "had", "how", "what", "which", "who", "when", "where",
    "why", "much", "many", "us", "get", "got",
}
# Question words are not meaningful on their own but matter in pairs ("how much", "why was").
KEEP_IN_PAIRS = {"how", "what", "which", "why", "much", "many", "my", "me", "i"}


def normalize(text: str) -> str:
    text = text.lower().replace("’", "'")
    text = re.sub(r"[^a-z0-9%₹ ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _stem(word: str) -> str:
    for suffix in ("ings", "ing", "ies", "ed", "es", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)] + ("y" if suffix == "ies" else "")
    return word


def tokens(text: str) -> list[str]:
    return [_stem(w) for w in normalize(text).split()]


def features(text: str) -> Counter:
    words = tokens(text)
    feats: Counter = Counter()
    content = [w for w in words if w not in STOPWORDS]
    for w in content:
        feats["w:" + w] += 1.0
        padded = f"#{w}#"
        for i in range(len(padded) - 3):
            feats["c:" + padded[i:i + 4]] += 0.3          # letter groups: survive small typos
    kept = [w for w in words if w not in STOPWORDS or w in KEEP_IN_PAIRS]
    for a, b in zip(kept, kept[1:]):
        feats[f"b:{a}_{b}"] += 1.2
    return feats


class IntentMatcher:
    """TF-IDF + cosine similarity against the example questions. Score of a type = best example similarity."""

    name = "built-in TF-IDF matcher (local, no model download)"

    def __init__(self, examples: dict[str, list[str]] = INTENT_EXAMPLES):
        docs = [(intent, features(q)) for intent, qs in examples.items() for q in qs]
        df: Counter = Counter()
        for _, f in docs:
            df.update(f.keys())
        n = len(docs)
        self.idf = {k: math.log((n + 1) / (c + 1)) + 1.0 for k, c in df.items()}
        self.docs = [(intent, self._vector(f)) for intent, f in docs]

    def _vector(self, f: Counter) -> dict:
        v = {k: x * self.idf.get(k, 0.0) for k, x in f.items() if k in self.idf}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {k: x / norm for k, x in v.items()}

    def scores(self, text: str) -> list[tuple[str, float]]:
        q = self._vector(features(text))
        best: dict[str, float] = {}
        for intent, d in self.docs:
            s = sum(x * d.get(k, 0.0) for k, x in q.items())
            if s > best.get(intent, 0.0):
                best[intent] = s
        return sorted(best.items(), key=lambda kv: -kv[1])


# ------------------------------------------------------------- entities ----

STAGE_WORDS = {
    "excavation": ("excavation", "excavate", "digging", "dig", "earthwork", "earth work", "trench"),
    "foundation": ("foundation", "footing", "footings", "plinth", "pcc"),
    "rcc_structure": ("rcc", "structure", "slab", "column", "columns", "beam", "beams", "concrete", "casting",
                      "frame", "rcc structure"),
    "brickwork": ("brickwork", "brick", "bricks", "masonry", "block work", "blockwork"),
    "plastering": ("plastering", "plaster", "plastered"),
    "flooring": ("flooring", "floor tiles", "tiles", "tiling", "tile"),
    "painting": ("painting", "paint", "painted", "colour", "color"),
    "finishing": ("finishing", "finishes", "fittings", "fixtures"),
}
CATEGORY_WORDS = {
    "material": ("material", "materials", "cement", "steel", "sand"),
    "labour": ("labour", "labor", "wages", "workers pay"),
    "equipment": ("equipment", "machine", "machinery", "rental"),
    "subcontractor": ("subcontractor", "sub contractor", "contractor", "subcontract"),
    "overheads": ("overheads", "overhead"),
    "other": ("other expenses", "miscellaneous"),
}
PAGES = {
    "dashboard": ("dashboard", "home"),
    "projects": ("projects", "project list"),
    "upload": ("upload", "take photo", "send photo", "camera"),
    "ai_verification": ("ai verification", "verification page", "verify photos"),
    "review": ("review", "to review", "review page"),
    "authenticity": ("authenticity queue", "authenticity"),
    "my_photos": ("my photos",),
    "finance": ("finance", "expenses page", "budget page"),
    "my_payments": ("my payments", "payments page"),
    "reports": ("reports", "report", "analytics", "pdf"),
    "users": ("users", "user management"),
}
PAGE_LABELS = {"dashboard": "Dashboard", "projects": "Projects", "upload": "Upload photos",
               "ai_verification": "AI verification", "review": "To review", "authenticity": "Authenticity queue",
               "my_photos": "My photos", "finance": "Finance", "my_payments": "My payments", "reports": "Reports",
               "users": "User management"}
assert set(STAGE_WORDS) == set(STAGES) and set(CATEGORY_WORDS) == set(FINANCE_CATEGORIES)
assert set(STAGE_LABELS) == set(STAGES) and set(CATEGORY_LABELS) == set(FINANCE_CATEGORIES)

SPEND_WORDS = {"spent", "spend", "spending", "cost", "costs", "costed", "expense", "expenses", "expenditure",
               "kharch", "kharcha", "paid", "budget"}
APPROVAL_WORDS = {"approve", "approval", "approvals", "approving", "unapproved", "pending"}
FINANCE_ITEM_WORDS = {"expense", "expenses", "bill", "bills", "entries", "entry", "transaction", "transactions",
                      "finance"}
OPEN_WORDS = ("open ", "go to ", "goto ", "take me", "navigate", "show me the page", "show the page")
AI_WORDS = {"ai", "estimate", "estimated", "confidence", "confident", "detect", "detected", "analysis"}


def _phrase_in(phrase: str, text: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", text) is not None


def find_keyed(text: str, table: dict[str, tuple[str, ...]]) -> str | None:
    """Longest phrase wins, so "rcc structure" beats "structure"."""
    norm = f" {normalize(text)} "
    hits = [(len(p), key) for key, phrases in table.items() for p in phrases if _phrase_in(p, norm)]
    return max(hits)[1] if hits else None


NAME_STOPWORDS = STOPWORDS | {"floor", "area", "room", "project", "site", "house", "demo", "g", "1", "-", "stage",
                              "progress", "budget"}


def _name_words(name: str) -> set[str]:
    return {w for w in tokens(name) if w not in NAME_STOPWORDS and len(w) > 1}


def find_named(text: str, items: list, name=lambda x: x.name) -> object | None:
    """Best item whose name shares a distinctive word with the question (small typos allowed)."""
    q = [w for w in tokens(text) if w not in STOPWORDS and len(w) > 2]
    if not q:
        return None
    norm = normalize(text)
    best, best_score = None, 0.0
    for it in items:
        full = normalize(name(it))
        if full and _phrase_in(full, norm):
            return it                                         # whole name typed
        words = _name_words(name(it))
        if not words:
            continue
        score = 0.0
        for w in words:
            score += max((1.0 if w == x else (0.8 if SequenceMatcher(None, w, x).ratio() >= 0.84 else 0.0))
                         for x in q)
        score /= len(words) ** 0.5
        if score > best_score:
            best, best_score = it, score
    return best if best_score >= 0.7 else None


def keyword_rules(text: str, stage: str | None, category: str | None, page: str | None) -> str | None:
    """Clear cases decided by keywords before the similarity score."""
    words = set(tokens(text)) | set(normalize(text).split())
    norm = f" {normalize(text)} "
    if page and any(w in norm for w in OPEN_WORDS):
        return "open_page"
    if words & APPROVAL_WORDS and words & FINANCE_ITEM_WORDS and not words & {"photo", "photos", "image"}:
        return "expense_approvals"
    if words & SPEND_WORDS and (stage or category):
        return "stage_spend"
    norm_text = normalize(text)
    if re.match(r"^(who am i|whoami|what is my role|what's my role|my role)\b", norm_text):
        return "whoami"
    if re.match(r"^(how (does|do|is|are)|what does|what do|explain how|why does)\b", norm_text) and \
            words & {"calculated", "calculate", "work", "works", "mean", "means", "computed", "decided", "check",
                     "checked", "measured"}:
        return "progress_method"
    if words & {"worker", "queue", "queued", "running", "stuck", "jobs", "job"} and words & {"ai", "analysis",
                                                                                         "analyses"}:
        return "ai_queue"
    if re.match(r"^who (is|are)\b", norm_text) and words & {"pm", "manager", "managers", "engineer", "engineers",
                                                             "worker", "workers", "team", "members", "member",
                                                             "labour", "staff"}:
        return "team"
    if re.match(r"^(what is|what's|whats|explain|define|meaning of) (the )?[a-z ]{3,20}\??$", normalize(text)) \
            and stage and not words & {"status", "progress", "done", "finished", "complete", "spent", "cost"} \
            and not re.search(r" (in|of|at|for) ", normalize(text)):
        return "stage_info"
    if words & {"when", "planned", "schedule", "due", "deadline"} and stage and not words & {"spent", "cost"}:
        return "schedule"
    if words & {"vendor", "vendors", "supplier", "suppliers"}:
        return "vendor_spend"
    if words & {"fake", "genuine", "suspicious", "suspect", "manipulated", "authentic", "authenticity", "generated",
                "edited", "flagged", "tampered"}:
        return "suspicious_photo"
    if words & AI_WORDS and not words & SPEND_WORDS:
        return "area_ai"
    return None
