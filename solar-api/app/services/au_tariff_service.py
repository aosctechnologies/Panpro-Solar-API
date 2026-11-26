"""Unified Australian utility tariff lookup service across all 8 states and territories."""

from __future__ import annotations

import statistics
from typing import Literal

from app.providers.au_cdr_tariff_provider import (
    fetch_cdr_plan_raw_detail,
    lookup_cdr_tariffs,
    normalize_cdr_plan_detail,
)
from app.providers.au_regulated_tariff_provider import (
    get_regulated_plan_detail,
    lookup_nt_regulated_tariffs,
    lookup_wa_regulated_tariffs,
)
from app.providers.geocoding_provider import resolve_au_postcode, reverse_geocode
from app.schemas.tariff import AuStateCode, AuTariffLookupData, CustomerType, TariffPlanDetail

_STATE_NAME_TO_CODE: dict[str, AuStateCode] = {
    "NSW": "NSW",
    "NEW SOUTH WALES": "NSW",
    "VIC": "VIC",
    "VICTORIA": "VIC",
    "QLD": "QLD",
    "QUEENSLAND": "QLD",
    "SA": "SA",
    "SOUTH AUSTRALIA": "SA",
    "WA": "WA",
    "WESTERN AUSTRALIA": "WA",
    "TAS": "TAS",
    "TASMANIA": "TAS",
    "ACT": "ACT",
    "AUSTRALIAN CAPITAL TERRITORY": "ACT",
    "NT": "NT",
    "NORTHERN TERRITORY": "NT",
}


def normalize_au_state(raw_state: str | None) -> AuStateCode | None:
    """Normalize state abbreviations, ISO codes (AU-SA), or full names to AuStateCode."""
    if not raw_state:
        return None
    cleaned = raw_state.strip().upper()
    if cleaned.startswith("AU-"):
        cleaned = cleaned[3:]
    return _STATE_NAME_TO_CODE.get(cleaned)


def infer_au_state_from_postcode(postcode: str | None) -> AuStateCode | None:
    """Infer Australian state/territory from a 4-digit postcode."""
    if not postcode or not postcode.strip().isdigit() or len(postcode.strip()) != 4:
        return None
    pc = int(postcode.strip())
    if 800 <= pc <= 899:
        return "NT"
    if (2600 <= pc <= 2618) or (2900 <= pc <= 2920):
        return "ACT"
    if (2000 <= pc <= 2599) or (2619 <= pc <= 2899) or (2921 <= pc <= 2999):
        return "NSW"
    if 3000 <= pc <= 3999:
        return "VIC"
    if 4000 <= pc <= 4999:
        return "QLD"
    if 5000 <= pc <= 5799:
        return "SA"
    if 6000 <= pc <= 6799:
        return "WA"
    if 7000 <= pc <= 7799:
        return "TAS"
    return None


async def lookup_au_tariffs(
    state: str | None = None,
    postcode: str | None = None,
    city: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    customer_type: CustomerType = "RESIDENTIAL",
    limit: int = 12,
) -> AuTariffLookupData:
    """Resolve location to postcode/state and return live Australian electricity tariffs."""
    resolved_postcode = postcode.strip() if postcode and postcode.strip() else None
    resolved_state = normalize_au_state(state) or infer_au_state_from_postcode(resolved_postcode)
    resolved_from: Literal["postcode", "city_geocoded", "coords_geocoded", "state_fallback"] = (
        "postcode" if resolved_postcode else "state_fallback"
    )

    if resolved_postcode is None and lat is not None and lon is not None:
        rev = await reverse_geocode(lat, lon)
        if rev.postcode:
            resolved_postcode = rev.postcode
            resolved_from = "coords_geocoded"
        if resolved_state is None:
            resolved_state = normalize_au_state(rev.state) or infer_au_state_from_postcode(
                resolved_postcode
            )

    if resolved_postcode is None and resolved_state is not None and city and city.strip():
        city_pc = await resolve_au_postcode(resolved_state, city)
        if city_pc:
            resolved_postcode = city_pc
            resolved_from = "city_geocoded"

    if resolved_state is None:
        raise ValueError(
            "Could not resolve Australian state/territory. Provide state "
            "(NSW/VIC/QLD/SA/WA/TAS/ACT/NT), postcode, or AU coordinates."
        )

    if resolved_state == "WA":
        plans, cache_status, notes = await lookup_wa_regulated_tariffs(
            postcode=resolved_postcode,
            customer_type=customer_type,
        )
    elif resolved_state == "NT":
        plans, cache_status, notes = await lookup_nt_regulated_tariffs(
            customer_type=customer_type,
        )
    else:
        plans, cache_status, notes = await lookup_cdr_tariffs(
            state=resolved_state,
            postcode=resolved_postcode,
            customer_type=customer_type,
            limit=limit,
        )

    distributors = sorted({d for p in plans for d in p.distributors if d})
    import_rates = [p.import_rate_aud_kwh for p in plans]
    fit_rates = [p.feed_in_tariff_aud_kwh for p in plans]
    supply_rates = [
        p.daily_supply_charge_aud for p in plans if p.daily_supply_charge_aud is not None
    ]

    return AuTariffLookupData(
        state=resolved_state,
        postcode=resolved_postcode,
        resolved_from=resolved_from,
        distributors=distributors,
        median_import_rate_aud_kwh=round(statistics.median(import_rates), 4),
        median_feed_in_tariff_aud_kwh=round(statistics.median(fit_rates), 4),
        median_daily_supply_charge_aud=(
            round(statistics.median(supply_rates), 4) if supply_rates else None
        ),
        plan_count=len(plans),
        plans=plans,
        cache_status=cache_status,  # type: ignore[arg-type]
        notes=notes,
    )


async def get_au_plan_detail(
    brand: str,
    plan_id: str,
    state: AuStateCode | None = None,
) -> TariffPlanDetail:
    """Return full tariff rate detail for either regulated (WA/NT) or CDR (NEM) plans."""
    cleaned_brand = brand.strip().lower()
    if cleaned_brand in ("synergy", "horizon-power", "jacana"):
        return await get_regulated_plan_detail(cleaned_brand, plan_id)

    raw_detail, _ = await fetch_cdr_plan_raw_detail(cleaned_brand, plan_id)
    inferred_state = state or "NSW"
    geo = raw_detail.get("geography") or {}
    pcs = geo.get("includedPostcodes") or []
    if state is None and pcs:
        inferred_state = infer_au_state_from_postcode(str(pcs[0])) or "NSW"

    detail = normalize_cdr_plan_detail(cleaned_brand, raw_detail, inferred_state)
    if detail is None:
        raise ValueError(
            f"Plan {cleaned_brand}/{plan_id} has no usable electricity tariff periods."
        )
    return detail
