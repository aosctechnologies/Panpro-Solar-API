export type RoofMaterial = 'tile' | 'metal' | 'shingle' | 'flat_concrete';
export type GridPhase = 'single' | 'three';

export interface ApiError {
  code: string;
  message: string;
  details?: Record<string, unknown> | null;
}

export interface ApiResponse<T> {
  success: boolean;
  data: T | null;
  error: ApiError | null;
  meta: Record<string, unknown>;
}

export interface GeoJSONGeometry {
  type: string;
  coordinates: unknown;
}

export interface GeoJSONFeature {
  type: 'Feature';
  geometry: GeoJSONGeometry;
  properties: Record<string, unknown>;
}

export interface GeoJSONFeatureCollection {
  type: 'FeatureCollection';
  features: GeoJSONFeature[];
}

export interface QuoteRequest {
  address?: string;
  lat?: number;
  lon?: number;
  dsm_id?: string;
  dtm_id?: string;
  radius_m: number;
  panel_width_m: number;
  panel_height_m: number;
  panel_watts: number;
  setback_m: number;
  min_solar_access: number;
  system_losses: number;
  monthly_consumption_kwh?: number;
  electricity_rate: number;
  feed_in_tariff: number;
  daily_supply_charge?: number;
  tariff_plan_id?: string;
  tariff_source?: string;
  currency: string;
  roof_material?: RoofMaterial;
  target_building_id?: string;
  nudge_east_m?: number;
  nudge_north_m?: number;
  grid_phase: GridPhase;
  include_battery: boolean;
  battery_kwh: number;
  incentive_amount: number;
  exclusion_polygons?: [number, number][][];
  custom_footprint?: [number, number][];
}

export interface BuildingHeightSummary {
  target_building_height_m: number;
  target_eaves_height_m: number;
  target_roof_peak_m: number;
  surrounding_buildings_count: number;
  surrounding_trees_count: number;
  max_neighbor_height_m: number;
  max_tree_height_m: number;
}

export interface RoofFacetSummary {
  facet_id: string;
  area_m2: number;
  usable_area_m2: number;
  tilt_deg: number;
  azimuth_deg: number;
  mean_solar_access: number;
  panel_count: number;
  estimated_annual_kwh: number;
}

export interface PlacementSummary {
  total_panels: number;
  total_capacity_kwp: number;
  total_usable_area_m2: number;
  total_roof_area_m2: number;
  estimated_annual_kwh: number;
  mean_solar_access: number;
}

export interface MonthlyEnergyPoint {
  month: string;
  production_kwh: number;
  consumption_kwh: number;
}

export interface EnergyYieldEstimate {
  annual_production_kwh: number;
  annual_consumption_kwh: number;
  self_consumption_pct: number;
  self_consumed_kwh: number;
  exported_kwh: number;
  grid_imported_kwh: number;
  bill_offset_pct: number;
  shading_loss_pct: number;
  system_losses_pct: number;
  monthly_breakdown: MonthlyEnergyPoint[];
}

export interface SystemBomSummary {
  panel_count: number;
  panel_watts: number;
  dc_capacity_kwp: number;
  recommended_inverter_type: 'string' | 'microinverter' | 'hybrid';
  inverter_ac_kw: number;
  dc_ac_ratio: number;
  racking_type: string;
  battery_kwh: number;
  scaffolding_recommended: boolean;
}

export interface FinancialQuoteSummary {
  currency: string;
  equipment_cost: number;
  racking_and_bos_cost: number;
  installation_and_permitting_cost: number;
  battery_cost: number;
  gross_capex: number;
  incentives: number;
  net_capex: number;
  year1_savings: number;
  payback_years: number | null;
  lifetime_25yr_savings: number;
  roi_25yr_pct: number;
  lcoe_per_kwh: number;
  co2_offset_tonnes_per_year: number;
}

export interface QuoteResponseData {
  data_mode: 'dsm' | 'osm_fallback';
  location: {
    lat: number;
    lon: number;
    address?: string;
    building_name?: string;
  };
  building_heights: BuildingHeightSummary;
  roof_facets: RoofFacetSummary[];
  placement: PlacementSummary;
  energy_yield: EnergyYieldEstimate;
  system_bom: SystemBomSummary;
  financials: FinancialQuoteSummary;
  assumptions_used: string[];
  geojson: {
    buildings: GeoJSONFeatureCollection;
    trees: GeoJSONFeatureCollection;
    roof_facets: GeoJSONFeatureCollection;
    usable_area: GeoJSONFeatureCollection;
    panels: GeoJSONFeatureCollection;
  };
}

export interface UploadDsmResponseData {
  raster_id: string;
  filename: string;
  crs: string;
  bounds_wgs84: number[];
  resolution_m: [number, number];
  size_bytes: number;
}

export interface AddressSuggestion {
  display_name: string;
  lat: number;
  lon: number;
  postcode?: string | null;
  state?: string | null;
  city?: string | null;
  country?: string | null;
  country_code?: string | null;
}
