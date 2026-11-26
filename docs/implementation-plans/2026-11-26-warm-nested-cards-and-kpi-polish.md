# Implementation Plan — Warm Nested Cards, Pill Badges & KPI Layout Polish

**Date**: 2026-11-26  
**Feature**: Warm Nested Cards, Pill Badges & Executive KPI Layout Polish  
**Status**: Pending Approval  

---

## 1. Existing Implementation Analysis
- In `solar-web/src/components/QuoteReportPanel.tsx`, the 6 executive KPI cards (`AppleKpiCard`) are rendered inside a CSS grid with `gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))'`. With 20px-22px internal padding, the usable width drops to ~116px, causing labels and badges to collide.
- The badges (`.badge`) in `solar-web/src/styles/tokens.css` lack `white-space: nowrap` and `flex-shrink: 0`. Any badge text containing spaces (`Optimal Layout`, `Zero Grid Import`, `94% Utilized`, `Pre-Incentive`, `170.74 t CO2/yr`, `0% Shading Loss`, `1 Facet Analyzed`) breaks into multi-line vertical text inside the pill.
- Large numerical values (e.g. `AUD 3,45,106`, `4,06,523.2 kWh`) break across lines at space characters, leaving `AUD` or `kWh` dangling.
- Nested metric containers in `SiteElevationWidget.tsx` and `RoofFacetCompassWidget.tsx` use stark, cold white backgrounds with plain borders instead of the warm sand/cream bed aesthetic specified in Korean Minimal.

---

## 2. Problem Definition & Desired Outcome
1. **Pill Badges**:
   - Every badge must remain strictly on a single line (`white-space: nowrap`, `flex-shrink: 0`).
   - Pill chips must never vertically wrap or distort into oval balls.
2. **Numbers & Units**:
   - Numbers and their currency/units (`AUD 3,45,106`, `406,523 kWh`) must render without line wrapping.
   - Dynamic font-size scaling for large currency/kWh figures (`fontSize: 20px` to `22px`) with `whiteSpace: 'nowrap'`.
3. **KPI Grid Layout**:
   - Expand the KPI card grid to `repeat(auto-fit, minmax(210px, 1fr))` with `gap: 14px`, providing ample space for both the category label and the status pill.
4. **Warm Card Theme & Nested Hierarchy**:
   - Introduce `.card-warm` in `tokens.css`:
     - Surface: `rgba(247, 245, 240, 0.72)` (warm ivory/sand bed).
     - Border: `1px solid rgba(61, 74, 92, 0.08)`.
     - Border-radius: `18px` (`--radius-cards-inner`).
     - Padding: `18px 20px`.
   - Apply `.card-warm` across KPI cards and the nested metric grids in `SiteElevationWidget` and `RoofFacetCompassWidget`.

---

## 3. Dependency & File Inspection
- `solar-web/src/styles/tokens.css`: Add `.card-warm`, `--radius-cards-inner: 18px`, `--bg-card-warm`, and update `.badge` with `white-space: nowrap; flex-shrink: 0;`.
- `solar-web/src/components/QuoteReportPanel.tsx`: Refactor `AppleKpiCard` to use `.card-warm`, adjust KPI grid min-width to `210px`, protect number/currency formatting with `whiteSpace: 'nowrap'`.
- `solar-web/src/components/SiteElevationWidget.tsx`: Add `white-space: nowrap` to header badges; wrap the bottom metrics in a warm nested sub-card.
- `solar-web/src/components/RoofFacetCompassWidget.tsx`: Add `white-space: nowrap` to header badge; wrap the geometry metrics in a warm nested sub-card.

---

## 4. Phased Implementation Roadmap
- **Phase 1**: Update `tokens.css` with `.card-warm` design token, `--radius-cards-inner`, and enforce `white-space: nowrap; flex-shrink: 0;` on `.badge`.
- **Phase 2**: Refactor `QuoteReportPanel.tsx`:
  - Update `gridTemplateColumns` to `repeat(auto-fit, minmax(210px, 1fr))`.
  - Refactor `AppleKpiCard` with `.card-warm`, single-line flex header, and `whiteSpace: 'nowrap'` on values and sub-labels.
- **Phase 3**: Refactor `SiteElevationWidget.tsx` and `RoofFacetCompassWidget.tsx`:
  - Fix header badges with non-wrapping styling and clean gap.
  - Wrap internal metric sections in `.card-warm` beds with clean typography and aligned icons.
- **Phase 4**: Verification & Testing:
  - Run `npx.cmd tsc --noEmit` to verify type safety.
  - Run `npm.cmd test -- --run` to verify all Vitest tests pass.
  - Run `pytest tests/` on backend.
- **Phase 5**: Git Commit & Push:
  - Commit changes with conventional commit `fix(ui): polish warm nested cards, badges, and kpi layout`.
  - Push to remote `main` branch on `https://github.com/aosctechnologies/Panpro-Solar-API.git`.

---

## 5. Acceptance Criteria
1. No badge anywhere in the UI wraps its text onto multiple lines (`white-space: nowrap`).
2. All 6 KPI cards render labels and pill badges on a clean, single row without collision.
3. Currency (`AUD 3,45,106`) and energy (`406,523.2 kWh`) stay on a single line.
4. KPI cards and nested metric widgets display a warm ivory/sand background (`.card-warm`) with soft 18px radii.
5. All automated tests pass with 0 errors.
6. Changes committed and pushed to `aosctechnologies/Panpro-Solar-API.git`.
