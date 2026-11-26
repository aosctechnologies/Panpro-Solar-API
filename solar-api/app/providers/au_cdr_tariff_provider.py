"""CDR Energy Product Reference Data provider for NEM states (NSW, VIC, QLD, SA, ACT, TAS)."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from app.core.config import get_settings
from app.providers.tariff_cache import get_or_fetch_cached
from app.schemas.tariff import AuStateCode, CustomerType, TariffPlanDetail, TariffPlanSummary

GST_FACTOR = 1.10

NEM_STATE_BRANDS: dict[AuStateCode, tuple[str, ...]] = {
    "NSW": ("agl", "origin", "energyaustralia", "red-energy"),
    "VIC": ("agl", "origin", "energyaustralia", "red-energy"),
    "QLD": ("agl", "origin", "red-energy", "ergon"),
    "SA": ("agl", "origin", "red-energy"),
    "ACT": ("actewagl", "origin", "red-energy"),
    "TAS": ("aurora",),
    "WA": (),
    "NT": (),
}

DISTRIBUTOR_STATE_MAP: dict[str, AuStateCode] = {
    "ausgrid": "NSW",
    "endeavour": "NSW",
    "essential energy": "NSW",
    "essential energy standard": "NSW",
    "essential energy far west": "NSW",
    "citipower": "VIC",
    "powercor": "VIC",
    "jemena": "VIC",
    "ausnet services (electricity)": "VIC",
    "ausnet": "VIC",
    "united energy": "VIC",
    "energex": "QLD",
    "ergon": "QLD",
    "sa power networks": "SA",
    "evoenergy": "ACT",
    "actewagl": "ACT",
    "tasnetworks": "TAS",
}

_BRAND_DISPLAY_NAMES: dict[str, str] = {
    "agl": "AGL",
    "origin": "Origin Energy",
    "energyaustralia": "EnergyAustralia",
    "red-energy": "Red Energy",
    "ergon": "Ergon Energy",
    "actewagl": "ActewAGL",
    "aurora": "Aurora Energy",
}


def _plan_matches_state(plan: dict[str, Any], state: AuStateCode) -> bool:
    geo = plan.get("geography") or {}
    for dist in geo.get("distributors") or []:
        mapped = DISTRIBUTOR_STATE_MAP.get(str(dist).strip().lower())
        if mapped == state:
            return True
    return False


def _plan_matches_postcode(plan: dict[str, Any], postcode: str) -> bool:
    geo = plan.get("geography") or {}
    included = {str(p).strip() for p in (geo.get("includedPostcodes") or [])}
    excluded = {str(p).strip() for p in (geo.get("excludedPostcodes") or [])}
    if postcode in excluded:
        return False
    return postcode in included


async def _fetch_brand_plan_summaries(brand: str) -> tuple[list[dict[str, Any]], str]:
    settings = get_settings()
    base = settings.cdr_eme_base_url.rstrip("/")

    async def _fetch() -> list[dict[str, Any]]:
        url = f"{base}/{brand}/cds-au/v1/energy/plans"
        headers = {"x-v": "1"}
        params: dict[str, str | int] = {
            "fuelType": "ELECTRICITY",
            "effective": "CURRENT",
            "page-size": 200,
            "page": 1,
        }
        async with httpx.AsyncClient(
            timeout=max(settings.http_timeout_seconds, 20.0),
            follow_redirects=True,
        ) as client:
            first_resp = await client.get(url, params=params, headers=headers)
            first_resp.raise_for_status()
            first_json = first_resp.json()
            plans: list[dict[str, Any]] = list(first_json.get("data", {}).get("plans", []))
            total_pages = int(first_json.get("meta", {}).get("totalPages", 1) or 1)
            # Cap page fan-out safely while covering full active catalogs
            total_pages = min(total_pages, 25)
            if total_pages > 1:
                tasks = [
                    client.get(url, params={**params, "page": pg}, headers=headers)
                    for pg in range(2, total_pages + 1)
                ]
                responses = await asyncio.gather(*tasks, return_exceptions=True)
                for resp in responses:
                    if isinstance(resp, httpx.Response) and resp.status_code == 200:
                        plans.extend(resp.json().get("data", {}).get("plans", []))
            return plans

    payload, status = await get_or_fetch_cached(f"cdr_plans_{brand}", _fetch)
    return list(payload), status


async def fetch_cdr_plan_raw_detail(brand: str, plan_id: str) -> tuple[dict[str, Any], str]:
    """Fetch and cache a single CDR plan detail payload (x-v: 3)."""
    settings = get_settings()
    base = settings.cdr_eme_base_url.rstrip("/")

    async def _fetch() -> dict[str, Any]:
        url = f"{base}/{brand}/cds-au/v1/energy/plans/{plan_id}"
        async with httpx.AsyncClient(
            timeout=max(settings.http_timeout_seconds, 15.0),
            follow_redirects=True,
        ) as client:
            resp = await client.get(url, headers={"x-v": "3"})
            resp.raise_for_status()
            data = resp.json().get("data")
            if not isinstance(data, dict):
                raise ValueError(f"Malformed CDR plan detail response for {brand}/{plan_id}")
            return data

    payload, status = await get_or_fetch_cached(f"cdr_detail_{brand}_{plan_id}", _fetch)
    return dict(payload), status


def _extract_unit_prices(rates: list[dict[str, Any]]) -> list[float]:
    prices: list[float] = []
    for r in rates:
        raw = r.get("unitPrice")
        if raw is None:
            continue
        try:
            val = float(raw)
            if val >= 0.0:
                prices.append(val)
        except (TypeError, ValueError):
            continue
    return prices


def _normalize_usage_and_supply(
    tariff_periods: list[dict[str, Any]],
) -> tuple[str, float | None, float | None]:
    """Extract (tariff_type, gst_inc_import_rate_aud_kwh, gst_inc_daily_supply_aud)."""
    if not tariff_periods:
        return "SINGLE_RATE", None, None

    tp = tariff_periods[0]
    supply_raw = tp.get("dailySupplyCharge")
    supply_aud: float | None = None
    if supply_raw is not None:
        try:
            supply_aud = round(float(supply_raw) * GST_FACTOR, 4)
        except (TypeError, ValueError):
            supply_aud = None

    single_rate = tp.get("singleRate")
    if isinstance(single_rate, dict):
        prices = _extract_unit_prices(single_rate.get("rates") or [])
        if prices:
            return "SINGLE_RATE", round(prices[0] * GST_FACTOR, 4), supply_aud

    tou_rates = tp.get("timeOfUseRates")
    if isinstance(tou_rates, list) and tou_rates:
        weights = {"PEAK": 0.30, "SHOULDER": 0.35, "OFF_PEAK": 0.35}
        weighted_sum = 0.0
        weight_total = 0.0
        fallback_prices: list[float] = []
        for block in tou_rates:
            if not isinstance(block, dict):
                continue
            prices = _extract_unit_prices(block.get("rates") or [])
            if not prices:
                continue
            avg_p = sum(prices) / len(prices)
            fallback_prices.append(avg_p)
            b_type = str(block.get("type", "")).upper()
            w = weights.get(b_type, 0.25)
            weighted_sum += avg_p * w
            weight_total += w
        if weight_total > 0.0:
            rate = (weighted_sum / weight_total) * GST_FACTOR
            return "TIME_OF_USE", round(rate, 4), supply_aud
        if fallback_prices:
            rate = (sum(fallback_prices) / len(fallback_prices)) * GST_FACTOR
            return "TIME_OF_USE", round(rate, 4), supply_aud

    demand_rates = tp.get("demandCharges")
    if isinstance(demand_rates, list) and demand_rates:
        return "DEMAND", None, supply_aud

    return "SINGLE_RATE", None, supply_aud


def _normalize_solar_fit(fit_list: list[dict[str, Any]]) -> float:
    """Extract current retailer solar feed-in tariff in AUD/kWh, excluding closed legacy schemes."""
    if not fit_list:
        return 0.0

    retailer_candidates: list[float] = []
    fallback_candidates: list[float] = []
    for fit in fit_list:
        if not isinstance(fit, dict):
            continue
        payer = str(fit.get("payerType", "")).upper()
        scheme = str(fit.get("scheme", "")).upper()
        rate_val: float | None = None

        single = fit.get("singleTariff")
        if isinstance(single, dict):
            prices = _extract_unit_prices(single.get("rates") or [])
            if prices:
                rate_val = prices[0]
        if rate_val is None:
            varying = fit.get("timeVaryingTariffs")
            if isinstance(varying, dict):
                prices = _extract_unit_prices(varying.get("rates") or [])
                if prices:
                    rate_val = sum(prices) / len(prices)

        if rate_val is None:
            continue
        if payer == "RETAILER" and scheme != "PREMIUM":
            retailer_candidates.append(rate_val)
        elif scheme != "PREMIUM":
            fallback_candidates.append(rate_val)

    if retailer_candidates:
        return round(max(retailer_candidates), 4)
    if fallback_candidates:
        return round(max(fallback_candidates), 4)
    return 0.0


def normalize_cdr_plan_detail(
    brand: str,
    raw: dict[str, Any],
    state: AuStateCode,
) -> TariffPlanDetail | None:
    """Convert raw CDR plan detail JSON into a typed TariffPlanDetail."""
    ec = raw.get("electricityContract")
    if not isinstance(ec, dict):
        return None
    tariff_periods = ec.get("tariffPeriod") or []
    t_type, import_rate, supply_aud = _normalize_usage_and_supply(tariff_periods)
    if import_rate is None or import_rate <= 0.0:
        return None

    fit_list = ec.get("solarFeedInTariff") or []
    fit_rate = _normalize_solar_fit(fit_list)
    geo = raw.get("geography") or {}
    dists = [str(d) for d in (geo.get("distributors") or [])]
    cust_raw = str(raw.get("customerType", "RESIDENTIAL")).upper()
    cust_type: CustomerType = "BUSINESS" if cust_raw == "BUSINESS" else "RESIDENTIAL"

    settings = get_settings()
    plan_id = str(raw.get("planId", ""))
    source_url = f"{settings.cdr_eme_base_url.rstrip('/')}/{brand}/cds-au/v1/energy/plans/{plan_id}"

    return TariffPlanDetail(
        brand=brand,
        brand_name=str(raw.get("brandName") or _BRAND_DISPLAY_NAMES.get(brand, brand.upper())),
        plan_id=plan_id,
        display_name=str(raw.get("displayName") or plan_id),
        state=state,
        distributors=dists,
        customer_type=cust_type,
        tariff_type=t_type,  # type: ignore[arg-type]
        import_rate_aud_kwh=import_rate,
        feed_in_tariff_aud_kwh=fit_rate,
        daily_supply_charge_aud=supply_aud,
        gst_included=True,
        source="cdr_eme",
        last_updated=str(raw.get("lastUpdated")) if raw.get("lastUpdated") else None,
        tariff_periods=list(tariff_periods),
        solar_fit_tiers=list(fit_list),
        source_url=source_url,
    )


async def lookup_cdr_tariffs(
    state: AuStateCode,
    postcode: str | None = None,
    customer_type: CustomerType = "RESIDENTIAL",
    limit: int = 12,
) -> tuple[list[TariffPlanSummary], str, list[str]]:
    """Fetch, filter, and normalize live CDR electricity plans for a NEM state/postcode."""
    brands = NEM_STATE_BRANDS.get(state, ())
    if not brands:
        return [], "hit", []

    notes: list[str] = []
    brand_results = await asyncio.gather(
        *[_fetch_brand_plan_summaries(b) for b in brands],
        return_exceptions=True,
    )

    per_brand_candidates: list[tuple[str, dict[str, Any]]] = []
    state_fallback_candidates: list[tuple[str, dict[str, Any]]] = []
    cache_statuses: list[str] = []
    per_brand_cap = max(2, min(4, limit // max(1, len(brands)) + 1))

    def _sort_key(p: dict[str, Any]) -> tuple[int, str]:
        return (
            0 if str(p.get("type", "")).upper() == "MARKET" else 1,
            str(p.get("displayName", "")),
        )

    for brand, res in zip(brands, brand_results, strict=True):
        if isinstance(res, BaseException):
            notes.append(f"Skipped {brand} CDR feed due to upstream error: {type(res).__name__}")
            continue
        plans, status = res
        cache_statuses.append(status)

        filtered: list[dict[str, Any]] = []
        state_only: list[dict[str, Any]] = []
        for p in plans:
            p_cust = str(p.get("customerType", "RESIDENTIAL")).upper()
            if p_cust != customer_type:
                continue
            if postcode:
                if _plan_matches_postcode(p, postcode):
                    filtered.append(p)
                elif _plan_matches_state(p, state):
                    state_only.append(p)
            elif _plan_matches_state(p, state):
                filtered.append(p)

        filtered.sort(key=_sort_key)
        for p in filtered[:per_brand_cap]:
            pid = p.get("planId")
            if isinstance(pid, str) and pid:
                per_brand_candidates.append((brand, p))

        state_only.sort(key=_sort_key)
        for p in state_only[:per_brand_cap]:
            pid = p.get("planId")
            if isinstance(pid, str) and pid:
                state_fallback_candidates.append((brand, p))

    # Only fall back to state-level plans if NO brand matched the postcode directly
    if postcode and not per_brand_candidates and state_fallback_candidates:
        per_brand_candidates = state_fallback_candidates
        notes.append(
            f"No direct postcode {postcode} match; used {state} state distributor plans."
        )

    if not per_brand_candidates:
        raise RuntimeError(f"No live CDR plans returned for {state} (postcode={postcode}).")

    detail_tasks = [
        fetch_cdr_plan_raw_detail(brand, str(p["planId"]))
        for brand, p in per_brand_candidates[:limit]
    ]
    detail_results = await asyncio.gather(*detail_tasks, return_exceptions=True)

    normalized: list[TariffPlanSummary] = []
    for (brand, _p), d_res in zip(per_brand_candidates[:limit], detail_results, strict=True):
        if isinstance(d_res, BaseException):
            continue
        raw_detail, d_status = d_res
        cache_statuses.append(d_status)
        detail = normalize_cdr_plan_detail(brand, raw_detail, state)
        if detail is not None:
            summary_fields = detail.model_dump(
                exclude={"tariff_periods", "solar_fit_tiers", "source_url"}
            )
            normalized.append(TariffPlanSummary(**summary_fields))

    if not normalized:
        raise RuntimeError(f"Could not normalize any CDR tariff plans for {state}.")

    agg_status = "hit"
    if "stale_fallback" in cache_statuses:
        agg_status = "stale_fallback"
    elif "refreshed" in cache_statuses:
        agg_status = "refreshed"

    return normalized, agg_status, notes
