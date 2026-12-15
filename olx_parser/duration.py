"""Human-friendly duration parsing and formatting for listing and account ages."""

from __future__ import annotations

import re


_DURATION_RE = re.compile(
    r"^\s*(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>m|min|mins|minute|minutes|"
    r"h|hr|hrs|hour|hours|"
    r"d|day|days|"
    r"w|wk|wks|week|weeks|"
    r"mo|mon|month|months|"
    r"y|yr|yrs|year|years)?\s*$",
    re.IGNORECASE,
)

_UNIT_TO_HOURS: dict[str, float] = {
    "m": 1.0 / 60.0,
    "min": 1.0 / 60.0,
    "mins": 1.0 / 60.0,
    "minute": 1.0 / 60.0,
    "minutes": 1.0 / 60.0,
    "h": 1.0,
    "hr": 1.0,
    "hrs": 1.0,
    "hour": 1.0,
    "hours": 1.0,
    "d": 24.0,
    "day": 24.0,
    "days": 24.0,
    "w": 24.0 * 7.0,
    "wk": 24.0 * 7.0,
    "wks": 24.0 * 7.0,
    "week": 24.0 * 7.0,
    "weeks": 24.0 * 7.0,
    "mo": 24.0 * 30.0,
    "mon": 24.0 * 30.0,
    "month": 24.0 * 30.0,
    "months": 24.0 * 30.0,
    "y": 24.0 * 365.0,
    "yr": 24.0 * 365.0,
    "yrs": 24.0 * 365.0,
    "year": 24.0 * 365.0,
    "years": 24.0 * 365.0,
}


def parse_duration_hours(raw: str | float | int | None, *, default_unit: str = "h") -> float | None:
    """Parse a duration string (e.g. '30m', '24h', '7d', '2w', '3mo', '1y') into hours."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        val = float(raw)
        if val < 0:
            raise ValueError(f"Duration must be non-negative, got {raw!r}")
        return val * _UNIT_TO_HOURS[default_unit.lower()]

    text = str(raw).strip()
    if not text or text.lower() in {"none", "any", "inf", "unlimited"}:
        return None

    match = _DURATION_RE.match(text)
    if not match:
        raise ValueError(
            f"Invalid duration {raw!r}. Examples: '30m', '6h', '24h', '7d', '2w', '3mo', '1y'."
        )
    value = float(match.group("value"))
    unit = (match.group("unit") or default_unit).lower()
    return value * _UNIT_TO_HOURS[unit]


def parse_duration_days(raw: str | float | int | None) -> float | None:
    """Parse a duration string into days (bare numbers default to days)."""
    hours = parse_duration_hours(raw, default_unit="d")
    return None if hours is None else hours / 24.0


def format_listing_age(hours: float | None) -> str:
    """Format listing age in hours to a compact human-readable label."""
    if hours is None:
        return "Unknown"
    if hours < 0:
        return "0m"
    if hours < 1.0:
        mins = max(1, int(round(hours * 60)))
        return f"{mins}m"
    if hours < 48.0:
        whole_h = int(hours)
        rem_m = int(round((hours - whole_h) * 60))
        if whole_h < 6 and rem_m >= 5:
            return f"{whole_h}h {rem_m}m"
        return f"{whole_h}h"
    days = hours / 24.0
    if days < 60.0:
        return f"{int(round(days))}d"
    months = days / 30.0
    if months < 24.0:
        return f"{months:.1f}mo"
    years = days / 365.0
    return f"{years:.1f}y"


def format_account_age(days: float | None) -> str:
    """Format seller account age in days to a human-readable label (e.g. '6y 4m', '14d')."""
    if days is None:
        return "Unknown"
    if days < 1.0:
        return "<1d"
    total_days = int(days)
    if total_days < 30:
        return f"{total_days}d"
    if total_days < 365:
        months = total_days // 30
        rem_days = total_days % 30
        if months < 3 and rem_days >= 5:
            return f"{months}m {rem_days}d"
        return f"{months}m"
    years = total_days // 365
    months = (total_days % 365) // 30
    if months > 0:
        return f"{years}y {months}m"
    return f"{years}y"
