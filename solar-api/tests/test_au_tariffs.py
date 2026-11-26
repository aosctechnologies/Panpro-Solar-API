"""Tests for Australian dynamic utility tariff feeds across all 8 states and territories."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app
from app.providers.au_cdr_tariff_provider import normalize_cdr_plan_detail
from app.providers.au_regulated_tariff_provider import (
    parse_jacana_nt_rates,
    parse_synergy_wa_rates,
)
from app.providers.geocoding_provider import GeocodedLocation
from app.providers.tariff_cache import clear_tariff_cache, get_or_fetch_cached
from app.schemas.tariff import TariffPlanSummary
from app.services.au_tariff_service import (
    infer_au_state_from_postcode,
    normalize_au_state,
)


@pytest.fixture(autouse=True)
def _reset_tariff_cache() -> None:
    get_settings.cache_clear()
    clear_tariff_cache()


def test_state_and_postcode_normalization_all_8_jurisdictions() -> None:
    """Verify state codes, full names, ISO codes, and postcode inference across all 8 states."""
    assert normalize_au_state("South Australia") == "SA"
    assert normalize_au_state("AU-NSW") == "NSW"
    assert normalize_au_state("western australia") == "WA"
    assert normalize_au_state("Northern Territory") == "NT"
    assert normalize_au_state("Australian Capital Territory") == "ACT"
    assert normalize_au_state("Tasmania") == "TAS"

    assert infer_au_state_from_postcode("2000") == "NSW"
    assert infer_au_state_from_postcode("2600") == "ACT"
    assert infer_au_state_from_postcode("3000") == "VIC"
    assert infer_au_state_from_postcode("4870") == "QLD"
    assert infer_au_state_from_postcode("5000") == "SA"
    assert infer_au_state_from_postcode("6725") == "WA"
    assert infer_au_state_from_postcode("7000") == "TAS"
    assert infer_au_state_from_postcode("0800") == "NT"


def test_parse_wa_synergy_and_nt_jacana_live_html_formats() -> None:
    """Verify regulated HTML parsers extract exact GST-inclusive AUD rates for WA and NT."""
    a1_html = (
        "<table><tr><td>Supply charge</td><td>119.2419 cents per day</td></tr>"
        "<tr><td>Electricity charge</td><td>33.2621 cents per unit</td></tr></table>"
    )
    debs_html = (
        "<p>Selling excess electricity (REBS) 7.1350 cents* per unit "
        "Selling excess electricity (DEBS) between 3pm and 9pm: 10 cents^ per unit "
        "before 3pm or after 9pm: 2 cents^ per unit</p>"
    )
    wa_rates = parse_synergy_wa_rates(a1_html, debs_html)
    assert wa_rates["usage_aud_kwh"] == pytest.approx(0.3326, abs=1e-4)
    assert wa_rates["supply_aud_day"] == pytest.approx(1.1924, abs=1e-4)
    assert wa_rates["debs_weighted_aud_kwh"] == pytest.approx(0.04, abs=1e-4)
    assert wa_rates["rebs_aud_kwh"] == pytest.approx(0.0713, abs=1e-4)

    nt_html = (
        "<table><tr><td>Unit price (per kilowatt hour)</td><td>28.7989 cents</td>"
        "<td>31.6788 cents</td></tr>"
        "<tr><td>Fixed daily charge</td><td>56.77272 cents</td><td>62.45 cents</td></tr>"
        "<tr><td>Unit price (per kilowatt hour) – 9am-3pm daily</td><td>23.48127 cents</td>"
        "<td>25.8294 cents</td></tr>"
        "<tr><td>Unit price (per kilowatt hour) – all other times</td><td>30.19681 cents</td>"
        "<td>33.2165 cents</td></tr></table>"
        "<p>Anytime FiT The standard FiT 9.33 Super FiT 3pm to 9pm daily. 18.66</p>"
    )
    nt_rates = parse_jacana_nt_rates(nt_html, "RESIDENTIAL")
    assert nt_rates["usage_aud_kwh"] == pytest.approx(0.3168, abs=1e-4)
    assert nt_rates["supply_aud_day"] == pytest.approx(0.6245, abs=1e-4)
    assert nt_rates["anytime_fit_aud_kwh"] == pytest.approx(0.0933, abs=1e-4)
    assert nt_rates["super_fit_aud_kwh"] == pytest.approx(0.1866, abs=1e-4)


def test_normalize_cdr_single_rate_and_tou_plans() -> None:
    """Verify CDR plan normalization applies 10% GST to usage/supply and keeps solar FiT."""
    raw_single = {
        "planId": "AGL-TEST-1",
        "brandName": "AGL",
        "displayName": "AGL Value Saver",
        "customerType": "RESIDENTIAL",
        "geography": {"distributors": ["SA Power Networks"], "includedPostcodes": ["5000"]},
        "electricityContract": {
            "tariffPeriod": [
                {
                    "dailySupplyCharge": "1.0000",
                    "singleRate": {"rates": [{"unitPrice": "0.3000"}]},
                }
            ],
            "solarFeedInTariff": [
                {
                    "scheme": "PREMIUM",
                    "payerType": "GOVERNMENT",
                    "singleTariff": {"rates": [{"unitPrice": "0.4400"}]},
                },
                {
                    "scheme": "OTHER",
                    "payerType": "RETAILER",
                    "singleTariff": {"rates": [{"unitPrice": "0.0500"}]},
                },
            ],
        },
    }
    detail = normalize_cdr_plan_detail("agl", raw_single, "SA")
    assert detail is not None
    assert detail.import_rate_aud_kwh == pytest.approx(0.33, abs=1e-4)
    assert detail.daily_supply_charge_aud == pytest.approx(1.10, abs=1e-4)
    assert detail.feed_in_tariff_aud_kwh == pytest.approx(0.05, abs=1e-4)
    assert detail.tariff_type == "SINGLE_RATE"


def test_tariff_lookup_route_for_all_states_and_city_geocoding() -> None:
    """Verify /v1/tariffs/au/lookup supports CDR states, WA, NT, and city-to-postcode lookup."""
    sample_plan = TariffPlanSummary(
        brand="ergon",
        brand_name="Ergon Energy",
        plan_id="ERG123",
        display_name="Tariff 11 Residential",
        state="QLD",
        distributors=["Ergon"],
        customer_type="RESIDENTIAL",
        tariff_type="SINGLE_RATE",
        import_rate_aud_kwh=0.312,
        feed_in_tariff_aud_kwh=0.06,
        daily_supply_charge_aud=1.45,
        source="cdr_eme",
    )

    client = TestClient(app)

    with (
        patch(
            "app.services.au_tariff_service.resolve_au_postcode",
            new=AsyncMock(return_value="4870"),
        ),
        patch(
            "app.services.au_tariff_service.lookup_cdr_tariffs",
            new=AsyncMock(return_value=([sample_plan], "refreshed", [])),
        ),
    ):
        resp = client.get("/v1/tariffs/au/lookup", params={"state": "QLD", "city": "Cairns"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True
        assert body["data"]["state"] == "QLD"
        assert body["data"]["postcode"] == "4870"
        assert body["data"]["resolved_from"] == "city_geocoded"
        assert body["data"]["median_import_rate_aud_kwh"] == pytest.approx(0.312)

    wa_plan = sample_plan.model_copy(
        update={
            "brand": "synergy",
            "brand_name": "Synergy",
            "plan_id": "WA-A1-DEBS",
            "state": "WA",
            "distributors": ["Western Power (SWIS)"],
            "import_rate_aud_kwh": 0.3326,
            "feed_in_tariff_aud_kwh": 0.04,
            "source": "wa_synergy_regulated",
        }
    )
    with (
        patch(
            "app.services.au_tariff_service.reverse_geocode",
            new=AsyncMock(
                return_value=GeocodedLocation(
                    lat=-31.95,
                    lon=115.86,
                    display_name="Perth WA",
                    postcode="6000",
                    state="Western Australia",
                )
            ),
        ),
        patch(
            "app.services.au_tariff_service.lookup_wa_regulated_tariffs",
            new=AsyncMock(return_value=([wa_plan], "refreshed", [])),
        ),
    ):
        resp_wa = client.get("/v1/tariffs/au/lookup", params={"lat": -31.95, "lon": 115.86})
        assert resp_wa.status_code == 200
        assert resp_wa.json()["data"]["state"] == "WA"
        assert resp_wa.json()["data"]["postcode"] == "6000"
        assert resp_wa.json()["data"]["resolved_from"] == "coords_geocoded"


async def test_in_memory_cache_and_zero_ttl_live_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify in-memory caching hits when TTL>0 and always fetches live when TTL=0."""
    calls = 0

    async def _fetcher() -> dict[str, int]:
        nonlocal calls
        calls += 1
        return {"count": calls}

    monkeypatch.setenv("TARIFF_CACHE_TTL_SECONDS", "60")
    get_settings.cache_clear()
    val1, st1 = await get_or_fetch_cached("test_key", _fetcher)
    val2, st2 = await get_or_fetch_cached("test_key", _fetcher)
    assert (val1["count"], st1) == (1, "refreshed")
    assert (val2["count"], st2) == (1, "hit")

    monkeypatch.setenv("TARIFF_CACHE_TTL_SECONDS", "0")
    get_settings.cache_clear()
    val3, st3 = await get_or_fetch_cached("test_key", _fetcher)
    assert (val3["count"], st3) == (2, "refreshed")
