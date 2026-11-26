"""Financial quotation and Bill of Materials (BOM) tools for MCP server."""

from __future__ import annotations

import httpx
from config import settings


async def calculate_solar_quotation(
    system_capacity_kw: float,
    panel_count: int,
    annual_energy_kwh: float,
    currency: str = "AUD",
    electricity_rate: float = 0.28,
    feed_in_tariff: float = 0.07,
    battery_kwh: float = 0.0,
) -> dict:
    """Calculate a 25-year financial solar quotation, Bill of Materials, and ROI metrics.

    Args:
        system_capacity_kw: Total peak DC system capacity in kilowatts (kW).
        panel_count: Total physical solar modules.
        annual_energy_kwh: Estimated annual generation in kilowatt-hours.
        currency: 3-letter currency code (defaults to AUD).
        electricity_rate: Retail electricity tariff per kWh in local currency.
        feed_in_tariff: Feed-in export tariff per kWh in local currency.
        battery_kwh: Optional battery energy storage capacity in kWh.
    """
    if system_capacity_kw <= 0 or panel_count <= 0:
        return {"error": "System capacity and panel count must be positive numbers"}

    url = f"{settings.solar_api_base_url}/v1/solar/quote"
    payload = {
        "system_capacity_kw": system_capacity_kw,
        "panel_count": panel_count,
        "annual_energy_kwh": annual_energy_kwh,
        "currency": currency or settings.default_currency,
        "electricity_rate": electricity_rate,
        "feed_in_tariff": feed_in_tariff,
        "battery_kwh": battery_kwh,
    }

    try:
        async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code == 200:
                body = resp.json()
                data = body.get("data", {})
                bom = data.get("bom", {})
                financials = data.get("financials", {})
                return {
                    "success": True,
                    "currency": data.get("currency", currency),
                    "total_system_cost": bom.get("total_gross_cost"),
                    "net_investment_cost": bom.get("net_cost_after_rebate"),
                    "payback_years": financials.get("simple_payback_years"),
                    "lcoe_per_kwh": financials.get("lcoe"),
                    "lifetime_25yr_savings": financials.get("lifetime_savings_25yr"),
                    "co2_offset_tonnes_per_year": financials.get("co2_offset_tonnes_annual"),
                    "bill_of_materials": {
                        "panels": f"{panel_count}x Tier-1 High-Efficiency Modules",
                        "inverter": bom.get("inverter_type", "Hybrid String Inverter"),
                        "racking": bom.get("racking_type", "Flush Roof Racking"),
                        "battery_storage_kwh": battery_kwh,
                    },
                }
            return {
                "error": f"Quotation calculation failed with status {resp.status_code}",
                "details": resp.text,
            }
    except Exception as exc:
        return {"error": f"Failed to calculate quotation: {exc!s}"}
