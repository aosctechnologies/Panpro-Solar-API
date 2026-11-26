"""Pydantic schemas for Australian dynamic utility tariff feeds (all 8 states/territories)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

AuStateCode = Literal["NSW", "VIC", "QLD", "SA", "WA", "TAS", "ACT", "NT"]
CustomerType = Literal["RESIDENTIAL", "BUSINESS"]
TariffSourceType = Literal["cdr_eme", "wa_synergy_regulated", "nt_jacana_regulated"]


class TariffPlanSummary(BaseModel):
    """Normalized electricity tariff summary in AUD (GST-inclusive)."""

    brand: str
    brand_name: str
    plan_id: str
    display_name: str
    state: AuStateCode
    distributors: list[str] = Field(default_factory=list)
    customer_type: CustomerType = "RESIDENTIAL"
    tariff_type: Literal["SINGLE_RATE", "TIME_OF_USE", "DEMAND", "REGULATED"] = "SINGLE_RATE"
    import_rate_aud_kwh: float = Field(gt=0.0)
    feed_in_tariff_aud_kwh: float = Field(ge=0.0)
    daily_supply_charge_aud: float | None = Field(default=None, ge=0.0)
    gst_included: bool = True
    source: TariffSourceType
    last_updated: str | None = None


class TariffPlanDetail(TariffPlanSummary):
    """Detailed tariff breakdown including time-of-use windows and feed-in tiers."""

    tariff_periods: list[dict[str, Any]] = Field(default_factory=list)
    solar_fit_tiers: list[dict[str, Any]] = Field(default_factory=list)
    source_url: str


class AuTariffLookupData(BaseModel):
    """Live tariff lookup response for any Australian state, city, suburb, or postcode."""

    state: AuStateCode
    postcode: str | None = None
    resolved_from: Literal["postcode", "city_geocoded", "coords_geocoded", "state_fallback"]
    distributors: list[str] = Field(default_factory=list)
    median_import_rate_aud_kwh: float = Field(gt=0.0)
    median_feed_in_tariff_aud_kwh: float = Field(ge=0.0)
    median_daily_supply_charge_aud: float | None = Field(default=None, ge=0.0)
    plan_count: int = Field(ge=0)
    plans: list[TariffPlanSummary] = Field(default_factory=list)
    cache_status: Literal["hit", "refreshed", "stale_fallback"] = "refreshed"
    notes: list[str] = Field(default_factory=list)
