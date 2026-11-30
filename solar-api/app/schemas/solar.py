"""Typed request/response models and standard API envelope."""

from __future__ import annotations

from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, Field, model_validator

T = TypeVar("T")


class ApiError(BaseModel):
    """Structured error object inside ApiResponse."""

    code: str
    message: str
    details: dict[str, Any] | None = None


class ApiResponse(BaseModel, Generic[T]):
    """Predictable JSON envelope across all endpoints."""

    success: bool
    data: T | None = None
    error: ApiError | None = None
    meta: dict[str, Any] = Field(default_factory=dict)


class GeoJSONFeature(BaseModel):
    """Minimal GeoJSON Feature."""

    type: Literal["Feature"] = "Feature"
    geometry: dict[str, Any]
    properties: dict[str, Any] = Field(default_factory=dict)


class GeoJSONFeatureCollection(BaseModel):
    """Minimal GeoJSON FeatureCollection."""

    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[GeoJSONFeature] = Field(default_factory=list)


class AnalyzeRequest(BaseModel):
    """Request payload for full rooftop solar analysis & panel optimization."""

    address: str | None = Field(
        default=None,
        description="Home or site street address (used if lat/lon are omitted)",
    )
    lat: float | None = Field(
        default=None,
        ge=-90.0,
        le=90.0,
        description="Target building latitude (WGS84)",
    )
    lon: float | None = Field(
        default=None,
        ge=-180.0,
        le=180.0,
        description="Target building longitude (WGS84)",
    )
    dsm_id: str | None = Field(
        default=None,
        description="Optional ID of an uploaded DSM GeoTIFF from /v1/solar/upload-dsm",
    )
    dtm_id: str | None = Field(
        default=None,
        description="Optional ID of an uploaded DTM GeoTIFF from /v1/solar/upload-dsm",
    )
    radius_m: float = Field(default=60.0, ge=20.0, le=200.0, description="Context analysis radius")
    panel_width_m: float = Field(default=1.134, gt=0.3, le=3.0)
    panel_height_m: float = Field(default=1.722, gt=0.3, le=3.0)
    panel_watts: int = Field(default=430, ge=50, le=1000)
    setback_m: float = Field(default=0.5, ge=0.0, le=3.0)
    min_solar_access: float = Field(default=0.70, ge=0.1, le=1.0)
    system_losses: float = Field(default=0.14, ge=0.0, le=0.5)
    grid_resolution_m: float = Field(default=0.5, ge=0.25, le=2.0)
    target_building_id: str | None = Field(
        default=None,
        description="Optional explicit building ID to target instead of auto-matching",
    )
    nudge_east_m: float = Field(
        default=0.0,
        ge=-25.0,
        le=25.0,
        description="Optional horizontal parallax alignment offset in meters (positive = east)",
    )
    nudge_north_m: float = Field(
        default=0.0,
        ge=-25.0,
        le=25.0,
        description="Optional vertical parallax alignment offset in meters (positive = north)",
    )
    exclusion_polygons: list[list[list[float]]] = Field(
        default_factory=list,
        description="Optional user-defined keep-out polygons in WGS84 coordinates [[[lon, lat], ...], ...]",
    )
    custom_footprint: list[list[float]] | None = Field(
        default=None,
        description="Optional user-supplied or user-edited building footprint polygon in WGS84 coordinates [[lon, lat], ...]",
    )

    @model_validator(mode="after")
    def validate_location_input(self) -> AnalyzeRequest:
        """Require either a home address or both lat and lon."""
        has_coords = self.lat is not None and self.lon is not None
        has_address = self.address is not None and len(self.address.strip()) > 0
        if not has_coords and not has_address:
            raise ValueError("Provide either 'address' or both 'lat' and 'lon'.")
        return self


class RoofFacetSummary(BaseModel):
    """Detected roof plane with slope, orientation, usable area, and shading."""

    facet_id: str
    area_m2: float
    usable_area_m2: float
    tilt_deg: float
    azimuth_deg: float
    mean_solar_access: float
    panel_count: int
    estimated_annual_kwh: float


class SurroundingObject(BaseModel):
    """Height & distance summary for a neighbor building or tree cluster."""

    object_id: str
    kind: Literal["building", "tree"]
    height_m: float
    centroid_offset_m: tuple[float, float]


class BuildingHeightSummary(BaseModel):
    """Target building and surrounding height analysis."""

    target_building_height_m: float
    target_eaves_height_m: float
    target_roof_peak_m: float
    surrounding_buildings_count: int
    surrounding_trees_count: int
    max_neighbor_height_m: float
    max_tree_height_m: float


class PlacementSummary(BaseModel):
    """Aggregated optimal solar panel placement metrics."""

    total_panels: int
    total_capacity_kwp: float
    total_usable_area_m2: float
    total_roof_area_m2: float
    estimated_annual_kwh: float
    mean_solar_access: float


