"""Tests for SQLite seen-listing history and price-drop detection."""

from datetime import datetime, timezone

from olx_parser.models import Offer
from olx_parser.storage import HistoryStore


def _offer(oid: int, price: float) -> Offer:
    return Offer(
        offer_id=oid,
        url=f"https://www.olx.ua/d/uk/obyavlenie/ID{oid}.html",
        title=f"Item {oid}",
        price=price,
        currency="UAH",
        created_time=datetime(2026, 12, 14, 10, 0, 0, tzinfo=timezone.utc),
        seller_created_at=datetime(2019, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
        listing_age_hours=24.0,
        seller_account_age_days=2900.0,
    )


def test_sqlite_tracks_new_seen_and_price_drops(tmp_path):
    store = HistoryStore(tmp_path / "test.db")
    t1 = datetime(2026, 12, 15, 8, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 12, 15, 10, 0, 0, tzinfo=timezone.utc)

    run1_id, enriched1, new1 = store.record_run(
        source_label="iphone",
        request_data={"query": "iphone"},
        offers=[_offer(1, 20000), _offer(2, 15000)],
        now=t1,
    )
    assert run1_id == 1
    assert new1 == 2
    assert all(o.is_new for o in enriched1)
    assert all(o.price_delta is None for o in enriched1)

    # Second run: #1 dropped price by 1500 UAH, #2 unchanged, #3 is newly appeared
    run2_id, enriched2, new2 = store.record_run(
        source_label="iphone",
        request_data={"query": "iphone"},
        offers=[_offer(1, 18500), _offer(2, 15000), _offer(3, 25000)],
        now=t2,
    )
    assert run2_id == 2
    assert new2 == 1

    by_id = {o.offer_id: o for o in enriched2}
    assert by_id[1].is_new is False
    assert by_id[1].price_delta == -1500.0
    assert by_id[2].is_new is False
    assert by_id[2].price_delta is None
    assert by_id[3].is_new is True
    assert store.total_tracked_listings() == 3

    runs = store.list_runs()
    assert [r.run_id for r in runs] == [2, 1]

    reloaded = store.get_run(run2_id, now=t2)
    assert reloaded is not None
    summary, reloaded_offers = reloaded
    assert summary.run_id == 2
    assert len(reloaded_offers) == 3
    assert {o.offer_id: o.price_delta for o in reloaded_offers}[1] == -1500.0
