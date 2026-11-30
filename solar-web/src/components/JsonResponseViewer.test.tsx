import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { JsonResponseViewer } from './JsonResponseViewer';
import type { QuoteResponseData } from '../types/solar';

const MOCK_DATA: QuoteResponseData = {
  data_mode: 'dsm',
  location: {
    lat: -34.92878,
    lon: 138.59113,
    address: '200, Grote Street, Adelaide SA',
    building_name: 'Adelaide University Village',
  },
  building_heights: {
    target_building_height_m: 8.42,
    target_eaves_height_m: 6.1,
    target_roof_peak_m: 8.42,
    surrounding_buildings_count: 14,
    surrounding_trees_count: 3,
    max_neighbor_height_m: 24.5,
    max_tree_height_m: 12.0,
  },
  roof_facets: [
    {
      facet_id: 'facet-0',
      area_m2: 245.5,
      usable_area_m2: 180.2,
      tilt_deg: 18.0,
      azimuth_deg: 0.0,
      mean_solar_access: 0.88,
      panel_count: 42,
      estimated_annual_kwh: 26800,
    },
  ],
  placement: {
    total_panels: 42,
    total_capacity_kwp: 18.06,
    total_usable_area_m2: 180.2,
    total_roof_area_m2: 245.5,
    estimated_annual_kwh: 26800,
    mean_solar_access: 0.88,
  },
  energy_yield: {
    annual_production_kwh: 26800,
    annual_consumption_kwh: 6600,
    self_consumption_pct: 35.2,
    self_consumed_kwh: 9433,
    exported_kwh: 17367,
    grid_imported_kwh: 0,
    bill_offset_pct: 100.0,
    shading_loss_pct: 4.5,
    system_losses_pct: 14.0,
    monthly_breakdown: [],
  },
  system_bom: {
    panel_count: 42,
    panel_watts: 430,
    dc_capacity_kwp: 18.06,
    recommended_inverter_type: 'string',
    inverter_ac_kw: 15.0,
    dc_ac_ratio: 1.2,
    racking_type: 'Pitched Tile Roof Hooks',
    battery_kwh: 0,
    scaffolding_recommended: true,
  },
  financials: {
    currency: 'AUD',
    equipment_cost: 16500,
    racking_and_bos_cost: 3200,
    installation_and_permitting_cost: 7500,
    battery_cost: 0,
    gross_capex: 27200,
    incentives: 0,
    net_capex: 27200,
    year1_savings: 3250,
    payback_years: 8.4,
    lifetime_25yr_savings: 105000,
    roi_25yr_pct: 286.0,
    lcoe_per_kwh: 0.052,
    co2_offset_tonnes_per_year: 11.2,
  },
  assumptions_used: ['Standard 430W N-type TOPCon modules'],
  geojson: {
    buildings: { type: 'FeatureCollection', features: [] },
    trees: { type: 'FeatureCollection', features: [] },
    roof_facets: { type: 'FeatureCollection', features: [] },
    usable_area: { type: 'FeatureCollection', features: [] },
    panels: { type: 'FeatureCollection', features: [] },
  },
};

describe('JsonResponseViewer', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('renders the complete JSON payload with lines and size indicators', () => {
    render(<JsonResponseViewer data={MOCK_DATA} />);
    expect(screen.getByRole('region', { name: /Formatted JSON Response/i })).toBeTruthy();
    expect(screen.getByText(/Adelaide University Village/i)).toBeTruthy();
    expect(screen.getByText(/lines/i)).toBeTruthy();
    expect(screen.getByText(/KB/i)).toBeTruthy();
  });

  it('filters JSON down to specific section when a filter pill is clicked', () => {
    render(<JsonResponseViewer data={MOCK_DATA} />);
    const facetPill = screen.getByRole('button', { name: /^Roof Facets$/i });
    fireEvent.click(facetPill);

    const container = screen.getByRole('region', { name: /Formatted JSON Response/i });
    expect(container.textContent).toContain('roof_facets');
    expect(container.textContent).toContain('facet-0');
  });

  it('copies formatted JSON to clipboard when clicking Copy JSON button', async () => {
    const writeTextSpy = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, {
      clipboard: {
        writeText: writeTextSpy,
      },
    });

    render(<JsonResponseViewer data={MOCK_DATA} />);
    const copyBtn = screen.getByRole('button', { name: /Copy JSON/i });
    fireEvent.click(copyBtn);

    await waitFor(() => {
      expect(writeTextSpy).toHaveBeenCalled();
      expect(screen.getByText(/Copied!/i)).toBeTruthy();
    });
  });

  it('triggers file download when clicking Download button', () => {
    const createObjectURLSpy = vi.fn().mockReturnValue('blob:mock-url');
    const revokeObjectURLSpy = vi.fn();
    window.URL.createObjectURL = createObjectURLSpy;
    window.URL.revokeObjectURL = revokeObjectURLSpy;
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});

    render(<JsonResponseViewer data={MOCK_DATA} />);
    const downloadBtn = screen.getByRole('button', { name: /Download \.json/i });
    fireEvent.click(downloadBtn);

    expect(createObjectURLSpy).toHaveBeenCalled();
    expect(clickSpy).toHaveBeenCalled();
    expect(revokeObjectURLSpy).toHaveBeenCalledWith('blob:mock-url');
    clickSpy.mockRestore();
  });
});
