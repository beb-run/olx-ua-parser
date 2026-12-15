"""Tests for raw OLX JSON normalization."""

from datetime import datetime, timezone

import pytest

from olx_parser.normalizer import clean_html_text, normalize_offer


def test_clean_html_text():
    raw = "<p>Hello<br/>World</p><p>Price &amp; delivery</p>"
    assert clean_html_text(raw) == "Hello\nWorld\nPrice & delivery"


def test_normalize_offer_full_fields():
    now = datetime(2026, 12, 15, 10, 0, 0, tzinfo=timezone.utc)
    raw = {
        "id": 123456,
        "url": "https://www.olx.ua/d/uk/obyavlenie/test-ID123456.html",
        "title": "  iPhone 15 Pro  ",
        "description": "<p>Good condition<br>Full box</p>",
        "created_time": "2026-12-14T10:00:00+00:00",
        "last_refresh_time": "2026-12-15T08:00:00+00:00",
        "business": False,
        "category": {"id": 37, "type": "electronics"},
        "location": {
            "city": {"name": "Київ"},
            "district": {"name": "Печерський"},
            "region": {"name": "Київська область"},
        },
        "map": {"lat": 50.45, "lon": 30.52},
        "params": [
            {
                "key": "price",
                "name": "Ціна",
                "value": {"value": 30000, "currency": "UAH", "label": "30 000 грн.", "negotiable": True},
            },
            {"key": "state", "name": "Стан", "value": {"key": "used", "label": "Вживане"}},
        ],
        "user": {
            "id": 999,
            "name": "Олександр",
            "created": "2021-12-15T10:00:00+00:00",
            "last_seen": "2026-12-15T09:30:00+00:00",
            "is_online": True,
            "seller_type": "private",
        },
        "promotion": {"top_ad": True, "highlighted": False, "urgent": False},
        "delivery": {"rock": {"active": True}},
        "contact": {"phone": True},
        "photos": [{"link": "https://cdn.example/img;s={width}x{height}"}],
    }

    offer = normalize_offer(raw, now=now)
    assert offer.offer_id == 123456
    assert offer.title == "iPhone 15 Pro"
    assert offer.description == "Good condition\nFull box"
    assert offer.price == 30000.0
    assert offer.currency == "UAH"
    assert offer.negotiable is True
    assert offer.condition == "used"
    assert offer.city == "Київ"
    assert offer.listing_age_hours == pytest.approx(24.0)
    assert offer.refreshed_age_hours == pytest.approx(2.0)
    assert offer.seller_account_age_days == pytest.approx(1826.0, abs=1.0)
    assert offer.seller_type == "private"
    assert offer.is_promoted is True
    assert offer.delivery_available is True
    assert offer.thumbnail_url == "https://cdn.example/img;s=400x400"
    assert offer.photos == ["https://cdn.example/img;s=1200x1200"]


def test_normalize_offer_missing_user_created():
    now = datetime(2026, 12, 15, 10, 0, 0, tzinfo=timezone.utc)
    offer = normalize_offer(
        {
            "id": 777,
            "title": "No Seller Date",
            "created_time": "2026-12-15T09:00:00+00:00",
            "user": {"id": 5, "name": "Anon", "created": None},
        },
        now=now,
    )
    assert offer.seller_created_at is None
    assert offer.seller_account_age_days is None
    assert offer.listing_age_hours == pytest.approx(1.0)
