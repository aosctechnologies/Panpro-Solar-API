# Implementation Plan: Streamline Site Input Panel by Removing Manual Quotation & Estimation Inputs

**Date**: 2026-11-30  
**Feature Name**: `remove-quotation-estimation-inputs`  
**Target Scope**: `solar-web/src/components/SiteInputPanel.tsx`, `solar-web/src/App.test.tsx`

---

## 1. Existing Implementation Analysis
Currently, `solar-web/src/components/SiteInputPanel.tsx` contains:
- A collapsible accordion section titled **"Quotation & System Parameters"** (lines 496–633).
- 11 manual configuration inputs:
  1. `Monthly Usage (kWh)`
  2. `Currency`
  3. `AuTariffControl` (state-level utility tariff lookup)
  4. `Import Rate (/kWh)`
  5. `Feed-in Rate (/kWh)`
  6. `Roof Material` (Tile, Metal, Shingle, Flat Concrete)
  7. `Grid Phase` (Single, Three)
  8. `Panel Watts (W)`
  9. `Min Solar Access`
  10. `Incentive / Rebate`
  11. `Include Battery (10 kWh)`
- The primary action button says: `"Analyze Site & Generate Quote"`.

This creates unnecessary visual clutter and friction for users who only want to enter their site address/coordinates and get an instant solar CAD layout and quotation report.

---

## 2. Problem Definition & Desired Outcome
- **Requirement**: Remove all manual quotation and estimation inputs from the user interface.
- **Desired User Experience**:
  - The input panel only prompts for site location: **Address** (with cascading Country/State/City & global search) OR **Coordinates (Lat / Lon)**, plus the optional **DSM GeoTIFF upload**.
  - A clean, prominent button: **"Analyze Site"**.
  - All quotation, panel, and financial calculations continue functioning without interruption by sending robust, production-grade defaults under the hood to the backend API (`/v1/solar/analyze-and-quote`).

---

## 3. Dependency & File Inspection
1. `solar-web/src/components/SiteInputPanel.tsx`:
   - Remove unused state hooks (`monthlyKwh`, `electricityRate`, `feedInTariff`, `tariffMeta`, `currency`, `roofMaterial`, `gridPhase`, `includeBattery`, `batteryKwh`, `incentiveAmount`, `minSolarAccess`, `panelWatts`, `showAdvanced`).
   - Remove unused component imports: `CurrencySelect`, `AuTariffControl`, and `SlidersHorizontal`.
   - Remove JSX accordion and input fields.
   - Construct `req: QuoteRequest` in `handleFormSubmit` using clean, constant defaults.
   - Update submit button label to `"Analyze Site"`.
2. `solar-web/src/App.test.tsx`:
   - Update button selector regex from `/Analyze Site & Generate Quote/i` to `/Analyze Site/i`.
3. `solar-web/src/components/AuTariffControl.test.tsx`:
   - Retain component unit tests as `AuTariffControl` remains available as an independent module.

---

## 4. Impact Analysis
- **Breaking Changes**: None. The backend API schema (`QuoteRequest`) remains completely unchanged.
- **Backend Compatibility**: The backend already accepts all these fields in `QuoteRequest` with default fallback handling in `pipeline_runner.py` and `quote_engine.py`.
- **User Interface**: Substantially cleaner layout, zero layout jumping from expanding accordions, faster user interaction.

---

## 5. Phased Implementation Roadmap

### Phase 1: Streamline `SiteInputPanel.tsx`
- Remove the quotation and estimation inputs JSX markup.
- Remove unused React state variables and helper callbacks (`handleApplyTariff`).
- Clean up unused imports (`CurrencySelect`, `AuTariffControl`, `SlidersHorizontal`).
- Update `handleFormSubmit` to supply standard defaults:
  - `panel_watts: 430`
  - `panel_width_m: 1.134`
  - `panel_height_m: 1.722`
  - `min_solar_access: 0.55`
  - `monthly_consumption_kwh: 550`
  - `electricity_rate: 0.28`
  - `feed_in_tariff: 0.07`
  - `currency: 'AUD'`
  - `roof_material: 'tile'`
  - `grid_phase: 'single'`
  - `include_battery: false`
- Update button text to `"Analyze Site"` (loading: `"Analyzing site..."`).

### Phase 2: Update Frontend Tests
- In `solar-web/src/App.test.tsx`, update test button queries to match `/Analyze Site/i`.
- Run `npm test -- --run` to ensure all 5 Vitest tests pass.
- Run `npx tsc --noEmit` to ensure 0 TypeScript compilation errors.

### Phase 3: Verification & Visual Confirmation
- Verify backend FastAPI integration with `pytest solar-api/tests`.
- Verify the Vite dev server renders the clean sidebar correctly.

---

## 6. Acceptance Criteria
1. The "Quotation & System Parameters" accordion and all 11 child inputs are completely removed from the DOM.
2. The user can submit an Address or Coordinates and receive the full 2D heatmap, 3D building mesh, and quotation metrics card without any missing-parameter errors.
3. TypeScript compiles with 0 errors (`npx tsc --noEmit`).
4. All Vitest tests pass cleanly.
