"""State-regulated utility tariff provider for non-NEM jurisdictions (WA and NT)."""

from __future__ import annotations

import asyncio
import html
import re

import httpx

from app.core.config import get_settings
from app.providers.tariff_cache import get_or_fetch_cached
from app.schemas.tariff import CustomerType, TariffPlanDetail, TariffPlanSummary

_BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
}


def _strip_html(raw_html: str) -> str:
    text = html.unescape(raw_html)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _infer_wa_distributor(postcode: str | None) -> str:
    if postcode and postcode.isdigit():
        pc_num = int(postcode)
        # Regional/remote WA areas outside SWIS are served by Horizon Power
        if 6600 <= pc_num <= 6799 or pc_num in {6429, 6430, 6432, 6440, 6442, 6443, 6450}:
            return "Horizon Power (Uniform Tariff Policy)"
    return "Western Power (SWIS)"


def parse_synergy_wa_rates(a1_html: str, debs_html: str) -> dict[str, float]:
    """Parse Synergy Home Plan (A1) and DEBS/REBS feed-in rates from live official HTML."""
    a1_text = _strip_html(a1_html)
    debs_text = _strip_html(debs_html)

    supply_match = re.search(
        r"Supply charge\s+(\d+(?:\.\d+)?)\s*cents\s*per\s*day",
        a1_text,
        re.IGNORECASE,
    )
    usage_match = re.search(
        r"Electricity charge\s+(\d+(?:\.\d+)?)\s*cents\s*per\s*unit",
        a1_text,
        re.IGNORECASE,
    )
    if not supply_match or not usage_match:
        raise ValueError("Failed to parse Synergy Home Plan (A1) supply/usage charges.")

    supply_aud_day = round(float(supply_match.group(1)) / 100.0, 4)
    usage_aud_kwh = round(float(usage_match.group(1)) / 100.0, 4)

    rebs_match = re.search(
        r"Selling excess electricity\s*\(REBS\)\s*(\d+(?:\.\d+)?)\s*cents",
        debs_text,
        re.IGNORECASE,
    )
    debs_peak_match = re.search(
        r"between 3pm and 9pm:\s*(\d+(?:\.\d+)?)\s*cents",
        debs_text,
        re.IGNORECASE,
    )
    debs_offpeak_match = re.search(
        r"before 3pm or after 9pm:\s*(\d+(?:\.\d+)?)\s*cents",
        debs_text,
        re.IGNORECASE,
    )

    rebs_aud = round(float(rebs_match.group(1)) / 100.0, 4) if rebs_match else 0.0714
    debs_peak_aud = round(float(debs_peak_match.group(1)) / 100.0, 4) if debs_peak_match else 0.10
    debs_offpeak_aud = (
        round(float(debs_offpeak_match.group(1)) / 100.0, 4) if debs_offpeak_match else 0.02
    )
    # Typical rooftop solar exports ~75% before 3pm and ~25% between 3pm-5pm
    debs_weighted_aud = round(0.75 * debs_offpeak_aud + 0.25 * debs_peak_aud, 4)

    return {
        "usage_aud_kwh": usage_aud_kwh,
        "supply_aud_day": supply_aud_day,
        "debs_weighted_aud_kwh": debs_weighted_aud,
        "debs_peak_aud_kwh": debs_peak_aud,
        "debs_offpeak_aud_kwh": debs_offpeak_aud,
        "rebs_aud_kwh": rebs_aud,
    }


