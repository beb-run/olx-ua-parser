"""Tests for listing age thresholds, seller account-age sorting, and marketplace filters."""

from datetime import datetime, timedelta, timezone

from olx_parser.filters import apply_filters_and_sort
from olx_parser.models import FilterAndSortConfig, Offer


def _make_offer(
    offer_id: int,
    *,
    age_hours: float,
    refreshed_hours: float | None = None,
    account_age_days: float | None = 365.0,
    price: float | None = 10000.0,
    seller_type: str = "private",
    is_promoted: bool = False,
    delivery: bool = True,
    is_new: bool = True,
    title: str = "Item",
    city: str = "Київ",
) -> Offer:
    now = datetime(2026, 12, 15, 10, 0, 0, tzinfo=timezone.utc)
    created = now - timedelta(hours=age_hours)
    refreshed = now - timedelta(hours=refreshed_hours if refreshed_hours is not None else age_hours)
    seller_created = now - timedelta(days=account_age_days) if account_age_days is not None else None
    return Offer(
        offer_id=offer_id,
        url=f"https://www.olx.ua/d/uk/obyavlenie/ID{offer_id}.html",
        title=title,
        price=price,
        currency="UAH",
        city=city,
        created_time=created,
        last_refresh_time=refreshed,
        listing_age_hours=age_hours,
        refreshed_age_hours=refreshed_hours if refreshed_hours is not None else age_hours,
        seller_type=seller_type,  # type: ignore[arg-type]
        seller_created_at=seller_created,
        seller_account_age_days=account_age_days,
        is_promoted=is_promoted,
        delivery_available=delivery,
        is_new=is_new,
    )


def test_sort_by_account_age_desc_and_asc_nulls_last():
    offers = [
        _make_offer(1, age_hours=5, account_age_days=30),
        _make_offer(2, age_hours=2, account_age_days=None),
        _make_offer(3, age_hours=10, account_age_days=2500),
        _make_offer(4, age_hours=1, account_age_days=2500),  # tie-break: newer listing first
        _make_offer(5, age_hours=3, account_age_days=500),
    ]

    desc = apply_filters_and_sort(offers, FilterAndSortConfig(sort_by="account_age_desc"))
    assert [o.offer_id for o in desc] == [4, 3, 5, 1, 2]

    asc = apply_filters_and_sort(offers, FilterAndSortConfig(sort_by="account_age_asc"))
    assert [o.offer_id for o in asc] == [1, 5, 4, 3, 2]


def test_listing_age_threshold_created_vs_refreshed():
    offers = [
        _make_offer(1, age_hours=2, refreshed_hours=2),
        _make_offer(2, age_hours=500, refreshed_hours=1),  # bumped old listing!
        _make_offer(3, age_hours=48, refreshed_hours=48),
    ]

    # Created basis <= 24h should only keep #1 (not bumped #2!)
    created_fresh = apply_filters_and_sort(
        offers,
        FilterAndSortConfig(max_listing_age_hours=24, listing_age_basis="created"),
    )
    assert [o.offer_id for o in created_fresh] == [1]

    # Refreshed basis <= 24h keeps both #1 and bumped #2
    refreshed_fresh = apply_filters_and_sort(
        offers,
        FilterAndSortConfig(max_listing_age_hours=24, listing_age_basis="refreshed"),
    )
    assert {o.offer_id for o in refreshed_fresh} == {1, 2}

    # Stale window: >= 24h and <= 100h
    window = apply_filters_and_sort(
        offers,
        FilterAndSortConfig(min_listing_age_hours=24, max_listing_age_hours=100),
    )
    assert [o.offer_id for o in window] == [3]


def test_marketplace_filters_and_deduplication():
    offers = [
        _make_offer(1, age_hours=4, account_age_days=1000, seller_type="private", is_promoted=False, delivery=True, title="iPhone 15"),
        _make_offer(1, age_hours=4, account_age_days=1000, seller_type="private", is_promoted=False, delivery=True, title="iPhone 15"),
        _make_offer(2, age_hours=4, account_age_days=2000, seller_type="business", is_promoted=True, delivery=True, title="iPhone 15 Shop"),
        _make_offer(3, age_hours=4, account_age_days=15, seller_type="private", is_promoted=False, delivery=False, title="iPhone 15 broken"),
    ]

    cfg = FilterAndSortConfig(
        min_account_age_days=180,
        seller_type="private",
        exclude_promoted=True,
        delivery_only=True,
        exclude_words=["broken"],
    )
    result = apply_filters_and_sort(offers, cfg)
    assert [o.offer_id for o in result] == [1]
