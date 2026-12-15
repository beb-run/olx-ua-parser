"""Normalize raw OLX.ua /api/v1/offers/ JSON objects into Offer models."""

from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from typing import Any

from olx_parser.models import Offer


_BR_TAG_RE = re.compile(r"<\s*br\s*/?\s*>", re.IGNORECASE)
_BLOCK_END_RE = re.compile(r"</\s*(?:p|div|li|h[1-6])\s*>", re.IGNORECASE)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")


def clean_html_text(raw_html: str | None) -> str:
    """Strip HTML tags from OLX descriptions while preserving readable line breaks."""
    if not raw_html:
        return ""
    text = _BR_TAG_RE.sub("\n", raw_html)
    text = _BLOCK_END_RE.sub("\n", text)
    text = _HTML_TAG_RE.sub("", text)
    text = html.unescape(text)
    lines = [line.strip() for line in text.splitlines()]
    joined = "\n".join(lines).strip()
    return _MULTI_NEWLINE_RE.sub("\n\n", joined)


def parse_iso_datetime(value: str | None) -> datetime | None:
    """Parse an OLX ISO 8601 timestamp into a timezone-aware UTC datetime."""
    if not value or not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _resolve_photo_url(link: str, size: str = "800x800") -> str:
    width, height = size.split("x", 1)
    return link.replace("{width}", width).replace("{height}", height)


def _extract_condition(param_key: str, raw_val: dict[str, Any]) -> tuple[str | None, str | None]:
    if param_key not in {"state", "condition"}:
        return None, None
    key_code = str(raw_val.get("key") or "").lower()
    label = str(raw_val.get("label") or "").strip() or None
    lowered_label = (label or "").lower()
    if key_code == "new" or "нов" in lowered_label:
        return "new", label
    if key_code == "used" or "вживан" in lowered_label or "б/у" in lowered_label:
        return "used", label
    return None, label