def parse_jacana_nt_rates(pricing_html: str, customer_type: CustomerType) -> dict[str, float]:
    """Parse Jacana Energy NT flat, TOU, daily supply, and solar FiT from live HTML."""
    text = _strip_html(pricing_html)

    unit_match = re.search(
        r"Unit price\s*\(per kilowatt hour\)\s+(\d+(?:\.\d+)?)\s*cents\s+(\d+(?:\.\d+)?)\s*cents",
        text,
        re.IGNORECASE,
    )
    supply_match = re.search(
        r"Fixed daily charge\s+(\d+(?:\.\d+)?)\s*cents\s+(\d+(?:\.\d+)?)\s*cents",
        text,
        re.IGNORECASE,
    )
    if not unit_match or not supply_match:
        raise ValueError(f"Failed to parse Jacana Energy {customer_type} pricing table.")

    # Second number in the table row is inc GST
    usage_aud_kwh = round(float(unit_match.group(2)) / 100.0, 4)
    supply_aud_day = round(float(supply_match.group(2)) / 100.0, 4)

    tou_day_match = re.search(
        r"9am-3pm daily\s+(\d+(?:\.\d+)?)\s*cents\s+(\d+(?:\.\d+)?)\s*cents",
        text,
        re.IGNORECASE,
    )
    tou_other_match = re.search(
        r"all other times\s+(\d+(?:\.\d+)?)\s*cents\s+(\d+(?:\.\d+)?)\s*cents",
        text,
        re.IGNORECASE,
    )
    anytime_fit_match = re.search(
        r"Anytime FiT.*?(\d+(?:\.\d+)?)\s+Super FiT",
        text,
        re.IGNORECASE,
    )
    super_fit_match = re.search(
        r"Super FiT.*?3pm to 9pm daily\.\s*(\d+(?:\.\d+)?)",
        text,
        re.IGNORECASE,
    )

    tou_day_aud = (
        round(float(tou_day_match.group(2)) / 100.0, 4) if tou_day_match else usage_aud_kwh
    )
    tou_other_aud = (
        round(float(tou_other_match.group(2)) / 100.0, 4) if tou_other_match else usage_aud_kwh
    )
    anytime_fit_aud = (
        round(float(anytime_fit_match.group(1)) / 100.0, 4) if anytime_fit_match else 0.0
    )
    super_fit_aud = (
        round(float(super_fit_match.group(1)) / 100.0, 4)
        if super_fit_match
        else anytime_fit_aud
    )

    return {
        "usage_aud_kwh": usage_aud_kwh,
        "supply_aud_day": supply_aud_day,
        "tou_day_aud_kwh": tou_day_aud,
        "tou_other_aud_kwh": tou_other_aud,
        "anytime_fit_aud_kwh": anytime_fit_aud,
        "super_fit_aud_kwh": super_fit_aud,
    }


async def lookup_wa_regulated_tariffs(
    postcode: str | None = None,
    customer_type: CustomerType = "RESIDENTIAL",
) -> tuple[list[TariffPlanSummary], str, list[str]]:
    """Fetch live WA Synergy/Horizon regulated rates with two-tier caching."""
    settings = get_settings()

    async def _fetch() -> dict[str, float]:
        async with httpx.AsyncClient(
            timeout=settings.http_timeout_seconds,
            follow_redirects=True,
            headers=_BROWSER_HEADERS,
        ) as client:
            r_a1, r_debs = await asyncio.gather(
                client.get(settings.wa_synergy_a1_url),
                client.get(settings.wa_synergy_debs_url),
            )
            r_a1.raise_for_status()
            r_debs.raise_for_status()
        return parse_synergy_wa_rates(r_a1.text, r_debs.text)

    rates, cache_status = await get_or_fetch_cached("wa_synergy_regulated", _fetch)
    dist = _infer_wa_distributor(postcode)
    is_horizon = dist.startswith("Horizon Power")
    brand = "horizon-power" if is_horizon else "synergy"
    brand_name = "Horizon Power" if is_horizon else "Synergy"
    plan_label = "A2 Residential Tariff (Uniform Tariff)" if is_horizon else "Home Plan (A1)"

    plans = [
        TariffPlanSummary(
            brand=brand,
            brand_name=brand_name,
            plan_id="WA-A1-DEBS",
            display_name=f"{plan_label} — DEBS Solar Buyback",
            state="WA",
            distributors=[dist],
            customer_type=customer_type,
            tariff_type="REGULATED",
            import_rate_aud_kwh=rates["usage_aud_kwh"],
            feed_in_tariff_aud_kwh=rates["debs_weighted_aud_kwh"],
            daily_supply_charge_aud=rates["supply_aud_day"],
            gst_included=True,
            source="wa_synergy_regulated",
        ),
        TariffPlanSummary(
            brand=brand,
            brand_name=brand_name,
            plan_id="WA-A1-REBS",
            display_name=f"{plan_label} — Legacy REBS Export",
            state="WA",
            distributors=[dist],
            customer_type=customer_type,
            tariff_type="REGULATED",
            import_rate_aud_kwh=rates["usage_aud_kwh"],
            feed_in_tariff_aud_kwh=rates["rebs_aud_kwh"],
            daily_supply_charge_aud=rates["supply_aud_day"],
            gst_included=True,
            source="wa_synergy_regulated",
        ),
    ]
    notes = [
        f"WA uses state-regulated Uniform Tariff pricing ({brand_name}); "
        f"DEBS export weighted across off-peak ({rates['debs_offpeak_aud_kwh']}/kWh) "
        f"and 3pm-9pm peak ({rates['debs_peak_aud_kwh']}/kWh)."
    ]
    return plans, cache_status, notes


