"""Tests for human-friendly duration parsing and formatting."""

import pytest

from olx_parser.duration import (
    format_account_age,
    format_listing_age,
    parse_duration_days,
    parse_duration_hours,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("30m", 0.5),
        ("6h", 6.0),
        ("24h", 24.0),
        ("2d", 48.0),
        ("2w", 336.0),
        ("1mo", 720.0),
        ("1y", 8760.0),
        ("12", 12.0),
        ("any", None),
        ("", None),
        (None, None),
    ],
)
def test_parse_duration_hours(raw, expected):
    result = parse_duration_hours(raw)
    if expected is None:
        assert result is None
    else:
        assert result == pytest.approx(expected)


def test_parse_duration_days():
    assert parse_duration_days("180d") == pytest.approx(180.0)
    assert parse_duration_days("1y") == pytest.approx(365.0)
    assert parse_duration_days("12h") == pytest.approx(0.5)
    assert parse_duration_days(30) == pytest.approx(30.0)


def test_parse_duration_invalid():
    with pytest.raises(ValueError):
        parse_duration_hours("invalid")
    with pytest.raises(ValueError):
        parse_duration_hours(-5)


def test_formatters():
    assert format_listing_age(None) == "Unknown"
    assert format_listing_age(0.5) == "30m"
    assert format_listing_age(3.5) == "3h 30m"
    assert format_listing_age(24.0) == "24h"
    assert format_listing_age(72.0) == "3d"
    assert format_account_age(None) == "Unknown"
    assert format_account_age(0.4) == "<1d"
    assert format_account_age(14) == "14d"
    assert format_account_age(185) == "6m"
    assert format_account_age(365 * 4 + 95) == "4y 3m"
