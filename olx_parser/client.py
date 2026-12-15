"""Async OLX.ua public offers API client with proxy, rate limiting, and retries."""

from __future__ import annotations

import asyncio
import json
import os
import random
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

from olx_parser.filters import deduplicate_offers
from olx_parser.models import Offer, SearchRequest
from olx_parser.normalizer import normalize_offer, parse_iso_datetime
from olx_parser.url_parser import lookup_city_id, parse_olx_search_url


_CREDENTIAL_URL_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://)([^/\s:@]+):([^/\s@]+)@")


def _redact_credentials(text: str) -> str:
    """Mask embedded credentials in proxy/HTTP URLs before surfacing error strings."""
    return _CREDENTIAL_URL_RE.sub(r"\1***:***@", text)


OLX_UA_BASE = "https://www.olx.ua"
OFFERS_ENDPOINT = f"{OLX_UA_BASE}/api/v1/offers/"
FRIENDLY_LINKS_ENDPOINT = f"{OLX_UA_BASE}/api/v1/friendly-links/query-params"
DEFAULT_PAGE_LIMIT = 40

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "uk-UA,uk;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": "https://www.olx.ua/uk/",
    "Origin": "https://www.olx.ua",
}


class OlxApiError(RuntimeError):
    """Base error for OLX.ua API failures."""


class OlxBlockedError(OlxApiError):
    """Raised when OLX.ua CloudFront WAF returns HTTP 403."""


@dataclass
class FetchResult:
    """Raw fetch outcome from OLX.ua or a local fixture."""

    offers: list[Offer]
    source_label: str
    fetched_at: datetime
    pages_fetched: int = 0
    warnings: list[str] = field(default_factory=list)
    effective_price_min: float | None = None
    effective_price_max: float | None = None
    effective_currency: str | None = None
    effective_seller_type: str | None = None
    effective_delivery_only: bool = False