async def lookup_nt_regulated_tariffs(
    customer_type: CustomerType = "RESIDENTIAL",
) -> tuple[list[TariffPlanSummary], str, list[str]]:
    """Fetch live NT Jacana Energy regulated rates with two-tier caching."""
    settings = get_settings()
    target_url = (
        settings.nt_jacana_bus_url if customer_type == "BUSINESS" else settings.nt_jacana_res_url
    )

    async def _fetch() -> dict[str, float]:
        async with httpx.AsyncClient(
            timeout=settings.http_timeout_seconds,
            follow_redirects=True,
            headers=_BROWSER_HEADERS,
        ) as client:
            resp = await client.get(target_url)
            resp.raise_for_status()
        return parse_jacana_nt_rates(resp.text, customer_type)

    rates, cache_status = await get_or_fetch_cached(f"nt_jacana_{customer_type.lower()}", _fetch)
    tou_weighted = round(0.35 * rates["tou_day_aud_kwh"] + 0.65 * rates["tou_other_aud_kwh"], 4)

    plans = [
        TariffPlanSummary(
            brand="jacana",
            brand_name="Jacana Energy",
            plan_id=f"NT-JACANA-{customer_type}-FLAT",
            display_name=f"Standard {customer_type.title()} (Flat Rate)",
            state="NT",
            distributors=["Power and Water Corporation"],
            customer_type=customer_type,
            tariff_type="REGULATED",
            import_rate_aud_kwh=rates["usage_aud_kwh"],
            feed_in_tariff_aud_kwh=rates["anytime_fit_aud_kwh"],
            daily_supply_charge_aud=rates["supply_aud_day"],
            gst_included=True,
            source="nt_jacana_regulated",
        ),
        TariffPlanSummary(
            brand="jacana",
            brand_name="Jacana Energy",
            plan_id=f"NT-JACANA-{customer_type}-TOU",
            display_name=f"Time of Use {customer_type.title()} (9am-3pm Off-Peak)",
            state="NT",
            distributors=["Power and Water Corporation"],
            customer_type=customer_type,
            tariff_type="TIME_OF_USE",
            import_rate_aud_kwh=tou_weighted,
            feed_in_tariff_aud_kwh=rates["anytime_fit_aud_kwh"],
            daily_supply_charge_aud=rates["supply_aud_day"],
            gst_included=True,
            source="nt_jacana_regulated",
        ),
    ]
    notes = [
        "NT uses Northern Territory Electricity Pricing Order regulated tariffs via Jacana Energy "
        "(Power and Water network)."
    ]
    return plans, cache_status, notes


async def get_regulated_plan_detail(brand: str, plan_id: str) -> TariffPlanDetail:
    """Return detailed breakdown for a WA or NT regulated tariff plan."""
    settings = get_settings()
    if brand in ("synergy", "horizon-power"):
        plans, _, _ = await lookup_wa_regulated_tariffs()
        match = next((p for p in plans if p.plan_id == plan_id), plans[0])
        return TariffPlanDetail(
            **match.model_dump(),
            tariff_periods=[
                {
                    "displayName": match.display_name,
                    "dailySupplyChargeAud": match.daily_supply_charge_aud,
                    "importRateAudKwh": match.import_rate_aud_kwh,
                }
            ],
            solar_fit_tiers=[{"feedInTariffAudKwh": match.feed_in_tariff_aud_kwh}],
            source_url=settings.wa_synergy_a1_url,
        )

    cust: CustomerType = "BUSINESS" if "BUSINESS" in plan_id.upper() else "RESIDENTIAL"
    plans, _, _ = await lookup_nt_regulated_tariffs(customer_type=cust)
    match = next((p for p in plans if p.plan_id == plan_id), plans[0])
    source_url = settings.nt_jacana_bus_url if cust == "BUSINESS" else settings.nt_jacana_res_url
    return TariffPlanDetail(
        **match.model_dump(),
        tariff_periods=[
            {
                "displayName": match.display_name,
                "dailySupplyChargeAud": match.daily_supply_charge_aud,
                "importRateAudKwh": match.import_rate_aud_kwh,
            }
        ],
        solar_fit_tiers=[{"feedInTariffAudKwh": match.feed_in_tariff_aud_kwh}],
        source_url=source_url,
    )
