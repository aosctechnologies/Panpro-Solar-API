# Implementation Plan: Apple-Grade Frontend Revamp & Comprehensive Variable Coverage

**Date:** 2026-11-26  
**Status:** Approved for Implementation  
**Workspace:** `solar-web/`  
**Goal:** Revamp the frontend applying Apple Design System principles (human interface guidelines, glassmorphism materials, segmented pill controls, SF-style typography, high-density yet breathable cards) and showcase **100% of the variables** present in the Solar API JSON response.

---

## 1. Existing Implementation Analysis
The current frontend displays core metrics and maps, but several rich variables from the API JSON response are currently unrepresented or only displayed as plain text without specialized visualizations:
- `building_heights`: `target_eaves_height_m`, `target_roof_peak_m`, `surrounding_trees_count`, `max_neighbor_height_m`, `max_tree_height_m` have no visual cross-section/elevation diagram.
- `roof_facets`: `tilt_deg`, `azimuth_deg` have no visual compass/orientation indicator.
- `placement`: `total_usable_area_m2`, `total_roof_area_m2`, power density (W/m²) lack utilization breakdown gauges.
- `energy_yield`: `self_consumed_kwh`, `exported_kwh`, `grid_imported_kwh`, `system_losses_pct` lack an energy flow balance diagram.
- `financials`: `equipment_cost`, `racking_and_bos_cost`, `installation_and_permitting_cost`, `gross_capex`, `net_capex`, `year1_savings`, `payback_years`, `lifetime_25yr_savings`, `roi_25yr_pct`, `lcoe_per_kwh`, `co2_offset_tonnes_per_year` lack equivalent environmental benchmarks (trees, car km).
- `geojson.panels`: 100 individual panels with `panel_id`, `watts`, `solar_access`, `estimated_annual_kwh`, and `orientation` lack an interactive searchable & filterable CAD panel table.
- `system_bom`: `inverter_ac_kw`, `dc_ac_ratio`, `scaffolding_recommended`, `racking_type` need technical specification badges.

---

## 2. Problem Definition & Desired Outcome
Create a Cupertino-level Solar CAD & Financial Intelligence application that:
1. **Covers 100% of JSON variables** with purposeful, domain-specific visual components.
2. **Adopts Apple Design Ethos**:
   - Refined neutral palette with soft shadows, translucent blur headers, and crisp borders.
   - iOS/macOS segmented capsule switches for view modes (`2D Map`, `3D Twin`, `Split`).
   - Cupertino-style KPI metric widgets with sparklines and comparison indicators.
   - Visual Cross-Section Elevation widget for building & neighbor heights.
   - Compass & Facet Geometry card showing tilt, azimuth ($180^\circ$ South), and roof area utilization.
   - Energy Balance Sankey/Bar breakdown showing $100\%$ bill offset, $19.3\%$ self-consumption, and $27.6\text{ MWh}$ export.
   - Searchable, filterable 100-Panel CAD Directory with instant map highlighting.
   - Environmental Equivalency Widget (CO2 offset converted to trees planted, barrels of oil avoided, passenger vehicle km).
   - Clean client quote sheet with full print layout.

---

## 3. Dependency & File Inspection
### Files to Create / Enhance:
- `src/styles/tokens.css`: Apple-inspired design tokens (translucent surfaces, SF Pro/Inter typography, segmented control capsules, card materials, subtle border rings).
- `src/components/SiteElevationWidget.tsx`: **New** — Visual cross-section diagram showing target building ($8\text{m}$ eaves, $8\text{m}$ peak) vs 39 surrounding obstacles (up to $26\text{m}$).
- `src/components/RoofFacetCompassWidget.tsx`: **New** — Facet geometry with compass rose orientation ($180^\circ$ South azimuth, $0^\circ$ tilt) and area packing efficiency.
- `src/components/PanelCADTable.tsx`: **New** — Searchable, sortable, filterable directory of all 100 panels with solar access and annual kWh.
- `src/components/EnvironmentalImpactWidget.tsx`: **New** — CO2 abatement translated into tangible environmental metrics (trees planted, driving km avoided).
- `src/components/MonthlyYieldChart.tsx`: Apple-styled interactive bar chart with net balance and hover pill.
- `src/components/CashFlowTimelineChart.tsx`: Apple-styled financial breakeven trajectory with zero-axis fill.
- `src/components/Map2DViewer.tsx`: Enhanced 3D building extrusion, panel heatmap, hover tooltip HUD, and panel highlight sync.
- `src/components/QuoteReportPanel.tsx`: Master Apple dashboard orchestrating all modular widgets.
- `src/App.tsx`: Refined Apple-style topbar with segmented view toggle, quick site switcher, and full print action.

---

## 4. Impact Analysis
- 100% frontend changes in `solar-web/`.
- Zero breaking changes to `solar-api`.
- Maintains strict TypeScript types and passes all Vitest tests.

---

## 5. Phased Implementation Roadmap
- **Phase 1**: Refine `tokens.css` with Apple design tokens (SF fonts, glassmorphism, segmented capsules, widget shadows).
- **Phase 2**: Build `SiteElevationWidget.tsx` (Urban canyon obstacle height visualizer).
- **Phase 3**: Build `RoofFacetCompassWidget.tsx` (Azimuth compass & roof facet metrics).
- **Phase 4**: Build `EnvironmentalImpactWidget.tsx` (CO2 offset equivalents).
- **Phase 5**: Build `PanelCADTable.tsx` (Interactive 100-panel CAD table with search & tier filters).
- **Phase 6**: Revamp `QuoteReportPanel.tsx` and `App.tsx` uniting all widgets into an Apple-grade interface.
- **Phase 7**: Verify with typecheck (`npx tsc --noEmit`), unit tests (`npm test`), and production build (`npm run build`).

---

## 6. Acceptance Criteria
- [ ] Every single JSON variable in `QuoteResponseData` is explicitly presented and explained.
- [ ] UI features Apple design elements: segmented pill controls, clean typography, soft card elevations, and quiet chrome.
- [ ] 100 panels can be searched, sorted, and filtered by solar access tier.
- [ ] Visual site elevation and roof compass widgets render cleanly without layout shift.
- [ ] `tsc --noEmit`, `vitest`, and `npm run build` pass with zero errors.