class AnalyzeResponseData(BaseModel):
    """Full structured output of /v1/solar/analyze."""

    data_mode: Literal["dsm", "osm_fallback"]
    location: dict[str, Any]
    building_heights: BuildingHeightSummary
    roof_facets: list[RoofFacetSummary]
    surrounding_objects: list[SurroundingObject]
    placement: PlacementSummary
    geojson: dict[str, GeoJSONFeatureCollection]


class UploadDsmResponseData(BaseModel):
    """Response from /v1/solar/upload-dsm."""

    raster_id: str
    filename: str
    crs: str
    bounds_wgs84: list[float]
    resolution_m: tuple[float, float]
    size_bytes: int


class AddressSuggestion(BaseModel):
    """Single address autocomplete suggestion."""

    display_name: str
    lat: float
    lon: float
    postcode: str | None = None
    state: str | None = None
    city: str | None = None
    country: str | None = None
    country_code: str | None = None


class QuoteRequest(AnalyzeRequest):
    """Full engineering estimation and customer quotation request."""

    monthly_consumption_kwh: float | None = Field(
        default=None,
        gt=0.0,
        description="Customer average monthly electricity usage in kWh",
    )
    electricity_rate: float = Field(default=0.22, gt=0.0, description="Import tariff per kWh")
    feed_in_tariff: float = Field(default=0.08, ge=0.0, description="Export feed-in rate per kWh")
    daily_supply_charge: float | None = Field(
        default=None,
        ge=0.0,
        description="Optional fixed daily supply charge for tariff attribution",
    )
    tariff_plan_id: str | None = Field(
        default=None,
        max_length=120,
        description="Optional live utility tariff plan ID applied",
    )
    tariff_source: str | None = Field(
        default=None,
        max_length=120,
        description="Optional live tariff source/retailer label",
    )
    currency: str = Field(default="USD", min_length=3, max_length=5)
    roof_material: Literal["tile", "metal", "shingle", "flat_concrete"] | None = None
    grid_phase: Literal["single", "three"] = "single"
    include_battery: bool = False
    battery_kwh: float = Field(default=10.0, ge=0.0, le=100.0)
    incentive_amount: float = Field(default=0.0, ge=0.0)
    hardware_cost_per_kwp: float = Field(default=950.0, gt=0.0)
    battery_cost_per_kwh: float = Field(default=550.0, ge=0.0)
    install_cost_per_kwp: float = Field(default=450.0, gt=0.0)
    tariff_escalation_pct: float = Field(default=3.5, ge=0.0, le=15.0)
    panel_degradation_pct: float = Field(default=0.45, ge=0.0, le=2.0)


class MonthlyEnergyPoint(BaseModel):
    """Monthly production vs consumption estimate."""

    month: str
    production_kwh: float
    consumption_kwh: float


class EnergyYieldEstimate(BaseModel):
    """Detailed energy production and self-consumption breakdown."""

    annual_production_kwh: float
    annual_consumption_kwh: float
    self_consumption_pct: float
    self_consumed_kwh: float
    exported_kwh: float
    grid_imported_kwh: float
    bill_offset_pct: float
    shading_loss_pct: float
    system_losses_pct: float
    monthly_breakdown: list[MonthlyEnergyPoint]


class SystemBomSummary(BaseModel):
    """Hardware & Balance-of-System (BOM) specification."""

    panel_count: int
    panel_watts: int
    dc_capacity_kwp: float
    recommended_inverter_type: Literal["string", "microinverter", "hybrid"]
    inverter_ac_kw: float
    dc_ac_ratio: float
    racking_type: str
    battery_kwh: float
    scaffolding_recommended: bool


class FinancialQuoteSummary(BaseModel):
    """Itemized CAPEX, savings, payback, and 25-year ROI."""

    currency: str
    equipment_cost: float
    racking_and_bos_cost: float
    installation_and_permitting_cost: float
    battery_cost: float
    gross_capex: float
    incentives: float
    net_capex: float
    year1_savings: float
    payback_years: float | None
    lifetime_25yr_savings: float
    roi_25yr_pct: float
    lcoe_per_kwh: float
    co2_offset_tonnes_per_year: float


class QuoteResponseData(BaseModel):
    """Complete quotation payload for a Solar Panel Management System."""

    data_mode: Literal["dsm", "osm_fallback"]
    location: dict[str, Any]
    building_heights: BuildingHeightSummary
    roof_facets: list[RoofFacetSummary]
    placement: PlacementSummary
    energy_yield: EnergyYieldEstimate
    system_bom: SystemBomSummary
    financials: FinancialQuoteSummary
    assumptions_used: list[str]
    geojson: dict[str, GeoJSONFeatureCollection]