def normalize_offer(raw: dict[str, Any], *, now: datetime | None = None) -> Offer:
    """Convert a raw JSON offer dict from OLX.ua /api/v1/offers/ into an Offer."""
    ref_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)

    offer_id = int(raw["id"])
    url = str(raw.get("url") or f"https://www.olx.ua/d/uk/obyavlenie/ID{offer_id}.html")
    title = str(raw.get("title") or "").strip()
    description = clean_html_text(raw.get("description"))

    # Category
    category_obj = raw.get("category") or {}
    category_id = category_obj.get("id")
    category_type = category_obj.get("type")

    # Photos
    raw_photos = raw.get("photos") or []
    photos: list[str] = []
    thumbnail_url: str | None = None
    for idx, photo in enumerate(raw_photos):
        if isinstance(photo, dict) and photo.get("link"):
            link = str(photo["link"])
            if idx == 0:
                thumbnail_url = _resolve_photo_url(link, "400x400")
            photos.append(_resolve_photo_url(link, "1200x1200"))
        elif isinstance(photo, str):
            if idx == 0:
                thumbnail_url = photo
            photos.append(photo)

    # Params (price, condition, category-specific attributes)
    price: float | None = None
    currency: str | None = None
    price_display: str | None = None
    negotiable = False
    previous_price: float | None = None
    free = False
    exchange = False
    condition: str | None = None
    condition_label: str | None = None
    attributes: dict[str, str] = {}

    for param in raw.get("params") or []:
        if not isinstance(param, dict):
            continue
        key = str(param.get("key") or "")
        val = param.get("value")
        if not isinstance(val, dict):
            continue

        if key == "price":
            price_type = str(val.get("type") or "").lower()
            if price_type == "free":
                free = True
            elif price_type == "exchange":
                exchange = True

            if val.get("value") is not None:
                try:
                    price = float(val["value"])
                except (TypeError, ValueError):
                    price = None
            if val.get("currency"):
                currency = str(val["currency"]).upper()
            if val.get("label"):
                price_display = str(val["label"])
            negotiable = bool(val.get("negotiable", False))
            if val.get("previous_value") is not None:
                try:
                    previous_price = float(val["previous_value"])
                except (TypeError, ValueError):
                    previous_price = None
            continue

        cond_norm, cond_lbl = _extract_condition(key, val)
        if cond_norm:
            condition = cond_norm
            condition_label = cond_lbl

        label = val.get("label") or val.get("key")
        name = param.get("name") or key
        if name and label is not None:
            attributes[str(name)] = str(label)

    # Location & GPS
    location = raw.get("location") or {}
    city = (location.get("city") or {}).get("name")
    district = (location.get("district") or {}).get("name")
    region = (location.get("region") or {}).get("name")

    geo = raw.get("map") or {}
    lat = float(geo["lat"]) if geo.get("lat") is not None else None
    lon = float(geo["lon"]) if geo.get("lon") is not None else None

    # Listing timestamps
    created_time = parse_iso_datetime(raw.get("created_time"))
    last_refresh_time = parse_iso_datetime(raw.get("last_refresh_time"))
    valid_to_time = parse_iso_datetime(raw.get("valid_to_time"))

    listing_age_hours: float | None = None
    if created_time is not None:
        listing_age_hours = max(0.0, (ref_now - created_time).total_seconds() / 3600.0)

    refreshed_age_hours: float | None = None
    if last_refresh_time is not None:
        refreshed_age_hours = max(0.0, (ref_now - last_refresh_time).total_seconds() / 3600.0)
    elif listing_age_hours is not None:
        refreshed_age_hours = listing_age_hours

    # Seller & account age
    user = raw.get("user") or {}
    seller_id = int(user["id"]) if user.get("id") is not None else None
    seller_name = str(user.get("name")).strip() if user.get("name") else None
    is_business = bool(raw.get("business")) or str(user.get("seller_type") or "").lower() == "business"
    seller_type = "business" if is_business else "private"
    company_name = str(user.get("company_name")).strip() if user.get("company_name") else None
    seller_created_at = parse_iso_datetime(user.get("created"))
    seller_last_seen = parse_iso_datetime(user.get("last_seen"))
    seller_is_online = bool(user.get("is_online", False))

    seller_account_age_days: float | None = None
    if seller_created_at is not None:
        seller_account_age_days = max(0.0, (ref_now - seller_created_at).total_seconds() / 86400.0)

    # Promotions
    promo = raw.get("promotion") or {}
    promo_flags = [
        flag
        for flag in ("top_ad", "highlighted", "urgent", "premium_ad_page", "b2c_ad_page")
        if promo.get(flag)
    ]
    is_promoted = bool(promo.get("top_ad") or promo.get("highlighted") or promo.get("urgent"))

    # OLX Delivery & Contact
    delivery = raw.get("delivery") or {}
    rock = delivery.get("rock") or {}
    delivery_available = bool(rock.get("active", False))

    contact = raw.get("contact") or {}
    has_phone = bool(contact.get("phone", False))

    return Offer(
        offer_id=offer_id,
        url=url,
        title=title,
        description=description,
        category_id=int(category_id) if category_id is not None else None,
        category_type=str(category_type) if category_type is not None else None,
        photos=photos,
        thumbnail_url=thumbnail_url,
        price=price,
        currency=currency,
        price_display=price_display,
        negotiable=negotiable,
        previous_price=previous_price,
        free=free,
        exchange=exchange,
        city=str(city) if city else None,
        district=str(district) if district else None,
        region=str(region) if region else None,
        lat=lat,
        lon=lon,
        created_time=created_time,
        last_refresh_time=last_refresh_time,
        valid_to_time=valid_to_time,
        listing_age_hours=listing_age_hours,
        refreshed_age_hours=refreshed_age_hours,
        seller_id=seller_id,
        seller_name=seller_name,
        seller_type=seller_type,
        company_name=company_name,
        seller_created_at=seller_created_at,
        seller_last_seen=seller_last_seen,
        seller_is_online=seller_is_online,
        seller_account_age_days=seller_account_age_days,
        is_promoted=is_promoted,
        promotion_flags=promo_flags,
        delivery_available=delivery_available,
        condition=condition,  # type: ignore[arg-type]
        condition_label=condition_label,
        has_phone=has_phone,
        params=attributes,
    )
