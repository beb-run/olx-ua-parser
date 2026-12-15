"""Filtering and sorting engine for normalized OLX.ua offers."""

from __future__ import annotations

from datetime import datetime, timezone

from olx_parser.models import FilterAndSortConfig, Offer


def offer_listing_age_hours(offer: Offer, basis: str = "created") -> float | None:
    """Return the listing age in hours for the requested timestamp basis."""
    if basis == "refreshed":
        return offer.refreshed_age_hours if offer.refreshed_age_hours is not None else offer.listing_age_hours
    return offer.listing_age_hours


def recalculate_ages(offers: list[Offer], *, now: datetime | None = None) -> list[Offer]:
    """Recompute listing and seller account ages relative to `now`."""
    ref_now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    updated: list[Offer] = []
    for offer in offers:
        listing_age = (
            max(0.0, (ref_now - offer.created_time).total_seconds() / 3600.0)
            if offer.created_time is not None
            else offer.listing_age_hours
        )
        refreshed_age = (
            max(0.0, (ref_now - offer.last_refresh_time).total_seconds() / 3600.0)
            if offer.last_refresh_time is not None
            else listing_age
        )
        account_age = (
            max(0.0, (ref_now - offer.seller_created_at).total_seconds() / 86400.0)
            if offer.seller_created_at is not None
            else offer.seller_account_age_days
        )
        updated.append(
            offer.model_copy(
                update={
                    "listing_age_hours": listing_age,
                    "refreshed_age_hours": refreshed_age,
                    "seller_account_age_days": account_age,
                }
            )
        )
    return updated


def deduplicate_offers(offers: list[Offer]) -> list[Offer]:
    """Deduplicate offers by offer_id while preserving first-seen order."""
    seen: set[int] = set()
    result: list[Offer] = []
    for offer in offers:
        if offer.offer_id not in seen:
            seen.add(offer.offer_id)
            result.append(offer)
    return result


def matches_filters(offer: Offer, cfg: FilterAndSortConfig) -> bool:
    """Return True if an offer passes all configured thresholds and marketplace filters."""
    # Listing age threshold
    age_hours = offer_listing_age_hours(offer, cfg.listing_age_basis)
    if cfg.min_listing_age_hours is not None:
        if age_hours is None or age_hours < cfg.min_listing_age_hours:
            return False
    if cfg.max_listing_age_hours is not None:
        if age_hours is None or age_hours > cfg.max_listing_age_hours:
            return False

    # Seller account age threshold
    if cfg.min_account_age_days is not None:
        if offer.seller_account_age_days is None or offer.seller_account_age_days < cfg.min_account_age_days:
            return False
    if cfg.max_account_age_days is not None:
        if offer.seller_account_age_days is None or offer.seller_account_age_days > cfg.max_account_age_days:
            return False

    # Marketplace filters
    if cfg.exclude_promoted and offer.is_promoted:
        return False
    if cfg.delivery_only and not offer.delivery_available:
        return False
    if cfg.only_new and not offer.is_new:
        return False
    if cfg.seller_type != "all" and offer.seller_type != cfg.seller_type:
        return False
    if cfg.condition != "all" and offer.condition != cfg.condition:
        return False

    # Currency & price bounds
    if cfg.currency and offer.currency and offer.currency.upper() != cfg.currency.upper():
        return False
    if cfg.price_min is not None:
        if offer.price is None or offer.price < cfg.price_min:
            return False
    if cfg.price_max is not None:
        if offer.price is None or offer.price > cfg.price_max:
            return False

    # City substring filter (case-insensitive)
    if cfg.city_query:
        needle = cfg.city_query.strip().lower()
        haystack = " ".join(
            part for part in (offer.city, offer.district, offer.region) if part
        ).lower()
        if needle and needle not in haystack:
            return False

    # Excluded keywords
    if cfg.exclude_words:
        searchable = f"{offer.title}\n{offer.description}".lower()
        for word in cfg.exclude_words:
            term = word.strip().lower()
            if term and term in searchable:
                return False

    return True


def _tie_break_created_desc(offer: Offer) -> float:
    """Secondary sort key: newest listing first (smaller negative timestamp first)."""
    if offer.created_time is not None:
        return -offer.created_time.timestamp()
    return float("inf")


def sort_offers(offers: list[Offer], sort_by: str = "account_age_desc", *, basis: str = "created") -> list[Offer]:
    """Sort offers deterministically with nulls always placed last."""
    if sort_by == "account_age_desc":
        # Oldest seller accounts first (largest seller_account_age_days first)
        return sorted(
            offers,
            key=lambda o: (
                o.seller_account_age_days is None,
                -(o.seller_account_age_days or 0.0),
                _tie_break_created_desc(o),
                o.offer_id,
            ),
        )

    if sort_by == "account_age_asc":
        # Newest seller accounts first (smallest seller_account_age_days first)
        return sorted(
            offers,
            key=lambda o: (
                o.seller_account_age_days is None,
                o.seller_account_age_days if o.seller_account_age_days is not None else float("inf"),
                _tie_break_created_desc(o),
                o.offer_id,
            ),
        )

    if sort_by == "listing_age_asc":
        # Fresh / newest listings first
        return sorted(
            offers,
            key=lambda o: (
                offer_listing_age_hours(o, basis) is None,
                offer_listing_age_hours(o, basis) if offer_listing_age_hours(o, basis) is not None else float("inf"),
                o.offer_id,
            ),
        )

    if sort_by == "listing_age_desc":
        # Oldest listings first
        return sorted(
            offers,
            key=lambda o: (
                offer_listing_age_hours(o, basis) is None,
                -(offer_listing_age_hours(o, basis) or 0.0),
                o.offer_id,
            ),
        )

    if sort_by == "price_asc":
        return sorted(
            offers,
            key=lambda o: (
                o.price is None,
                o.price if o.price is not None else float("inf"),
                _tie_break_created_desc(o),
                o.offer_id,
            ),
        )

    if sort_by == "price_desc":
        return sorted(
            offers,
            key=lambda o: (
                o.price is None,
                -(o.price or 0.0),
                _tie_break_created_desc(o),
                o.offer_id,
            ),
        )

    raise ValueError(f"Unsupported sort option: {sort_by!r}")


def apply_filters_and_sort(offers: list[Offer], cfg: FilterAndSortConfig) -> list[Offer]:
    """Deduplicate, filter, and sort offers according to cfg."""
    deduped = deduplicate_offers(offers)
    filtered = [o for o in deduped if matches_filters(o, cfg)]
    return sort_offers(filtered, cfg.sort_by, basis=cfg.listing_age_basis)
