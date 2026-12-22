"""Application configuration. All secrets come from the root .env file."""
import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[2]
load_dotenv(ROOT_DIR / ".env")


def _int_env(name: str, default: int) -> int:
    return int(os.getenv(name, default))


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL")
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    JWT_TOKEN_LOCATION = ["headers"]
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=_int_env("JWT_ACCESS_MINUTES", 15))
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=_int_env("JWT_REFRESH_DAYS", 7))

    CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER") or str(ROOT_DIR / "uploads")
    BCRYPT_ROUNDS = 12
    MAX_PER_PAGE = 100

    # Module 3 - image uploads
    STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "local")
    MAX_IMAGE_BYTES = _int_env("MAX_IMAGE_MB", 10) * 1024 * 1024
    MAX_CONTENT_LENGTH = 25 * 1024 * 1024  # whole request (two photos + form fields)
    MIN_IMAGE_LONG_SIDE = _int_env("MIN_IMAGE_LONG_SIDE", 640)
    MIN_IMAGE_SHORT_SIDE = _int_env("MIN_IMAGE_SHORT_SIDE", 480)
    MAX_IMAGE_PIXELS = 50_000_000
    THUMBNAIL_SIZE = 400

    # Module 4 - AI analysis. Model ids / threshold are read by vastunetra_ai.config from env.
    # Site photos must carry GPS coordinates in their EXIF; photos without them are refused.
    REQUIRE_PHOTO_GPS = os.getenv("REQUIRE_PHOTO_GPS", "true").lower() in ("1", "true", "yes")
    # The "previous" photo of a comparison always comes from the database (latest approved photo of the area).
    # An uploaded previous photo is refused unless this is on (seed-demo turns it on for its own photo pairs only).
    ALLOW_UPLOADED_PREVIOUS = os.getenv("ALLOW_UPLOADED_PREVIOUS", "false").lower() in ("1", "true", "yes")
    AI_AUTO_ANALYSE = os.getenv("AI_AUTO_ANALYSE", "true").lower() in ("1", "true", "yes")
    AI_PIPELINE_FACTORY = None  # tests inject a stand-in; None = load the real models
    # Module 5 - authenticity checks on every uploaded photo.
    AI_AUTO_AUTHENTICITY = os.getenv("AI_AUTO_AUTHENTICITY", "true").lower() in ("1", "true", "yes")
    AI_AUTHENTICITY_FACTORY = None  # tests inject a stand-in; None = load the real checker
    # Module 6 - "today" for stage dates and delays is the site's local date (India: +05:30)
    SITE_UTC_OFFSET = os.getenv("SITE_UTC_OFFSET", "+05:30")
    DELAY_CHECK_INTERVAL_MINUTES = int(os.getenv("DELAY_CHECK_INTERVAL_MINUTES", "60"))
    # Module 7 - finance. Spend vs progress: flag when spent % is at least GAP points ahead of verified %,
    # once at least MIN % of the budget is spent. A budget line is "near limit" from NEAR %.
    FINANCE_SPEND_GAP_POINTS = float(os.getenv("FINANCE_SPEND_GAP_POINTS", "20"))
    FINANCE_MIN_SPEND_PERCENT = float(os.getenv("FINANCE_MIN_SPEND_PERCENT", "10"))
    FINANCE_NEAR_LIMIT_PERCENT = float(os.getenv("FINANCE_NEAR_LIMIT_PERCENT", "90"))
    MAX_RECEIPT_BYTES = _int_env("MAX_RECEIPT_MB", 10) * 1024 * 1024
    # Ask VastuNetra - English text chat assistant (read-only, answers only from real data).
    ASSISTANT_ENABLED = os.getenv("ASSISTANT_ENABLED", "true").lower() in ("1", "true", "yes")
    ASSISTANT_MATCH_THRESHOLD = float(os.getenv("ASSISTANT_MATCH_THRESHOLD", "0.35"))
    ASSISTANT_CONFIRM_THRESHOLD = float(os.getenv("ASSISTANT_CONFIRM_THRESHOLD", "0.22"))
    ASSISTANT_RATE_PER_MINUTE = _int_env("ASSISTANT_RATE_PER_MINUTE", 30)
    AI_ASSISTANT_FACTORY = None  # tests may inject a stand-in matcher; None = the built-in matcher


class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SECRET_KEY = "test-secret-key"
    JWT_SECRET_KEY = "test-jwt-secret-key-that-is-at-least-32-bytes"
    BCRYPT_ROUNDS = 4  # fast hashing in tests only
    # Most tests build comparisons from uploaded pairs; tests of the database-only rule switch this off.
    ALLOW_UPLOADED_PREVIOUS = True


class ProductionConfig(Config):
    DEBUG = False


CONFIGS = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
