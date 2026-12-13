"""Common types for authenticity signals."""
from dataclasses import asdict, dataclass, field
from datetime import datetime

FAMILIES = ("metadata", "pixel_forensics", "copy_move", "reuse", "ai_generated")

TRIGGERED, CLEAR, NOT_APPLICABLE, ERROR = "triggered", "clear", "not_applicable", "error"


@dataclass
class Signal:
    key: str
    family: str
    label: str
    status: str                 # triggered | clear | not_applicable | error
    weight: float               # how much this signal is trusted (0..1), see docs/AI_PIPELINE.md
    strength: float = 0.0       # how strongly it fired (0..1); 0 unless triggered
    strong: bool = False        # may decide "Likely Manipulated" on its own (e.g. AI-generator metadata)
    explanation: str = ""
    evidence: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def triggered(key, family, label, weight, strength, explanation, evidence=None, strong=False) -> Signal:
    return Signal(key, family, label, TRIGGERED, weight, float(min(1.0, max(0.0, strength))), strong,
                  explanation, evidence or {})


def clear(key, family, label, weight, explanation, evidence=None) -> Signal:
    return Signal(key, family, label, CLEAR, weight, 0.0, False, explanation, evidence or {})


def not_applicable(key, family, label, weight, explanation, evidence=None) -> Signal:
    return Signal(key, family, label, NOT_APPLICABLE, weight, 0.0, False, explanation, evidence or {})


def error(key, family, label, weight, exc: Exception) -> Signal:
    return Signal(key, family, label, ERROR, weight, 0.0, False,
                  f"Check could not run: {type(exc).__name__}: {exc}", {})


@dataclass
class ReferencePhoto:
    """An older photo to compare against for reuse detection."""

    image_id: int
    phash: str | None
    same_project: bool
    load_bytes: object = None   # callable () -> bytes, used only for close pHash matches


@dataclass
class AuthenticityContext:
    """Facts the backend knows that are not inside the image file."""

    uploaded_at: datetime | None = None          # UTC
    site_latitude: float | None = None
    site_longitude: float | None = None
    site_radius_m: float | None = None
    pair_role: str | None = None                 # "current" | "previous" | None
    other_captured_at: datetime | None = None    # capture time of the other photo in the pair
    references: list = field(default_factory=list)  # list[ReferencePhoto]
