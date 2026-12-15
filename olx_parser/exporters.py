"""CSV and JSON exporters for filtered OLX.ua listings."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from olx_parser.duration import format_account_age, format_listing_age
from olx_parser.models import Offer


CSV_COLUMNS = [
    "offer_id",
    "title",
    "price",
    "currency",
    "negotiable",
    "price_delta",
    "listing_age",
    "listing_age_hours",
    "created_time",
    "last_refresh_time",
    "seller_account_age",
    "seller_account_age_days",
    "seller_created_at",
    "seller_name",
    "seller_type",
    "city",
    "region",
    "condition",
    "delivery_available",
    "is_promoted",
    "is_new",
    "url",
]


def offers_to_csv(offers: list[Offer], *, include_bom: bool = True) -> str:
    """Serialize offers into a UTF-8 CSV string (optionally with BOM for Excel)."""
    buf = io.StringIO()
    if include_bom:
        buf.write("\ufeff")
    writer = csv.DictWriter(buf, fieldnames=CSV_COLUMNS)
    writer.writeheader()
    for o in offers:
        writer.writerow(
            {
                "offer_id": o.offer_id,
                "title": o.title,
                "price": o.price if o.price is not None else "",
                "currency": o.currency or "",
                "negotiable": o.negotiable,
                "price_delta": o.price_delta if o.price_delta is not None else "",
                "listing_age": format_listing_age(o.listing_age_hours),
                "listing_age_hours": round(o.listing_age_hours, 2) if o.listing_age_hours is not None else "",
                "created_time": o.created_time.isoformat() if o.created_time else "",
                "last_refresh_time": o.last_refresh_time.isoformat() if o.last_refresh_time else "",
                "seller_account_age": format_account_age(o.seller_account_age_days),
                "seller_account_age_days": (
                    round(o.seller_account_age_days, 1) if o.seller_account_age_days is not None else ""
                ),
                "seller_created_at": o.seller_created_at.isoformat() if o.seller_created_at else "",
                "seller_name": o.seller_name or "",
                "seller_type": o.seller_type,
                "city": o.city or "",
                "region": o.region or "",
                "condition": o.condition_label or o.condition or "",
                "delivery_available": o.delivery_available,
                "is_promoted": o.is_promoted,
                "is_new": o.is_new,
                "url": o.url,
            }
        )
    return buf.getvalue()


def offers_to_json(offers: list[Offer]) -> str:
    """Serialize offers into pretty-printed JSON."""
    data = [o.model_dump(mode="json") for o in offers]
    return json.dumps(data, ensure_ascii=False, indent=2)


def export_offers_to_file(offers: list[Offer], output_path: str | Path) -> Path:
    """Export offers to CSV or JSON based on file suffix."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    suffix = path.suffix.lower()
    if suffix == ".csv":
        path.write_text(offers_to_csv(offers, include_bom=True), encoding="utf-8")
    elif suffix == ".json":
        path.write_text(offers_to_json(offers), encoding="utf-8")
    else:
        raise ValueError(f"Unsupported export extension {suffix!r}. Use '.csv' or '.json'.")
    return path
