"""Tests for OlxClient pagination, deduplication, 400 fallback, 429 retry, and 403 block handling."""

from datetime import datetime, timezone

import httpx
import pytest

from olx_parser.client import OlxBlockedError, OlxClient, load_fixture_offers
from olx_parser.models import SearchRequest
from olx_parser.web.app import SAMPLE_FIXTURE_PATH


def _raw_offer(oid: int, created_time: str, *, promoted: bool = False, price: float = 10000) -> dict:
    return {
        "id": oid,
        "url": f"https://www.olx.ua/d/uk/obyavlenie/ID{oid}.html",
        "title": f"Offer {oid}",
        "created_time": created_time,
        "last_refresh_time": created_time,
        "params": [{"key": "price", "value": {"value": price, "currency": "UAH"}}],
        "user": {"id": oid * 10, "name": "Seller", "created": "2018-01-01T00:00:00+00:00"},
        "promotion": {"top_ad": promoted},
    }


async def test_client_pagination_dedup_and_early_stop():
    now = datetime(2026, 12, 15, 10, 0, 0, tzinfo=timezone.utc)
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        offset = int(request.url.params.get("offset", "0"))
        if offset == 0:
            return httpx.Response(
                200,
                json={
                    "data": [
                        _raw_offer(999, "2026-11-01T10:00:00+00:00", promoted=True),
                        _raw_offer(101, "2026-12-15T09:00:00+00:00"),
                    ],
                    "links": {"next": {"href": "https://www.olx.ua/api/v1/offers/?offset=2&limit=40"}},
                },
            )
        return httpx.Response(
            200,
            json={
                "data": [
                    _raw_offer(999, "2026-11-01T10:00:00+00:00", promoted=True),  # duplicate promoted
                    _raw_offer(102, "2026-12-10T10:00:00+00:00"),  # > 24h -> triggers early stop
                ],
                "links": {"next": {"href": "https://www.olx.ua/api/v1/offers/?offset=4&limit=40"}},
            },
        )

    client = OlxClient(delay_seconds=0, transport=httpx.MockTransport(handler))
    req = SearchRequest(query="iphone", max_pages=5, max_listing_age_hours_hint=24.0)
    res = await client.fetch(req, now=now)

    assert calls == 2  # stopped early before page 3
    assert [o.offer_id for o in res.offers] == [999, 101, 102]


async def test_client_400_price_filter_fallback():
    seen_params = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_params.append(dict(request.url.params))
        if "filter_float_price:from" in request.url.params:
            return httpx.Response(400, json={"error": {"detail": "Price filter not allowed on broad search"}})
        return httpx.Response(
            200,
            json={"data": [_raw_offer(1, "2026-12-15T09:00:00+00:00", price=15000)]},
        )

    client = OlxClient(delay_seconds=0, transport=httpx.MockTransport(handler))
    res = await client.fetch(SearchRequest(query="iphone", price_min=10000, max_pages=1))

    assert len(seen_params) == 2
    assert "filter_float_price:from" in seen_params[0]
    assert "filter_float_price:from" not in seen_params[1]
    assert len(res.offers) == 1
    assert any("HTTP 400" in w for w in res.warnings)


async def test_client_retries_429_and_raises_on_403():
    attempts = 0

    def retry_handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})
        return httpx.Response(200, json={"data": [_raw_offer(5, "2026-12-15T09:00:00+00:00")]})

    client = OlxClient(delay_seconds=0, max_retries=2, transport=httpx.MockTransport(retry_handler))
    res = await client.fetch(SearchRequest(query="laptop", max_pages=1))
    assert attempts == 2
    assert len(res.offers) == 1

    def block_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, text="CloudFront blocked")

    blocked_client = OlxClient(delay_seconds=0, transport=httpx.MockTransport(block_handler))
    with pytest.raises(OlxBlockedError, match="HTTP 403"):
        await blocked_client.fetch(SearchRequest(query="laptop", max_pages=1))


def test_load_bundled_fixture_shifts_timestamps_and_deduplicates():
    now = datetime(2027, 6, 1, 12, 0, 0, tzinfo=timezone.utc)
    res = load_fixture_offers(SAMPLE_FIXTURE_PATH, now=now, shift_to_now=True)
    # 16 entries in JSON with 1 duplicate promoted ID -> 15 unique offers
    assert len(res.offers) == 15
    newest = min(o.listing_age_hours for o in res.offers if o.listing_age_hours is not None)
    assert newest == pytest.approx(25 / 60, abs=0.05)


def test_redact_credentials_masks_proxy_passwords():
    from olx_parser.client import _redact_credentials

    raw = "ConnectError via socks5://alice:s3cr3tPass@proxy.example.com:1080 failed"
    redacted = _redact_credentials(raw)
    assert "s3cr3tPass" not in redacted
    assert "alice" not in redacted
    assert "socks5://***:***@proxy.example.com:1080" in redacted
