import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { App } from './App';
import * as solarClient from './api/solarClient';
import type { QuoteResponseData } from './types/solar';

vi.mock('./components/Map2DViewer', () => ({
  Map2DViewer: () => <div data-testid="mock-2d-map">2D Map Loaded</div>,
}));

vi.mock('./components/Model3DViewer', () => ({
  Model3DViewer: () => <div data-testid="mock-3d-model">3D Model Loaded</div>,
}));

const MOCK_QUOTE: QuoteResponseData = {
  data_mode: 'osm_fallback',
  location: { lat: 48.8511, lon: 2.3502, address: '1 Rue Maître Albert, Paris' },
  building_heights: {
    target_building_height_m: 8.0,
    target_eaves_height_m: 8.0,
    target_roof_peak_m: 8.0,
    surrounding_buildings_count: 12,
    surrounding_trees_count: 0,
    max_neighbor_height_m: 20.0,
    max_tree_height_m: 0.0,
  },
  roof_facets: [
    {
      facet_id: 'facet-1',
      area_m2: 120,
      usable_area_m2: 90,
      tilt_deg: 15,
      azimuth_deg: 180,
      mean_solar_access: 0.92,
      panel_count: 20,
      estimated_annual_kwh: 9800,
    },
  ],
  placement: {
    total_panels: 20,
    total_capacity_kwp: 8.6,
    total_usable_area_m2: 90,
    total_roof_area_m2: 120,
    estimated_annual_kwh: 9800,
    mean_solar_access: 0.92,
  },
  energy_yield: {
    annual_production_kwh: 9800,
    annual_consumption_kwh: 6600,
    self_consumption_pct: 38.0,
    self_consumed_kwh: 3724,
    exported_kwh: 6076,
    grid_imported_kwh: 2876,
    bill_offset_pct: 56.4,
    shading_loss_pct: 8.0,
    system_losses_pct: 14.0,
    monthly_breakdown: [
      { month: 'Jan', production_kwh: 420, consumption_kwh: 550 },
      { month: 'Feb', production_kwh: 560, consumption_kwh: 550 },
      { month: 'Mar', production_kwh: 850, consumption_kwh: 550 },
      { month: 'Apr', production_kwh: 980, consumption_kwh: 550 },
      { month: 'May', production_kwh: 1120, consumption_kwh: 550 },
      { month: 'Jun', production_kwh: 1200, consumption_kwh: 550 },
      { month: 'Jul', production_kwh: 1250, consumption_kwh: 550 },
      { month: 'Aug', production_kwh: 1100, consumption_kwh: 550 },
      { month: 'Sep', production_kwh: 880, consumption_kwh: 550 },
      { month: 'Oct', production_kwh: 650, consumption_kwh: 550 },
      { month: 'Nov', production_kwh: 440, consumption_kwh: 550 },
      { month: 'Dec', production_kwh: 350, consumption_kwh: 550 },
    ],
  },
  system_bom: {
    panel_count: 20,
    panel_watts: 430,
    dc_capacity_kwp: 8.6,
    recommended_inverter_type: 'string',
    inverter_ac_kw: 7.48,
    dc_ac_ratio: 1.15,
    racking_type: 'Pitched Tile Roof Hooks',
    battery_kwh: 0,
    scaffolding_recommended: true,
  },
  financials: {
    currency: 'EUR',
    equipment_cost: 8170,
    racking_and_bos_cost: 1548,
    installation_and_permitting_cost: 4520,
    battery_cost: 0,
    gross_capex: 14238,
    incentives: 0,
    net_capex: 14238,
    year1_savings: 1417,
    payback_years: 10.0,
    lifetime_25yr_savings: 51200,
    roi_25yr_pct: 259.6,
    lcoe_per_kwh: 0.061,
    co2_offset_tonnes_per_year: 4.12,
  },
  assumptions_used: [],
  geojson: {
    buildings: { type: 'FeatureCollection', features: [] },
    trees: { type: 'FeatureCollection', features: [] },
    roof_facets: { type: 'FeatureCollection', features: [] },
    usable_area: { type: 'FeatureCollection', features: [] },
    panels: { type: 'FeatureCollection', features: [] },
  },
};

describe('Panpro Solar API Frontend', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('renders empty state and submits address to show 2D/3D and quote report', async () => {
    vi.spyOn(solarClient, 'fetchSolarQuote').mockResolvedValue(MOCK_QUOTE);
    vi.spyOn(solarClient, 'fetch3dMeshGlb').mockResolvedValue(new ArrayBuffer(8));

    render(<App />);
    expect(screen.getByText(/Ready to Analyze a Solar Site/i)).toBeTruthy();

    const addrInput = screen.getByLabelText(/Full Street Address/i);
    fireEvent.change(addrInput, { target: { value: '17 Swanson Ct, Belconnen ACT' } });

    fireEvent.click(screen.getByRole('button', { name: /Analyze Site & Generate Quote/i }));

    await waitFor(() => {
      expect(screen.getByTestId('mock-2d-map')).toBeTruthy();
    });

    expect(screen.getByText(/20 panels/i)).toBeTruthy();
    expect(screen.getByText(/8.6 kWp DC/i)).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: /3D Model/i }));
    expect(screen.getByTestId('mock-3d-model')).toBeTruthy();
  });

  it('shows error banner when quote request fails', async () => {
    vi.spyOn(solarClient, 'fetchSolarQuote').mockRejectedValue(new Error('Geocoding failed'));
    vi.spyOn(solarClient, 'fetch3dMeshGlb').mockResolvedValue(new ArrayBuffer(8));

    render(<App />);
    const addrInput = screen.getByLabelText(/Full Street Address/i);
    fireEvent.change(addrInput, { target: { value: 'Unknown Street' } });

    fireEvent.click(screen.getByRole('button', { name: /Analyze Site & Generate Quote/i }));

    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('Geocoding failed');
    });
  });

  it('populates country/state/city dropdowns and selects an autocomplete suggestion', async () => {
    vi.spyOn(solarClient, 'fetchAddressSuggestions').mockResolvedValue([
      { display_name: '17 Swanson Ct, Belconnen ACT 2617, Australia', lat: -35.2392, lon: 149.069 },
    ]);
    const quoteSpy = vi.spyOn(solarClient, 'fetchSolarQuote').mockResolvedValue(MOCK_QUOTE);
    vi.spyOn(solarClient, 'fetch3dMeshGlb').mockResolvedValue(new ArrayBuffer(8));

    render(<App />);
    const countrySelect = screen.getByLabelText('Country') as HTMLSelectElement;
    fireEvent.change(countrySelect, { target: { value: 'AU' } });

    const addrInput = screen.getByLabelText(/Full Street Address/i);
    fireEvent.change(addrInput, { target: { value: '17 Swanson' } });

    await waitFor(() => {
      expect(screen.getByText('17 Swanson Ct, Belconnen ACT 2617, Australia')).toBeTruthy();
    });

    fireEvent.click(screen.getByText('17 Swanson Ct, Belconnen ACT 2617, Australia'));
    fireEvent.click(screen.getByRole('button', { name: /Analyze Site & Generate Quote/i }));

    await waitFor(() => {
      expect(quoteSpy).toHaveBeenCalled();
    });
    expect(quoteSpy.mock.calls[0][0].lat).toBe(-35.2392);
    expect(quoteSpy.mock.calls[0][0].lon).toBe(149.069);
  });
});
