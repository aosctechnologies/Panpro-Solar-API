"""Engineering BOM, monthly energy yield, and financial quotation engine."""

from __future__ import annotations

from app.core.solar_math import estimate_monthly_poa_kwh_per_kwp
from app.schemas.solar import (
    BuildingHeightSummary,
    EnergyYieldEstimate,
    FinancialQuoteSummary,
    MonthlyEnergyPoint,
    PlacementSummary,
    QuoteRequest,
    RoofFacetSummary,
    SystemBomSummary,
)

MONTH_NAMES = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]


def build_quote(
    req: QuoteRequest,
    lat: float,
    lon: float,
    avg_cloud_cover_pct: float,
    building_heights: BuildingHeightSummary,
    roof_facets: list[RoofFacetSummary],
    placement: PlacementSummary,
) -> tuple[EnergyYieldEstimate, SystemBomSummary, FinancialQuoteSummary, list[str]]:
    """Compute monthly yield, BOM, and 25-year financial quotation from site analysis."""
    assumptions: list[str] = []

    monthly_cons = req.monthly_consumption_kwh
    if monthly_cons is None:
        monthly_cons = 450.0
        assumptions.append("monthly_consumption_kwh not provided; defaulted to 450 kWh/month.")

    roof_mat = req.roof_material
    if roof_mat is None:
        roof_mat = "tile"
        assumptions.append("roof_material not provided; defaulted to 'tile' racking.")

    if req.tariff_plan_id or req.tariff_source:
        label = " / ".join(p for p in (req.tariff_source, req.tariff_plan_id) if p)
        supply_note = (
            f", supply {req.daily_supply_charge:.4f}/day"
            if req.daily_supply_charge is not None
            else ""
        )
        assumptions.append(
            f"Live utility tariff applied ({label}): "
            f"{req.electricity_rate:.4f} {req.currency.upper()}/kWh import, "
            f"{req.feed_in_tariff:.4f} {req.currency.upper()}/kWh feed-in{supply_note}."
        )

    # Monthly production aggregated across all facets with placed panels
    monthly_totals = [0.0] * 12
    for f in roof_facets:
        if f.panel_count <= 0:
            continue
        f_kwp = (f.panel_count * req.panel_watts) / 1000.0
        spec_monthly = estimate_monthly_poa_kwh_per_kwp(
            lat=lat,
            lon=lon,
            tilt_deg=f.tilt_deg,
            azimuth_deg=f.azimuth_deg,
            avg_cloud_cover_pct=avg_cloud_cover_pct,
            system_losses=req.system_losses,
        )
        for m_idx in range(12):
            monthly_totals[m_idx] += spec_monthly[m_idx] * f_kwp * f.mean_solar_access

    monthly_breakdown = [
        MonthlyEnergyPoint(
            month=MONTH_NAMES[i],
            production_kwh=round(monthly_totals[i], 1),
            consumption_kwh=round(monthly_cons, 1),
        )
        for i in range(12)
    ]

    annual_prod = round(sum(monthly_totals), 1)
    annual_cons = round(monthly_cons * 12.0, 1)

    # Self-consumption heuristic: ~38% without battery, ~78% with battery
    base_sc_pct = 78.0 if (req.include_battery and req.battery_kwh > 0.0) else 38.0
    self_consumed = min(annual_prod * (base_sc_pct / 100.0), annual_cons)
    exported = max(0.0, annual_prod - self_consumed)
    imported = max(0.0, annual_cons - self_consumed)
    actual_sc_pct = round((self_consumed / annual_prod * 100.0) if annual_prod > 0 else 0.0, 1)
    bill_offset = round(
        min(100.0, (self_consumed / annual_cons * 100.0) if annual_cons > 0 else 0.0),
        1,
    )
    shading_loss_pct = round((1.0 - placement.mean_solar_access) * 100.0, 1)

    energy_yield = EnergyYieldEstimate(
        annual_production_kwh=annual_prod,
        annual_consumption_kwh=annual_cons,
        self_consumption_pct=actual_sc_pct,
        self_consumed_kwh=round(self_consumed, 1),
        exported_kwh=round(exported, 1),
        grid_imported_kwh=round(imported, 1),
        bill_offset_pct=bill_offset,
        shading_loss_pct=shading_loss_pct,
        system_losses_pct=round(req.system_losses * 100.0, 1),
        monthly_breakdown=monthly_breakdown,
    )

    # BOM & inverter recommendation
    dc_kwp = placement.total_capacity_kwp
    active_facets = [f for f in roof_facets if f.panel_count > 0]
    if req.include_battery:
        inv_type = "hybrid"
    elif placement.mean_solar_access < 0.88 or len(active_facets) > 2:
        inv_type = "microinverter"
    else:
        inv_type = "string"

    target_ac_kw = round(dc_kwp / 1.15, 2) if dc_kwp > 0 else 0.0
    # Single-phase residential export cap typically ~5-10 kW
    if req.grid_phase == "single" and target_ac_kw > 10.0:
        assumptions.append("Single-phase grid service: inverter AC capped at 10.0 kW.")
        target_ac_kw = 10.0
    dc_ac_ratio = round(dc_kwp / target_ac_kw, 2) if target_ac_kw > 0 else 0.0

    racking_map = {
        "tile": "Pitched Tile Roof Hooks & Anodized Aluminum Rails",
        "metal": "Standing-Seam / Corrugated Metal Clamps & Rails",
        "shingle": "Asphalt Shingle Flashings & Lag-Bolt Rails",
        "flat_concrete": "Ballasted 10-deg Tilt Frames (Concrete/Membrane)",
    }
    battery_kwh = req.battery_kwh if req.include_battery else 0.0
    scaffolding = building_heights.target_eaves_height_m >= 5.0

    bom = SystemBomSummary(
        panel_count=placement.total_panels,
        panel_watts=req.panel_watts,
        dc_capacity_kwp=dc_kwp,
        recommended_inverter_type=inv_type,  # type: ignore[arg-type]
        inverter_ac_kw=target_ac_kw,
        dc_ac_ratio=dc_ac_ratio,
        racking_type=racking_map[roof_mat],
        battery_kwh=battery_kwh,
        scaffolding_recommended=scaffolding,
    )

    # Financials
    equip_cost = round(dc_kwp * req.hardware_cost_per_kwp, 2)
    racking_bos_cost = round(dc_kwp * (260.0 if roof_mat == "flat_concrete" else 180.0), 2)
    install_cost = round(dc_kwp * req.install_cost_per_kwp + (650.0 if scaffolding else 0.0), 2)
    batt_cost = round(battery_kwh * req.battery_cost_per_kwh, 2)
    gross_capex = round(equip_cost + racking_bos_cost + install_cost + batt_cost, 2)
    net_capex = round(max(0.0, gross_capex - req.incentive_amount), 2)

    year1_savings = round(
        self_consumed * req.electricity_rate + exported * req.feed_in_tariff,
        2,
    )
    payback = round(net_capex / year1_savings, 1) if year1_savings > 0 else None

    lifetime_savings = 0.0
    lifetime_kwh = 0.0
    deg = req.panel_degradation_pct / 100.0
    esc = req.tariff_escalation_pct / 100.0
    for yr in range(25):
        yr_factor = (1.0 - deg) ** yr
        rate_factor = (1.0 + esc) ** yr
        lifetime_kwh += annual_prod * yr_factor
        lifetime_savings += year1_savings * yr_factor * rate_factor

    lifetime_savings = round(lifetime_savings, 2)
    roi_pct = (
        round(((lifetime_savings - net_capex) / net_capex) * 100.0, 1)
        if net_capex > 0
        else 0.0
    )
    lcoe = round(net_capex / lifetime_kwh, 4) if lifetime_kwh > 0 else 0.0
    co2_tonnes = round((annual_prod * 0.42) / 1000.0, 2)

    financials = FinancialQuoteSummary(
        currency=req.currency.upper(),
        equipment_cost=equip_cost,
        racking_and_bos_cost=racking_bos_cost,
        installation_and_permitting_cost=install_cost,
        battery_cost=batt_cost,
        gross_capex=gross_capex,
        incentives=round(req.incentive_amount, 2),
        net_capex=net_capex,
        year1_savings=year1_savings,
        payback_years=payback,
        lifetime_25yr_savings=lifetime_savings,
        roi_25yr_pct=roi_pct,
        lcoe_per_kwh=lcoe,
        co2_offset_tonnes_per_year=co2_tonnes,
    )

    return energy_yield, bom, financials, assumptions