class OlxClient:
    """Async HTTP client for OLX.ua's public /api/v1/offers/ JSON endpoint."""

    def __init__(
        self,
        *,
        proxy: str | None = None,
        delay_seconds: float = 0.6,
        concurrency: int = 2,
        timeout_seconds: float = 20.0,
        max_retries: int = 3,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.proxy = proxy or os.environ.get("OLX_PROXY") or None
        self.delay_seconds = max(0.0, delay_seconds)
        self.concurrency = max(1, concurrency)
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self._transport = transport
        self._semaphore = asyncio.Semaphore(self.concurrency)

    def _create_http_client(self) -> httpx.AsyncClient:
        kwargs: dict[str, Any] = {
            "headers": DEFAULT_HEADERS,
            "timeout": httpx.Timeout(self.timeout_seconds),
            "follow_redirects": True,
            "http2": self._transport is None,
        }
        if self._transport is not None:
            kwargs["transport"] = self._transport
        elif self.proxy:
            kwargs["proxy"] = self.proxy
        return httpx.AsyncClient(**kwargs)

    async def _request_json(
        self,
        client: httpx.AsyncClient,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        allow_400: bool = False,
    ) -> tuple[int, dict[str, Any]]:
        """Issue a throttled GET request with retry/backoff on 429 and 5xx."""
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            async with self._semaphore:
                if attempt > 0:
                    backoff = min(15.0, (1.5**attempt) + random.uniform(0.1, 0.5))
                    await asyncio.sleep(backoff)
                elif self.delay_seconds > 0:
                    jitter = self.delay_seconds * random.uniform(0.75, 1.25)
                    await asyncio.sleep(jitter)

                try:
                    resp = await client.get(url, params=params)
                except httpx.HTTPError as exc:
                    last_exc = exc
                    if attempt < self.max_retries:
                        continue
                    safe_msg = _redact_credentials(str(exc))
                    raise OlxApiError(f"Network error contacting OLX.ua: {safe_msg}") from exc

            if resp.status_code == 403:
                raise OlxBlockedError(
                    "OLX.ua returned HTTP 403 (CloudFront WAF). Datacenter/VPS IPs are commonly "
                    "blocked by OLX.ua. Run from a residential IP or provide an HTTP/SOCKS5 proxy "
                    "via --proxy / OLX_PROXY (or test offline using --fixture / Sample Dataset)."
                )

            if resp.status_code == 429 or resp.status_code >= 500:
                if attempt < self.max_retries:
                    retry_after = resp.headers.get("Retry-After")
                    if retry_after and retry_after.isdigit():
                        await asyncio.sleep(min(20.0, float(retry_after)))
                    continue
                raise OlxApiError(
                    f"OLX.ua returned HTTP {resp.status_code} after {self.max_retries + 1} attempts."
                )

            if resp.status_code == 400 and allow_400:
                try:
                    return 400, resp.json()
                except ValueError:
                    return 400, {}

            if resp.status_code >= 400:
                raise OlxApiError(f"OLX.ua API error HTTP {resp.status_code}: {resp.text[:300]}")

            try:
                return resp.status_code, resp.json()
            except ValueError as exc:
                raise OlxApiError("OLX.ua returned non-JSON response.") from exc

        raise OlxApiError(f"Failed to fetch from OLX.ua: {last_exc}")

    async def _resolve_friendly_path(
        self, client: httpx.AsyncClient, friendly_path: str
    ) -> dict[str, Any]:
        """Resolve an OLX.ua category/city URL slug into API query params."""
        if not friendly_path:
            return {}
        endpoint = f"{FRIENDLY_LINKS_ENDPOINT}/{friendly_path.strip('/')}/"
        try:
            status, payload = await self._request_json(client, endpoint, allow_400=True)
        except OlxApiError:
            return {}
        if status != 200 or not isinstance(payload, dict):
            return {}
        data = payload.get("data")
        return data if isinstance(data, dict) else {}

    async def fetch(self, req: SearchRequest, *, now: datetime | None = None) -> FetchResult:
        """Fetch and normalize listings from OLX.ua for the given SearchRequest."""
        ref_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        warnings: list[str] = []
        api_params: dict[str, Any] = {}

        effective_price_min = req.price_min
        effective_price_max = req.price_max
        effective_currency = req.currency
        effective_seller_type = req.seller_type if req.seller_type != "all" else None
        effective_delivery_only = req.delivery_only

        source_label: str

        async with self._create_http_client() as client:
            if req.url:
                parsed_url = parse_olx_search_url(req.url)
                source_label = parsed_url.original_url
                if parsed_url.friendly_path:
                    resolved = await self._resolve_friendly_path(client, parsed_url.friendly_path)
                    if resolved:
                        api_params.update(resolved)
                    else:
                        warnings.append(
                            f"Could not resolve category/city path '{parsed_url.friendly_path}' via "
                            "OLX friendly-links API; falling back to URL query filters."
                        )
                api_params.update(parsed_url.api_params)
                if effective_price_min is None and parsed_url.price_min is not None:
                    effective_price_min = parsed_url.price_min
                if effective_price_max is None and parsed_url.price_max is not None:
                    effective_price_max = parsed_url.price_max
                if effective_currency is None and parsed_url.currency is not None:
                    effective_currency = parsed_url.currency
                if effective_seller_type is None and parsed_url.seller_type is not None:
                    effective_seller_type = parsed_url.seller_type
                if parsed_url.delivery_only:
                    effective_delivery_only = True
            else:
                parts = []
                if req.query:
                    query_str = req.query
                    if req.exclude_words:
                        negated = " ".join(f"-{w.strip()}" for w in req.exclude_words if w.strip())
                        query_str = f"{query_str} {negated}".strip()
                    api_params["query"] = query_str
                    parts.append(f'"{req.query}"')
                if req.category_id is not None:
                    api_params["category_id"] = req.category_id
                    parts.append(f"cat:{req.category_id}")
                resolved_city_id = req.city_id or lookup_city_id(req.city)
                if resolved_city_id is not None:
                    api_params["city_id"] = resolved_city_id
                    parts.append(req.city or f"city:{resolved_city_id}")
                elif req.city:
                    parts.append(req.city)
                    warnings.append(
                        f"City '{req.city}' not in built-in OLX city ID map; applying client-side city match."
                    )
                if req.region_id is not None:
                    api_params["region_id"] = req.region_id
                if req.distance_km is not None and "city_id" in api_params:
                    api_params["distance"] = req.distance_km

                source_label = " · ".join(parts) if parts else "OLX.ua All Listings"

            # Apply explicit overrides from SearchRequest
            if req.price_min is not None:
                api_params["filter_float_price:from"] = req.price_min
            if req.price_max is not None:
                api_params["filter_float_price:to"] = req.price_max
            if effective_currency:
                api_params["currency"] = effective_currency
            if req.seller_type != "all":
                api_params["owner_type"] = req.seller_type
            if req.delivery_only:
                api_params["courier"] = "1"
            if "sort_by" not in api_params:
                api_params["sort_by"] = req.olx_sort

            collected: list[Offer] = []
            seen_ids: set[int] = set()
            pages_fetched = 0
            offset = 0
            next_url: str | None = None
            price_filter_stripped = False

            while pages_fetched < req.max_pages and len(collected) < req.max_items:
                limit = min(DEFAULT_PAGE_LIMIT, max(10, req.max_items - len(collected)))

                if next_url:
                    status, payload = await self._request_json(client, next_url, allow_400=True)
                else:
                    page_params = {**api_params, "offset": offset, "limit": limit}
                    status, payload = await self._request_json(
                        client, OFFERS_ENDPOINT, params=page_params, allow_400=True
                    )

                # OLX rejects filter_float_price:* with HTTP 400 on non-leaf/broad queries.
                if (
                    status == 400
                    and not price_filter_stripped
                    and (
                        "filter_float_price:from" in api_params
                        or "filter_float_price:to" in api_params
                    )
                ):
                    api_params.pop("filter_float_price:from", None)
                    api_params.pop("filter_float_price:to", None)
                    price_filter_stripped = True
                    next_url = None
                    warnings.append(
                        "OLX rejected server-side price bounds for this broad query (HTTP 400); "
                        "retried without server price params and applying price filter client-side."
                    )
                    continue

                if status == 400:
                    detail = payload.get("error", {}).get("detail") if isinstance(payload, dict) else ""
                    raise OlxApiError(f"OLX.ua rejected query parameters (HTTP 400): {detail}")

                pages_fetched += 1
                raw_items = payload.get("data") if isinstance(payload, dict) else None
                if not isinstance(raw_items, list) or not raw_items:
                    break

                page_offers: list[Offer] = []
                for raw_item in raw_items:
                    if not isinstance(raw_item, dict) or "id" not in raw_item:
                        continue
                    offer = normalize_offer(raw_item, now=ref_now)
                    page_offers.append(offer)
                    if offer.offer_id not in seen_ids:
                        seen_ids.add(offer.offer_id)
                        collected.append(offer)
                        if len(collected) >= req.max_items:
                            break

                # Early stop when fetching newest-first and organic ads already exceed max listing age
                if (
                    api_params.get("sort_by") == "created_at:desc"
                    and req.max_listing_age_hours_hint is not None
                ):
                    organic = [o for o in page_offers if not o.is_promoted and o.listing_age_hours is not None]
                    if organic and all(
                        (o.listing_age_hours or 0.0) > req.max_listing_age_hours_hint for o in organic
                    ):
                        break

                links = payload.get("links") if isinstance(payload, dict) else None
                next_href = None
                if isinstance(links, dict) and isinstance(links.get("next"), dict):
                    next_href = links["next"].get("href")

                if next_href and isinstance(next_href, str):
                    next_url = next_href
                else:
                    if len(raw_items) < limit:
                        break
                    offset += len(raw_items)
                    next_url = None

        return FetchResult(
            offers=deduplicate_offers(collected),
            source_label=source_label,
            fetched_at=ref_now,
            pages_fetched=pages_fetched,
            warnings=warnings,
            effective_price_min=effective_price_min,
            effective_price_max=effective_price_max,
            effective_currency=effective_currency,
            effective_seller_type=effective_seller_type,
            effective_delivery_only=effective_delivery_only,
        )


def _shift_iso_timestamp(value: str | None, delta: timedelta) -> str | None:
    dt = parse_iso_datetime(value)
    if dt is None:
        return value
    return (dt + delta).isoformat()


def load_fixture_offers(
    fixture_path: str | Path,
    *,
    now: datetime | None = None,
    shift_to_now: bool = True,
) -> FetchResult:
    """Load and normalize OLX.ua offers from a local JSON fixture file."""
    path = Path(fixture_path)
    if not path.is_file():
        raise FileNotFoundError(f"Fixture file not found: {path}")

    ref_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    payload = json.loads(path.read_text(encoding="utf-8"))

    raw_items: list[dict[str, Any]]
    delta = timedelta(0)
    if isinstance(payload, dict):
        raw_items = payload.get("data") or []
        meta = payload.get("metadata") or {}
        generated_at = parse_iso_datetime(meta.get("fixture_generated_at"))
        if shift_to_now and generated_at is not None:
            delta = ref_now - generated_at
    elif isinstance(payload, list):
        raw_items = payload
    else:
        raise ValueError("Fixture JSON must be a list of offers or an object with a 'data' list.")

    offers: list[Offer] = []
    for item in raw_items:
        if not isinstance(item, dict) or "id" not in item:
            continue
        item_copy = json.loads(json.dumps(item))
        if delta != timedelta(0):
            for key in ("created_time", "last_refresh_time", "valid_to_time"):
                if item_copy.get(key):
                    item_copy[key] = _shift_iso_timestamp(item_copy[key], delta)
            user = item_copy.get("user")
            if isinstance(user, dict):
                for ukey in ("created", "last_seen"):
                    if user.get(ukey):
                        user[ukey] = _shift_iso_timestamp(user[ukey], delta)
        offers.append(normalize_offer(item_copy, now=ref_now))

    return FetchResult(
        offers=deduplicate_offers(offers),
        source_label=f"Fixture: {path.name}",
        fetched_at=ref_now,
        pages_fetched=1,
    )
