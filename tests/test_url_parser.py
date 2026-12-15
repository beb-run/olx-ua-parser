"""Tests for OLX.ua URL parsing and city lookup."""

import pytest

from olx_parser.url_parser import lookup_city_id, parse_olx_search_url


def test_parse_category_city_and_filters():
    url = (
        "https://www.olx.ua/uk/elektronika/telefony-i-aksesuary/mobilnye-telefony-smartfony/kiev/q-iphone-15/"
        "?currency=UAH"
        "&search%5Bfilter_float_price:from%5D=10000"
        "&search%5Bfilter_float_price:to%5D=35000"
        "&search%5Border%5D=created_at:desc"
        "&search%5Bcourier%5D=1"
        "&search%5Bowner_type%5D=private"
    )
    parsed = parse_olx_search_url(url)
    assert parsed.friendly_path == "elektronika/telefony-i-aksesuary/mobilnye-telefony-smartfony/kiev"
    assert parsed.query == "iphone 15"
    assert parsed.price_min == 10000.0
    assert parsed.price_max == 35000.0
    assert parsed.currency == "UAH"
    assert parsed.seller_type == "private"
    assert parsed.delivery_only is True
    assert parsed.api_params["sort_by"] == "created_at:desc"
    assert parsed.api_params["query"] == "iphone 15"


def test_parse_generic_list_query():
    parsed = parse_olx_search_url("https://www.olx.ua/uk/list/q-macbook-air/")
    assert parsed.friendly_path == ""
    assert parsed.query == "macbook air"


def test_rejects_single_ad_url():
    with pytest.raises(ValueError, match="Single listing URLs"):
        parse_olx_search_url("https://www.olx.ua/d/uk/obyavlenie/iphone-15-ID12345.html")


def test_rejects_other_domain():
    with pytest.raises(ValueError, match="Unsupported host"):
        parse_olx_search_url("https://example.com/search?q=iphone")


def test_lookup_city_id():
    assert lookup_city_id("Kyiv") == 268
    assert lookup_city_id("київ") == 268
    assert lookup_city_id("lviv") == 209
    assert lookup_city_id("UnknownTownXYZ") is None
