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
    if words & {"fake", "genuine", "suspicious", "suspect", "manipulated", "authentic", "authenticity", "generated",
                "edited", "flagged", "tampered"}:
        return "suspicious_photo"
    if words & AI_WORDS and not words & SPEND_WORDS:
        return "area_ai"
    return None
