"""Pydantic v2 data models for OLX.ua search requests, offers, filters, and runs."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


SellerTypeFilter = Literal["all", "private", "business"]
ConditionFilter = Literal["all", "new", "used"]
AgeBasis = Literal["created", "refreshed"]
OlxServerSort = Literal[
    "created_at:desc",
    "relevance:desc",
    "filter_float_price:asc",
    "filter_float_price:desc",
]
SortOption = Literal[
    "account_age_desc",
    "account_age_asc",
    "listing_age_asc",
    "listing_age_desc",
    "price_asc",
    "price_desc",
]


class SearchRequest(BaseModel):
    """Parameters describing what to fetch from OLX.ua."""

    url: str | None = Field(default=None, description="Pasted olx.ua search or category URL")
    query: str | None = Field(default=None, description="Search keyword(s)")
    exclude_words: list[str] = Field(default_factory=list, description="Keywords to exclude")
    category_id: int | None = Field(default=None, ge=1)
    city: str | None = Field(default=None, description="City name or slug (e.g. kyiv, lviv)")
    city_id: int | None = Field(default=None, ge=1)
    region_id: int | None = Field(default=None, ge=1)
    distance_km: int | None = Field(default=None, ge=0, le=500)
    price_min: float | None = Field(default=None, ge=0)
    price_max: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, description="UAH, USD, or EUR")
    seller_type: SellerTypeFilter = "all"
    delivery_only: bool = False
    exclude_promoted: bool = False
    condition: ConditionFilter = "all"
    olx_sort: OlxServerSort = "created_at:desc"
    max_pages: int = Field(default=5, ge=1, le=30)
    max_items: int = Field(default=200, ge=1, le=1000)
    proxy: str | None = Field(default=None, description="HTTP/HTTPS/SOCKS5 proxy URL")
    delay_seconds: float = Field(default=0.6, ge=0.0, le=30.0)
    concurrency: int = Field(default=2, ge=1, le=8)
    only_new: bool = False
    max_listing_age_hours_hint: float | None = Field(
        default=None,
        ge=0,
        description="Optional early-stop hint when olx_sort == 'created_at:desc'",
    )

    @field_validator("url", "query", "city", "currency", "proxy", mode="before")
    @classmethod
    def _strip_empty_strings(cls, v: Any) -> Any:
        if isinstance(v, str):
            stripped = v.strip()
            return stripped if stripped else None
        return v

    @field_validator("currency")
    @classmethod
    def _upper_currency(cls, v: str | None) -> str | None:
        return v.upper() if v else None


class FilterAndSortConfig(BaseModel):
    """Client-side filtering and sorting rules applied to normalized offers."""

    min_listing_age_hours: float | None = Field(default=None, ge=0)
    max_listing_age_hours: float | None = Field(default=None, ge=0)
    listing_age_basis: AgeBasis = "created"
    min_account_age_days: float | None = Field(default=None, ge=0)
    max_account_age_days: float | None = Field(default=None, ge=0)
    sort_by: SortOption = "account_age_desc"

    # Client-side marketplace filters
    price_min: float | None = Field(default=None, ge=0)
    price_max: float | None = Field(default=None, ge=0)
    currency: str | None = None
    seller_type: SellerTypeFilter = "all"
    exclude_promoted: bool = False
    delivery_only: bool = False
    condition: ConditionFilter = "all"
    only_new: bool = False
    exclude_words: list[str] = Field(default_factory=list)
    city_query: str | None = None


class Offer(BaseModel):
    """Normalized OLX.ua listing enriched with age metrics and SQLite history."""

    offer_id: int
    url: str
    title: str
    description: str = ""
    category_id: int | None = None
    category_type: str | None = None
    photos: list[str] = Field(default_factory=list)
    thumbnail_url: str | None = None

    # Pricing
    price: float | None = None
    currency: str | None = None
    price_display: str | None = None
    negotiable: bool = False
    previous_price: float | None = None
    free: bool = False
    exchange: bool = False

    # Location
    city: str | None = None
    district: str | None = None
    region: str | None = None
    lat: float | None = None
    lon: float | None = None

    # Listing timestamps & ages
    created_time: datetime | None = None
    last_refresh_time: datetime | None = None
    valid_to_time: datetime | None = None
    listing_age_hours: float | None = None
    refreshed_age_hours: float | None = None

    # Seller info & account age
    seller_id: int | None = None
    seller_name: str | None = None
    seller_type: Literal["private", "business"] = "private"
    company_name: str | None = None
    seller_created_at: datetime | None = None
    seller_last_seen: datetime | None = None
    seller_is_online: bool = False
    seller_account_age_days: float | None = None

    # Flags & attributes
    is_promoted: bool = False
    promotion_flags: list[str] = Field(default_factory=list)
    delivery_available: bool = False
    condition: Literal["new", "used"] | None = None
    condition_label: str | None = None
    has_phone: bool = False
    params: dict[str, str] = Field(default_factory=dict)

    # SQLite history enrichment
    is_new: bool = True
    first_seen_at: datetime | None = None
    price_delta: float | None = None


class RunSummary(BaseModel):
    """Metadata for a persisted search run."""

    run_id: int
    created_at: datetime
    source_label: str
    total_fetched: int
    new_count: int
    request: dict[str, Any] = Field(default_factory=dict)


class SearchResponse(BaseModel):
    """Response returned by the search pipeline / web API."""

    run_id: int | None = None
    source_label: str
    fetched_at: datetime
    total_fetched: int
    new_count: int
    warnings: list[str] = Field(default_factory=list)
    offers: list[Offer] = Field(default_factory=list)
