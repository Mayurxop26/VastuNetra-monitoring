import re
from datetime import date, datetime, timedelta, timezone

from flask import current_app, has_app_context


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def site_timezone() -> timezone:
    """The site's fixed UTC offset (SITE_UTC_OFFSET, default +05:30 for India; no DST there)."""
    raw = current_app.config.get("SITE_UTC_OFFSET", "+05:30") if has_app_context() else "+05:30"
    m = re.fullmatch(r"([+-])(\d{2}):(\d{2})", raw or "")
    if not m:
        raise ValueError(f"SITE_UTC_OFFSET must look like +05:30, got {raw!r}")
    minutes = int(m.group(2)) * 60 + int(m.group(3))
    return timezone(timedelta(minutes=minutes if m.group(1) == "+" else -minutes))


def site_today() -> date:
    return utcnow().astimezone(site_timezone()).date()


def as_utc(value: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes for timezone-aware columns; they are stored in UTC."""
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def iso_utc(value: datetime | None) -> str | None:
    value = as_utc(value)
    return value.isoformat() if value else None
