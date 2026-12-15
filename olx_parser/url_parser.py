"""Parse pasted olx.ua search/category URLs and map Ukrainian city names to OLX IDs."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import parse_qs, unquote, urlparse


ALLOWED_OLX_UA_HOSTS = {"olx.ua", "www.olx.ua", "m.olx.ua"}

# Common Ukrainian cities -> (olx city_id, canonical display name)
# These IDs correspond to OLX.ua's internal location table; unknown cities
# fall back gracefully to client-side city name filtering.
UKRAINE_CITIES: dict[str, tuple[int, str]] = {
    "kyiv": (268, "Київ"),
    "kiev": (268, "Київ"),
    "київ": (268, "Київ"),
    "киев": (268, "Київ"),
    "lviv": (209, "Львів"),
    "львів": (209, "Львів"),
    "львов": (209, "Львів"),
    "odesa": (106, "Одеса"),
    "odessa": (106, "Одеса"),
    "одеса": (106, "Одеса"),
    "одесса": (106, "Одеса"),
    "kharkiv": (290, "Харків"),
    "kharkov": (290, "Харків"),
    "харків": (290, "Харків"),
    "харьков": (290, "Харків"),
    "dnipro": (175, "Дніпро"),
    "dnepr": (175, "Дніпро"),
    "дніпро": (175, "Дніпро"),
    "днепр": (175, "Дніпро"),
    "zaporizhzhia": (197, "Запоріжжя"),
    "zaporozhye": (197, "Запоріжжя"),
    "запоріжжя": (197, "Запоріжжя"),
    "vinnytsia": (162, "Вінниця"),
    "vinnitsa": (162, "Вінниця"),
    "вінниця": (162, "Вінниця"),
    "poltava": (239, "Полтава"),
    "полтава": (239, "Полтава"),
    "chernihiv": (307, "Чернігів"),
    "чернігів": (307, "Чернігів"),
    "cherkasy": (298, "Черкаси"),
    "черкаси": (298, "Черкаси"),
    "zhytomyr": (190, "Житомир"),
    "житомир": (190, "Житомир"),
    "sumy": (260, "Суми"),
    "суми": (260, "Суми"),
    "ivano-frankivsk": (201, "Івано-Франківськ"),
    "івано-франківськ": (201, "Івано-Франківськ"),
    "ternopil": (277, "Тернопіль"),
    "тернопіль": (277, "Тернопіль"),
    "lutsk": (168, "Луцьк"),
    "луцьк": (168, "Луцьк"),
    "rivne": (248, "Рівне"),
    "рівне": (248, "Рівне"),
    "khmelnytskyi": (294, "Хмельницький"),
    "хмельницький": (294, "Хмельницький"),
    "uzhhorod": (192, "Ужгород"),
    "ужгород": (192, "Ужгород"),
    "mykolaiv": (222, "Миколаїв"),
    "миколаїв": (222, "Миколаїв"),
    "kropyvnytskyi": (205, "Кропивницький"),
    "кропивницький": (205, "Кропивницький"),
    "chernivtsi": (303, "Чернівці"),
    "чернівці": (303, "Чернівці"),
}

_SEARCH_PARAM_RE = re.compile(r"^search\[(?P<key>[^\]]+)\](?:\[(?P<idx>\d+)\])?$")
_SINGLE_AD_PATH_RE = re.compile(r"/(?:d/)?(?:uk/|ru/)?(?:obyavlenie|oferta)/", re.IGNORECASE)


@dataclass
class ParsedOlxUrl:
    """Extracted query information from a pasted olx.ua search or category URL."""

    original_url: str
    friendly_path: str
    query: str | None = None
    api_params: dict[str, str] = field(default_factory=dict)
    price_min: float | None = None
    price_max: float | None = None
    currency: str | None = None
    seller_type: str | None = None
    delivery_only: bool = False


def lookup_city_id(city_name: str | None) -> int | None:
    """Return the OLX.ua city_id for a known Ukrainian city name/slug, or None."""
    if not city_name:
        return None
    normalized = city_name.strip().lower().replace("_", "-")
    entry = UKRAINE_CITIES.get(normalized)
    return entry[0] if entry else None


def parse_olx_search_url(raw_url: str) -> ParsedOlxUrl:
    """Parse an olx.ua search or category URL into structured API parameters.

    Raises ValueError if the URL is not a valid olx.ua search/category URL
    or if it points to a single listing page.
    """
    cleaned = raw_url.strip()
    if not cleaned:
        raise ValueError("URL cannot be empty.")
    if not cleaned.startswith(("http://", "https://")):
        cleaned = f"https://{cleaned}"

    parsed = urlparse(cleaned)
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_OLX_UA_HOSTS:
        raise ValueError(
            f"Unsupported host {host!r}. Please provide an olx.ua search or category URL."
        )

    path = parsed.path or "/"
    if _SINGLE_AD_PATH_RE.search(path):
        raise ValueError(
            "Single listing URLs (/d/uk/obyavlenie/...) are not search pages. "
            "Paste an OLX.ua search or category results URL instead."
        )

    # Strip leading /uk/ or /ru/ locale prefix for friendly-links API resolution
    segments = [seg for seg in path.split("/") if seg]
    if segments and segments[0].lower() in {"uk", "ru"}:
        segments = segments[1:]

    # Extract keyword from q-<slug> segment if present
    query: str | None = None
    friendly_segments: list[str] = []
    for seg in segments:
        if seg.startswith("q-"):
            raw_kw = unquote(seg[2:]).replace("-", " ").strip()
            if raw_kw:
                query = raw_kw
        elif seg == "list" and not friendly_segments:
            # /list/q-iphone/ is generic search without a category slug
            continue
        else:
            friendly_segments.append(seg)

    friendly_path = "/".join(friendly_segments)

    qs = parse_qs(parsed.query, keep_blank_values=False)
    api_params: dict[str, str] = {}
    price_min: float | None = None
    price_max: float | None = None
    currency: str | None = None
    seller_type: str | None = None
    delivery_only = False

    if "currency" in qs and qs["currency"]:
        currency = qs["currency"][0].upper()
        api_params["currency"] = currency

    for raw_key, values in qs.items():
        if not values:
            continue
        val = values[0]

        if raw_key == "q" and not query:
            query = val.strip() or None
            continue

        match = _SEARCH_PARAM_RE.match(raw_key)
        if not match:
            continue

        inner_key = match.group("key")
        idx = match.group("idx")

        if inner_key == "order":
            api_params["sort_by"] = val
        elif inner_key == "filter_float_price:from":
            try:
                price_min = float(val)
                api_params["filter_float_price:from"] = val
            except ValueError:
                pass
        elif inner_key == "filter_float_price:to":
            try:
                price_max = float(val)
                api_params["filter_float_price:to"] = val
            except ValueError:
                pass
        elif inner_key == "courier":
            if val in {"1", "true", "yes"}:
                delivery_only = True
                api_params["courier"] = "1"
        elif inner_key in {"owner_type", "private_business"}:
            lowered = val.lower()
            if lowered in {"private", "business"}:
                seller_type = lowered
                api_params["owner_type"] = lowered
        elif inner_key == "dist":
            api_params["distance"] = val
        elif inner_key.startswith("filter_"):
            target_key = f"{inner_key}[{idx}]" if idx is not None else inner_key
            api_params[target_key] = val

    if query:
        api_params["query"] = query

    return ParsedOlxUrl(
        original_url=cleaned,
        friendly_path=friendly_path,
        query=query,
        api_params=api_params,
        price_min=price_min,
        price_max=price_max,
        currency=currency,
        seller_type=seller_type,
        delivery_only=delivery_only,
    )
